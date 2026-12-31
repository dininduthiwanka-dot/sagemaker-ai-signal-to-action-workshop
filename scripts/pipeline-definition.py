"""Emit the SageMaker Pipelines definition for one workshop release."""

import json
import sys
from pathlib import Path

limits = json.loads((Path(__file__).resolve().parents[1] / "gate.json").read_text())


(
    bucket, dataset_uri, training_image, serving_image, job_role,
    package_group, version, training_type, evaluation_type, serving_type,
) = sys.argv[1:]

# New accounts can have no training job quota, so the model is trained in a
# processing job, which writes model.tar.gz to a folder for this execution.
model_prefix = {
    "Std:Join": {
        "On": "/",
        "Values": [f"s3://{bucket}/training-output", {"Get": "Execution.PipelineExecutionId"}],
    }
}
model_uri = {
    "Std:Join": {
        "On": "/",
        "Values": [*model_prefix["Std:Join"]["Values"], "model.tar.gz"],
    }
}
report_prefix = {
    "Std:Join": {
        "On": "/",
        "Values": [f"s3://{bucket}/evaluation-output", {"Get": "Execution.PipelineExecutionId"}],
    }
}
report_uri = {
    "Std:Join": {
        "On": "/",
        "Values": [*report_prefix["Std:Join"]["Values"], "evaluation.json"],
    }
}

def processing_input(name, uri):
    return {
        "InputName": name,
        "S3Input": {
            "S3Uri": uri,
            "LocalPath": f"/opt/ml/processing/{name}",
            "S3DataType": "S3Prefix",
            "S3InputMode": "File",
            "S3DataDistributionType": "FullyReplicated",
        },
    }


TRAIN_COMMAND = (
    "set -e; mkdir -p /tmp/model /opt/ml/processing/model; "
    "python /opt/program/train.py; "
    "tar -czf /opt/ml/processing/model/model.tar.gz -C /tmp/model "
    "complaint_classifier.joblib model-version.txt"
)
training = {
    "Name": "TrainModel",
    "Type": "Processing",
    "Arguments": {
        "RoleArn": job_role,
        "AppSpecification": {
            "ImageUri": training_image,
            "ContainerEntrypoint": ["bash", "-c", TRAIN_COMMAND],
        },
        "Environment": {
            "WORKSHOP_DATA_PATH": "/opt/ml/processing/data/complaints.csv",
            "WORKSHOP_MODEL_DIR": "/tmp/model",
            "WORKSHOP_MODEL_VERSION": version,
            "WORKSHOP_EVALUATE_SEPARATELY": "true",
        },
        "ProcessingInputs": [processing_input("data", dataset_uri)],
        "ProcessingResources": {
            "ClusterConfig": {"InstanceCount": 1, "InstanceType": training_type, "VolumeSizeInGB": 10}
        },
        "ProcessingOutputConfig": {"Outputs": [{
            "OutputName": "model",
            "S3Output": {
                "S3Uri": model_prefix,
                "LocalPath": "/opt/ml/processing/model",
                "S3UploadMode": "EndOfJob",
            },
        }]},
        "NetworkConfig": {"EnableNetworkIsolation": True},
        "StoppingCondition": {"MaxRuntimeInSeconds": 900},
    },
}
evaluation = {
    "Name": "EvaluateModel",
    "Type": "Processing",
    "DependsOn": ["TrainModel"],
    "PropertyFiles": [{
        "PropertyFileName": "EvaluationReport",
        "OutputName": "evaluation",
        "FilePath": "evaluation.json",
    }],
    "Arguments": {
        "RoleArn": job_role,
        "AppSpecification": {
            "ImageUri": training_image,
            "ContainerEntrypoint": ["python", "/opt/program/evaluate.py"],
            "ContainerArguments": [
                "--model", "/opt/ml/processing/model/model.tar.gz",
                "--data", "/opt/ml/processing/data/complaints.csv",
                "--report", "/opt/ml/processing/evaluation/evaluation.json",
            ],
        },
        "ProcessingInputs": [processing_input("model", model_uri), processing_input("data", dataset_uri)],
        "ProcessingResources": {
            "ClusterConfig": {"InstanceCount": 1, "InstanceType": evaluation_type, "VolumeSizeInGB": 10}
        },
        "ProcessingOutputConfig": {"Outputs": [{
            "OutputName": "evaluation",
            "S3Output": {
                "S3Uri": report_prefix,
                "LocalPath": "/opt/ml/processing/evaluation",
                "S3UploadMode": "EndOfJob",
            },
        }]},
        "NetworkConfig": {"EnableNetworkIsolation": True},
        "StoppingCondition": {"MaxRuntimeInSeconds": 900},
    },
}
register = {
    "Name": "RegisterCandidate",
    "Type": "RegisterModel",
    "Arguments": {
        "ModelPackageGroupName": package_group,
        "ModelPackageDescription": f"Workshop pipeline release {version}",
        "ModelApprovalStatus": "PendingManualApproval",
        "SkipModelValidation": "All",
        "CustomerMetadataProperties": {"ReleaseVersion": version},
        "InferenceSpecification": {
            "Containers": [{"Image": serving_image, "ModelDataUrl": model_uri}],
            "SupportedContentTypes": ["application/json"],
            "SupportedResponseMIMETypes": ["application/json"],
            "SupportedRealtimeInferenceInstanceTypes": [serving_type],
        },
        "ModelMetrics": {"ModelQuality": {
            "Statistics": {"ContentType": "application/json", "S3Uri": report_uri},
        }},
    },
}
def at_least(metric, parameter):
    return {
        "Type": "GreaterThanOrEqualTo",
        "LeftValue": {"Std:JsonGet": {
            "PropertyFile": {"Get": "Steps.EvaluateModel.PropertyFiles.EvaluationReport"},
            "Path": f"multiclass_classification_metrics.{metric}.value",
        }},
        "RightValue": {"Get": f"Parameters.{parameter}"},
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
            "Arguments": {"ErrorMessage": "Critical recall or macro F1 is below the configured quality gate."},
        }],
    },
}

print(json.dumps({
    "Version": "2020-12-01",
    "Parameters": [
        {"Name": "MinimumCriticalRecall", "Type": "Float",
         "DefaultValue": limits["min_critical_recall"],
         "Description": "Minimum recall for the no_connection label."},
        {"Name": "MinimumMacroF1", "Type": "Float",
         "DefaultValue": limits["min_macro_f1"],
         "Description": "Minimum macro F1 across all labels."},
    ],
    "Steps": [training, evaluation, gate],
}, indent=2))
