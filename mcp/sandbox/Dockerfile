FROM python:3.12-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends gcc g++ libc6-dev && apt-get clean && rm -rf /var/lib/apt/lists/*

RUN groupadd -r sandbox && useradd -r -g sandbox -s /usr/sbin/nologin -M sandbox_user

# Create workspace mount point owned by root
RUN mkdir -p /workspace && chown root:root /workspace && chmod 755 /workspace

WORKDIR /workspace
USER sandbox_user