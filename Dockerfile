FROM python:3.12-slim

WORKDIR /app
COPY requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt
COPY api.py .
COPY restaurant_ai ./restaurant_ai
COPY widget ./widget
COPY examples ./examples
COPY data/restaurants.json ./data/restaurants.json

EXPOSE 8000
CMD ["sh", "-c", "uvicorn api:app --host 0.0.0.0 --port ${PORT:-8000}"]
