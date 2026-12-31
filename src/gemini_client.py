"""Call the managed Gemini API through the same interface as Bedrock Converse."""
import json
import os
import time
import urllib.error
import urllib.request

URL = "https://generativelanguage.googleapis.com/v1beta/models/{}:generateContent"
TEMPORARY = {429, 500, 503}
WAITS = (3, 10)  # seconds before the second and third attempts
CATEGORIES = ("HARASSMENT", "HATE_SPEECH", "SEXUALLY_EXPLICIT", "DANGEROUS_CONTENT")


class GeminiClient:
    def __init__(self, api_key=None, timeout=20, opener=urllib.request.urlopen,
                 sleep=time.sleep):
        self.api_key = api_key or os.environ["GEMINI_API_KEY"]
        self.timeout, self.opener, self.sleep = timeout, opener, sleep

    def converse(self, **request):
        body = {
            "systemInstruction": {"parts": request["system"]},
            "contents": [{"role": "user", "parts": request["messages"][0]["content"]}],
            "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 2048},
            "safetySettings": [
                {"category": f"HARM_CATEGORY_{name}", "threshold": "BLOCK_LOW_AND_ABOVE"}
                for name in CATEGORIES
            ],
        }
        # The key travels in a header, so it never appears in a URL or a log line.
        call = urllib.request.Request(
            URL.format(request["modelId"]), data=json.dumps(body).encode(), method="POST",
            headers={"Content-Type": "application/json", "x-goog-api-key": self.api_key})
        for wait in (*WAITS, None):
            try:
                with self.opener(call, timeout=self.timeout) as response:
                    result = json.loads(response.read())
                break
            except urllib.error.HTTPError as error:
                if error.code not in TEMPORARY or wait is None:
                    raise
                self.sleep(wait)
        candidates = result.get("candidates") or []
        if not candidates or candidates[0].get("finishReason") not in ("STOP", "MAX_TOKENS"):
            return {"stopReason": "guardrail_intervened"}
        parts = candidates[0].get("content", {}).get("parts", [])
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        return {"stopReason": "end_turn", "output": {"message": {"content": [{"text": text}]}}}
