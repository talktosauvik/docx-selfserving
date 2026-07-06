import os
import time
import io
import base64
import json
from datetime import datetime, timezone
import streamlit as st
import pandas as pd
from google.cloud import storage
from google.cloud import bigquery
from google.cloud import documentai_v1 as docai_v1
from google.cloud import documentai_v1beta3 as docai_v1beta3
from google.protobuf.field_mask_pb2 import FieldMask

def get_processor_id_by_class(class_name: str) -> str:
    """Returns the processor ID for a given class name matching display_name DoCX-{class_name}."""
    client = docai_v1.DocumentProcessorServiceClient(
        client_options={"api_endpoint": f"{DOCAI_LOCATION}-documentai.googleapis.com"}
    )
    parent = f"projects/{GCP_PROJECT}/locations/{DOCAI_LOCATION}"
    display_name = f"DoCX-{class_name}"
    try:
        for p in client.list_processors(parent=parent):
            if p.display_name == display_name:
                return p.name.split("/")[-1]
    except Exception as e:
        print(f"Error listing processors: {e}")
    return None

def add_field_to_processor_schema(processor_id: str, field_name: str):
    """Appends a new property to the Custom Extractor's dataset schema dynamically."""
    client = docai_v1beta3.DocumentServiceClient()
    schema_name = f"projects/{GCP_PROJECT}/locations/{DOCAI_LOCATION}/processors/{processor_id}/dataset/datasetSchema"
    try:
        existing_schema = client.get_dataset_schema(name=schema_name)
        
        # Find root entity type
        root_entity = None
        for et in existing_schema.document_schema.entity_types:
            if et.name == "custom_extraction_document_type":
                root_entity = et
                break
                
        if root_entity:
            # Check if property already exists
            exists = any(p.name == field_name for p in root_entity.properties)
            if not exists:
                # 1. Create a new EntityType for the value representation
                new_entity = docai_v1beta3.DocumentSchema.EntityType(
                    name=field_name,
                    base_types=["text"],
                    display_name=field_name.replace("_", " ").title()
                )
                existing_schema.document_schema.entity_types.append(new_entity)
                
                # 2. Add it as a property linking to that value entity type on the root
                new_prop = docai_v1beta3.DocumentSchema.EntityType.Property(
                    name=field_name,
                    value_type=field_name,
                    occurrence_type="OPTIONAL_ONCE"
                )
                root_entity.properties.append(new_prop)
                
                client.update_dataset_schema(
                    dataset_schema=existing_schema,
                    update_mask=FieldMask(paths=["document_schema"])
                )
    except Exception as e:
        print(f"Failed to dynamically update schema for processor '{processor_id}': {e}")

# -----------------------------------------------------------------------------
# CONFIGURATION (Injected via environment variables)
# -----------------------------------------------------------------------------
INPUT_BUCKET_NAME = os.environ.get("INPUT_BUCKET_NAME", "efx-docx-input-121190797389")
GCP_PROJECT = os.environ.get("GCP_PROJECT", "vertexai-l300-capstone")
BQ_DATASET = os.environ.get("BQ_DATASET", "docx_dataset")
BQ_TABLE = os.environ.get("BQ_TABLE", "extraction_ledger")
REVIEW_BUCKET_NAME = os.environ.get("REVIEW_BUCKET_NAME", "efx-docx-review-121190797389")
DOCAI_LOCATION = os.environ.get("DOCAI_LOCATION", "us")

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
def upload_to_gcs(file_obj, track: str, template_type: str, business_unit: str) -> str:
    """Uploads file to GCS with tracking metadata encoded in the filename, with auto-compression for large TIFF files."""
    bucket = get_storage_client().bucket(INPUT_BUCKET_NAME)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    original_name = file_obj.name or "document.pdf"
    
    # Sanitization
    safe_name = "".join(c for c in original_name if c.isalnum() or c in "._-")
    track_tag = track.replace(" ", "")
    template_tag = template_type.replace(" ", "-").replace("_", "-")
    bu_tag = business_unit.replace(" ", "")
    
    object_name = f"{timestamp}_{track_tag}_{template_tag}_{bu_tag}_{safe_name}"
    blob = bucket.blob(object_name)
    
    file_bytes = file_obj.getvalue()
    size_mb = len(file_bytes) / 1024 / 1024
    is_tiff = original_name.lower().endswith(('.tif', '.tiff'))
    
    if is_tiff and size_mb > 20:
        try:
            from PIL import Image, ImageSequence
            img = Image.open(io.BytesIO(file_bytes))
            frames = [frame.copy() for frame in ImageSequence.Iterator(img)]
            
            compressed_buffer = io.BytesIO()
            frames[0].save(
                compressed_buffer,
                format="TIFF",
                save_all=True,
                append_images=frames[1:],
                compression="tiff_adobe_deflate"
            )
            compressed_bytes = compressed_buffer.getvalue()
            new_size_mb = len(compressed_bytes) / 1024 / 1024
            
            st.info(f"Compressed large TIFF file: {size_mb:.1f} MB ➜ {new_size_mb:.1f} MB (Saved {100*(size_mb - new_size_mb)/size_mb:.0f}%)")
            blob.upload_from_string(compressed_bytes, content_type="image/tiff")
            return object_name
        except Exception as e:
            st.warning(f"Auto-compression failed: {e}. Uploading original file.")
            
    blob.upload_from_file(file_obj, content_type=file_obj.type)
    return object_name

