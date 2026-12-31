# Broadband complaint triage prototype

A contact-centre agent submits a complaint. Personal data is redacted locally, a classifier on Amazon SageMaker AI selects the queue, and a foundation model on Amazon Bedrock drafts a handover note for the agent to review. If either service fails, the complaint goes to manual review.

All complaints, names and numbers in this repository are synthetic.

## Architecture

```mermaid
flowchart LR
  subgraph Build[SageMaker Pipeline]
    D[Synthetic CSV in S3] --> T[Train] --> E[Evaluate] --> G{Recall and F1 gate}
    G -- fail --> X[Stop, not registered]
  end
  G -- pass --> R[Model Registry, pending]
  R --> A[Human approval] --> C[GitHub Actions via OIDC]
  C --> P[SageMaker endpoint]
  U[Agent, IAM signed] --> L[Redact locally] --> P
  P --> B[Bedrock with guardrail] --> V{Validate output}
  V -- valid --> O[Draft note for agent]
  V -- invalid --> M[Manual review]
  P -. failure .-> M
  B -. failure or blocked .-> M
```

## Prerequisites

AWS CLI v2, Docker with Buildx, Python 3.13, `uv`, and an AWS account with SageMaker quota and Bedrock access.

## Local tests (no AWS needed)

```bash
uv venv --python 3.13 && source .venv/bin/activate
uv pip install -r requirements.txt boto3
python tests/test_all.py

# A model that should pass
bash scripts/package-model.sh local-v1
python src/evaluate.py --model artifacts/model.tar.gz --data data/complaints.csv --report artifacts/evaluation.json
python src/gate.py artifacts/evaluation.json gate.json

# A model that must be rejected
mkdir -p artifacts/bad
python tests/make_bad_data.py data/complaints.csv artifacts/bad/data.csv
WORKSHOP_DATA_PATH=artifacts/bad/data.csv WORKSHOP_MODEL_DIR=artifacts/bad bash scripts/package-model.sh bad-v1
python src/evaluate.py --model artifacts/bad/model.tar.gz --data data/complaints.csv --report artifacts/bad/evaluation.json
python src/gate.py artifacts/bad/evaluation.json gate.json; echo "exit code $?"
```

## Deploy

```bash
export AWS_PROFILE=your-profile AWS_REGION=us-east-1
export WORKSHOP_ACCOUNT_ID=your-account-id WORKSHOP_STACK=fwa-complaint-triage
export WORKSHOP_TRAINING_INSTANCE_TYPE=ml.t3.medium
bash scripts/deploy.sh fwa-v1
```

1. Review the evaluation report and approve the version in the SageMaker Model Registry.
2. Set up GitHub access and repository variables, as described in `docs/model-registry-ci-cd.md`.
3. Run the workflow **Deploy approved SageMaker release** with the approved package ARN.
4. Deploy the guardrail:

```bash
aws cloudformation deploy --template-file guardrail.yaml --stack-name "$WORKSHOP_STACK-guardrail"
aws cloudformation describe-stacks --stack-name "$WORKSHOP_STACK-guardrail" --query 'Stacks[0].Outputs' --output table
```

## Run the triage

```bash
export AWS_DEFAULT_REGION="$AWS_REGION" ENDPOINT_NAME="$WORKSHOP_STACK"
export BEDROCK_MODEL_ID=global.anthropic.claude-haiku-4-5-20251001-v1:0
export BEDROCK_GUARDRAIL_ID=from-stack-output BEDROCK_GUARDRAIL_VERSION=from-stack-output
python src/app.py events/complaint.json
```

The output holds the queue, the prediction with its `modelVersion`, the types of data redacted, and either a validated note or a `manual_review` reason.

## Evidence

See `evidence/README.md`. Video: ADD LINK. Decision note: ADD LINK.

## Reused code and own contributions

| Files | Source | Change |
| --- | --- | --- |
| `Dockerfile`, `scripts/deploy*.sh`, `src/serve.py`, `src/dataset.py`, `deploy-approved.yml`, remaining CloudFormation templates | [SageMaker workshop repository](https://github.com/rav94/sagemaker-ai-signal-to-action-workshop) (MIT) | None |
| `src/train.py`, `src/evaluate.py`, `src/action.py`, `scripts/pipeline-definition.py`, `scripts/smoke-containers.sh`, `ci.yml` | Same repository | New labels, two release criteria, regularisation setting, training as a processing job and unit-test step |
| `guardrail.yaml` | [Bedrock workshop repository](https://github.com/rav94/ai-signal-insight-action-workshop) | Extracted to its own stack, NIC pattern added |
| `src/app.py`, `src/safe_fm.py`, `src/gate.py`, `gate.json`, `tests/`, `prompt.txt`, `data/`, `events/` | Added for this project | DECLARE AI ASSISTANCE HERE, as module policy requires |

## Clean-up

```bash
aws cloudformation delete-stack --stack-name "$WORKSHOP_STACK"
aws cloudformation delete-stack --stack-name "$WORKSHOP_STACK-guardrail"
```

Then follow `docs/costing.md` for the Studio, pipeline, registry, GitHub IAM and asset stacks.
