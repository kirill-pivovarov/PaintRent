FROM python:3.13-slim

WORKDIR /srv/gateway

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY alembic.ini ./
COPY migrations/ ./migrations/
EXPOSE 8000
CMD ["python", "-m", "app"]
