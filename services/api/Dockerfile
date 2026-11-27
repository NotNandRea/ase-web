FROM python:3.14.4-slim-trixie

# Show logs immediately
ENV PYTHONUNBUFFERED=1

# The original backend (imported as "ase_studio.backend") with its frontend, and the API
COPY ase_studio/ /app/ase_studio/
COPY services/api/ /app/services/api/
RUN pip install --no-cache-dir -r /app/services/api/requirements.txt

# /app makes "from ase_studio import backend" work;
# the working folder makes the local modules (dao, storage, ...) importable
ENV PYTHONPATH=/app
WORKDIR /app/services/api

# Run as an unprivileged user; the code stays owned by root (read-only for it)
RUN useradd --system --no-create-home --shell /usr/sbin/nologin api
USER api

EXPOSE 8000

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]