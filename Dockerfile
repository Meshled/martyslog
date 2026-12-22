# Martyslog witness API + dashboard (Phase 2C demo image).
# Read-only API; serves the hash-chained witness log and static dashboard.
FROM python:3.13-slim

WORKDIR /app

# Install deps first for layer caching.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy the project.
COPY . .

# Default: serve on all interfaces INSIDE the container; the Compose file
# publishes only to the host loopback (127.0.0.1), which is what keeps the
# demo local. Override with --host if you really mean to expose it.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
