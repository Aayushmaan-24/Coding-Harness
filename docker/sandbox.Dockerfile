FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* \
    && git config --global user.email "agent@harness.local" \
    && git config --global user.name "agent"
WORKDIR /workspace