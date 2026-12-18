FROM python:3.11-slim

WORKDIR /app

COPY pyproject.toml ./
COPY config/ ./config/
COPY contracts/ ./contracts/
COPY src/ ./src/

RUN pip install --no-cache-dir --no-build-isolation --no-deps . || true

ENV PYTHONPATH=/app/src
ENTRYPOINT ["python3", "-m", "ecs_k8s_rollout_blast_sim"]
CMD ["compare"]
