import functions_framework
import os
from datetime import datetime
from google.cloud import documentai_v1 as documentai
from google.cloud import storage
from google.cloud import bigquery

# ======================================================================================
# SECTION 1: Configuration (Injected via Environment Variables)
# ======================================================================================
PROJECT_ID = os.environ.get("GCP_PROJECT_ID")
LOCATION = os.environ.get("DOCAI_LOCATION", "us")
PROCESSOR_ID = os.environ.get("DOCAI_PROCESSOR_ID") 

# GCS buckets
REVIEW_BUCKET_NAME = os.environ.get("REVIEW_BUCKET_NAME") 

# BigQuery details
BQ_DATASET = os.environ.get("BQ_DATASET")
BQ_TABLE = os.environ.get("BQ_TABLE")

# Confidence threshold for routing to human review
CONFIDENCE_THRESHOLD = float(os.environ.get("CONFIDENCE_THRESHOLD", "0.95"))

# ======================================================================================
# SECTION 2: GCP Client Initialization
# ======================================================================================
docai_client = documentai.DocumentProcessorServiceClient(
    client_options={"api_endpoint": f"{LOCATION}-documentai.googleapis.com"}
)
storage_client = storage.Client()
bigquery_client = bigquery.Client()

# ======================================================================================
# SECTION 3: Main Cloud Function Handler
# ======================================================================================
@functions_framework.cloud_event
def process_quote_renewal(cloud_event):
    """
    Processes a document with Document AI, handles nested line items, moves it for 
    review if confidence is low, and loads the extracted data into BigQuery.
    """
    data = cloud_event.data
    input_bucket_name = data["bucket"]
    file_name = data["name"]
    
    print(f"File '{file_name}' uploaded to bucket '{input_bucket_name}'. Starting processing.")

    if not (PROJECT_ID and PROCESSOR_ID and REVIEW_BUCKET_NAME and BQ_DATASET and BQ_TABLE):
        print("❌ Error: Missing environment variables.")
        return

    # 1. Read the document file from GCS.
    source_bucket = storage_client.bucket(input_bucket_name)
    source_blob = source_bucket.blob(file_name)
    file_content = source_blob.download_as_bytes()
    mime_type = "application/pdf" # Assuming PDF files
    
    # 2. Call the Document AI Processor.
    processor_name = docai_client.processor_path(PROJECT_ID, LOCATION, PROCESSOR_ID)
    raw_document = documentai.RawDocument(content=file_content, mime_type=mime_type)
    request = documentai.ProcessRequest(name=processor_name, raw_document=raw_document)
    
    try:
        result = docai_client.process_document(request=request)
        document = result.document
        print(f"Successfully processed '{file_name}' with Document AI.")
    except Exception as e:
        print(f"Error calling Document AI API for '{file_name}': {e}")
        return

    # 3. Parse the API response, handling both top-level and nested entities.
    row_to_insert = {}
    line_item_list =[]
    line_item2_list =[]
    total_confidence = 0
    entity_count = 0
    
    for entity in document.entities:
        entity_type_clean = entity.type_.replace('-', '_').lower()
        
        if entity.properties:
            line_item_data = {}
            for prop in entity.properties:
                prop_type_clean = prop.type_.replace('-', '_').lower()
                prop_value = prop.mention_text.strip().replace('\n', ' ')
                line_item_data[prop_type_clean] = prop_value
                total_confidence += prop.confidence
                entity_count += 1
            
            if entity_type_clean == 'line_item':
                line_item_list.append(line_item_data)
            elif entity_type_clean == 'line_item2':
                line_item2_list.append(line_item_data)
        else: 
            value = entity.mention_text.strip().replace('\n', ' ')
            row_to_insert[entity_type_clean] = value
            total_confidence += entity.confidence
            entity_count += 1
            
    row_to_insert['line_item'] = line_item_list
    row_to_insert['line_item2'] = line_item2_list

    # 4. Calculate overall confidence and check if the document needs review.
    overall_confidence = (total_confidence / entity_count) if entity_count > 0 else 0
    needs_review = overall_confidence < CONFIDENCE_THRESHOLD

    if needs_review:
        print(f"Document '{file_name}' has low confidence ({overall_confidence:.2%}). Moving to review bucket.")
        review_bucket = storage_client.bucket(REVIEW_BUCKET_NAME)
        destination_blob = source_bucket.copy_blob(source_blob, review_bucket, file_name)
        print(f"Moved '{file_name}' to '{destination_blob.name}' in bucket '{REVIEW_BUCKET_NAME}'.")

    # 5. Prepare the final row and load to BigQuery.
    row_to_insert["document_name"] = file_name
    row_to_insert["processed_timestamp"] = datetime.utcnow().isoformat()
    row_to_insert["overall_confidence"] = overall_confidence
    row_to_insert["needs_review"] = needs_review
    
    table_id = f"{PROJECT_ID}.{BQ_DATASET}.{BQ_TABLE}"
    errors = bigquery_client.insert_rows_json(table_id, [row_to_insert])
    
    if not errors:
        print(f"Successfully inserted extracted data for '{file_name}' into BigQuery.")
    else:
        print(f"Encountered errors while inserting data into BigQuery for '{file_name}': {errors}")