def fetch_bq_record_for_document(document_name: str, max_retries=90):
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
        query_parameters=[bigquery.ScalarQueryParameter("doc_name", "STRING", document_name)],
        use_query_cache=False
    )

    for _ in range(max_retries):
        try:
            rows = list(client.query(query, job_config=job_config))
            if rows:
                return rows
        except Exception:
            pass 
        time.sleep(2)
    return []

def register_custom_field_in_bq(document_class: str, field_name: str, source: str):
    """Registers a user-added custom field in the BigQuery custom_fields_registry table."""
    client = get_bq_client()
    registry_table_fq = f"`{GCP_PROJECT}.{BQ_DATASET}.custom_fields_registry`"
    
    check_query = f"""
        SELECT 1 FROM {registry_table_fq}
        WHERE document_class = @doc_class AND field_name = @field_name AND extraction_source = @source
    """
    job_config = bigquery.QueryJobConfig(
        query_parameters=[
            bigquery.ScalarQueryParameter("doc_class", "STRING", document_class),
            bigquery.ScalarQueryParameter("field_name", "STRING", field_name),
            bigquery.ScalarQueryParameter("source", "STRING", source)
        ],
        use_query_cache=False
    )
    try:
        rows = list(client.query(check_query, job_config=job_config))
        if rows:
            return
    except Exception as e:
        print(f"Failed to check custom fields registry: {e}")
        return
        
    insert_query = f"""
        INSERT INTO {registry_table_fq} (document_class, field_name, field_type, extraction_source)
        VALUES (@doc_class, @field_name, 'string', @source)
    """
    try:
        client.query(insert_query, job_config=job_config).result()
    except Exception as e:
        print(f"Failed to register custom field: {e}")

def update_bq_record(document_name: str, needs_review: bool, updated_fields: dict = None):
    """Updates BQ row review status and corrected JSON extractions."""
    client = get_bq_client()
    table_fq = f"`{GCP_PROJECT}.{BQ_DATASET}.{BQ_TABLE}`"
    
    if updated_fields is not None:
        # Reconstruct nested dictionaries from flat dotted keys (e.g. driver_license.license_number)
        nested_fields = {}
        for key, value in updated_fields.items():
            parts = key.split('.')
            d = nested_fields
            for part in parts[:-1]:
                if part not in d or not isinstance(d[part], dict):
                    d[part] = {}
                d = d[part]
            d[parts[-1]] = value
            
        json_str = json.dumps(nested_fields)
        query = f"""
            UPDATE {table_fq}
            SET needs_review = @needs_review,
                extracted_json_raw = @json_raw,
                processed_timestamp = CURRENT_TIMESTAMP()
            WHERE document_name = @doc_name
        """
        job_config = bigquery.QueryJobConfig(
            query_parameters=[
                bigquery.ScalarQueryParameter("needs_review", "BOOL", needs_review),
                bigquery.ScalarQueryParameter("json_raw", "STRING", json_str),
                bigquery.ScalarQueryParameter("doc_name", "STRING", document_name)
            ]
        )
    else:
        query = f"""
            UPDATE {table_fq}
            SET needs_review = @needs_review,
                processed_timestamp = CURRENT_TIMESTAMP()
            WHERE document_name = @doc_name
        """
        job_config = bigquery.QueryJobConfig(
            query_parameters=[
                bigquery.ScalarQueryParameter("needs_review", "BOOL", needs_review),
                bigquery.ScalarQueryParameter("doc_name", "STRING", document_name)
            ]
        )
    
    try:
        query_job = client.query(query, job_config=job_config)
        query_job.result()
        return True
    except Exception as e:
        st.error(f"Error updating BigQuery record: {e}")
        return False

