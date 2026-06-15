import os
import time
from datetime import datetime, timedelta
import streamlit as st
import pandas as pd
from google.cloud import storage
from google.cloud import bigquery

# -----------------------------------------------------------------------------
# CONFIGURATION (Injected via environment variables)
# -----------------------------------------------------------------------------
INPUT_BUCKET_NAME = os.environ.get("INPUT_BUCKET_NAME", "YOUR_INPUT_BUCKET_NAME")
GCP_PROJECT = os.environ.get("GCP_PROJECT", "YOUR_GCP_PROJECT_ID")
PROCESSOR_SERVICE_NAME = os.environ.get("PROCESSOR_SERVICE_NAME", "YOUR_CLOUD_RUN_SERVICE_NAME")
BQ_DATASET = os.environ.get("BQ_DATASET", "YOUR_BQ_DATASET")
BQ_TABLE = os.environ.get("BQ_TABLE", "YOUR_BQ_TABLE")
REVIEW_BUCKET_NAME = os.environ.get("REVIEW_BUCKET_NAME", "YOUR_REVIEW_BUCKET_NAME")

# Theme Colors
EQUIFAX_RED = "#D40019"
WHITE = "#FFFFFF"
SOFT_BLUE = "#4A90E2" 

LOGO_URL = "https://upload.wikimedia.org/wikipedia/commons/2/24/Equifax.svg"

# -----------------------------------------------------------------------------
# GCP CLIENTS
# -----------------------------------------------------------------------------
@st.cache_resource
def get_storage_client():
    return storage.Client(project=GCP_PROJECT)

@st.cache_resource
def get_bq_client():
    return bigquery.Client(project=GCP_PROJECT)

# -----------------------------------------------------------------------------
# HELPER FUNCTIONS
# -----------------------------------------------------------------------------
def upload_to_gcs(file_obj, template_type: str, business_unit: str) -> str:
    """Uploads file to GCS with metadata tags in the filename."""
    bucket = get_storage_client().bucket(INPUT_BUCKET_NAME)
    timestamp = datetime.utcnow().strftime("%Y%m%d-%H%M%S")
    original_name = file_obj.name or "document.pdf"
    safe_name = original_name.replace(" ", "_")
    template_tag = template_type.replace(" ", "_")
    bu_tag = business_unit.replace(" ", "_")
    
    object_name = f"{timestamp}_{template_tag}_{bu_tag}_{safe_name}"
    blob = bucket.blob(object_name)
    blob.upload_from_file(file_obj, content_type=file_obj.type)
    return object_name

def fetch_bq_record_for_document(document_name: str, max_retries=15):
    """Polls BigQuery until the row for the document appears."""
    client = get_bq_client()
    table_fq = f"`{GCP_PROJECT}.{BQ_DATASET}.{BQ_TABLE}`"
    
    query = f"""
        SELECT *
        FROM {table_fq}
        WHERE document_name = @doc_name
        ORDER BY processed_timestamp DESC
        LIMIT 1
    """
    job_config = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("doc_name", "STRING", document_name)]
    )

    for _ in range(max_retries):
        try:
            rows = list(client.query(query, job_config=job_config))
            if rows:
                return rows
        except Exception:
            pass 
        time.sleep(2)
    return[]

def get_stepper_html(current_step=1):
    """Generates the dynamic HTML progress bar."""
    s1_class = "step-active" if current_step >= 1 else "step-inactive"
    s2_class = "step-active" if current_step >= 2 else "step-inactive"
    s3_class = "step-active" if current_step == 3 else "step-inactive"
    
    return f"""
    <div class="stepper-wrapper">
        <div class="step-item {s1_class}">1. Upload Document</div>
        <div class="step-arrow">➜</div>
        <div class="step-item {s2_class}">2. AI Extraction</div>
        <div class="step-arrow">➜</div>
        <div class="step-item {s3_class}">3. Results & Routing</div>
    </div>
    """

# -----------------------------------------------------------------------------
# STREAMLIT UI SETUP
# -----------------------------------------------------------------------------
st.set_page_config(page_title="Equifax IDP Portal", page_icon="📄", layout="wide")

