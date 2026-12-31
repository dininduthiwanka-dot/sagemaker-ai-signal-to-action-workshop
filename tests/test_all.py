import json, sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from gate import check
from safe_fm import handover_note, redact, validate

LIMITS = json.loads((ROOT / "gate.json").read_text())
CONFIG = dict(model_id="m", system_prompt="p", guardrail_id="g", guardrail_version="1")
GOOD = {"summary": "Router has no signal since morning.", "recommendedAction": "remote_check",
        "customerReply": "We are checking your connection and will update you soon."}


def report(recall, f1):
    return {"multiclass_classification_metrics": {
        "critical_recall": {"value": recall}, "macro_f1": {"value": f1}}}


class Fake:
    def __init__(self, text=None, stop="end_turn", error=None):
        self.text, self.stop, self.error, self.sent = text, stop, error, []

    def converse(self, **request):
        self.sent.append(request)
        if self.error:
            raise self.error
        return {"stopReason": self.stop, "output": {"message": {"content": [{"text": self.text}]}}}


class Tests(unittest.TestCase):
    def run_fm(self, fake, message="No signal"):
        return handover_note(fake, CONFIG, message, "no_connection")

    def test_gate_passes(self):
        self.assertEqual(check(report(.9, .8), LIMITS), [])

    def test_gate_rejects_bad_model(self):
        self.assertEqual(len(check(report(.25, .4), LIMITS)), 2)

    def test_gate_rejects_one_miss(self):
        self.assertEqual(len(check(report(.79, .9), LIMITS)), 1)

    def test_pii_never_leaves(self):
        fake = Fake(json.dumps(GOOD))
        raw = ["199012345678", "901234567V", "0771234567", "+94 77 123 4567", "a.b@example.com",
               "4111 1111 1111 1111", "413011234567890", "FWA-0012345"]
        self.assertEqual(self.run_fm(fake, "Details " + ", ".join(raw))["status"], "ok")
        sent = json.dumps(fake.sent)
        for value in raw:
            self.assertNotIn(value, sent)

    def test_ordinary_text_untouched(self):
        text = "Speed is 2 Mbps since 28 Nov 2026, 3 devices"
        self.assertEqual(redact(text), (text, []))

    def test_guardrail(self):
        self.assertEqual(self.run_fm(Fake("blocked", "guardrail_intervened"))["reason"], "guardrail_intervened")

    def test_timeout(self):
        r = self.run_fm(Fake(error=TimeoutError()))
        self.assertEqual((r["status"], r["note"]), ("manual_review", None))

    def test_invalid_output_retried_then_reviewed(self):
        fake = Fake("not json")
        self.assertEqual(self.run_fm(fake)["reason"], "invalid_model_output")
        self.assertEqual(len(fake.sent), 2)

    def test_rejects_unsafe_outputs(self):
        for change in ({"recommendedAction": "delete_account"}, {"extra": 1},
                       {"customerReply": "We will refund you."}, {"summary": "Call 0771234567"},
                       {"summary": ["x"]}, {"recommendedAction": []}):
            with self.assertRaises((ValueError, TypeError)):
                validate(json.dumps({**GOOD, **change}))


if __name__ == "__main__":
    unittest.main()
