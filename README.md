# Equifax DoCX: Self-Service Intelligent Ingestion Design Document

This document outlines the detailed system design, ingestion tracks, data flows, and technical infrastructure constraints of the **DoCX** platform.

---

## 1. End-to-End System Architecture

DoCX is an enterprise-grade ingestion portal that handles structured, semi-structured, and handwritten document packages through two decoupled execution tracks:

![Equifax DoCX System Architecture](/usr/local/google/home/iamsouvik/EFX-DocX-Selfserving/docx_system_architecture_detailed.png)

### End-to-End Business Workflow (Steps 01-07)
*   **01 Request**: The Equifax Business User uploads a document package via the Streamlit Portal interface by selecting the Business Unit, Document Class, Ingestion Track (Gemini or DocAI), and uploading the files.
*   **02 Ingest**: The portal triggers the ingestion engine, routing the raw documents to the **Generate Schema** agent to compile the dynamic extraction schema constraints (using Gemini Controlled Generation or Doc AI schema parsing).
*   **03 Extract**: The schema is passed to the **Extract Entities** agent (using specialized GenAI-powered processors or Gemini dynamic extraction) to extract structured values.
*   **04 Validate**: The extracted values are sent to the **Generate Validation** agent to evaluate confidence scores and determine routing.
*   **05 Engine Response**: The extraction engine returns the structured JSON and validation payload back to the Client Front-end.
*   **06 User Review (Response)**: The portal displays the results to the user via the **Side-by-Side Review UI**, allowing them to inspect the original document preview side-by-side with the editable extracted fields.
*   **07 Sign-off**: The user reviews the extractions and signs off:
    *   *Approve*: The finalized data is released and written to the *BigQuery Ingestion Ledger* (Move to Testing / Agentic Application).
    *   *Review*: If rejected or flagged for audit, the document is moved to the *GCS Quarantine Bucket* (HITL Review Bucket / Cloud Storage).

---

## 2. Dual Ingestion Track Comparison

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

## 3. Ingestion Track Deep Dive

### Track 1: Gemini Track (Dynamic On-the-Fly Processing)
*   **Prompt-driven Execution**: Every single upload is a "cold start" dynamic run.
*   **Duplicates Allowed**: You can upload the exact same document 10 times. Since we tag the filename in GCS with a unique timestamp (`%Y%m%d-%H%M%S`), the system treats them as 10 independent ingestion jobs, creating 10 separate rows in the BigQuery ledger.
*   **Human-in-the-loop Review**: For each upload, the system extracts the fields dynamically on-the-fly and presents them on the Streamlit screen. The data is *only* marked as approved and updated in BigQuery once you review it and click **Approve Extractions** (which sets `needs_review = False` for that specific unique file).
*   **Repetition Loop Safeguards**: Under complex dynamic schemas, smaller models can hit repetition loops. To prevent this, the code dynamically appends cleaning instructions to every string field description:
    > `Extract only actual typed or handwritten text. Do NOT include printed underlines, repeating underscores (e.g. '_ _ _'), or blank filler lines. If blank, set to null.`
*   **Pydantic Dynamic Schema Compilation**: 
    - Rather than sending the entire, large, static `ConsolidatedResponseModel` to Vertex AI (which would hit response schema limits or cause reasoning dilution), the backend dynamically constructs a Pydantic model namespace at runtime:
      ```python
      # Isolates schema to only include the active document class
      annotations = {field_name: Optional[extended_model_class]}
      dict_fields = {field_name: Field(None, alias=alias) if alias else None}
      namespace = {'__annotations__': annotations, **dict_fields}
      DynamicExtractedDataModel = type('DynamicExtractedDataModel', (BaseModel,), namespace)
      ```
    - This forces Vertex AI to return a JSON structure restricted *only* to the specific active document class, achieving **Controlled Generation** and guaranteeing structural validation.
