"""
Dataset Management Page — localhost:.../dataset
Handles ingesting new datasets and deleting existing ones.
"""

import os
import requests
import tempfile
import pathlib
from typing import List

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

# ==================== Configuration ====================

API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8888")
API_TIMEOUT = None

# ==================== API Client ====================

class APIClient:
    def __init__(self, base_url: str = API_BASE_URL, timeout: int = API_TIMEOUT):
        self.base_url = base_url
        self.timeout = timeout

    def _make_request(self, method: str, endpoint: str, **kwargs) -> dict:
        url = f"{self.base_url}{endpoint}"
        try:
            if method.upper() == "GET":
                response = requests.get(url, timeout=self.timeout, **kwargs)
            elif method.upper() == "POST":
                response = requests.post(url, timeout=self.timeout, **kwargs)
            elif method.upper() == "DELETE":
                response = requests.delete(url, timeout=self.timeout, **kwargs)
            else:
                raise ValueError(f"Unsupported HTTP method: {method}")

            response.raise_for_status()
            return response.json() if response.text else {}
        except requests.exceptions.Timeout:
            raise Exception(f"Request timeout after {self.timeout}s")
        except requests.exceptions.ConnectionError:
            raise Exception(f"Cannot connect to API at {self.base_url}")
        except requests.exceptions.HTTPError as e:
            detail = e.response.json().get("detail", str(e))
            raise Exception(f"API Error: {detail}")
        except Exception as e:
            raise Exception(f"Request failed: {str(e)}")

    def login(self, email: str, password: str) -> dict:
        return self._make_request(
            "POST", "/api/account/login",
            json={"email": email, "password": password}
        )

    def get_datasets(self, email: str) -> dict:
        return self._make_request(
            "POST", "/api/tools/datasets",
            json={"email": email}
        )

    def delete_dataset(self, dataset_id: str, email: str) -> dict:
        return self._make_request(
            "DELETE", f"/api/tools/datasets/{dataset_id}",
            json={"email": email}
        )

    def ingest(self, files, dataset_name: str, email: str, node_set: List[str] = None) -> dict:
        """Send files directly to ingest endpoint via multipart/form-data"""
        url = f"{self.base_url}/api/tools/ingest"
        try:
            # Prepare files and form data
            file_list = [("files", (f.name, f.getvalue(), "application/octet-stream")) for f in files]
            data = {
                "dataset_name": dataset_name,
                "email": email,
                "node_set": node_set or []
            }
            response = requests.post(url, files=file_list, data=data, timeout=self.timeout)
            response.raise_for_status()
            return response.json() if response.text else {}
        except requests.exceptions.Timeout:
            raise Exception(f"Request timeout after {self.timeout}s")
        except requests.exceptions.ConnectionError:
            raise Exception(f"Cannot connect to API at {self.base_url}")
        except requests.exceptions.HTTPError as e:
            detail = e.response.json().get("detail", str(e)) if e.response.text else str(e)
            raise Exception(f"API Error: {detail}")
        except Exception as e:
            raise Exception(f"Request failed: {str(e)}")

    def health_check(self) -> dict:
        return self._make_request("GET", "/health")


api_client = APIClient()

# ==================== Page Config ====================


st.markdown("""
    <style>
    #custom-header {
        position: fixed;
        top: 0; left: 0; right: 0;
        height: 52px;
        background: #0f1117;
        border-bottom: 1px solid #2a2a2a;
        display: flex;
        align-items: center;
        padding: 0 24px;
        z-index: 999999;
    }
    #custom-header .logo {
        font-size: 1rem;
        font-weight: 700;
        color: #f5a623;
        font-family: sans-serif;
    }

    /* Ép sidebar xuống dưới header */
    section[data-testid="stSidebar"] {
        z-index: 99999 !important;
    }
    </style>

    <div id="custom-header">
        <span class="logo">HBG Tenant</span>
    </div>

    <script>
        function moveHeader() {
            const header = document.getElementById('custom-header');
            if (header && header.parentNode !== document.body) {
                document.body.appendChild(header);
            }
        }
        // Chạy ngay và sau khi Streamlit render xong
        moveHeader();
        setTimeout(moveHeader, 500);
        setTimeout(moveHeader, 1500);
    </script>
""", unsafe_allow_html=True)

