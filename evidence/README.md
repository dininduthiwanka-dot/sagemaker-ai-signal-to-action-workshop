# Evidence index

## A. Model deployment and inference

| Criterion | Evidence |
| --- | --- |
| Automated cloud ML pipeline | [Pipeline steps](A1-pipeline-steps.txt), [definition](../scripts/pipeline-definition.py), [template](../pipeline.yaml) |
| Registration gate and failure test | [Limits](../gate.json), [cloud metrics for version 1](A2-cloud-metrics.txt), [cloud metrics for version 2](A2-cloud-metrics-v3.txt), [local pass](A2-gate-pass.txt), [local rejection](A2-gate-rejection.txt) |
| Registry, versioning and approval | [Pending](A3-pending-approval.txt), [approved with reason](A3-approved.txt), [both versions](A3-registry-versions.txt) |
| Separate CI/CD deployment | [Unapproved package blocked](A4-unapproved-blocked.txt) ([run](https://github.com/dininduthiwanka-dot/sagemaker-ai-signal-to-action-workshop/actions/runs/52928295641)), [approved deployment](A4-approved-deployment.txt) ([run](https://github.com/dininduthiwanka-dot/sagemaker-ai-signal-to-action-workshop/actions/runs/52928746921)), [workflow](../.github/workflows/deploy-approved.yml) |
| Authenticated inference | [Signed request, and the same request refused with 403](A5-authenticated-inference.txt) |
| Rollback strategy | [Technical decision note, section 5](../docs/technical-decision-note.docx) |

## B. Foundation model integration

| Criterion | Evidence |
| --- | --- |
| Managed model integration | [Full triage with SageMaker and Gemini](B-full-triage.txt), [client](../src/gemini_client.py) |
| Output validation | [Checks](../src/safe_fm.py), [unit tests](unit-tests.txt), [test code](../tests/test_all.py) |
| Sensitive data protection | [Text sent after redaction](B-gemini-notes.txt) |
| Output safety | [Threat blocked and prompt injection resisted](B-gemini-notes.txt), [unclear complaint before and after a fix](B-failure-tests.txt) |
| Dependency failure handling | [Gemini and SageMaker unavailable](B-failure-tests.txt), [rejected API key](B-dependency-failure.txt) |

## C. Documentation

[Architecture diagram](../docs/architecture/fwa-triage.png), [instructions](../README.md) and [proposal](../docs/proposal.docx). The demonstration video is submitted on Moodle.

## Screenshots

The AWS account number is covered in the screenshots.

### A. Model deployment and inference

**All four pipeline steps succeeded on AWS**

![All four pipeline steps succeeded on AWS](screenshots/A1-pipeline-succeeded.png)

**Cloud metrics for version 1 (`fwa-v2`)**

![Cloud metrics for version 1 (fwa-v2)](screenshots/A2-cloud-metrics-version-1.png)

**Cloud metrics for version 2 (`fwa-v3`)**

![Cloud metrics for version 2 (fwa-v3)](screenshots/A2-cloud-metrics-version-2.png)

**Version 1 pending approval, and the first deployment request**

![Version 1 pending approval, and the first deployment request](screenshots/A3-pending-approval.png)

**GitHub Actions refuses the unapproved version**

![GitHub Actions refuses the unapproved version](screenshots/A4-unapproved-blocked.png)

**Version 1 approved, with the reason recorded**

![Version 1 approved, with the reason recorded](screenshots/A3-approved-with-reason.png)

**Both versions in the registry**

![Both versions in the registry](screenshots/A3-registry-versions.png)

**GitHub deployment role created without stored access keys**

![GitHub deployment role created without stored access keys](screenshots/A4-github-oidc-role.png)

**The approved version is deployed and verified**

![The approved version is deployed and verified](screenshots/A4-approved-deployment.png)

**Deployment runs and automated tests**

![Deployment runs and automated tests](screenshots/A4-github-runs.png)

**Signed request accepted, unsigned request refused with 403**

![Signed request accepted, unsigned request refused with 403](screenshots/A5-authenticated-inference.png)

### B. Foundation model integration

**Full triage of an outage complaint**

![Full triage of an outage complaint](screenshots/B-full-triage-1.png)

**Redacted personal data, and a billing complaint**

![Redacted personal data, and a billing complaint](screenshots/B-full-triage-2.png)

**Gemini unavailable, then SageMaker unavailable**

![Gemini unavailable, then SageMaker unavailable](screenshots/B-failure-tests-1.png)

**An unclear complaint, where the note described an uncertain guess as a fact**

![An unclear complaint, where the note described an uncertain guess as a fact](screenshots/B-failure-tests-2.png)

**The same complaint after the fix**

![The same complaint after the fix](screenshots/B-unclear-complaint-after-fix.png)

**A rejected API key handled through manual review**

![A rejected API key handled through manual review](screenshots/B-rejected-api-key.png)

**Fifteen unit tests passed**

![Fifteen unit tests passed](screenshots/B-unit-tests.png)

### Account limits that changed the design

**Bedrock refused while the new AWS account was being verified**

![Bedrock refused while the new AWS account was being verified](screenshots/C-account-verification-error.png)

**No training quota. The processing quota is listed as 4, although AWS enforced 0 when the job was started**

![No training quota. The processing quota is listed as 4, although AWS enforced 0 when the job was started](screenshots/C-account-quotas.png)
