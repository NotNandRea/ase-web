FROM python:3.14.4-slim-trixie

# Show logs immediately
ENV PYTHONUNBUFFERED=1

COPY services/cleanup/ /app/services/cleanup/
RUN pip install --no-cache-dir -r /app/services/cleanup/requirements.txt

WORKDIR /app/services/cleanup

# Run as an unprivileged user; the code stays owned by root (read-only for it)
RUN useradd --system --no-create-home --shell /usr/sbin/nologin cleanup
USER cleanup

CMD ["python3", "cleanup.py"]