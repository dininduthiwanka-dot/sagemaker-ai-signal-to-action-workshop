"""Emit the SageMaker Pipelines definition for one release."""

import json
import sys
from pathlib import Path

limits = json.loads((Path(__file__).resolve().parents[1] / "gate.json").read_text())
(bucket, dataset_uri, serving_image, package_group, version, function_arn, serving_type) = sys.argv[1:]


def output(step, name):
    return {"Get": f"Steps.{step}.OutputParameters['{name}']"}


def lambda_step(name, arguments, outputs):
    return {
        "Name": name,
        "Type": "Lambda",
        "FunctionArn": function_arn,
        "Arguments": {
            "bucket": bucket,
            "data_uri": dataset_uri,
            "execution_id": {"Get": "Execution.PipelineExecutionId"},
            **arguments,
        },
        "OutputParameters": [
            {"OutputName": key, "OutputType": kind} for key, kind in outputs.items()
        ],
    }


def at_least(metric, parameter):
    return {
        "Type": "GreaterThanOrEqualTo",
        "LeftValue": output("EvaluateModel", metric),
        "RightValue": {"Get": f"Parameters.{parameter}"},
    }


model_uri = output("TrainModel", "model_uri")
training = lambda_step("TrainModel", {"action": "train", "version": version}, {"model_uri": "String"})
evaluation = lambda_step(
    "EvaluateModel", {"action": "evaluate", "model_uri": model_uri},
    {"critical_recall": "Float", "macro_f1": "Float", "report_uri": "String"})
register = {
    "Name": "RegisterCandidate",
    "Type": "RegisterModel",
    "Arguments": {
        "ModelPackageGroupName": package_group,
        "ModelPackageDescription": f"Complaint triage release {version}",
        "ModelApprovalStatus": "PendingManualApproval",
        "SkipModelValidation": "All",
        "CustomerMetadataProperties": {"ReleaseVersion": version},
        "InferenceSpecification": {
            "Containers": [{"Image": serving_image, "ModelDataUrl": model_uri}],
            "SupportedContentTypes": ["application/json"],
            "SupportedResponseMIMETypes": ["application/json"],
            "SupportedRealtimeInferenceInstanceTypes": [serving_type],
        },
        "ModelMetrics": {"ModelQuality": {"Statistics": {
            "ContentType": "application/json",
            "S3Uri": output("EvaluateModel", "report_uri"),
        }}},
    },
}
gate = {
    "Name": "CheckReleaseCriteria",
    "Type": "Condition",
    "Arguments": {
        "Conditions": [
            at_least("critical_recall", "MinimumCriticalRecall"),
            at_least("macro_f1", "MinimumMacroF1"),
        ],
        "IfSteps": [register],
        "ElseSteps": [{
            "Name": "RejectBelowThreshold",
            "Type": "Fail",
            "Arguments": {
                "ErrorMessage": "Critical recall or macro F1 is below the configured quality gate."
            },
        }],
    },
}

print(json.dumps({
    "Version": "2020-12-01",
    "Parameters": [
        {"Name": "MinimumCriticalRecall", "Type": "Float",
         "DefaultValue": limits["min_critical_recall"]},
        {"Name": "MinimumMacroF1", "Type": "Float", "DefaultValue": limits["min_macro_f1"]},
    ],
    "Steps": [training, evaluation, gate],
}, indent=2))
