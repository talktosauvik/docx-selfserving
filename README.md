# 📄 DoCX: Self-Service Intelligent Document Processing Platform

An enterprise-grade, highly scalable self-service document processing accelerator powered by **Google Cloud Agentic AI, Google Cloud Document AI, and Gemini**.

---

## 1. 🎯 Strategic Context & Vision

The DoCX initiative is an enterprise-wide effort at {Your customer Name} to build a unified document processing service capable of handling fixed-format, semi-structured, and handwritten documents across multiple business units. This platform demonstrates a 100% self-service onboarding engine that enables business users to onboard new document types in minutes rather than months, with configurable accuracy thresholds and automated Human-in-the-Loop (HITL) routing.

---

## 2. 🏗️ End-to-End System Architecture

The following diagram represents the self-service business user and processing workflow:

![DoCX System Architecture](docx_system_architecture_detailed.png)

### 🔄 End-to-End Business Workflow (Steps 01-07)
*   **01 Request 📥**: The Business User uploads a document package via the Streamlit Portal interface (e.g., uploading an I-9 form, dispute package, or utility bill), choosing the Ingestion Track.
*   **02 Ingest (Dynamic Classification & Partitioning) ⚙️**: The portal triggers the ingestion engine. For the Document AI track, a **Custom Splitter** powered by a GenAI-based processor runs in the background to dynamically identify document classes and resolve page boundaries:
    1.  **Splitter Classification**: The incoming package is scanned to identify page ranges and classes (e.g., Pages 1–2 mapped as `i9_form` with `0.98` confidence, Page 3 as `utility_bill` with `0.92` confidence).
    2.  **Split & Partition**: The splitter partitions the file into distinct sub-documents (e.g., pages 1–2 = `dispute_letter`, page 3 = `utility_bill`, and page 4 = `1099-form` which is completely new).
    3.  **Extraction Resolution (Hybrid Loop)**:
        *   *Existing Classes (Warm Start)*: If the processor for the class already exists (e.g. `dispute_letter`), the backend bypasses schema generation and executes extraction immediately.
        *   *New Class (Cold Start)*: If the class is new (e.g. `1099-form`), the backend dynamically instantiates a new Custom Extractor, configures its dataset, generates the schema version using the document layout template, and updates the processor's active dataset schema.
    4.  **Unified Results**: Extractions from all partitioned sub-documents are merged into a single payload. The Streamlit UI dynamically renders individual tabs for each class (e.g., 📂 `1099-Form`) alongside existing classes.
*   **03 Extract 🔍**: The schema is passed to the **Extract Entities** agent (using specialized GenAI-powered processors or Gemini dynamic extraction) to extract structured values.
*   **04 Validate ⚖️**: The extracted values are sent to the **Generate Validation** agent to evaluate confidence scores and determine routing.
*   **05 Engine Response 📤**: The extraction engine returns the structured JSON and validation payload back to the Client Front-end.
*   **06 User Review (Response) 📂**: The portal displays the results to the user via the **Side-by-Side Review UI**, allowing them to inspect the original document preview side-by-side with the editable extracted fields.
*   **07 Sign-off 🟢/🔴**: The user reviews the extractions and signs off:
    *   *Approve*: The finalized data is released and written to the *BigQuery Ingestion Ledger* (Move to Testing / Agentic Application).
    *   *Review*: If rejected or flagged for audit, the document is moved to the *GCS Quarantine Bucket* (HITL Review Bucket / Cloud Storage).

---

## 3. ⚡ Dual Ingestion Track Comparison

