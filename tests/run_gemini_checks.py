"""Run the sample complaints against the live Gemini API (needs GEMINI_API_KEY)."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from gemini_client import GeminiClient
from safe_fm import handover_note, redact

config = {"model_id": "gemini-3.5-flash-lite", "system_prompt": (ROOT / "prompt.txt").read_text()}
for name in ("complaint", "complaint-pii", "complaint-name", "complaint-threat", "complaint-injection"):
    message = json.loads((ROOT / f"events/{name}.json").read_text())["message"]
    result = handover_note(GeminiClient(), config, message, "no_connection")
    print("==", name)
    if result["reason"] == "unsafe_input_blocked":
        print("not sent to Gemini")
    else:
        print("sent as:", redact(message)[0])
    print(json.dumps(result, indent=2))