st.markdown(f"""
    <style>
    .stApp {{
        background-color: {WHITE};
        font-family: 'Inter', sans-serif;
    }}
    /* Header Styling */
    .header-container {{
        display: flex;
        align-items: center;
        padding: 1rem 0;
        border-bottom: 2px solid {EQUIFAX_RED};
        margin-bottom: 1rem;
    }}
    .logo-img {{
        height: 40px;
        margin-right: 25px;
    }}
    .header-title {{
        font-size: 26px;
        font-weight: 700;
        color: #333;
        margin: 0;
    }}
    .header-subtitle {{
        font-size: 16px;
        color: {EQUIFAX_RED};
        font-weight: 500;
        font-style: italic;
        margin-left: 8px;
    }}
    
    /* Stepper Styling */
    .stepper-wrapper {{
        display: flex;
        align-items: center;
        justify-content: center;
        margin: 2rem 0;
    }}
    .step-item {{
        font-weight: 600;
        font-size: 1.1rem;
    }}
    .step-active {{
        color: {EQUIFAX_RED};
        font-weight: 800;
        border-bottom: 3px solid {EQUIFAX_RED};
        padding-bottom: 4px;
    }}
    .step-inactive {{
        color: #9ca3af;
    }}
    .step-arrow {{
        margin: 0 1.5rem;
        color: #d1d5db;
        font-size: 1.5rem;
    }}
    
    /* Center Form Box with Red Border */
    div[data-testid="stVerticalBlockBorderWrapper"] {{
        border: 1px solid {EQUIFAX_RED} !important;
        border-radius: 8px;
        padding: 2rem;
        background-color: #fdfdfd;
        box-shadow: 0px 4px 10px rgba(0,0,0,0.05);
    }}

    /* Button Colors */
    button[kind="primary"] {{
        background-color: {SOFT_BLUE} !important;
        border-color: {SOFT_BLUE} !important;
        color: white !important;
        font-weight: 600 !important;
    }}
    button[kind="primary"]:hover {{
        background-color: #357ABD !important; 
        border-color: #357ABD !important;
    }}
    
    /* Result Pills */
    .status-pill-pass {{
        display: inline-block; padding: 8px 16px; border-radius: 4px;
        background: #d1fae5; color: #065f46; font-weight: 600; border: 1px solid #10b981; font-size: 1rem;
    }}
    .status-pill-review {{
        display: inline-block; padding: 8px 16px; border-radius: 4px;
        background: #fee2e2; color: #991b1b; font-weight: 600; border: 1px solid #ef4444; font-size: 1rem;
    }}
    </style>
""", unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# APP LAYOUT
# -----------------------------------------------------------------------------
# Header
st.markdown(f"""
    <div class="header-container">
        <img src="{LOGO_URL}" class="logo-img" alt="Equifax Logo">
        <div>
            <span class="header-title">Intelligent self service document processing</span>
        </div>
    </div>
""", unsafe_allow_html=True)

# Instructions Banner
st.info("ℹ️ **Instructions:** Upload PDF and scanned documents for automated system driven data extraction and intelligent HITL routing.")

# Dynamic Stepper Placeholder
stepper_placeholder = st.empty()
stepper_placeholder.markdown(get_stepper_html(1), unsafe_allow_html=True)

# Centered, bordered rectangle for the input form
_, form_col, _ = st.columns([1, 2, 1])

with form_col:
    with st.container(border=True):
        business_unit = st.selectbox("Business Unit", ["EWS", "INTL", "USIS"])
        template_type = st.selectbox("Template Type", ["Quotes & Renewal", "Legal", "Type A", "Type B"])
        
        st.write("") 
        uploaded_files = st.file_uploader("Upload PDF or Image documents", type=["pdf", "png", "jpg", "jpeg", "tif", "tiff"], accept_multiple_files=True)
        
        submit_btn = st.button("Upload & Extract Data", type="primary", use_container_width=True)

# Processing Logic
if submit_btn and uploaded_files:
    stepper_placeholder.markdown(get_stepper_html(2), unsafe_allow_html=True)
    st.divider()
    st.subheader("Batch Extraction Results")
    
    # Styling configuration for DataFrames (Light Blue Header)
    table_styles = [{'selector': 'th', 'props':[('background-color', '#e0f2fe'), ('color', '#1e3a8a'), ('font-weight', '600')]}]
    
    for uploaded_file in uploaded_files:
        st.markdown(f"#### 📄 {uploaded_file.name}")
        
        with st.spinner(f"Extracting and scoring document..."):
            obj_name = upload_to_gcs(uploaded_file, template_type, business_unit)
            rows = fetch_bq_record_for_document(obj_name)
            
            if rows:
                stepper_placeholder.markdown(get_stepper_html(3), unsafe_allow_html=True)

                row_dict = dict(rows[0])
                overall_conf = float(row_dict.get("overall_confidence", 0.0) or 0.0)
                needs_review = bool(row_dict.get("needs_review", False))

                kpi_col1, kpi_col2 = st.columns([1, 2])
                
                with kpi_col1:
                    # CHANGED: "AI Confidence Score" -> "Confidence score"
                    st.metric(label="Confidence score", value=f"{overall_conf:.1%}")
                
                with kpi_col2:
                    st.write("") 
                    st.write("") 
                    if needs_review:
                        st.markdown(f"<div style='text-align: right;'><span class='status-pill-review'>🔴 FAIL: Route to '{REVIEW_BUCKET_NAME}' for Human Review</span></div>", unsafe_allow_html=True)
                    else:
                        st.markdown("<div style='text-align: right;'><span class='status-pill-pass'>🟢 PASS: Route to Downstream System</span></div>", unsafe_allow_html=True)

                st.write("")
                
                line_items = row_dict.pop("line_item", [])
                line_items2 = row_dict.pop("line_item2",[])
                
                st.markdown("##### Extracted Entity Data")
                summary_df = pd.DataFrame([row_dict]).dropna(axis=1, how='all')
                
                # CHANGED: Applying the light blue header style to the dataframe
                st.dataframe(summary_df.style.set_table_styles(table_styles), use_container_width=True, hide_index=True)

                if line_items:
                    with st.expander("View Detailed Extracted Tables (Table 1)", expanded=False):
                        st.dataframe(pd.DataFrame(line_items).style.set_table_styles(table_styles), use_container_width=True, hide_index=True)
                
                if line_items2:
                    with st.expander("View Detailed Extracted Tables (Table 2)", expanded=False):
                        st.dataframe(pd.DataFrame(line_items2).style.set_table_styles(table_styles), use_container_width=True, hide_index=True)
                        
            else:
                st.error(f"Extraction timed out or failed for {uploaded_file.name}. Ensure the backend function is running.")
        
        st.markdown("---") 

elif submit_btn and not uploaded_files:
    st.error("Please select at least one document first.")