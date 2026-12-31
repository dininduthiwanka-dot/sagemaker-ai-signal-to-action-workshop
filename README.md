# Broadband complaint triage prototype

A contact-centre agent submits a complaint. Personal data is redacted locally, a classifier on Amazon SageMaker AI selects the queue, and Google's managed Gemini model drafts a handover note for the agent to review. If either service fails, the complaint goes to manual review.

All complaints, names and numbers in this repository are synthetic.

## Architecture

![Architecture of the complaint triage prototype](docs/architecture/fwa-triage.png)

## Prerequisites

AWS CLI v2, Docker with Buildx, Python 3.13, `uv`, and an AWS account with SageMaker quota, and a Gemini API key from Google AI Studio.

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
export DOCKER_CONFIG="$HOME/.docker"  # use a separate folder if WSL cannot save the ECR login
bash scripts/deploy.sh fwa-v1
```

1. Review the evaluation report and approve the version in the SageMaker Model Registry.
2. Set up GitHub access and repository variables, as described in `docs/model-registry-ci-cd.md`.
3. Run the workflow **Deploy approved SageMaker release** with the approved package ARN.

## Run the triage

```bash
export AWS_DEFAULT_REGION="$AWS_REGION" ENDPOINT_NAME="$WORKSHOP_STACK"
export FM_PROVIDER=gemini
# Run this line by itself, then paste the key. Never store the key in the repository.
read -rsp "Gemini key: " GEMINI_API_KEY; export GEMINI_API_KEY
python src/app.py events/complaint.json
```

The output holds the queue, the prediction with its `modelVersion`, the types of data redacted, and either a validated note or a `manual_review` reason.

## Why the pipeline steps run on Lambda

The new AWS account allowed no SageMaker training or processing instances. The SageMaker Pipeline therefore calls one Lambda function for the train and evaluate steps, using the same `train.py` and `evaluate.py` scripts. The gate, model registry, approval and endpoint remain on SageMaker.

## Foundation model provider

The proposal named Amazon Bedrock. The new AWS account was refused every Bedrock model call with `ValidationException: Operation not allowed`, so `src/gemini_client.py` provides the same interface for the Gemini API. The Bedrock path is kept in `src/app.py` and `guardrail.yaml` as an option, but it was not tested against live Bedrock.

## Evidence

[Evidence index](evidence/README.md) · [Technical decision note](docs/technical-decision-note.docx) · [Proposal](docs/proposal.docx). The demonstration video is submitted separately on Moodle.

The registry holds two versions. Version 1 (`fwa-v2`) is approved and was deployed. Version 2 (`fwa-v3`) uses character n-grams to handle misspelt complaints, passed the gate, and was left pending approval. The first release, `fwa-v1`, was never registered because its training step was refused by the account limit, and hence `src/train.py` now holds the `fwa-v3` settings.

## Reused code and own contributions

| Files | Source | Change |
| --- | --- | --- |
| `scripts/deploy-approved.sh`, `src/serve.py`, `src/dataset.py`, `deploy-approved.yml`, remaining CloudFormation templates | [SageMaker workshop repository](https://github.com/rav94/sagemaker-ai-signal-to-action-workshop) (MIT) | None |
| `src/train.py`, `src/evaluate.py`, `src/action.py`, `scripts/smoke-containers.sh`, `ci.yml` | Same repository | New labels, two release criteria, regularisation setting, and unit-test step |
| `Dockerfile`, `pipeline.yaml`, `scripts/deploy.sh`, `scripts/pipeline-definition.py` | Same repository | Training and evaluation moved from SageMaker jobs to Lambda steps, two-condition gate |
| `guardrail.yaml` (optional, not deployed) | [Bedrock workshop repository](https://github.com/rav94/ai-signal-insight-action-workshop) | Extracted to its own stack, NIC pattern added |
| `src/app.py`, `src/safe_fm.py`, `src/gemini_client.py`, `src/pipeline_lambda.py`, `src/gate.py`, `gate.json`, `tests/`, `prompt.txt`, `data/`, `events/` | Added for this project | See the AI assistance statement below |

## AI assistance

Claude (Anthropic) was used to plan the work, write and debug much of the code listed as added or changed above, generate the synthetic complaints, and draft the documents. The author set up the accounts, ran the tests and deployments, approved the model and recorded the demonstration.

## Clean-up

```bash
aws cloudformation delete-stack --stack-name "$WORKSHOP_STACK"
```

Then follow `docs/costing.md` for the Studio, pipeline, registry, GitHub IAM and asset stacks.
