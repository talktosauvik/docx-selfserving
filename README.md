# Equifax DoCX: Intelligent Self-Service Document Processing Platform

An enterprise-grade, highly scalable self-service document processing accelerator powered by **Google Cloud Agentic AI, Google Cloud Document AI, and Gemini**. 

---

## 1. Strategic Context & Vision

The **DoCX** initiative is an enterprise-wide effort at Equifax to build a unified document processing service capable of handling fixed-format, semi-structured, and handwritten documents across multiple business units (including Equifax EWS, USIS dispute teams, government/employer services, and internal market sentiment analysis teams).

### Why Google Must Win
Equifax has historically faced an IT-heavy bottleneck, requiring **3–9 months** to onboard and support any new document type. They are currently exploring competitor AI solutions (such as *kunfu.ai* and other LLM providers) who are promising higher accuracy and faster onboarding. To secure both the current Document AI workload and future Gemini enterprise workloads, this platform demonstrates a **100% self-service onboarding engine** that enables business users to onboard new document types in minutes rather than months, with configurable accuracy thresholds and automated Human-in-the-Loop (HITL) routing.

---

## 2. End-to-End System Architecture Flowchart

The following procedural flowchart represents our exact execution pipeline. It is structured with procedural execution steps, dotted side-callouts for AI predicates/client pools, central validation diamonds, and distinct green/red operational endpoints.

```mermaid
graph TD
    Start([Start: User Accesses Self-Service Portal]) --> SelectUI
    
    SelectUI[User Selects Extraction Engine & Uploads Document]
    
    SelectUI -.->|GCS Object Tagging| Tag[Appends Mechanism & BU Tags to GCS Filename]
    Tag --> Event[GCS Finalized Event Triggers Serverless Cloud Function]
    
    Event --> Branch{Selected Extraction Track?}
    
    %% Track 1: Gemini On-The-Fly Dynamic Extractor
    Branch -->|Track 1: Gemini API| Gem1[Analyze Document Bytes via Gemini 3.0 Pro]
    Gem1 -.->|Agentic API Call| GemPred[Autonomously Infer Logical Business Schema]
    Gem1 --> Gem2[Dynamically Extract Structured JSON & Self-Score Confidence]
    Gem2 --> Eval{Overall Confidence >= Threshold?}

    %% Track 2: Document AI Automated CDE & Pre-Trained Track
    Branch -->|Track 2: Document AI| DocAI1[Invoke DocAI Custom Classifier Endpoint]
    DocAI1 -.->|gRPC Client Pool| DocAIPred[Determine Document Class: Dispute vs I-9]
    DocAI1 --> DocAIClass{Recognized Document Class?}
    
    DocAIClass -->|Dispute Form| Dedicated1[Invoke Specialized Dispute Extractor Endpoint]
    DocAIClass -->|I-9 Form| Dedicated2[Invoke Specialized I-9 Extractor Endpoint]
    DocAIClass -->|New / Unregistered Type| Programmatic[Programmatically Invoke create_processor API]
    
    Programmatic -.->|DocAI GenAI Capability| AutomatedCDE[Instantiate Custom CDE Engine, Auto-Label & Extract]
    
    Dedicated1 --> DocScores[Aggregate Extracted Fields & Compute Mean Confidence]
    Dedicated2 --> DocScores
    AutomatedCDE --> DocScores
    
    DocScores --> Eval
    
    %% Confidence Evaluation Diamond
    Eval -->|Passed >= 90%| Pass[Green PASS: Stream Structured Row to BigQuery Table]
    Eval -->|Not Passed < 90%| Quarantine[Red FAIL: Duplicate Document to HITL Review Queue]
    Quarantine --> FailBQ[Stream Extracted Row & Low-Confidence Flags to BigQuery]
    
    Pass --> Join([End: UI Live Stepper Completes & Renders Extracted Data])
    FailBQ --> Join
    
    %% Styling to match premium reference aesthetics
    style Start fill:#22c55e,stroke:#16a34a,stroke-width:2px,color:#fff
    style SelectUI fill:#fef08a,stroke:#ca8a04,stroke-width:1px,color:#854d0e
    style Gem1 fill:#fef08a,stroke:#ca8a04,stroke-width:1px,color:#854d0e
    style Gem2 fill:#fef08a,stroke:#ca8a04,stroke-width:1px,color:#854d0e
    style DocAI1 fill:#fef08a,stroke:#ca8a04,stroke-width:1px,color:#854d0e
    style Programmatic fill:#fef08a,stroke:#ca8a04,stroke-width:1px,color:#854d0e
    style Dedicated1 fill:#e0f2fe,stroke:#0284c7,stroke-width:1px,color:#0369a1
    style Dedicated2 fill:#e0f2fe,stroke:#0284c7,stroke-width:1px,color:#0369a1
    
    style GemPred fill:#c084fc,stroke:#9333ea,stroke-width:1px,color:#fff
    style DocAIPred fill:#c084fc,stroke:#9333ea,stroke-width:1px,color:#fff
    style AutomatedCDE fill:#c084fc,stroke:#9333ea,stroke-width:1px,color:#fff
    
    style Branch fill:#38bdf8,stroke:#0284c7,stroke-width:2px,color:#fff
    style DocAIClass fill:#38bdf8,stroke:#0284c7,stroke-width:2px,color:#fff
    style Eval fill:#38bdf8,stroke:#0284c7,stroke-width:2px,color:#fff
    
    style Pass fill:#bbf7d0,stroke:#16a34a,stroke-width:2px,color:#166534
    style Quarantine fill:#fecaca,stroke:#dc2626,stroke-width:2px,color:#991b1b
    style FailBQ fill:#fecaca,stroke:#dc2626,stroke-width:1px,color:#991b1b
    style Join fill:#22c55e,stroke:#16a34a,stroke-width:2px,color:#fff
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
