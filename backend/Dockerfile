FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml .
COPY career_agent ./career_agent
RUN pip install --no-cache-dir . && useradd --create-home app
USER app
CMD ["uvicorn", "career_agent.api:app", "--host", "0.0.0.0", "--port", "8000"]
