import os
from google.cloud import storage
from google.api_core.exceptions import Conflict

def setup_gcs():
    # 1. Read environment variables
    project_id = os.environ.get("GCP_PROJECT_ID", "vertexai-l300-capstone")
    input_bucket_name = os.environ.get("INPUT_BUCKET_NAME", "efx-docx-input-121190797389")
    review_bucket_name = os.environ.get("REVIEW_BUCKET_NAME", "efx-docx-review-121190797389")
    location = os.environ.get("GCS_LOCATION", "us-central1")

    if not project_id or not input_bucket_name or not review_bucket_name:
        print("Error: GCP_PROJECT_ID, INPUT_BUCKET_NAME, and REVIEW_BUCKET_NAME environment variables must be set.")
        return

    print(f"Initializing Storage client for project: {project_id}")
    client = storage.Client(project=project_id)

    # 2. Create Input Bucket
    try:
        bucket = client.bucket(input_bucket_name)
        bucket.storage_class = "STANDARD"
        client.create_bucket(bucket, location=location)
        print(f"Created input bucket: {input_bucket_name} in {location}")
    except Conflict:
        print(f"Input bucket {input_bucket_name} already exists.")
    except Exception as e:
        print(f"Failed to create input bucket: {e}")

    # 3. Create Quarantine/Review Bucket
    try:
        bucket = client.bucket(review_bucket_name)
        bucket.storage_class = "STANDARD"
        client.create_bucket(bucket, location=location)
        print(f"Created quarantine bucket: {review_bucket_name} in {location}")
    except Conflict:
        print(f"Quarantine bucket {review_bucket_name} already exists.")
    except Exception as e:
        print(f"Failed to create quarantine bucket: {e}")

if __name__ == "__main__":
    setup_gcs()