*   **Custom Field Registration & Dynamic Subclassing**:
    - The platform supports a fully self-service field onboarding loop. When a new custom field (e.g., `audit_custom_field_1`) is added by an auditor via the frontend, it is registered in the BigQuery `custom_fields_registry` table.
    - During subsequent extractions, the backend queries this registry and dynamically subclasses the base model class using Python's standard `type()` function:
      ```python
      # Dynamically extends base model with custom fields retrieved from BQ
      sub_annotations = {cf: Optional[str] for cf in custom_fields}
      sub_dict_fields = {cf: Field(None, description=f"Custom field: {cf}") for cf in custom_fields}
      new_annotations = {**model_class.__annotations__, **sub_annotations}
      extended_namespace = {'__annotations__': new_annotations, **sub_dict_fields}
      extended_model_class = type(f"Dynamic_{model_class.__name__}", (model_class,), extended_namespace)
      ```
    - This compiles an extended schema constraint on the fly, forcing Gemini to extract newly registered custom fields without restarting or redeploying any backend services.


### Track 2: Document AI Track (Stable & Versioned Schemas)
*   **Schema-driven Execution**: Once we map and approve a schema for a specific document class (e.g., an `i9` schema for the `i9` class, or a `driver_license` schema for the `driver_license` class), the system will reuse that exact schema version for all future documents of that class.
*   **Schema Lifecycle**: If a new document class comes in, we create a new schema. If an existing class is uploaded, it uses the existing, registered schema.
*   **Hybrid Ingestion Loop**:
    1.  **Split & Partition**: The Custom Splitter scans the uploaded file and partitions the pages into classes (e.g., Pages 1–2 = `dispute_letter`, Page 3 = `utility_bill`, and Page 4 = `1099-form` which is completely new).
    2.  **Extraction Resolution**:
        *   **Warm Start (Existing Classes)**: The backend finds that their processors already exist. It bypasses schema generation and executes extraction immediately (`DoCX-{class_name}` processor reuse - fast extraction).
        *   **Cold Start (New Class)**: The backend detects that no processor exists for this class (e.g., `1099-form`). It dynamically creates the processor endpoint, configures its dataset, generates its schema using the document layout template, and updates the processor's `datasetSchema` on the fly.
    3.  **Unified Results**: Extractions for all classes are merged and stored in BigQuery. The Streamlit UI will automatically display a new tab for each class (e.g. `📂 1099-Form`) alongside the existing tabs!

---

## 4. Confidence Calculations & HITL

### Field-Level vs. Overall Confidence
*   **Field-Level (DocAI)**: Document AI returns a confidence score (from `0.0` to `1.0`) for each extracted key-value pair based on classification and OCR read accuracy. If a schema field is missing, it defaults to a confidence of `1.0` (with a blank value) to preserve layout.
*   **Overall Confidence (DocAI)**: Calculated as the mathematical average of the **Splitter classification confidence scores** across all partitioned sub-documents:
    $$\text{Overall Confidence} = \frac{\sum \text{Splitter Chunk Confidences}}{\text{Total Document Chunks}}$$
    In Python:
    ```python
    row_to_insert["overall_confidence"] = (total_confidence / entity_count) if entity_count > 0 else 1.0
    ```
*   **Gemini Confidence**: Gemini self-assesses its extraction accuracy at generation time, outputting a float value directly in the structured JSON schema.

### Auditor Quarantine & Release Flow
*   **Sync Copy to GCS**: If `overall_confidence < 0.90` (configured via `CONFIDENCE_THRESHOLD`), the row is marked as `needs_review = True`, and the original file is duplicated into the GCS Quarantine Bucket (`REVIEW_BUCKET_NAME`).
*   **GCS Review Ledger CSV**: A reporting sync system automatically updates `audit_ledgers/needs_review_ledger.csv` in the quarantine bucket when a file is flagged or released. 
*   **Console Links**: Instead of public pre-signed URLs, the ledger includes secure, authenticated **Google Cloud Console Detail Links**, enforcing enterprise IAM credentials.
*   **Auditor Release**: When the auditor corrects and approves a file from the portal, the system moves the file out of the quarantine bucket back to the input bucket and updates BigQuery (`needs_review = False`).

---

## 5. Technical Considerations & Infrastructure Constraints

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
