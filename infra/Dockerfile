FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN groupadd -r rasa -g 10001 && useradd -r -g rasa -u 10001 rasa

WORKDIR /app
COPY backend ./backend
COPY frontend ./frontend
COPY run.py ./run.py

RUN mkdir -p /data && chown -R rasa:rasa /data /app

USER rasa
EXPOSE 8080

CMD ["python", "run.py"]