st.markdown("""
    <style>
    
    /* Push main content down */
    .block-container { padding-top: 68px !important; }

    section[data-testid="stSidebar"] {
        margin-top: 52px !important;
        height: calc(100vh - 52px) !important;
        overflow: hidden !important;
    }
    section[data-testid="stSidebar"] > div:first-child {
        padding-top: 12px !important;
        overflow-y: hidden !important;
    }

    section[data-testid="stSidebar"] > div:first-child {
        padding-top: 12px !important;
    }

    [data-testid="stSidebarCollapseButton"] {
        top: 52px !important;
    }

    [data-testid="stIconMaterial"] {
        top: 72px !important;
    }
            
    button[data-testid="stExpandSidebarButton"] {
        position: fixed !important;
        top: 72px !important;
        left: 0 !important;
    }

    </style>
""", unsafe_allow_html=True)

st.set_page_config(
    page_title="Knowledge Bases Manager — Cognee",
    page_icon="🗂️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
    <style>
    .stTabs [data-baseweb="tab-list"] button { font-weight: 500; }
    div[data-testid="stMetricValue"] { font-size: 2rem; }
    /* Hide default multipage navigation menu */
    [data-testid="stSidebarNav"] { display: none !important; }
    </style>
""", unsafe_allow_html=True)


# ==================== Session State ====================

def init_session_state():
    defaults = {
        "user_logged_in": False,
        "user_email": os.getenv("DEFAULT_USER_EMAIL", "user@example.com"),
        "user_password": os.getenv("DEFAULT_USER_PASSWORD", "123456"),
        "user_id": "",
        "available_datasets": [],
        # ingest form
        "ds_ingest_status": "",
        "ds_ingest_success": False,
        "ds_ingest_uploaded_files": None,   # uploaded files list
        # delete form
        "ds_delete_dataset_id": "",
        "ds_delete_status": "",
        "ds_delete_success": False,
        # general
        "ds_page_message": "",
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)

init_session_state()

# Auto-login
if not st.session_state.user_logged_in:
    default_email = os.getenv("DEFAULT_USER_EMAIL", "user@example.com")
    if st.session_state.user_email == default_email:
        try:
            response = api_client.login(st.session_state.user_email, st.session_state.user_password)
            st.session_state.user_logged_in = True
            st.session_state.user_id = response.get("email", st.session_state.user_email)
        except Exception:
            pass

# ==================== Helper Functions ====================

def check_api_connection():
    try:
        api_client.health_check()
        return True
    except Exception:
        return False

def load_datasets():
    if not st.session_state.user_logged_in:
        return
    try:
        response = api_client.get_datasets(st.session_state.user_id)
        st.session_state.available_datasets = response.get("datasets", [])
    except Exception as e:
        st.session_state.ds_page_message = f"Failed to load datasets: {str(e)}"

def ingest_data(uploaded_files: List, dataset_name: str):
    if not st.session_state.user_logged_in:
        st.session_state.ds_ingest_status = "Please login first"
        st.session_state.ds_ingest_success = False
        return

    if not uploaded_files or not dataset_name:
        st.session_state.ds_ingest_status = "Please upload at least one file and enter a knowledge base name"
        st.session_state.ds_ingest_success = False
        return

    try:
        with st.spinner("Ingesting data — this may take a while…"):
            response = api_client.ingest(uploaded_files, dataset_name, st.session_state.user_id)

        st.session_state.ds_ingest_status = response.get("status", "Data ingestion started successfully")
        st.session_state.ds_ingest_success = True
        st.session_state.ds_ingest_uploaded_files = None  # reset after successful ingest
        load_datasets()
    except Exception as e:
        st.session_state.ds_ingest_status = f"Ingestion failed: {str(e)}"
        st.session_state.ds_ingest_success = False

def delete_dataset(dataset_obj):
    if not st.session_state.user_logged_in:
        st.session_state.ds_delete_status = "Please login first"
        st.session_state.ds_delete_success = False
        return

    if not dataset_obj:
        st.session_state.ds_delete_status = "Please select a dataset to delete"
        st.session_state.ds_delete_success = False
        return

    dataset_id = dataset_obj.get("id") if isinstance(dataset_obj, dict) else dataset_obj
    dataset_name = dataset_obj.get("name", dataset_id) if isinstance(dataset_obj, dict) else dataset_id

    if not dataset_id:
        st.session_state.ds_delete_status = "Invalid dataset selected"
        st.session_state.ds_delete_success = False
        return

    try:
        with st.spinner(f"Deleting '{dataset_name}'…"):
            api_client.delete_dataset(dataset_id, st.session_state.user_id)

        st.session_state.ds_delete_status = f"Dataset **{dataset_name}** deleted successfully"
        st.session_state.ds_delete_success = True
        st.session_state.ds_delete_dataset_id = ""
        load_datasets()
    except Exception as e:
        st.session_state.ds_delete_status = f"Delete failed: {str(e)}"
        st.session_state.ds_delete_success = False

# ==================== Sidebar ====================

with st.sidebar:
    st.title("Settings")

    if check_api_connection():
        st.success("API Connected")
    else:
        st.error("API Unavailable")

    # st.divider()

    # if st.session_state.user_logged_in:
    #     st.success(f"Logged in as\n**{st.session_state.user_id}**")
    # else:
    #     st.error("Not logged in")

    st.divider()
    if st.button("⬅️ Back To Search", use_container_width=True):
        st.switch_page("app.py")

# ==================== Main Page ====================

st.title("🗂️ Knowledge Bases Management")

# Load datasets on page load
load_datasets()

# Summary metrics row
total = len(st.session_state.available_datasets)
col_m1, col_m2 = st.columns(2)
col_m1.metric("Total Knowledge base", total)
col_m2.metric("User", st.session_state.user_id or "—")

st.divider()

# ==================== Tabs ====================

tab_ingest, tab_delete, tab_list = st.tabs(["➕ Ingest", "🗑️ Delete", "📋 Detail"])

# ---------- Tab 1: Ingest ----------
with tab_ingest:

    with st.container(border=True):

        # ---- File uploader ----
        uploaded_files = st.file_uploader(
            "Select files *",
            accept_multiple_files=True,
            help="Select one or more files from your local machine",
        )

        # Store uploaded files directly (no temp directory needed)
        if uploaded_files:
            st.session_state.ds_ingest_uploaded_files = uploaded_files
            st.caption(
                f"📁 {len(uploaded_files)} file(s) ready · "
                + ", ".join(f"`{uf.name}`" for uf in uploaded_files)
            )
        else:
            st.session_state.ds_ingest_uploaded_files = None

        # ---- Knowledge base name ----
        dataset_name_input = st.text_input(
            "Knowledge Base Name *",
            placeholder="knowledge-base-v1",
            help="A unique, descriptive name for this knowledge base",
        )

        st.markdown("")  # spacing

        if st.button("🚀 Start Ingestion", type="primary", use_container_width=True):
            ingest_data(st.session_state.ds_ingest_uploaded_files, dataset_name_input)

    # Status feedback
    if st.session_state.ds_ingest_status:
        if st.session_state.ds_ingest_success:
            st.success(st.session_state.ds_ingest_status)
        else:
            st.error(st.session_state.ds_ingest_status)

# ---------- Tab 2: Delete ----------
with tab_delete:

    if not st.session_state.available_datasets:
        st.info("No knowledge base available. Ingest one first.")
    else:
        with st.container(border=True):
            delete_options = st.session_state.available_datasets
            delete_labels = [
                ds.get("name", "Unnamed") if isinstance(ds, dict) else str(ds)
                for ds in delete_options
            ]

            selected_delete_index = st.selectbox(
                "Select knowledge base to delete",
                options=range(len(delete_options)),
                format_func=lambda i: delete_labels[i],
                index=0,
            )
            selected_delete_obj = delete_options[selected_delete_index]
            selected_delete_name = delete_labels[selected_delete_index]

            st.markdown("")  # spacing

            # Confirm checkbox to prevent accidents
            confirmed = st.checkbox(
                f'I understand this will permanently delete **"{selected_delete_name}"**',
                value=False,
            )

            if st.button(
                "Delete Dataset",
                type="secondary",
                use_container_width=True,
                disabled=not confirmed,
            ):
                delete_dataset(selected_delete_obj)

    # Status feedback
    if st.session_state.ds_delete_status:
        if st.session_state.ds_delete_success:
            st.success(st.session_state.ds_delete_status)
        else:
            st.error(st.session_state.ds_delete_status)

# ---------- Tab 3: List ----------
with tab_list:

    if st.button("🔄 Refresh", use_container_width=False):
        load_datasets()
        st.rerun()

    if not st.session_state.available_datasets:
        st.info("No knowledge bases found for this account.")
    else:
        for ds in st.session_state.available_datasets:
            if isinstance(ds, dict):
                ds_name = ds.get("name", "Unnamed")
                ds_id   = ds.get("id", "—")
                ds_extra = {k: v for k, v in ds.items() if k not in ("name", "id")}
            else:
                ds_name = str(ds)
                ds_id   = "—"
                ds_extra = {}

            with st.expander(f"**{ds_name}**  •  `{ds_id}`"):
                st.write(f"**ID:** `{ds_id}`")
                st.write(f"**Name:** {ds_name}")
                for k, v in ds_extra.items():
                    st.write(f"**{k.capitalize()}:** {v}")