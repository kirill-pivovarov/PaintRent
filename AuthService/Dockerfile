FROM python:3.13-slim

WORKDIR /srv/auth

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/
COPY alembic.ini ./
COPY migrations/ ./migrations/
EXPOSE 8001
CMD ["python", "-m", "app"]
