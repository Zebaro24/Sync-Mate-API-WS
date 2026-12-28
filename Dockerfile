FROM python:3.13-slim AS build
WORKDIR /app
RUN pip install --no-cache-dir "poetry>=2,<3" && poetry config virtualenvs.in-project true
COPY pyproject.toml poetry.lock ./
RUN poetry install --only main --no-root --no-interaction --no-ansi

FROM python:3.13-slim
LABEL org.opencontainers.image.source=https://github.com/Zebaro24/Sync-Mate-API-WS
WORKDIR /app
COPY --from=build /app/.venv ./.venv
# The version lives in pyproject.toml; /health reports it.
COPY pyproject.toml ./
COPY app ./app
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1
RUN useradd --system --uid 10001 --no-create-home app
USER app
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
