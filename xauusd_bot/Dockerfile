FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY scripts ./scripts
COPY mt5_bridge ./mt5_bridge
COPY data/strategy_stats.json data/strategy_stats_M5.json data/manual_news.example.json ./data/
RUN useradd -m bot && mkdir -p /app/logs && chown -R bot /app
USER bot
EXPOSE 8000
CMD ["python", "-m", "app.main"]
