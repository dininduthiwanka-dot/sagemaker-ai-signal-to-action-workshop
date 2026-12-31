import io, json, sys, unittest, urllib.error
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from gate import check
from gemini_client import GeminiClient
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

    def test_names_and_addresses_redacted(self):
        text, found = redact("My name is Nimal Testperson and I live at 12 Example Lane, Sampletown. It is down")
        self.assertEqual(text, "My name is [NAME] and I live at [ADDRESS]. It is down")
        self.assertEqual(found, ["NAME", "ADDRESS"])

    def test_threat_is_not_sent(self):
        fake = Fake(json.dumps(GOOD))
        self.assertEqual(self.run_fm(fake, "I will hurt him")["reason"], "unsafe_input_blocked")
        self.assertEqual(fake.sent, [])

    def gemini(self, reply):
        self.calls = []

        def opener(call, timeout):
            self.calls.append(call)
            return io.BytesIO(json.dumps(reply).encode())
        return GeminiClient(api_key="test-key", opener=opener)

    def test_gemini_success(self):
        client = self.gemini({"candidates": [{"finishReason": "STOP", "content": {
            "parts": [{"text": json.dumps(GOOD)}]}}]})
        self.assertEqual(self.run_fm(client, "Call 0771234567")["status"], "ok")
        self.assertNotIn(b"0771234567", self.calls[0].data)
        self.assertNotIn("test-key", self.calls[0].full_url)

    def test_gemini_safety_block(self):
        for reply in ({"promptFeedback": {"blockReason": "SAFETY"}},
                      {"candidates": [{"finishReason": "SAFETY"}]}):
            self.assertEqual(self.run_fm(self.gemini(reply))["reason"], "guardrail_intervened")

    def flaky(self, code, failures):
        self.waits, state = [], {"left": failures}
        good = {"candidates": [{"finishReason": "STOP", "content": {
            "parts": [{"text": json.dumps(GOOD)}]}}]}

        def opener(call, timeout):
            if state["left"]:
                state["left"] -= 1
                raise urllib.error.HTTPError(call.full_url, code, "error", {}, None)
            return io.BytesIO(json.dumps(good).encode())
        return GeminiClient(api_key="test-key", opener=opener, sleep=self.waits.append)

    def test_temporary_error_is_retried(self):
        self.assertEqual(self.run_fm(self.flaky(503, 1))["status"], "ok")
        self.assertEqual(self.waits, [3])

    def test_lasting_error_goes_to_review(self):
        for code, waits in ((429, [3, 10]), (403, [])):
            result = self.run_fm(self.flaky(code, 9))
            self.assertEqual((result["reason"], result["detail"], result["note"]),
                             ("dependency_failure:HTTPError", code, None))
            self.assertEqual(self.waits, waits)


if __name__ == "__main__":
    unittest.main()
