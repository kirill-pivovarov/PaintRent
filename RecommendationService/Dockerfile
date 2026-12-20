FROM python:3.13-slim

WORKDIR /srv/recommendation

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/

EXPOSE 8002
CMD ["python", "-m", "app.server"]