def move_gcs_file_to_review(file_name: str):
    """Moves a file from the raw upload bucket to the review quarantine bucket."""
    storage_client = get_storage_client()
    source_bucket = storage_client.bucket(INPUT_BUCKET_NAME)
    source_blob = source_bucket.blob(file_name)
    
    review_bucket = storage_client.bucket(REVIEW_BUCKET_NAME)
    try:
        source_bucket.copy_blob(source_blob, review_bucket, file_name)
        source_blob.delete()
        return True
    except Exception as e:
        st.error(f"Error moving file to quarantine bucket: {e}")
        return False

def move_gcs_file_from_review_to_input(file_name: str) -> bool:
    """Moves a file from the review quarantine bucket back to the input bucket."""
    storage_client = get_storage_client()
    source_bucket = storage_client.bucket(REVIEW_BUCKET_NAME)
    source_blob = source_bucket.blob(file_name)
    
    dest_bucket = storage_client.bucket(INPUT_BUCKET_NAME)
    try:
        source_bucket.copy_blob(source_blob, dest_bucket, file_name)
        source_blob.delete()
        return True
    except Exception as e:
        st.error(f"Error restoring file from quarantine bucket: {e}")
        return False

def update_needs_review_ledger():
    """Queries BQ for needs_review=True rows, builds a CSV with authenticated console links, and uploads to GCS."""
    client = get_bq_client()
    table_fq = f"`{GCP_PROJECT}.{BQ_DATASET}.{BQ_TABLE}`"
    
    query = f"""
        SELECT document_name, processed_timestamp, extraction_source, document_class, overall_confidence
        FROM {table_fq}
        WHERE needs_review = TRUE
        ORDER BY processed_timestamp DESC
    """
    try:
        rows = list(client.query(query))
        csv_data = []
        for r in rows:
            doc_name = r.get("document_name")
            console_url = f"https://console.cloud.google.com/storage/browser/_details/{REVIEW_BUCKET_NAME}/{doc_name};tab=live_object?project={GCP_PROJECT}"
            csv_data.append({
                "Document Name": doc_name,
                "Processed Timestamp": str(r.get("processed_timestamp")),
                "Extraction Source": r.get("extraction_source"),
                "Document Class": r.get("document_class"),
                "Overall Confidence": f"{float(r.get('overall_confidence', 0.0)):.1%}",
                "Google Cloud Console link": console_url
            })
            
        if csv_data:
            df = pd.DataFrame(csv_data)
        else:
            df = pd.DataFrame(columns=["Document Name", "Processed Timestamp", "Extraction Source", "Document Class", "Overall Confidence", "Google Cloud Console link"])
            
        csv_bytes = df.to_csv(index=False).encode('utf-8')
        
        storage_client = get_storage_client()
        bucket = storage_client.bucket(REVIEW_BUCKET_NAME)
        blob = bucket.blob("audit_ledgers/needs_review_ledger.csv")
        blob.upload_from_string(csv_bytes, content_type="text/csv")
        print("Successfully updated needs_review_ledger.csv in GCS.")
    except Exception as e:
        print(f"Failed to update GCS review ledger: {e}")

def get_pdf_embed_html(file_name: str, bucket_name: str = INPUT_BUCKET_NAME) -> str:
    """Renders the source PDF/Image directly inside a base64 encoded iframe."""
    storage_client = get_storage_client()
    bucket = storage_client.bucket(bucket_name)
    blob = bucket.blob(file_name)
    try:
        content = blob.download_as_bytes()
        b64 = base64.b64encode(content).decode('utf-8')
        mime = "application/pdf"
        if file_name.lower().endswith('.png'):
            mime = "image/png"
        elif file_name.lower().endswith(('.jpg', '.jpeg')):
            mime = "image/jpeg"
        
        return f'<iframe src="data:{mime};base64,{b64}" width="100%" height="750px" style="border:1px solid #ddd; border-radius:8px;"></iframe>'
    except Exception as e:
        return f'<div style="color:red; padding:10px;">Error loading file preview: {e}</div>'

@st.cache_data
def download_gcs_file(file_name: str, bucket_name: str = INPUT_BUCKET_NAME) -> bytes:
    """Downloads a GCS file and caches the bytes in memory."""
    storage_client = get_storage_client()
    bucket = storage_client.bucket(bucket_name)
    blob = bucket.blob(file_name)
    return blob.download_as_bytes()

def get_tiff_page(file_name: str, page_index: int, bucket_name: str = INPUT_BUCKET_NAME) -> tuple[bytes, int]:
    """Extracts a single page from a multi-page TIFF file and converts it to PNG."""
    content = download_gcs_file(file_name, bucket_name)
    from PIL import Image, ImageSequence
    import io
    
    with Image.open(io.BytesIO(content)) as img:
        # Count total pages
        total_pages = sum(1 for _ in ImageSequence.Iterator(img))
        
        if page_index < 0 or page_index >= total_pages:
            page_index = 0
            
        img.seek(page_index)
        png_buffer = io.BytesIO()
        img.convert("RGB").save(png_buffer, format="PNG")
        return png_buffer.getvalue(), total_pages

