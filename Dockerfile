FROM python:3.13.14-slim AS base
WORKDIR /opt/program
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
ENV PYTHONUNBUFFERED=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1

FROM base AS training
COPY src/train.py src/dataset.py src/evaluate.py ./
ENV WORKSHOP_DATA_PATH=/opt/ml/input/data/train/complaints.csv \
    WORKSHOP_MODEL_DIR=/opt/ml/model
ENTRYPOINT ["python", "train.py"]

FROM base AS serving
COPY src/serve.py .
EXPOSE 8080
ENTRYPOINT ["python", "serve.py"]
CMD ["serve"]

# Runs the pipeline's train and evaluate steps on AWS Lambda.
FROM public.ecr.aws/lambda/python:3.13 AS pipeline-lambda
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
ENV OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
COPY src/train.py src/dataset.py src/evaluate.py src/pipeline_lambda.py ./
CMD ["pipeline_lambda.handler"]
