"""Triage one complaint: redact, classify on SageMaker, draft a note on Bedrock."""
import json
import os
import sys
from pathlib import Path

from safe_fm import fallback, handover_note, redact

LABELS = {"no_connection", "slow_speed", "billing_recharge", "device_sim"}
MINIMUM_SCORE = 0.50


def classify(runtime, endpoint, safe_text):
    response = runtime.invoke_endpoint(
        EndpointName=endpoint, ContentType="application/json",
        Body=json.dumps({"message": safe_text}))
    result = json.loads(response["Body"].read())
    if result["category"] not in LABELS or not 0 <= result["score"] <= 1:
        raise ValueError("unexpected classifier output")
    return result


def triage(message, runtime, bedrock, config):
    safe_text, found = redact(message)
    try:
        prediction = classify(runtime, config["endpoint"], safe_text)
    except Exception as error:
        return {**fallback(f"classifier_failure:{type(error).__name__}"), "queue": "review"}
    confident = prediction["score"] >= MINIMUM_SCORE
    return {
        "queue": prediction["category"] if confident else "review",
        "prediction": prediction,
        "redacted": found,
        **handover_note(bedrock, config, safe_text, prediction["category"]),
    }


if __name__ == "__main__":
    import boto3
    from botocore.config import Config

    limits = Config(connect_timeout=3, read_timeout=15, retries={"total_max_attempts": 2})
    config = {
        "endpoint": os.environ["ENDPOINT_NAME"],
        "model_id": os.environ["BEDROCK_MODEL_ID"],
        "guardrail_id": os.environ["BEDROCK_GUARDRAIL_ID"],
        "guardrail_version": os.environ["BEDROCK_GUARDRAIL_VERSION"],
        "system_prompt": Path("prompt.txt").read_text(encoding="utf-8"),
    }
    message = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["message"]
    print(json.dumps(triage(message, boto3.client("sagemaker-runtime", config=limits),
                            boto3.client("bedrock-runtime", config=limits), config), indent=2))