def render_auditor_inbox():
    st.markdown("## 📥 Downstream Auditor Inbox")
    st.info("ℹ️ **Auditor Mode:** Query and action quarantined files that failed confidence thresholds.")
    
    # 1. Fetch pending reviews from BigQuery
    client = get_bq_client()
    table_fq = f"`{GCP_PROJECT}.{BQ_DATASET}.{BQ_TABLE}`"
    
    query = f"""
        SELECT *
        FROM {table_fq}
        WHERE needs_review = TRUE
        ORDER BY processed_timestamp DESC
    """
    with st.spinner("Fetching quarantined files..."):
        try:
            rows = list(client.query(query))
        except Exception as e:
            st.error(f"Failed to query BigQuery: {e}")
            return
            
    if not rows:
        st.success("🎉 No documents currently pending review!")
        if st.button("🔄 Refresh Inbox"):
            st.rerun()
        return
        
    # 2. Display selection dropdown/table
    st.markdown(f"**Total Quarantined Documents:** `{len(rows)}`")
    
    pending_list = [r["document_name"] for r in rows]
    selected_doc = st.selectbox("Select document to audit:", pending_list, index=0)
    
    row_dict = None
    for r in rows:
        if r["document_name"] == selected_doc:
            row_dict = dict(r)
            break
            
    if not row_dict:
        return
        
    overall_conf = float(row_dict.get("overall_confidence", 0.0) or 0.0)
    track = row_dict.get("extraction_source", "DocAI")
    raw_json_str = row_dict.get("extracted_json_raw", "{}")
    
    try:
        extracted_fields = json.loads(raw_json_str)
    except Exception:
        extracted_fields = {}
        
    st.divider()
    
    # 3. Render side-by-side
    left_col, right_col = st.columns([1, 1])
    
    with left_col:
        st.markdown("### 📄 Quarantined Document Viewer")
        st.info("Preview loaded from the secure quarantine storage.")
        
        if selected_doc.lower().endswith(('.tif', '.tiff')):
            page_key = f"tiff_page_audit_{selected_doc}"
            if page_key not in st.session_state:
                st.session_state[page_key] = 0
                
            try:
                current_page = st.session_state[page_key]
                page_bytes, total_pages = get_tiff_page(selected_doc, current_page, REVIEW_BUCKET_NAME)
                
                col_nav1, col_nav2, col_nav3 = st.columns([1, 2, 1])
                with col_nav1:
                    if st.button("◀ Prev", key=f"prev_audit_{selected_doc}", disabled=current_page == 0, width="stretch"):
                        st.session_state[page_key] -= 1
                        st.rerun()
                with col_nav2:
                    st.markdown(f"<p style='text-align:center; font-weight:bold; margin-top:5px;'>Page {current_page + 1} of {total_pages}</p>", unsafe_allow_html=True)
                with col_nav3:
                    if st.button("Next ▶", key=f"next_audit_{selected_doc}", disabled=current_page == total_pages - 1, width="stretch"):
                        st.session_state[page_key] += 1
                        st.rerun()
                        
                st.image(page_bytes, width="stretch")
            except Exception as e:
                st.error(f"Error rendering TIFF file: {e}")
        else:
            st.markdown(get_pdf_embed_html(selected_doc, REVIEW_BUCKET_NAME), unsafe_allow_html=True)
            
    with right_col:
        st.markdown("### 📝 Auditor Extractions Review")
        st.markdown(f'<div class="confidence-badge" style="background-color: #fee2e2; color: #991b1b;">⚠️ Quarantined Confidence: {overall_conf:.1%}</div>', unsafe_allow_html=True)
        
        with st.form(key="auditor_review_form"):
            st.markdown("Verify and adjust the extraction data before releasing:")
            
            updated_fields = {}
            classes = [k for k, v in extracted_fields.items() if isinstance(v, dict)]
            
            if classes:
                tabs = st.tabs([f"📂 {c.replace('_', ' ').title()}" for c in classes])
                for tab, key in zip(tabs, classes):
                    val = extracted_fields[key]
                    with tab:
                        for sub_key, sub_val in val.items():
                            field_key = f"{key}.{sub_key}"
                            if isinstance(sub_val, list):
                                st.write(f"📊 **Table: {sub_key.replace('_', ' ').title()}**")
                                updated_fields[field_key] = st.data_editor(
                                    sub_val,
                                    key=f"audit_field_{field_key}",
                                    width="stretch",
                                    num_rows="dynamic"
                                )
                            else:
                                if isinstance(sub_val, dict) and "value" in sub_val:
                                    display_val = "" if sub_val["value"] is None else str(sub_val["value"])
                                    confidence = sub_val.get("confidence", 1.0)
                                else:
                                    display_val = "" if sub_val is None else str(sub_val)
                                    confidence = 1.0
                                    
                                conf_suffix = f" (Confidence: {confidence:.0%})" if confidence < 1.0 else ""
                                label_text = f"🔑 {sub_key}{conf_suffix}"
                                
                                if sub_key in ["letter_body", "dispute_explanation"] or len(display_val) > 80:
                                    updated_fields[field_key] = st.text_area(
                                        label=label_text, 
                                        value=display_val,
                                        key=f"audit_field_{field_key}",
                                        height=150
                                    )
                                else:
                                    updated_fields[field_key] = st.text_input(
                                        label=label_text, 
                                        value=display_val,
                                        key=f"audit_field_{field_key}"
                                    )
                        st.write("")
                        with st.expander("➕ Add Custom Field to Schema"):
                            col_new1, col_new2 = st.columns([2, 1])
                            with col_new1:
                                st.text_input(
                                    "New Field Name", 
                                    key=f"audit_new_name_{key}",
                                    placeholder="e.g. current_residential_address"
                                )
                            with col_new2:
                                st.text_input(
                                    "Value", 
                                    key=f"audit_new_val_{key}",
                                    placeholder="e.g. 51 WZFHYYI RG..."
                                )
            else:
                for key, val in extracted_fields.items():
                    display_val = "" if val is None else str(val)
                    updated_fields[key] = st.text_input(
                        label=f"🔑 {key}", 
                        value=display_val,
                        key=f"audit_field_{key}"
                    )
            
            st.divider()
            
            col_btn1, col_btn2 = st.columns(2)
            with col_btn1:
                approve_released = st.form_submit_button("🟢 Approve & Release", width="stretch")
            with col_btn2:
                keep_quarantine = st.form_submit_button("🔒 Keep in Quarantine", width="stretch")
                
        if approve_released or keep_quarantine:
            for key in classes:
                new_name_raw = st.session_state.get(f"audit_new_name_{key}", "").strip()
                new_val_raw = st.session_state.get(f"audit_new_val_{key}", "").strip()
                if new_name_raw and new_val_raw:
                    clean_name = "".join(c if c.isalnum() else "_" for c in new_name_raw).strip("_").lower()
                    dotted_key = f"{key}.{clean_name}"
                    updated_fields[dotted_key] = new_val_raw
                    
                    register_custom_field_in_bq(key, clean_name, track)
                    
                    if track == "DocAI":
                        proc_id = get_processor_id_by_class(key)
                        if proc_id:
                            with st.spinner(f"Updating processor schema for '{key}' with '{clean_name}'..."):
                                add_field_to_processor_schema(proc_id, clean_name)
                                
        if approve_released:
            with st.spinner("Releasing document from quarantine..."):
                db_success = update_bq_record(selected_doc, needs_review=False, updated_fields=updated_fields)
                gcs_success = move_gcs_file_from_review_to_input(selected_doc)
                if db_success and gcs_success:
                    update_needs_review_ledger()
                    st.toast("✅ Document approved, released and restored!", icon="🟢")
                    time.sleep(1)
                    st.rerun()
                    
        elif keep_quarantine:
            with st.spinner("Saving corrections..."):
                db_success = update_bq_record(selected_doc, needs_review=True, updated_fields=updated_fields)
                if db_success:
                    update_needs_review_ledger()
                    st.toast("🔒 Corrections saved to quarantined record.", icon="ℹ️")
                    time.sleep(1)
                    st.rerun()

