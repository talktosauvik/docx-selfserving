import os
import json
from google.cloud import bigquery
from google.api_core.exceptions import Conflict

def setup_bigquery():
    # 1. Read environment variables
    project_id = os.environ.get("GCP_PROJECT_ID", "vertexai-l300-capstone")
    dataset_id = os.environ.get("BQ_DATASET", "docx_dataset")
    table_id = os.environ.get("BQ_TABLE", "extraction_ledger")
    location = os.environ.get("BQ_LOCATION", "US")

    if not project_id or not dataset_id or not table_id:
        print("Error: GCP_PROJECT_ID, BQ_DATASET, and BQ_TABLE environment variables must be set.")
        return

    print(f"Initializing BigQuery client for project: {project_id}")
    client = bigquery.Client(project=project_id)

    # 2. Load schema from bq_schema.json
    schema_path = os.path.join(os.path.dirname(__file__), "bq_schema.json")
    if not os.path.exists(schema_path):
        print(f"Error: Schema file not found at {schema_path}")
        return

    with open(schema_path, "r") as f:
        schema_json = json.load(f)

    # Convert dictionary representation to SchemaField objects
    schema = [bigquery.SchemaField.from_api_repr(field) for field in schema_json]

    # 3. Create Dataset if it doesn't exist
    dataset_ref = bigquery.DatasetReference(project_id, dataset_id)
    dataset = bigquery.Dataset(dataset_ref)
    dataset.location = location

    try:
        dataset = client.create_dataset(dataset, timeout=30)  # Make an API request.
        print(f"Created dataset {project_id}.{dataset_id} in {location}")
    except Conflict:
        print(f"Dataset {project_id}.{dataset_id} already exists.")
    except Exception as e:
        print(f"Failed to create dataset: {e}")
        return

    # 4. Create Table if it doesn't exist
    table_ref = dataset_ref.table(table_id)
    table = bigquery.Table(table_ref, schema=schema)

    try:
        table = client.create_table(table, timeout=30)  # Make an API request.
        print(f"Created table {project_id}.{dataset_id}.{table_id} with schema from bq_schema.json")
    except Conflict:
        print(f"Table {project_id}.{dataset_id}.{table_id} already exists.")
    except Exception as e:
        print(f"Failed to create table: {e}")

if __name__ == "__main__":
    setup_bigquery()
