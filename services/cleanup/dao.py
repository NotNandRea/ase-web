"""Database access: the queries used by the cleanup
I didn't use sqlalchemy because it is just a single query
"""

import os
from datetime import datetime

import psycopg

DATABASE_URL = os.environ["DATABASE_URL"]


def delete_old_jobs(limit: datetime):
    """Delete the jobs created before limit and return the count"""
    
    with psycopg.connect(DATABASE_URL) as db:
        result = db.execute("DELETE FROM jobs WHERE created_at < %s", (limit,))
        deleted = result.rowcount
    return deleted