"""S3 access: deletes the files of the jobs"""

import os
from datetime import datetime

import boto3

BUCKET = os.environ["S3_BUCKET"]

s3 = boto3.client("s3")


def delete_old_files(limit: datetime):
    """Delete the files of the jobs written before limit and return the count"""

    deleted = 0
    # S3 lists maximum 1000 files at a time, the paginator asks for all in pages
    paginator = s3.get_paginator("list_objects_v2")

    # iterate on pages
    for page in paginator.paginate(Bucket=BUCKET, Prefix="jobs/"):

        # there are no files
        if "Contents" not in page:
            break

        # iterate on files of the page
        for file in page["Contents"]:
            if file["LastModified"] < limit:
                s3.delete_object(Bucket=BUCKET, Key=file["Key"])
                deleted += 1

    return deleted