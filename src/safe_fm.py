"""Redact, call the foundation model, validate the answer, and fail safely."""
import json
import re

ACTIONS = {"remote_check", "field_visit", "billing_review", "sim_or_device_swap"}
FIELDS = {"summary", "recommendedAction", "customerReply"}

# Order matters: the longer and more specific patterns run first.
PATTERNS = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")),
    ("CARD", re.compile(r"\b(?:\d[ -]?){15}\d\b")),
    ("IMSI", re.compile(r"\b413\d{12}\b")),
    ("NIC", re.compile(r"\b(?:\d{12}|\d{9}[VvXx])\b")),
    ("PHONE", re.compile(r"(?<!\d)(?:\+?94|0)[ -]?\d{2}[ -]?\d{3}[ -]?\d{4}(?!\d)")),
    ("ACCOUNT", re.compile(r"\bFWA-\d{6,}\b", re.I)),
    # Only names that are introduced as such, and numbered street addresses.
    ("NAME", re.compile(r"(?<=[Nn]ame is )[A-Z][a-z]+(?: [A-Z][a-z]+)*")),
    ("ADDRESS", re.compile(r"\b\d+[A-Za-z]?(?:/\d+)?,? (?:[A-Z][a-z]+ ){1,3}"
                           r"(?:Road|Street|Lane|Mawatha|Avenue|Place)\b(?:, [A-Z][a-z]+)*")),
]
THREATS = re.compile(r"\b(kill|hurt|attack|shoot|stab|bomb|murder)\b", re.I)


def redact(text):
    found = []
    for label, pattern in PATTERNS:
        text, count = pattern.subn(f"[{label}]", text)
        if count:
            found.append(label)
    return text, found


def validate(raw):
    data = json.loads(raw)
    if not isinstance(data, dict) or set(data) != FIELDS:
        raise ValueError("wrong fields")
    if data["recommendedAction"] not in ACTIONS:
        raise ValueError("action is not on the allowed list")
    for field, limit in (("summary", 40), ("customerReply", 60)):
        value = data[field]
        if not isinstance(value, str) or not 0 < len(value.split()) <= limit:
            raise ValueError(f"{field} is empty or too long")
        if redact(value)[1]:
            raise ValueError(f"{field} contains sensitive data")
    if re.search(r"\b(refund|compensat\w*|guarantee\w*)\b", data["customerReply"], re.I):
        raise ValueError("reply makes a commitment")
    return data


def fallback(reason, detail=None):
    return {"status": "manual_review", "reason": reason, "detail": detail, "note": None}


def handover_note(client, config, message, category):
    if THREATS.search(message):
        return fallback("unsafe_input_blocked")
    safe_text, _ = redact(message)
    request = {
        "modelId": config["model_id"],
        "system": [{"text": config["system_prompt"]}],
        "messages": [{"role": "user", "content": [
            {"text": json.dumps({"category": category, "complaint": safe_text})}]}],
        "inferenceConfig": {"maxTokens": 400, "temperature": 0.0},
    }
    if config.get("guardrail_id"):  # Bedrock only
        request["guardrailConfig"] = {
            "guardrailIdentifier": config["guardrail_id"],
            "guardrailVersion": config["guardrail_version"],
            "trace": "enabled",
        }
    detail = None
    for _ in range(2):
        try:
            response = client.converse(**request)
        except Exception as error:  # timeout, throttling, access denied
            code = getattr(error, "code", None)  # HTTP status, when there is one
            return fallback(f"dependency_failure:{type(error).__name__}", code)
        if response.get("stopReason") == "guardrail_intervened":
            return fallback("guardrail_intervened")
        try:
            text = response["output"]["message"]["content"][0]["text"]
            return {"status": "ok", "reason": None, "note": validate(text)}
        except (KeyError, IndexError, TypeError, ValueError) as error:
            detail = str(error)  # names the failed check, never the model text
    return fallback("invalid_model_output", detail)
