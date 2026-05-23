FROM python:3.11-slim

WORKDIR /app

# System deps (minimal — no TA-Lib)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY pyproject.toml .
RUN pip install --no-cache-dir -e .

# Copy source
COPY . .

# Create DB directory
RUN mkdir -p data/db memory/vectordb

EXPOSE 8000 8501

# Default: run API. Override CMD in docker-compose for dashboard.
CMD ["uvicorn", "analysis.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
