FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY backend /app
COPY research/results /research/results
RUN useradd --system --uid 10001 appuser
USER appuser
CMD ["sh", "-c", "alembic upgrade head && python -m recallquest.seed && exec uvicorn recallquest.main:app --host 0.0.0.0 --port 8000"]