| Dimension | Document AI Track (Stable/Versioned) | Gemini Track (Dynamic/On-the-Fly) |
| :--- | :--- | :--- |
| **Trigger Mechanism** | GCS Finalized event triggers backend Cloud Function. | GCS Finalized event triggers backend Cloud Function. |
| **Core Intent & Purpose** | Structured, schema-enforced processing for production pipelines. | Prompt-driven processing for rapid execution and instant onboarding. |
| **Processor & Schema Lifecycle** | Reuses matched active schemas (Warm Start). Automatically creates and bootstraps schema versions for new document classes (Cold Start). | Dynamically compiles Pydantic schemas on-the-fly based on registered custom fields. Enforces structured JSON output via Gemini Controlled Generation, and validates responses using Pydantic (`model_validate`). |
| **Model & API Usage** | `CUSTOM_EXTRACTION_PROCESSOR` using model `pretrained-foundation-model-v1.5-2025-05-05`. | `gemini-3.5-flash` Vertex AI REST API. |
| **Scope of Execution** | Processes page-level chunks targeted via `ProcessOptions.individual_page_selector`. | Full document context parsing using Vertex AI's large context window. |
| **Data Ingestion & Ledger** | Flat metadata table with dynamic fields nested inside `extracted_json_raw` (JSON string). | Flat metadata table with dynamic fields nested inside `extracted_json_raw` (JSON string). |
| **Review Strategy (HITL)** | User verifies classification, document splits, page ranges, and extracted entities. | User reviews/corrects dynamic extractions before approving ledger insertion. |

---

## 4. ⚖️ Confidence Calculations & HITL

For the Document AI Pipeline, the confidence scores are resolved at two distinct levels—**Field-Level Extraction Confidence** and **Overall Document Confidence**—using the following logic:

### 🔑 1. Field-Level Confidence Score (Extraction Model)
When a specialized Document AI Custom Extractor runs on a document chunk (like an I-9 form), the model uses machine learning to locate and read values:
*   For each extracted field (e.g., `employee_last_name`), Document AI returns a `confidence` float (typically between `0.0` and `1.0`).
*   This score represents the model's certainty regarding both **entity classification** (whether it correctly mapped the field label) and **OCR text reading** (whether it read the characters accurately).
*   **Defaulting**: If a field defined in the schema is not found/extracted on the document, our code inserts a blank value with a default confidence of `1.0` to preserve the structure in the UI.

### 🌐 2. Overall Confidence Score (Splitter Model)
In our current code implementation, the `overall_confidence` for the Document AI track is calculated using the **Custom Splitter** classification scores:
1.  **Splitter Classification**: The incoming document package is first sent to the Custom Splitter. It identifies page ranges and classes (e.g., Pages 1–2 are `i9_form` with `0.98` confidence; Page 3 is a `utility_bill` with `0.92` confidence).
2.  **Tracking Confidence**: For each identified chunk, the code takes the splitter's classification confidence:
    ```python
    confidence = entity.confidence  # E.g., 0.98 and 0.92
    ```
    Then, it computes the mathematical average across all identified sub-document chunks:
    ```python
    row_to_insert["overall_confidence"] = (total_confidence / entity_count) if entity_count > 0 else 1.0
    ```

### 🧠 3. Gemini Confidence & Judge LLM Extension
*   Gemini self-assesses its extraction accuracy at generation time, outputting a float value directly in the structured JSON schema.
*   **Judge LLM Extension (Gemini 3.5 Pro)**: For advanced verification, the architecture can be extended by routing Gemini's extraction output through a secondary independent **Judge LLM (powered by Gemini 3.5 Pro)**. The Judge LLM reviews the extracted JSON payload against the raw document context, performing semantic assertions and calculating a calibrated evaluation score to trigger HITL quarantines.

### 🔒 Auditor Quarantine & Release Flow
*   **Sync Copy to GCS**: If `overall_confidence < 0.90` (configured via `CONFIDENCE_THRESHOLD`), the row is marked as `needs_review = True`, and the original file is duplicated into the GCS Quarantine Bucket (`REVIEW_BUCKET_NAME`).
*   **GCS Review Ledger CSV**: A reporting sync system automatically updates `audit_ledgers/needs_review_ledger.csv` in the quarantine bucket when a file is flagged or released. 
*   **Console Links**: Instead of public pre-signed URLs, the ledger includes secure, authenticated **Google Cloud Console Detail Links**, enforcing enterprise IAM credentials.
*   **Auditor Release**: When the auditor corrects and approves a file from the portal, the system moves the file out of the quarantine bucket back to the input bucket and updates BigQuery (`needs_review = False`).

---

## 5. 🚀 Step-by-Step Deployment Guide

Follow these steps to deploy the serverless backend Cloud Function and the frontend Streamlit portal.

### 📋 Prerequisites
1.  Ensure you have `gcloud` CLI installed and authenticated to your GCP Project.
2.  Python 3.11 environment installed.

