FROM python:3.12-slim

WORKDIR /srv/backend
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY backend/pyproject.toml .
COPY backend/app app
COPY backend/evals evals
COPY samples /srv/samples
RUN pip install --no-cache-dir .

RUN useradd --create-home app && mkdir -p var && chown app var
USER app

ENV DATABASE_PATH=/srv/backend/var/invoices.db UPLOAD_DIR=/srv/backend/var/uploads \
    SAMPLES_DIR=/srv/samples
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
