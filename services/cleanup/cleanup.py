"""Cleanup: once a day deletes the old jobs, from the database and from S3

Jobs are temporary: the result of the last run is already copied in the project by the API
"""

import os
import time
from datetime import datetime, timedelta, timezone

import dao
import storage

MAX_AGE_DAYS = int(os.environ.get("CLEANUP_MAX_AGE_DAYS", "7")) # jobs older than this are deleted
INTERVAL = 24 * 60 * 60 # seconds between two cleanups


while True:
    # everything older than this date is deleted
    limit = datetime.now(timezone.utc) - timedelta(days=MAX_AGE_DAYS)

    records = dao.delete_old_jobs(limit)
    files = storage.delete_old_files(limit)

    print(f"Cleanup: deleted {records} jobs and {files} files older than {MAX_AGE_DAYS} days")
    time.sleep(INTERVAL)