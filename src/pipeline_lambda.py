"""Train and evaluate steps of the SageMaker Pipeline, run on AWS Lambda.

New AWS accounts can have no quota for training or processing jobs. The model is
small, so the same train.py and evaluate.py scripts run here instead.
"""
import json
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

CODE = Path(__file__).resolve().parent
WORK = Path("/tmp/work")


def split_uri(uri):
    bucket, key = uri.removeprefix("s3://").split("/", 1)
    return bucket, key


def run(script, *arguments, **variables):
    subprocess.run([sys.executable, str(CODE / script), *arguments], check=True,
                   env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **variables})


def train(s3, event):
    data, model_dir = WORK / "complaints.csv", WORK / "model"
    s3.download_file(*split_uri(event["data_uri"]), str(data))
    run("train.py", WORKSHOP_DATA_PATH=str(data), WORKSHOP_MODEL_DIR=str(model_dir),
        WORKSHOP_MODEL_VERSION=event["version"], WORKSHOP_EVALUATE_SEPARATELY="true")
    archive = WORK / "model.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for name in ("complaint_classifier.joblib", "model-version.txt"):
            tar.add(model_dir / name, arcname=name)
    model_uri = f"s3://{event['bucket']}/training-output/{event['execution_id']}/model.tar.gz"
    s3.upload_file(str(archive), *split_uri(model_uri))
    return {"model_uri": model_uri}


def evaluate(s3, event):
    data, archive, report = (WORK / n for n in ("complaints.csv", "model.tar.gz", "evaluation.json"))
    s3.download_file(*split_uri(event["data_uri"]), str(data))
    s3.download_file(*split_uri(event["model_uri"]), str(archive))
    run("evaluate.py", "--model", str(archive), "--data", str(data), "--report", str(report))
    metrics = json.loads(report.read_text())["multiclass_classification_metrics"]
    report_uri = f"s3://{event['bucket']}/evaluation-output/{event['execution_id']}/evaluation.json"
    s3.upload_file(str(report), *split_uri(report_uri))
    return {
        "critical_recall": float(metrics["critical_recall"]["value"]),
        "macro_f1": float(metrics["macro_f1"]["value"]),
        "report_uri": report_uri,
    }


def handler(event, _context, s3=None):
    if s3 is None:
        import boto3
        s3 = boto3.client("s3")
    shutil.rmtree(WORK, ignore_errors=True)
    WORK.mkdir(parents=True)
    result = {"train": train, "evaluate": evaluate}[event["action"]](s3, event)
    print(json.dumps({"action": event["action"], **result}))
    return {"statusCode": 200, **result}
