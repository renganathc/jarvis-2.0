FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY server.py client.py eval_web_search.py web_search_cases.jsonl ./
COPY tools/ ./tools/

USER 65534:65534
CMD ["/bin/sh", "-c", "exec python server.py"]
