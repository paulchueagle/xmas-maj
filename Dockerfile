FROM python:3.11-slim

WORKDIR /app

COPY server.py ./
COPY static ./static

ENV HOST=0.0.0.0
ENV PORT=8080
ENV MAX_PLAYERS=64
ENV DB_PATH=/app/data/tournament.db

EXPOSE 8080

CMD ["python", "server.py"]
