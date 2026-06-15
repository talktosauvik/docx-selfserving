# Equifax DoCX: Intelligent Self-Service Document Processing Platform

An enterprise-grade, highly scalable self-service document processing accelerator powered by **Google Cloud Agentic AI, Google Cloud Document AI, and Gemini**. 

---

## 1. Strategic Context & Vision

The **DoCX** initiative is an enterprise-wide effort at Equifax to build a unified document processing service capable of handling fixed-format, semi-structured, and handwritten documents across multiple business units (including Equifax EWS, USIS dispute teams, government/employer services, and internal market sentiment analysis teams).

### Why Google Must Win
Equifax has historically faced an IT-heavy bottleneck, requiring **3–9 months** to onboard and support any new document type. They are currently exploring competitor AI solutions (such as *kunfu.ai* and other LLM providers) who are promising higher accuracy and faster onboarding. To secure both the current Document AI workload and future Gemini enterprise workloads, this platform demonstrates a **100% self-service onboarding engine** that enables business users to onboard new document types in minutes rather than months, with configurable accuracy thresholds and automated Human-in-the-Loop (HITL) routing.

---

## 2. End-to-End System Architecture Flowchart

The following procedural flowchart represents the clean self-service business user workflow:

```mermaid
graph TD
    %% Executive Business Flow
    Start([User Accesses DoCX Portal]) --> Upload
    Upload[Uploads Document <br><i>Dispute Form, I-9, or Custom Doc</i>] --> Engine
    Engine[Selects Extraction Track] --> Branch{Which AI Track?}
    
    %% Gemini Track
    Branch -->|Gemini API Track| Gemini[<b>Gemini On-The-Fly Extractor</b> <br> Instant Auto-Schema & Entity Extraction]
    
    %% Document AI Track
    Branch -->|Document AI Track| Classify[<b>Document AI Classifier</b> <br> Auto-Detect Document Class]
    Classify --> CheckActive{Approved Extractor <br> Already Exists?}
    
    %% First Time Onboarding Flow
    CheckActive -->|No: Cold Start Track| AutoCreate[<b>Automated CDE Builder</b> <br> Auto-Creates & Trains New Processor Endpoint]
    AutoCreate --> Quarantine[🔴 **HITL TRAINING & AUDIT** <br> Reroutes to Quarantine for Human Approval]
    
    %% Subsequent Production Flow
    CheckActive -->|Yes: Production Track| Extractor[<b>Approved Specialized Extractor</b> <br> Executes Dedicated Model Endpoint]
    Extractor --> Score[Self-Evaluates Extraction Confidence Score]
    
    Gemini --> Score
    
    Score --> Eval{Confidence <br> Score >= 90%?}
    
    Eval -->|Pass| Pass[🟢 **PASS** <br> Stream Structured Data Downstream]
    Eval -->|Review Required| Quarantine
    
    Pass --> End([Done: Portal Shows Clean Extracted Entities])
    Quarantine --> End
    
    %% Clean, accessible premium color palette
    style Start fill:#10b981,stroke:#059669,stroke-width:2px,color:#fff
    style Upload fill:#f8fafc,stroke:#cbd5e1,stroke-width:1px,color:#334155
    style Engine fill:#f8fafc,stroke:#cbd5e1,stroke-width:1px,color:#334155
    
    style Branch fill:#38bdf8,stroke:#0284c7,stroke-width:2px,color:#fff
    style CheckActive fill:#38bdf8,stroke:#0284c7,stroke-width:2px,color:#fff
    style Eval fill:#38bdf8,stroke:#0284c7,stroke-width:2px,color:#fff
    
    style Gemini fill:#fef08a,stroke:#ca8a04,stroke-width:1px,color:#854d0e
    style Classify fill:#e0f2fe,stroke:#0284c7,stroke-width:1px,color:#0369a1
    style AutoCreate fill:#e0f2fe,stroke:#0284c7,stroke-width:1px,color:#0369a1
    style Extractor fill:#e0f2fe,stroke:#0284c7,stroke-width:1px,color:#0369a1
    
    style Score fill:#f3f4f6,stroke:#d1d5db,stroke-width:1px,color:#374151
    
    style Pass fill:#d1fae5,stroke:#10b981,stroke-width:2px,color:#065f46
    style Quarantine fill:#fee2e2,stroke:#ef4444,stroke-width:2px,color:#991b1b
    style End fill:#10b981,stroke:#059669,stroke-width:2px,color:#fff
```

---

## 3. Detailed Step-by-Step Architectural Plan

We are implementing a comprehensive dual-track pipeline. This empowers business users to select either an immediate Agentic AI track or a fully governed Document AI enterprise pipeline.

### Step 1: Upgrading the Ingestion UI (`frontend/app.py`)
1. **Extraction Engine Selection**: We replace the manual template selector with an interactive Engine Option Card:
   * `Track 1: Gemini On-The-Fly Dynamic Extractor` (Zero-IT instant onboarding).
   * `Track 2: Document AI Enterprise Pipeline` (Automated DocAI classification + specialized extractors or programmatic CDE processor creation).