### ⚙️ Step 1: Initialize GCP GCS Buckets and BigQuery Ledger
Before deploying resources, run the setup scripts to bootstrap the Storage buckets and BigQuery dataset schema:

```bash
# Set up environment variables
export GCP_PROJECT_ID="your-project-id"
export INPUT_BUCKET_NAME="your-input-bucket-name"
export REVIEW_BUCKET_NAME="your-review-bucket-name"
export BQ_DATASET="docx_dataset"
export BQ_TABLE="extraction_ledger"

# Run setup scripts
python3 backend/setup_gcs.py
python3 backend/setup_bigquery.py
```

### ⚡ Step 2: Deploy the Orchestrator Cloud Function
Deploy `backend/main.py` as a Gen 2 Eventarc-triggered Cloud Function. Ensure you provision the memory to at least `1Gi` and timeout to `540` to allow splitting/extracting multi-page TIFF packages:

```bash
gcloud functions deploy process_docx \
  --gen2 \
  --runtime=python311 \
  --region=us-central1 \
  --source=./backend \
  --entry-point=process_docx \
  --trigger-event-type=google.cloud.storage.object.v1.finalized \
  --trigger-event-filters="bucket=${INPUT_BUCKET_NAME}" \
  --memory=1Gi \
  --timeout=540s \
  --set-env-vars GCP_PROJECT_ID="${GCP_PROJECT_ID}",REVIEW_BUCKET_NAME="${REVIEW_BUCKET_NAME}",BQ_DATASET="${BQ_DATASET}",BQ_TABLE="${BQ_TABLE}",CONFIDENCE_THRESHOLD="0.90",DOCAI_LOCATION="us"
```

### 🌐 Step 3: Deploy the Streamlit Portal to Cloud Run
Build and run the Streamlit frontend as a Docker container hosted on serverless Cloud Run. Cloud Run automatically picks up the `frontend/Dockerfile` and exposes port `8080`:

```bash
gcloud run deploy docx-portal \
  --source=./frontend \
  --region=us-central1 \
  --allow-unauthenticated \
  --set-env-vars INPUT_BUCKET_NAME="${INPUT_BUCKET_NAME}",GCP_PROJECT="${GCP_PROJECT_ID}",BQ_DATASET="${BQ_DATASET}",BQ_TABLE="${BQ_TABLE}",REVIEW_BUCKET_NAME="${REVIEW_BUCKET_NAME}",DOCAI_LOCATION="us"
```

Once the terminal outputs the Service URL, copy and open it in your browser to access the portal!

---

## 6. 🛠️ Technical Considerations & Infrastructure Constraints

*   **Cloud Function Timeout & Memory limits**:
    *   Processing massive (10–100MB) multi-page TIFF packages exceeds default Cloud Function container limits.
    *   **Requirement**: The Cloud Function must be deployed with `--memory=1Gi` (minimum) and `--timeout=540` (9 minutes timeout).
*   **mTLS Workstation Verification**:
    *   To resolve workspace mTLS verification errors and prevent connection reuse crashes on local developer workstations running Python 3.13, `backend/requirements.txt` is pinned to `pyOpenSSL<26`.
*   **Vertex AI Regional Endpoint Mapping**:
    *   Requests targeting the `us` location for Vertex AI/Document AI must be routed explicitly to regional endpoints like `aiplatform.us.rep.googleapis.com` to prevent location routing mismatch errors.
*   **Client-Side Browser Pagination for TIFF**:
    *   Streamlit cannot render massive multi-page TIFF packages without crashing client browser memory. The dashboard uses server-side processing with **Pillow** to extract individual page frames dynamically and serve light, optimized PNGs page-by-page.
*   **Explicit BigQuery Schema Mapping**:
    *   To prevent BigQuery from default-inferring empty lists (`[]`) as strings and throwing schema exceptions, the Cloud Function retrieves the existing table schema first and explicitly maps it into the `LoadJobConfig`.
*   **Auto-Compression for Large TIFFs (Frontend)**:
    *   If a TIFF file > 20MB is uploaded via the Streamlit frontend, it is automatically compressed losslessly in-memory using the `tiff_adobe_deflate` scheme down to under 10MB (~88% reduction) before uploading to GCS. This avoids hitting Google Document AI's synchronous request file size limit.