def get_stepper_html(current_step=1):
    """Generates the dynamic HTML progress bar."""
    s1_class = "step-active" if current_step >= 1 else "step-inactive"
    s2_class = "step-active" if current_step >= 2 else "step-inactive"
    s3_class = "step-active" if current_step == 3 else "step-inactive"
    
    return f"""
    <div class="stepper-wrapper">
        <div class="step-item {s1_class}">1. Ingestion & Upload</div>
        <div class="step-arrow">➜</div>
        <div class="step-item {s2_class}">2. Side-by-Side Review</div>
        <div class="step-arrow">➜</div>
        <div class="step-item {s3_class}">3. Processing Completed</div>
    </div>
    """

# -----------------------------------------------------------------------------
# SESSION STATE INITIALIZATION
# -----------------------------------------------------------------------------
if "step" not in st.session_state:
    st.session_state.step = "upload"
if "current_uploads" not in st.session_state:
    st.session_state.current_uploads = []
if "active_review_index" not in st.session_state:
    st.session_state.active_review_index = 0

# -----------------------------------------------------------------------------
# STREAMLIT UI SETUP & STYLING
# -----------------------------------------------------------------------------
st.set_page_config(page_title="Equifax DoCX Portal", page_icon="📄", layout="wide")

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
    
    /* Stepper Styling */
    .stepper-wrapper {{
        display: flex;
        align-items: center;
        justify-content: center;
        margin: 1.5rem 0;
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
    
    /* Container Box Styling */
    div[data-testid="stVerticalBlockBorderWrapper"] {{
        border: 1px solid {EQUIFAX_RED} !important;
        border-radius: 8px;
        padding: 2rem;
        background-color: #fdfdfd;
        box-shadow: 0px 4px 10px rgba(0,0,0,0.05);
    }}

    /* Button Styling */
    button[kind="primary"] {{
        background-color: {SOFT_BLUE} !important;
        border-color: {SOFT_BLUE} !important;
        color: white !important;
        font-weight: 600 !important;
    }}
    
    /* Result Badges */
    .confidence-badge {{
        display: inline-block;
        padding: 6px 12px;
        border-radius: 4px;
        font-weight: bold;
        font-size: 1.1rem;
        margin-bottom: 10px;
    }}
    </style>
""", unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# APP HEADER
# -----------------------------------------------------------------------------
st.markdown(f"""
    <div class="header-container">
        <img src="{LOGO_URL}" class="logo-img" alt="Equifax Logo">
        <div>
            <span class="header-title">Intelligent Self-Service Document Processing (DoCX)</span>
        </div>
    </div>
""", unsafe_allow_html=True)

# -----------------------------------------------------------------------------
# NAVIGATION SIDEBAR
# -----------------------------------------------------------------------------
with st.sidebar:
    st.markdown("### Navigation")
    app_mode = st.radio("Go to:", ["Ingestion & Upload", "Auditor Inbox"])

if app_mode == "Auditor Inbox":
    render_auditor_inbox()
    st.stop()

# -----------------------------------------------------------------------------
# STEP 1: UPLOAD SCREEN
# -----------------------------------------------------------------------------
if st.session_state.step == "upload":
    st.markdown(get_stepper_html(1), unsafe_allow_html=True)
    st.info("ℹ️ **Instructions:** Upload your documents, choose the AI extraction engine, and review/verify the extracted values side-by-side.")
    
    _, form_col, _ = st.columns([1, 2, 1])
    
    with form_col:
        with st.container(border=True):
            st.subheader("Ingestion Settings")
            business_unit = st.selectbox("Business Unit", ["Select...", "EWS", "USIS", "INTL"])
            
            if business_unit == "EWS":
                template_options = ["I9"]
            elif business_unit == "USIS":
                template_options = ["dispute_package"]
            elif business_unit == "INTL":
                template_options = [""]
            else:
                template_options = ["Select a Business Unit first..."]
                
            template_type = st.selectbox("Template Type", template_options)
            
            st.write("")
            st.markdown("### Choose Extraction Track")
            extraction_track = st.radio(
                "AI Track Selection",
                ["Gemini", "DocAI"],
                captions=["Zero-IT dynamic schema generator powered by Gemini 3.5 Flash", "Enterprise workflow powered by Custom Splitter and Specialized Processors"]
            )
            
            st.write("") 
            uploaded_files = st.file_uploader(
                "Upload PDF or Image documents", 
                type=["pdf", "png", "jpg", "jpeg", "tif", "tiff"], 
                accept_multiple_files=True
            )
            
            submit_btn = st.button("Start AI Ingestion", type="primary", width="stretch")

    if submit_btn and uploaded_files:
        if business_unit == "Select...":
            st.error("⚠️ Please select a Business Unit before starting AI Ingestion.")
        else:
            st.session_state.current_uploads = []
        with st.spinner("Uploading batch to storage..."):
            for uploaded_file in uploaded_files:
                gcs_name = upload_to_gcs(uploaded_file, extraction_track, template_type, business_unit)
                st.session_state.current_uploads.append(gcs_name)
        st.session_state.active_review_index = 0
        st.session_state.step = "reviewing"
        st.rerun()

# -----------------------------------------------------------------------------
# STEP 2: SIDE-BY-SIDE REVIEW SCREEN
# -----------------------------------------------------------------------------
elif st.session_state.step == "reviewing":
    st.markdown(get_stepper_html(2), unsafe_allow_html=True)
    
    idx = st.session_state.active_review_index
    total_docs = len(st.session_state.current_uploads)
    
    if idx < total_docs:
        active_file = st.session_state.current_uploads[idx]
        
        st.subheader(f"🔍 Document Verification: {idx + 1} of {total_docs}")
        st.markdown(f"**Filename:** `{active_file}`")
        
        # Poll BigQuery for the document record
        with st.spinner("Waiting for AI extraction to complete..."):
            rows = fetch_bq_record_for_document(active_file)
            
        if not rows:
            st.error("Extraction is taking longer than expected. Please check your cloud environment or refresh.")
            if st.button("Retry Polling"):
                st.rerun()
            if st.button("Cancel & Return to Upload"):
                st.session_state.step = "upload"
                st.rerun()
        else:
            # Document record found! Show side-by-side
            row_dict = dict(rows[0])
            overall_conf = float(row_dict.get("overall_confidence", 0.0) or 0.0)
            raw_json_str = row_dict.get("extracted_json_raw", "{}")
            
            try:
                extracted_fields = json.loads(raw_json_str)
            except Exception:
                extracted_fields = {}
                
            # Columns
            left_col, right_col = st.columns([1, 1])
            
            with left_col:
                st.markdown("### 📄 Original Document Viewer")
                
                if active_file.lower().endswith(('.tif', '.tiff')):
                    page_key = f"tiff_page_{active_file}"
                    if page_key not in st.session_state:
                        st.session_state[page_key] = 0
                        
                    try:
                        current_page = st.session_state[page_key]
                        page_bytes, total_pages = get_tiff_page(active_file, current_page)
                        
                        col_nav1, col_nav2, col_nav3 = st.columns([1, 2, 1])
                        with col_nav1:
                            if st.button("◀ Prev", key=f"prev_{active_file}", disabled=current_page == 0, width="stretch"):
                                st.session_state[page_key] -= 1
                                st.rerun()
                        with col_nav2:
                            st.markdown(f"<p style='text-align:center; font-weight:bold; margin-top:5px;'>Page {current_page + 1} of {total_pages}</p>", unsafe_allow_html=True)
                        with col_nav3:
                            if st.button("Next ▶", key=f"next_{active_file}", disabled=current_page == total_pages - 1, width="stretch"):
                                st.session_state[page_key] += 1
                                st.rerun()
                                
                        st.image(page_bytes, width="stretch")
                    except Exception as e:
                        st.error(f"Error rendering TIFF file: {e}")
                else:
                    st.markdown(get_pdf_embed_html(active_file), unsafe_allow_html=True)
                
            with right_col:
                st.markdown("### 📝 Verify Extracted Entities")
                
                # Confidence indicator
                if overall_conf >= 0.90:
                    st.markdown(f'<div class="confidence-badge" style="background-color: #d1fae5; color: #065f46;">🟢 High Confidence: {overall_conf:.1%}</div>', unsafe_allow_html=True)
                else:
                    st.markdown(f'<div class="confidence-badge" style="background-color: #fee2e2; color: #991b1b;">⚠️ Low Confidence Check: {overall_conf:.1%}</div>', unsafe_allow_html=True)
                
                # Dynamic editable fields form
                with st.form(key=f"review_form_{idx}"):
                    st.markdown("Review and adjust the extracted key-value fields below:")
                    
                    updated_fields = {}
                    # Group extracted fields into class-specific tabs
                    classes = [k for k, v in extracted_fields.items() if isinstance(v, dict)]
                    
                    if classes:
                        tabs = st.tabs([f"📂 {c.replace('_', ' ').title()}" for c in classes])
                        for tab, key in zip(tabs, classes):
                            val = extracted_fields[key]
                            with tab:
                                for sub_key, sub_val in val.items():
                                    field_key = f"{key}.{sub_key}"
                                    if isinstance(sub_val, list):
                                        st.write(f"📊 **Table: {sub_key.replace('_', ' ').title()}**")
                                        updated_fields[field_key] = st.data_editor(
                                            sub_val,
                                            key=f"field_{field_key}_{idx}",
                                            width="stretch",
                                            num_rows="dynamic"
                                        )
                                    else:
                                        if isinstance(sub_val, dict) and "value" in sub_val:
                                            display_val = "" if sub_val["value"] is None else str(sub_val["value"])
                                            confidence = sub_val.get("confidence", 1.0)
                                        else:
                                            display_val = "" if sub_val is None else str(sub_val)
                                            confidence = 1.0
                                            
                                        conf_suffix = f" (Confidence: {confidence:.0%})" if confidence < 1.0 else ""
                                        label_text = f"🔑 {sub_key}{conf_suffix}"
                                        
                                        # Use multiline text area for paragraphs, text input for short keys
                                        if sub_key in ["letter_body", "dispute_explanation"] or len(display_val) > 80:
                                            updated_fields[field_key] = st.text_area(
                                                label=label_text, 
                                                value=display_val,
                                                key=f"field_{field_key}_{idx}",
                                                height=150
                                            )
                                        else:
                                            updated_fields[field_key] = st.text_input(
                                                label=label_text, 
                                                value=display_val,
                                                key=f"field_{field_key}_{idx}"
                                            )
                                st.write("")
                                with st.expander("➕ Add Custom Field to Schema"):
                                    col_new1, col_new2 = st.columns([2, 1])
                                    with col_new1:
                                        st.text_input(
                                            "New Field Name", 
                                            key=f"new_name_{key}_{idx}",
                                            placeholder="e.g. current_residential_address"
                                        )
                                    with col_new2:
                                        st.text_input(
                                            "Value", 
                                            key=f"new_val_{key}_{idx}",
                                            placeholder="e.g. 51 WZFHYYI RG..."
                                        )
                    else:
                        for key, val in extracted_fields.items():
                            display_val = "" if val is None else str(val)
                            updated_fields[key] = st.text_input(
                                label=f"🔑 {key}", 
                                value=display_val,
                                key=f"field_{key}_{idx}"
                            )
                    
                    st.write("")
                    
                    # Nested tables if present (read-only list view)
                    line_items = row_dict.get("line_item", [])
                    line_items2 = row_dict.get("line_item2", [])
                    
                    if line_items:
                        st.markdown("**Nested Table 1 (Read-Only Preview)**")
                        st.dataframe(pd.DataFrame(line_items), width="stretch", hide_index=True)
                        
                    if line_items2:
                        st.markdown("**Nested Table 2 (Read-Only Preview)**")
                        st.dataframe(pd.DataFrame(line_items2), width="stretch", hide_index=True)
                    
                    st.divider()
                    
                    # Action Buttons inside form
                    col_btn1, col_btn2 = st.columns(2)
                    
                    with col_btn1:
                        approve_clicked = st.form_submit_button("🟢 Approve Extractions", width="stretch")
                    with col_btn2:
                        reject_clicked = st.form_submit_button("🔴 Flag as Needs Review", width="stretch")
                        
                if approve_clicked:
                    # Process and register any custom fields added dynamically by the user
                    for key in classes:
                        new_name_raw = st.session_state.get(f"new_name_{key}_{idx}", "").strip()
                        new_val_raw = st.session_state.get(f"new_val_{key}_{idx}", "").strip()
                        if new_name_raw and new_val_raw:
                            clean_name = "".join(c if c.isalnum() else "_" for c in new_name_raw).strip("_").lower()
                            dotted_key = f"{key}.{clean_name}"
                            updated_fields[dotted_key] = new_val_raw
                            
                            proc_id = get_processor_id_by_class(key)
                            if proc_id:
                                with st.spinner(f"Updating processor schema for '{key}' with '{clean_name}'..."):
                                    add_field_to_processor_schema(proc_id, clean_name)
                                    
                    with st.spinner("Saving approved record to database..."):
                        # Save corrected values back to BQ, set needs_review=False
                        success = update_bq_record(active_file, needs_review=False, updated_fields=updated_fields)
                        if success:
                            st.toast("✅ Document approved & logged!", icon="🟢")
                            st.session_state.active_review_index += 1
                            time.sleep(1)
                            st.rerun()
                            
                elif reject_clicked:
                    with st.spinner("Moving document to quarantine..."):
                        # Set needs_review=True and move GCS file to quarantine
                        db_success = update_bq_record(active_file, needs_review=True, updated_fields=updated_fields)
                        gcs_success = move_gcs_file_to_review(active_file)
                        if db_success and gcs_success:
                            update_needs_review_ledger()
                            st.toast("⚠️ Document flagged and moved to review bucket.", icon="🔴")
                            st.session_state.active_review_index += 1
                            time.sleep(1)
                            st.rerun()
    else:
        st.session_state.step = "done"
        st.rerun()

# -----------------------------------------------------------------------------
# STEP 3: DONE SCREEN
# -----------------------------------------------------------------------------
elif st.session_state.step == "done":
    st.markdown(get_stepper_html(3), unsafe_allow_html=True)
    
    st.success("🎉 **Success! All documents in this batch have been processed, verified, and routed successfully!**")
    
    st.markdown("""
        ### What happened:
        1. All extractions were inserted directly into the core **BigQuery** ledger.
        2. Documents that were **Approved** are now immediately available downstream with `needs_review = False`.
        3. Documents flagged as **Needs Review** have been marked accordingly in BigQuery and moved to the **Quarantine GCS bucket** (`REVIEW_BUCKET_NAME`) for further audit.
    """)
    
    if st.button("Process Another Batch", type="primary"):
        st.session_state.step = "upload"
        st.session_state.current_uploads = []
        st.session_state.active_review_index = 0
        st.rerun()