2. **Metadata Bridge via GCS**: When a user drags and drops a document (e.g., a Dispute Form, an I-9 Form, or an unregistered invoice) and clicks submit, the frontend encodes the selected engine into the GCS filename before uploading to the Input Bucket:
   ```text
   20260615-163000_Gemini_Dispute_JohnDoe.pdf
   20260615-163000_DocAI_I9_JaneSmith.pdf
   ```
3. **Enhanced UI Synchronization**: The polling engine matches the uploaded filename in BigQuery and updates the interactive visual stepper. It renders new operational metadata, including `"extraction_source"`, `"document_class"`, and any auto-inferred GenAI JSON schemas.

### Step 2: Resilient Data Warehouse Upgrades (`backend/bq_schema.json`)
To enable users to onboard arbitrary document types with completely unpredictable fields without triggering BigQuery columnar exceptions, we expand our table schema:
```json
[
  { "name": "document_name", "type": "STRING", "mode": "NULLABLE" },
  { "name": "processed_timestamp", "type": "TIMESTAMP", "mode": "NULLABLE" },
  { "name": "extraction_source", "type": "STRING", "mode": "NULLABLE" },
  { "name": "document_class", "type": "STRING", "mode": "NULLABLE" },
  { "name": "overall_confidence", "type": "FLOAT", "mode": "NULLABLE" },
  { "name": "needs_review", "type": "BOOLEAN", "mode": "NULLABLE" },
  { "name": "inferred_schema", "type": "STRING", "mode": "NULLABLE" },
  { "name": "extracted_json_raw", "type": "STRING", "mode": "NULLABLE" },
  { 
    "name": "line_item", 
    "type": "RECORD", 
    "mode": "REPEATED",
    "fields": [
        { "name": "description", "type": "STRING" },
        { "name": "amount", "type": "STRING" }
    ]
  },
  { 
    "name": "line_item2", 
    "type": "RECORD", 
    "mode": "REPEATED",
    "fields": [
        { "name": "description", "type": "STRING" }
    ]
  }
]
```

### Step 3: Upgrading the Serverless Execution Engine (`backend/main.py`)
The Cloud Function acts as an intelligent FaaS traffic dispatcher. When an Eventarc `google.cloud.storage.object.v1.finalized` event fires, `main.py` performs the following automated orchestration:

#### Track 1: Gemini On-The-Fly Track
1. Downloads the raw blob bytes.
2. Invokes the Vertex AI / Gemini API with a strict multimodal schema generation prompt.
3. Gemini inspects the image/PDF, identifies the physical form type (`document_class`), infers its logical key-value pairs (`inferred_schema`), extracts all corresponding entities into an escaped JSON block (`extracted_json_raw`), and calculates a self-evaluated extraction confidence score.

#### Track 2: Document AI Automated Track
1. Downloads the raw blob bytes.
2. **Classification**: Invokes your custom **DocAI Custom Classifier** processor.
3. **Specialized Pre-Trained Routing**: If the classifier detects `"dispute_form"` or `"i9_form"`, the backend automatically calls the specific specialized Document AI Extractor processor endpoint.
4. **Automated Programmatic CDE Onboarding**: If the classifier detects an unregistered document class (e.g., `"unknown_invoice"`), the Cloud Function executes `docai_client.create_processor()` to programmatically instantiate a new `CUSTOM_EXTRACTION_PROCESSOR` resource. It utilizes Document AI's GenAI capabilities to infer the schema and auto-label the document.

#### HITL Interception & Ingestion
* The Cloud Function computes the overall extraction confidence.
* If `overall_confidence < CONFIDENCE_THRESHOLD` (e.g., `0.90`), `needs_review` is set to `True`, and the document is duplicated directly into the configured `REVIEW_BUCKET_NAME`.
* The fully populated dictionary is inserted into BigQuery using `bigquery_client.insert_rows_json()`.

---

## 4. Execution Milestones & Progress Tracker

- [x] **Phase 1**: Initial Codebase Inspection & Strategic Threat Alignment.
- [x] **Phase 2**: Master Step-by-Step Architecture & Readme Plan Generation.
- [ ] **Phase 3**: Upgrade `backend/bq_schema.json` with new tracking columns.
- [ ] **Phase 4**: Upgrade `frontend/app.py` with dual-track UI selectors and advanced BQ polling display.
- [ ] **Phase 5**: Upgrade `backend/main.py` with multi-track event dispatching (DocAI Classifier, Specialized Extractors, Dynamic CDE Creation, and Gemini On-The-Fly API).
- [ ] **Phase 6**: End-to-End System Integration Testing & Executive Demo Prep.

---
*Developed by Google Cloud Advanced Agentic Coding.*
