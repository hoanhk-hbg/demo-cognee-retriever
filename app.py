"""
Streamlit UI for Cognee Chat Demo
Uses FastAPI backend for all operations instead of direct imports.
"""

import os
import requests
from typing import List

import streamlit as st
from dotenv import load_dotenv
from graph_viewer import render_graph_result

load_dotenv()

# ==================== Configuration ====================

API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8888")
API_TIMEOUT = None  # No timeout for long-running operations

# ==================== API Client ====================

class APIClient:
    """Simple HTTP client for FastAPI endpoints"""
    
    def __init__(self, base_url: str = API_BASE_URL, timeout: int = API_TIMEOUT):
        self.base_url = base_url
        self.timeout = timeout
    
    def _make_request(self, method: str, endpoint: str, **kwargs) -> dict:
        """Make HTTP request to API"""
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
    
    # Account Management
    def login(self, email: str, password: str) -> dict:
        return self._make_request(
            "POST", "/api/account/login",
            json={"email": email, "password": password}
        )
    
    # Dataset Management
    def get_datasets(self, email: str) -> dict:
        return self._make_request(
            "POST", "/api/tools/datasets",
            json={"email": email}
        )
    
    # Tools
    def search(self, query: str, dataset_id: str, top_k: int = 10) -> dict:
        return self._make_request(
            "POST", "/api/tools/search",
            json={"query": query, "dataset_id": dataset_id, "top_k": top_k}
        )
    
    def health_check(self) -> dict:
        return self._make_request("GET", "/health")


# Initialize API client
api_client = APIClient()

# ==================== Streamlit configuration ====================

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
    page_title="Cognee Chat Demo",
    page_icon="💬",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
    <style>
    .stTabs [data-baseweb="tab-list"] button { font-weight: 500; }
    /* Hide default multipage navigation menu */
    [data-testid="stSidebarNav"] { display: none !important; }
    </style>
""", unsafe_allow_html=True)

# ==================== Session State Initialization ====================

def init_session_state():
    defaults = {
        "user_logged_in": False,
        "user_email": os.getenv("DEFAULT_USER_EMAIL", "user@example.com"),
        "user_password": os.getenv("DEFAULT_USER_PASSWORD", "123456"),
        "user_id": "",
        "available_datasets": [],
        "selected_dataset_id": None,
        "dataset_message": "",
        "messages": [],
        "search_results": [],
        "top_k": 10,
        "chat_error": "",
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)

init_session_state()

# Auto-login with default credentials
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
        datasets = response.get("datasets", [])
        st.session_state.available_datasets = datasets
        # st.session_state.dataset_message = f"Loaded {response.get('count', 0)} datasets"
    except Exception as e:
        st.session_state.dataset_message = f"Failed to load datasets: {str(e)}"

def perform_search(query: str, dataset_id: str):
    if not query or not dataset_id:
        return None
    try:
        with st.spinner("Searching..."):
            response = api_client.search(query, dataset_id, st.session_state.top_k)
        results = response.get("results", [])
        return results if isinstance(results, list) else [{"content": results}]
    except Exception as e:
        st.session_state.chat_error = f"Search failed: {str(e)}"
        return None



with st.sidebar:

    st.title("Settings")

    if check_api_connection():
        st.success("API Connected")
    else:
        st.error("API Unavailable")

    st.divider()

    # Dataset selection
    st.subheader("Knowledge Bases")
    load_datasets()

    if st.session_state.dataset_message:
        st.caption(st.session_state.dataset_message)

    dataset_options = st.session_state.available_datasets

    if dataset_options:
        dataset_labels = [
            ds.get("name", "Unnamed") if isinstance(ds, dict) else str(ds)
            for ds in dataset_options
        ]
        selected_index = st.selectbox(
            "Select",
            options=range(len(dataset_options)),
            format_func=lambda i: dataset_labels[i],
            index=0,
        )
        st.session_state.selected_dataset_id = dataset_options[selected_index]
    else:
        st.caption("No knowledge bases found.")
        st.session_state.selected_dataset_id = None

    if st.button("🗂️ Knowledge Bases Manager", use_container_width=True):
        st.switch_page("pages/dataset.py")

    st.divider()

    # Search Options
    st.subheader("Search Options")
    st.slider("Top K Results", min_value=1, max_value=50, key="top_k")

    st.divider()

    if st.button("Clear Chat", use_container_width=True):
        st.session_state.messages = []
        st.session_state.search_results = []
        st.session_state.chat_error = ""
        st.rerun()


# ==================== Main Chat Interface ====================

st.title("Knowledge Base Search")

# Resolve current dataset
selected = st.session_state.selected_dataset_id
if selected and isinstance(selected, dict):
    current_dataset_id = selected.get("id", "")
    current_dataset_name = selected.get("name", "Unknown")
else:
    current_dataset_id = ""
    current_dataset_name = ""

if current_dataset_id:
    st.success(f"Using dataset: **{current_dataset_name}**")
else:
    st.warning("No dataset selected. Please choose a dataset in the sidebar, or go to **Knowledge Bases Manager** to ingest one.")

# Display chat messages
for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

# Chat input
if prompt := st.chat_input("Enter your question..."):
    if not current_dataset_id:
        st.error("Please select a dataset first")
    else:
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        results = perform_search(prompt, current_dataset_id)

        if results is not None:
            st.session_state.search_results = results
            st.session_state.chat_error = ""
            assistant_message = f"Found **{len(results)}** result(s)"
            st.session_state.messages.append({"role": "assistant", "content": assistant_message})
            with st.chat_message("assistant"):
                st.markdown(assistant_message)
            render_graph_result(results)
        else:
            answer = st.session_state.chat_error or "Search failed"
            st.session_state.messages.append({"role": "assistant", "content": answer})
            with st.chat_message("assistant"):
                st.markdown(answer)