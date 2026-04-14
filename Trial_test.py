"""
FuelSeek Analysis & Compliance Dashboard  v2.1
-----------------------------------------------
Correct compliance logic:
  - Per Load ID: compare PLANNED stops (from fuel_plan JSON) vs ACTUAL stops (transactions)
  - A planned stop is "Visited" if any actual stop occurred within 2 miles
  - An actual stop is "Out-of-Network" if no planned stop is within 2 miles
  - Load Compliance % = Visited Planned Stops / Total Planned Stops
  - Count mismatch (e.g. 5 planned but only 2 actual) is automatically captured

Run:  python -m streamlit run fuelseek_dashboard.py
"""

import streamlit as st
import pandas as pd
import json
import folium
from folium.plugins import MarkerCluster
from streamlit_folium import st_folium
import plotly.express as px
import plotly.graph_objects as go
from math import radians, sin, cos, sqrt, atan2
from collections import defaultdict
import warnings, os

warnings.filterwarnings("ignore")

# ── Page config ────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="FuelSeek Compliance Dashboard",
    layout="wide",
    page_icon="⛽",
    initial_sidebar_state="expanded",
)

# ══════════════════════════════════════════════════════════════════════════════
# GLOBAL CSS — Industrial dark theme, sharp typography, clean components
# ══════════════════════════════════════════════════════════════════════════════
st.markdown("""
<style>
/* ── Google Fonts ─────────────────────────────────────────────────────────── */
@import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Sora:wght@300;400;600;700;800&display=swap');

/* ── CSS Variables ────────────────────────────────────────────────────────── */
:root {
    --bg-base:        #0d1117;
    --bg-surface:     #161b22;
    --bg-elevated:    #1c2333;
    --bg-hover:       #21262d;
    --border:         #30363d;
    --border-subtle:  #21262d;

    --text-primary:   #e6edf3;
    --text-secondary: #8b949e;
    --text-muted:     #484f58;

    --accent:         #00b4d8;
    --accent-dim:     rgba(0, 180, 216, 0.12);
    --accent-glow:    rgba(0, 180, 216, 0.25);

    --green:          #3fb950;
    --green-bg:       rgba(63, 185, 80, 0.12);
    --yellow:         #d29922;
    --yellow-bg:      rgba(210, 153, 34, 0.12);
    --red:            #f85149;
    --red-bg:         rgba(248, 81, 73, 0.12);

    --radius-sm:      6px;
    --radius-md:      10px;
    --radius-lg:      14px;

    --font-sans:      'Sora', sans-serif;
    --font-mono:      'DM Mono', monospace;
}

/* ── App shell ────────────────────────────────────────────────────────────── */
html, body, [class*="css"] {
    font-family: var(--font-sans) !important;
}

.stApp {
    background-color: var(--bg-base) !important;
}

/* ── Main container ───────────────────────────────────────────────────────── */
.block-container {
    padding: 2rem 2.5rem 3rem !important;
    max-width: 1600px !important;
}

/* ── Sidebar ──────────────────────────────────────────────────────────────── */
[data-testid="stSidebar"] {
    background-color: var(--bg-surface) !important;
    border-right: 1px solid var(--border) !important;
}

[data-testid="stSidebar"] * {
    font-family: var(--font-sans) !important;
    color: var(--text-primary) !important;
}

[data-testid="stSidebar"] .stMarkdown h2 {
    font-size: 1.1rem !important;
    font-weight: 800 !important;
    letter-spacing: 0.03em !important;
    color: var(--accent) !important;
    text-transform: uppercase !important;
}

[data-testid="stSidebar"] .stMarkdown h3 {
    font-size: 0.7rem !important;
    font-weight: 700 !important;
    letter-spacing: 0.12em !important;
    text-transform: uppercase !important;
    color: var(--text-secondary) !important;
    margin-top: 1rem !important;
}

[data-testid="stSidebar"] .stCaption p {
    font-size: 0.72rem !important;
    color: var(--text-muted) !important;
    font-family: var(--font-mono) !important;
}

/* ── Sidebar selectbox & text_input ──────────────────────────────────────── */
[data-testid="stSidebar"] .stSelectbox > div > div,
[data-testid="stSidebar"] .stTextInput > div > div > input {
    background-color: var(--bg-elevated) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-sm) !important;
    color: var(--text-primary) !important;
    font-size: 0.82rem !important;
    font-family: var(--font-sans) !important;
}

[data-testid="stSidebar"] .stSelectbox > div > div:focus-within,
[data-testid="stSidebar"] .stTextInput > div > div > input:focus {
    border-color: var(--accent) !important;
    box-shadow: 0 0 0 3px var(--accent-glow) !important;
}

/* ── Sidebar date inputs ─────────────────────────────────────────────────── */
[data-testid="stSidebar"] .stDateInput > div > div > input {
    background-color: var(--bg-elevated) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-sm) !important;
    color: var(--text-primary) !important;
    font-size: 0.82rem !important;
}

/* ── Sidebar buttons ─────────────────────────────────────────────────────── */
[data-testid="stSidebar"] .stButton > button {
    background-color: var(--bg-elevated) !important;
    border: 1px solid var(--border) !important;
    color: var(--text-secondary) !important;
    border-radius: var(--radius-sm) !important;
    font-size: 0.8rem !important;
    font-weight: 600 !important;
    transition: all 0.18s ease !important;
    letter-spacing: 0.02em !important;
}

[data-testid="stSidebar"] .stButton > button:hover {
    border-color: var(--accent) !important;
    color: var(--accent) !important;
    background-color: var(--accent-dim) !important;
}

/* ── Main page headings ───────────────────────────────────────────────────── */
h1 {
    font-family: var(--font-sans) !important;
    font-size: 1.7rem !important;
    font-weight: 800 !important;
    color: var(--text-primary) !important;
    letter-spacing: -0.01em !important;
    padding-bottom: 0.25rem !important;
    border-bottom: 2px solid var(--border) !important;
    margin-bottom: 1.5rem !important;
}

h2, h3 {
    font-family: var(--font-sans) !important;
    color: var(--text-primary) !important;
    font-weight: 700 !important;
}

h2 { font-size: 1.15rem !important; }
h3 { font-size: 0.95rem !important; }

/* ── StApp labels, captions ──────────────────────────────────────────────── */
p, li, span {
    font-family: var(--font-sans) !important;
    color: var(--text-primary) !important;
}

.stCaption p, [data-testid="caption"] {
    color: var(--text-secondary) !important;
    font-size: 0.76rem !important;
}

/* ── Metric cards ─────────────────────────────────────────────────────────── */
[data-testid="metric-container"] {
    background: var(--bg-surface) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-md) !important;
    padding: 1.1rem 1.3rem !important;
    transition: border-color 0.2s ease, box-shadow 0.2s ease !important;
    position: relative !important;
    overflow: hidden !important;
}

[data-testid="metric-container"]::before {
    content: '';
    position: absolute;
    top: 0; left: 0;
    width: 3px; height: 100%;
    background: var(--accent);
    border-radius: 2px 0 0 2px;
}

[data-testid="metric-container"]:hover {
    border-color: var(--accent) !important;
    box-shadow: 0 0 0 1px var(--accent-dim), 0 4px 16px rgba(0,0,0,0.3) !important;
}

[data-testid="metric-container"] label {
    font-size: 0.68rem !important;
    font-weight: 700 !important;
    letter-spacing: 0.1em !important;
    text-transform: uppercase !important;
    color: var(--text-secondary) !important;
    font-family: var(--font-sans) !important;
}

[data-testid="metric-container"] [data-testid="stMetricValue"] {
    font-size: 1.6rem !important;
    font-weight: 800 !important;
    color: var(--text-primary) !important;
    font-family: var(--font-mono) !important;
    letter-spacing: -0.02em !important;
    line-height: 1.1 !important;
}

[data-testid="metric-container"] [data-testid="stMetricDelta"] {
    font-size: 0.72rem !important;
}

/* ── Tabs ─────────────────────────────────────────────────────────────────── */
[data-testid="stTabs"] [role="tablist"] {
    border-bottom: 1px solid var(--border) !important;
    gap: 0 !important;
}

[data-testid="stTabs"] [role="tab"] {
    background: transparent !important;
    border: none !important;
    border-bottom: 2px solid transparent !important;
    color: var(--text-secondary) !important;
    font-size: 0.82rem !important;
    font-weight: 600 !important;
    padding: 0.55rem 1.1rem !important;
    letter-spacing: 0.03em !important;
    transition: all 0.18s ease !important;
    border-radius: 0 !important;
}

[data-testid="stTabs"] [role="tab"]:hover {
    color: var(--text-primary) !important;
    background: var(--bg-hover) !important;
}

[data-testid="stTabs"] [role="tab"][aria-selected="true"] {
    color: var(--accent) !important;
    border-bottom: 2px solid var(--accent) !important;
    font-weight: 700 !important;
}

/* ── Buttons (primary) ────────────────────────────────────────────────────── */
.stButton > button[kind="primary"] {
    background: var(--accent) !important;
    color: #0d1117 !important;
    border: none !important;
    border-radius: var(--radius-sm) !important;
    font-weight: 700 !important;
    font-size: 0.84rem !important;
    letter-spacing: 0.04em !important;
    padding: 0.55rem 1.2rem !important;
    transition: all 0.18s ease !important;
    box-shadow: 0 2px 8px var(--accent-glow) !important;
}

.stButton > button[kind="primary"]:hover {
    background: #38c9e8 !important;
    box-shadow: 0 4px 16px var(--accent-glow) !important;
    transform: translateY(-1px) !important;
}

/* ── Buttons (secondary/default) ─────────────────────────────────────────── */
.stButton > button:not([kind="primary"]) {
    background: var(--bg-elevated) !important;
    color: var(--text-primary) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-sm) !important;
    font-weight: 600 !important;
    font-size: 0.82rem !important;
    transition: all 0.18s ease !important;
}

.stButton > button:not([kind="primary"]):hover {
    border-color: var(--accent) !important;
    color: var(--accent) !important;
    background: var(--accent-dim) !important;
}

/* ── Text inputs (main content area) ─────────────────────────────────────── */
.stTextInput > div > div > input {
    background-color: var(--bg-surface) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-sm) !important;
    color: var(--text-primary) !important;
    font-size: 0.85rem !important;
    font-family: var(--font-sans) !important;
    transition: all 0.18s ease !important;
}

.stTextInput > div > div > input:focus {
    border-color: var(--accent) !important;
    box-shadow: 0 0 0 3px var(--accent-glow) !important;
}

.stTextInput > div > div > input::placeholder {
    color: var(--text-muted) !important;
}

/* ── Selectbox ────────────────────────────────────────────────────────────── */
.stSelectbox > div > div {
    background-color: var(--bg-surface) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-sm) !important;
    color: var(--text-primary) !important;
    font-size: 0.85rem !important;
}

.stSelectbox > div > div:focus-within {
    border-color: var(--accent) !important;
    box-shadow: 0 0 0 3px var(--accent-glow) !important;
}

/* ── Radio buttons ────────────────────────────────────────────────────────── */
.stRadio > label {
    color: var(--text-secondary) !important;
    font-size: 0.8rem !important;
    font-weight: 600 !important;
    text-transform: uppercase !important;
    letter-spacing: 0.08em !important;
}

.stRadio [data-testid="stRadio"] > div {
    gap: 0.5rem !important;
}

.stRadio [data-testid="stRadio"] label {
    background: var(--bg-surface) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-sm) !important;
    padding: 0.35rem 0.9rem !important;
    font-size: 0.78rem !important;
    font-weight: 600 !important;
    color: var(--text-secondary) !important;
    transition: all 0.15s ease !important;
    cursor: pointer !important;
    letter-spacing: 0.02em !important;
}

.stRadio [data-testid="stRadio"] label:hover {
    border-color: var(--accent) !important;
    color: var(--accent) !important;
}

/* ── Multiselect ──────────────────────────────────────────────────────────── */
.stMultiSelect > div > div {
    background-color: var(--bg-surface) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-sm) !important;
}

.stMultiSelect span[data-baseweb="tag"] {
    background-color: var(--accent-dim) !important;
    border: 1px solid var(--accent) !important;
    color: var(--accent) !important;
    border-radius: var(--radius-sm) !important;
    font-size: 0.72rem !important;
    font-weight: 600 !important;
}

/* ── Dataframe / tables ───────────────────────────────────────────────────── */
[data-testid="stDataFrame"] {
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-md) !important;
    overflow: hidden !important;
    background: var(--bg-surface) !important;
}

[data-testid="stDataFrame"] table {
    background: var(--bg-surface) !important;
}

[data-testid="stDataFrame"] th {
    background: var(--bg-elevated) !important;
    color: var(--text-secondary) !important;
    font-size: 0.7rem !important;
    font-weight: 700 !important;
    letter-spacing: 0.1em !important;
    text-transform: uppercase !important;
    border-bottom: 1px solid var(--border) !important;
    padding: 0.5rem 0.75rem !important;
}

[data-testid="stDataFrame"] td {
    color: var(--text-primary) !important;
    font-size: 0.82rem !important;
    font-family: var(--font-mono) !important;
    border-bottom: 1px solid var(--border-subtle) !important;
    padding: 0.45rem 0.75rem !important;
}

[data-testid="stDataFrame"] tr:hover td {
    background: var(--bg-hover) !important;
}

/* ── Horizontal rule ──────────────────────────────────────────────────────── */
hr {
    border: none !important;
    border-top: 1px solid var(--border) !important;
    margin: 1.5rem 0 !important;
}

/* ── Info / warning / success / error alerts ─────────────────────────────── */
[data-testid="stAlert"] {
    border-radius: var(--radius-md) !important;
    border-left-width: 4px !important;
    font-size: 0.83rem !important;
    font-weight: 500 !important;
    padding: 0.75rem 1rem !important;
}

/* info */
[data-testid="stAlert"][class*="st-emotion-cache"] div[class*="info"] {
    background: var(--accent-dim) !important;
    border-color: var(--accent) !important;
    color: var(--text-primary) !important;
}

/* Download button ────────────────────────────────────────────────────────── */
[data-testid="stDownloadButton"] > button {
    background: var(--bg-elevated) !important;
    border: 1px solid var(--border) !important;
    color: var(--text-secondary) !important;
    border-radius: var(--radius-sm) !important;
    font-size: 0.78rem !important;
    font-weight: 600 !important;
    letter-spacing: 0.03em !important;
    transition: all 0.18s ease !important;
}

[data-testid="stDownloadButton"] > button:hover {
    border-color: var(--accent) !important;
    color: var(--accent) !important;
    background: var(--accent-dim) !important;
}

/* ── Spinner ──────────────────────────────────────────────────────────────── */
[data-testid="stSpinner"] {
    color: var(--accent) !important;
}

/* ── Sidebar hr ───────────────────────────────────────────────────────────── */
[data-testid="stSidebar"] hr {
    border-color: var(--border) !important;
    margin: 0.8rem 0 !important;
}

/* ── Expander (admin panel) ───────────────────────────────────────────────── */
[data-testid="stExpander"] {
    background: var(--bg-elevated) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-sm) !important;
}

[data-testid="stExpander"] summary {
    font-size: 0.82rem !important;
    font-weight: 600 !important;
    color: var(--text-primary) !important;
}

/* ── Scrollbars ───────────────────────────────────────────────────────────── */
::-webkit-scrollbar { width: 6px; height: 6px; }
::-webkit-scrollbar-track { background: var(--bg-base); }
::-webkit-scrollbar-thumb { background: var(--border); border-radius: 3px; }
::-webkit-scrollbar-thumb:hover { background: var(--text-muted); }

/* ── Status badge helpers ─────────────────────────────────────────────────── */
.badge-compliant {
    display: inline-block;
    background: var(--green-bg);
    color: var(--green);
    border: 1px solid rgba(63,185,80,0.35);
    padding: 2px 10px;
    border-radius: 20px;
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    font-family: var(--font-sans);
}
.badge-partial {
    display: inline-block;
    background: var(--yellow-bg);
    color: var(--yellow);
    border: 1px solid rgba(210,153,34,0.35);
    padding: 2px 10px;
    border-radius: 20px;
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    font-family: var(--font-sans);
}
.badge-noncompliant {
    display: inline-block;
    background: var(--red-bg);
    color: var(--red);
    border: 1px solid rgba(248,81,73,0.35);
    padding: 2px 10px;
    border-radius: 20px;
    font-size: 0.72rem;
    font-weight: 700;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    font-family: var(--font-sans);
}

/* ── Section header label ─────────────────────────────────────────────────── */
.section-label {
    font-size: 0.65rem;
    font-weight: 700;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: var(--text-muted);
    font-family: var(--font-sans);
    margin-bottom: 0.5rem;
}

/* ── Subheader override ───────────────────────────────────────────────────── */
[data-testid="stMarkdownContainer"] h3 {
    font-size: 0.9rem !important;
    font-weight: 700 !important;
    color: var(--text-primary) !important;
    letter-spacing: 0.01em !important;
    border-left: 3px solid var(--accent) !important;
    padding-left: 0.6rem !important;
}

/* ── Plotly chart container ───────────────────────────────────────────────── */
[data-testid="stPlotlyChart"] {
    background: var(--bg-surface) !important;
    border: 1px solid var(--border) !important;
    border-radius: var(--radius-md) !important;
    padding: 0.25rem !important;
}

/* ── Date input ───────────────────────────────────────────────────────────── */
.stDateInput input {
    background: var(--bg-surface) !important;
    border: 1px solid var(--border) !important;
    color: var(--text-primary) !important;
    border-radius: var(--radius-sm) !important;
    font-size: 0.82rem !important;
}

/* ── Login page ───────────────────────────────────────────────────────────── */
.login-wrap {
    max-width: 440px;
    margin: 60px auto 0 auto;
    padding: 40px 36px 44px;
    background: var(--bg-surface);
    border: 1px solid var(--border);
    border-radius: var(--radius-lg);
    box-shadow: 0 8px 40px rgba(0,0,0,0.45), 0 0 0 1px var(--border-subtle);
}

.login-logo {
    font-family: var(--font-sans);
    font-size: 2rem;
    font-weight: 800;
    color: var(--accent);
    letter-spacing: -0.02em;
    margin-bottom: 4px;
}

.login-sub {
    font-family: var(--font-sans);
    font-size: 0.78rem;
    color: var(--text-muted);
    margin-bottom: 28px;
    letter-spacing: 0.02em;
}

.login-divider {
    width: 32px;
    height: 2px;
    background: var(--accent);
    border-radius: 2px;
    margin: 8px 0 20px;
}

/* ── Admin panel sidebar ──────────────────────────────────────────────────── */
.admin-badge {
    display: inline-block;
    background: rgba(210,153,34,0.15);
    color: #e3b341;
    border: 1px solid rgba(210,153,34,0.3);
    border-radius: 4px;
    font-size: 0.68rem;
    font-weight: 700;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    padding: 2px 8px;
    margin-bottom: 0.5rem;
}

/* ── Tooltip override ─────────────────────────────────────────────────────── */
[data-testid="stTooltipIcon"] {
    color: var(--text-muted) !important;
}

/* ── Info banner for active filters ─────────────────────────────────────────*/
.filter-banner {
    background: var(--accent-dim);
    border: 1px solid rgba(0,180,216,0.25);
    border-radius: var(--radius-sm);
    padding: 0.5rem 1rem;
    font-size: 0.8rem;
    color: var(--accent);
    font-family: var(--font-sans);
    font-weight: 500;
    margin-bottom: 1rem;
}

</style>
""", unsafe_allow_html=True)

# ── User credentials (Google Sheets + email approval flow) ────────────────────
import hashlib, json as _json, smtplib, secrets, string
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta

# ── Server-side session store ──────────────────────────────────────────────────
import uuid as _uuid

@st.cache_resource
def _session_store() -> dict:
    return {}

def _new_session(email: str, is_admin: bool, fname: str) -> str:
    token = _uuid.uuid4().hex
    store = _session_store()
    store[token] = {
        "email":    email,
        "is_admin": is_admin,
        "fname":    fname,
        "created":  datetime.now(),
    }
    return token

def _get_session(token: str) -> dict | None:
    if not token:
        return None
    store = _session_store()
    data  = store.get(token)
    if data is None:
        return None
    if (datetime.now() - data["created"]).days >= 7:
        store.pop(token, None)
        return None
    return data

def _delete_session(token: str) -> None:
    _session_store().pop(token, None)

def _hash_pw(pw: str) -> str:
    return hashlib.sha256(pw.encode()).hexdigest()

def _generate_temp_password(length: int = 10) -> str:
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))

# ── Google Sheets helpers ──────────────────────────────────────────────────────

def _get_sheets():
    import gspread
    from google.oauth2.service_account import Credentials
    try:
        creds_dict = _json.loads(st.secrets["google_sheets"]["credentials"])
        scopes = [
            "https://www.googleapis.com/auth/spreadsheets",
            "https://www.googleapis.com/auth/drive",
        ]
        creds  = Credentials.from_service_account_info(creds_dict, scopes=scopes)
        client = gspread.authorize(creds)
        sh     = client.open_by_key(st.secrets["google_sheets"]["spreadsheet_id"])

        try:
            approved_ws = sh.worksheet("approved_users")
        except gspread.WorksheetNotFound:
            approved_ws = sh.add_worksheet(title="approved_users", rows=500, cols=8)
            approved_ws.append_row(
                ["email", "password_hash", "first_name", "last_name",
                 "department", "approved_date", "is_admin"]
            )

        try:
            pending_ws = sh.worksheet("pending_requests")
        except gspread.WorksheetNotFound:
            pending_ws = sh.add_worksheet(title="pending_requests", rows=500, cols=7)
            pending_ws.append_row(
                ["email", "first_name", "last_name", "department",
                 "request_date", "status"]
            )

        return approved_ws, pending_ws

    except Exception as e:
        st.error(f"⚠️ Could not connect to Google Sheets: {e}")
        st.stop()

# ── Email helper ───────────────────────────────────────────────────────────────

def _send_email(to_email: str, subject: str, body: str) -> bool:
    try:
        sender  = st.secrets["email"]["sender_email"]
        app_pw  = st.secrets["email"]["sender_password"].replace(" ", "")
        msg = MIMEMultipart()
        msg["From"]    = sender
        msg["To"]      = to_email
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain"))
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as srv:
            srv.login(sender, app_pw)
            srv.sendmail(sender, to_email, msg.as_string())
        return True
    except smtplib.SMTPAuthenticationError:
        st.warning("⚠️ Email not sent — Gmail authentication failed.")
        return False
    except smtplib.SMTPException as e:
        st.warning(f"⚠️ Email not sent — SMTP error: {e}")
        return False
    except Exception as e:
        st.warning(f"⚠️ Email not sent — {type(e).__name__}: {e}")
        return False

# ── Auth actions ───────────────────────────────────────────────────────────────

def _check_login(email: str, password: str):
    try:
        approved_ws, _ = _get_sheets()
        for row in approved_ws.get_all_records():
            if (row.get("email", "").lower() == email.lower()
                    and row.get("password_hash", "") == _hash_pw(password)):
                is_admin = str(row.get("is_admin", "FALSE")).upper() in ("TRUE", "1", "YES")
                return True, is_admin, row.get("first_name", email.split("@")[0])
        return False, False, None
    except Exception:
        return False, False, None

def _submit_request(email: str, first_name: str, last_name: str, department: str):
    try:
        _, pending_ws = _get_sheets()
        records = pending_ws.get_all_records()
        for row in records:
            if (row.get("email", "").lower() == email.lower()
                    and row.get("status", "") == "pending"):
                return False, "A pending request with this email already exists."

        pending_ws.append_row([
            email, first_name, last_name, department,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "pending",
        ])

        admin_email = st.secrets["email"]["admin_email"]
        _send_email(
            admin_email,
            f"⛽ FuelSeek Access Request — {first_name} {last_name}",
            (
                f"A new access request has been submitted:\n\n"
                f"  Name:       {first_name} {last_name}\n"
                f"  Email:      {email}\n"
                f"  Department: {department}\n"
                f"  Date:       {datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
                f"Log in to FuelSeek as admin to approve or reject the request."
            ),
        )
        return True, "Request submitted!"
    except Exception as e:
        return False, f"Error submitting request: {e}"

def _approve_user(email: str, first_name: str, last_name: str, department: str) -> bool:
    try:
        approved_ws, pending_ws = _get_sheets()
        temp_pw = _generate_temp_password()

        approved_ws.append_row([
            email, _hash_pw(temp_pw), first_name, last_name, department,
            datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "FALSE",
        ])

        records = pending_ws.get_all_records()
        for i, row in enumerate(records, start=2):
            if (row.get("email", "").lower() == email.lower()
                    and row.get("status", "") == "pending"):
                pending_ws.update_cell(i, 6, "approved")
                break

        _send_email(
            email,
            "⛽ FuelSeek Access Approved — Your Login Details",
            (
                f"Hello {first_name},\n\n"
                f"Your access to the FuelSeek Compliance Dashboard has been approved!\n\n"
                f"Your login details:\n"
                f"  Username (Email): {email}\n"
                f"  Temporary Password: {temp_pw}\n\n"
                f"Please use these credentials to sign in.\n\n"
                f"Best regards,\nFuelSeek Admin"
            ),
        )
        return True
    except Exception:
        return False

def _reject_user(email: str) -> bool:
    try:
        _, pending_ws = _get_sheets()
        records = pending_ws.get_all_records()
        for i, row in enumerate(records, start=2):
            if (row.get("email", "").lower() == email.lower()
                    and row.get("status", "") == "pending"):
                pending_ws.update_cell(i, 6, "rejected")
                return True
        return False
    except Exception:
        return False

# ── UI: login / request-access page ───────────────────────────────────────────

def login_page():
    st.markdown("""
    <div class="login-wrap">
      <div class="login-logo">⛽ FuelSeek</div>
      <div class="login-divider"></div>
      <div class="login-sub">COMPLIANCE DASHBOARD &nbsp;·&nbsp; SIGN IN TO CONTINUE</div>
    </div>
    """, unsafe_allow_html=True)

    col_l, col_c, col_r = st.columns([1, 2, 1])
    with col_c:
        login_tab, request_tab = st.tabs(["🔑  Sign In", "📋  Request Access"])

        with login_tab:
            email    = st.text_input("Work Email", key="login_email",
                                     placeholder="your@company.com")
            password = st.text_input("Password", type="password", key="login_pass")
            if st.button("Login", use_container_width=True, type="primary"):
                if not email or not password:
                    st.error("Please enter your email and password.")
                else:
                    with st.spinner("Signing in…"):
                        ok, is_admin, fname = _check_login(email, password)
                    if ok:
                        st.session_state["authenticated"] = True
                        st.session_state["current_user"]  = email
                        st.session_state["is_admin"]       = is_admin
                        st.session_state["user_fname"]     = fname
                        token = _new_session(email, is_admin, fname)
                        st.session_state["_session_token"] = token
                        st.query_params["s"] = token
                        st.rerun()
                    else:
                        st.error("Invalid email or password.")

        with request_tab:
            st.markdown('<p class="section-label">Request access to FuelSeek Dashboard</p>', unsafe_allow_html=True)
            st.caption("Fill in your details. The admin will review and email your credentials.")
            req_email = st.text_input("Work Email", key="req_email",
                                      placeholder="your@company.com")
            req_first = st.text_input("First Name", key="req_first")
            req_last  = st.text_input("Last Name",  key="req_last")
            req_dept  = st.text_input("Department", key="req_dept")
            if st.button("Submit Request", use_container_width=True, type="primary"):
                if not all([req_email.strip(), req_first.strip(),
                             req_last.strip(), req_dept.strip()]):
                    st.error("Please fill in all fields.")
                elif "@" not in req_email or "." not in req_email.split("@")[-1]:
                    st.error("Please enter a valid work email address.")
                else:
                    with st.spinner("Submitting…"):
                        ok, msg = _submit_request(
                            req_email.strip(), req_first.strip(),
                            req_last.strip(), req_dept.strip(),
                        )
                    if ok:
                        st.success("✅ Request submitted! The admin will review and send your credentials via email.")
                    else:
                        st.warning(msg)


def check_auth():
    if not st.session_state.get("authenticated", False):
        token = st.query_params.get("s", "")
        data  = _get_session(token)
        if data:
            st.session_state["authenticated"]  = True
            st.session_state["current_user"]   = data["email"]
            st.session_state["is_admin"]        = data["is_admin"]
            st.session_state["user_fname"]      = data["fname"]
            st.session_state["_session_token"] = token

    if not st.session_state.get("authenticated", False):
        login_page()
        st.stop()

# ── UI: admin panel (sidebar) ──────────────────────────────────────────────────

def show_admin_panel():
    if not st.session_state.get("is_admin", False):
        return
    st.sidebar.markdown("---")
    st.sidebar.markdown('<div class="admin-badge">🛡 Admin Panel</div>', unsafe_allow_html=True)
    try:
        _, pending_ws = _get_sheets()
        records = pending_ws.get_all_records()
        pending = [r for r in records if str(r.get("status", "")).lower() == "pending"]

        if not pending:
            st.sidebar.caption("No pending access requests.")
        else:
            st.sidebar.markdown(f"📬 **{len(pending)} pending request(s)**")
            for req in pending:
                label = f"{req.get('first_name','')} {req.get('last_name','')}".strip() or req.get("email", "")
                with st.sidebar.expander(label):
                    st.markdown(f"📧 `{req.get('email','')}`")
                    st.markdown(f"🏢 {req.get('department','')}")
                    st.markdown(f"📅 {req.get('request_date','')}")
                    col1, col2 = st.columns(2)
                    with col1:
                        if st.button("✅ Approve", key=f"appr_{req.get('email','')}", use_container_width=True):
                            with st.spinner("Approving…"):
                                ok = _approve_user(
                                    req.get("email", ""),
                                    req.get("first_name", ""),
                                    req.get("last_name", ""),
                                    req.get("department", ""),
                                )
                            if ok:
                                st.success("Approved!")
                                st.rerun()
                            else:
                                st.error("Approval failed.")
                    with col2:
                        if st.button("❌ Reject", key=f"rej_{req.get('email','')}", use_container_width=True):
                            with st.spinner("Rejecting…"):
                                _reject_user(req.get("email", ""))
                            st.info("Request rejected.")
                            st.rerun()
    except Exception as e:
        st.sidebar.error(f"Admin panel error: {e}")

# ── Constants ──────────────────────────────────────────────────────────────────
RADIUS_MILES = 2.0

# ── Google Sheets data loader ──────────────────────────────────────────────────

def _load_gsheet_as_df(spreadsheet_id: str, worksheet_name: str) -> pd.DataFrame:
    import gspread
    from google.oauth2.service_account import Credentials
    creds_dict = _json.loads(st.secrets["google_sheets"]["credentials"])
    scopes = [
        "https://www.googleapis.com/auth/spreadsheets",
        "https://www.googleapis.com/auth/drive",
    ]
    creds  = Credentials.from_service_account_info(creds_dict, scopes=scopes)
    client = gspread.authorize(creds)
    sh     = client.open_by_key(spreadsheet_id)
    ws     = sh.worksheet(worksheet_name)
    all_vals = ws.get_all_values()
    if not all_vals:
        return pd.DataFrame()
    headers = all_vals[0]
    rows    = all_vals[1:]
    return pd.DataFrame(rows, columns=headers, dtype=str)


# ── Haversine distance ─────────────────────────────────────────────────────────
def haversine(lat1, lon1, lat2, lon2):
    R = 3958.8
    try:
        lat1, lon1, lat2, lon2 = map(radians, [float(lat1), float(lon1), float(lat2), float(lon2)])
    except Exception:
        return float("inf")
    dlat, dlon = lat2 - lat1, lon2 - lon1
    a = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    return R * 2 * atan2(sqrt(a), sqrt(1 - a))


# ── Core data processing ───────────────────────────────────────────────────────
@st.cache_data(show_spinner="🔄 Loading data from Google Sheets…", ttl=600)
def load_and_process():
    df = _load_gsheet_as_df(
        st.secrets["data_sheets"]["fuelseek_id"],
        "FuelSeek",
    )
    df.columns = df.columns.str.strip().str.lower()
    for col in ["lat", "lng", "amount", "quantity"]:
        df[col] = pd.to_numeric(df.get(col, pd.Series(dtype=float)), errors="coerce")

    if "pu_datetime" in df.columns:
        df["pu_datetime"] = pd.to_datetime(df["pu_datetime"], errors="coerce")

    blank_mask = df["transaction_date"].isna() & df["amount"].isna()
    blank_df   = df[blank_mask].copy()
    n_blank_transactions = blank_df["load_id"].nunique()
    df = df[~blank_mask].copy()

    item_order = {"ULSD": 0, "DSL1": 1, "CDSL": 2, "FUEL": 3, "DEFD": 4}
    df["_rank"] = df["item"].map(item_order).fillna(99)
    df_stops = (
        df.sort_values("_rank")
          .drop_duplicates(subset=["load_id", "transaction_date", "location_name"], keep="first")
          .copy()
          .reset_index(drop=True)
    )

    def parse_plan(s):
        try:
            return json.loads(s) if isinstance(s, str) else []
        except Exception:
            return []

    df_stops["parsed_plan"] = df_stops["fuel_plan"].apply(parse_plan)

    load_actual: dict = defaultdict(list)
    for _, r in df_stops.iterrows():
        entry = {
            "location_name": r.get("location_name", ""),
            "city":          r.get("city", ""),
            "state":         r.get("state", ""),
            "date":          r.get("transaction_date", ""),
            "amount":        r.get("amount", 0),
            "quantity":      r.get("quantity", 0),
            "lat":           r["lat"] if pd.notna(r["lat"]) else None,
            "lng":           r["lng"] if pd.notna(r["lng"]) else None,
        }
        load_actual[r["load_id"]].append(entry)

    load_meta: dict = {}
    for _, r in df_stops.iterrows():
        if r["load_id"] not in load_meta:
            did               = str(r.get("driver_a", ""))
            d_name            = str(r.get("driver_name", "")).strip() or did
            dispatcher_val    = str(r.get("dispatcher", "")).strip()
            dispatch_team_raw = str(r.get("dispatch_team_clean", "")).strip()
            dispatch_team_val = dispatch_team_raw if dispatch_team_raw else dispatcher_val
            franchise_raw     = str(r.get("franchise", "")).strip()
            franchise_val     = franchise_raw if franchise_raw else "NO FRANCHISE"
            load_meta[r["load_id"]] = {
                "driver_id":     did,
                "driver_name":   d_name,
                "dispatcher":    dispatcher_val,
                "dispatch_team": dispatch_team_val,
                "franchise":     franchise_val,
                "contract_name": r.get("contract_name", ""),
                "load_status":   r.get("load_status", ""),
                "plan":          r["parsed_plan"],
                "pu_datetime":   r.get("pu_datetime", None),
            }

    load_rows            = []
    planned_stop_details = []
    actual_stop_details  = []

    for load_id, meta in load_meta.items():
        plan        = meta["plan"]
        driver_id   = meta["driver_id"]
        driver_name = meta["driver_name"]
        actuals     = load_actual.get(load_id, [])

        planned_stops = [
            s for s in plan
            if s.get("is_fuel_stop") and s.get("fuel_stop_plan")
        ]
        planned_stops.sort(key=lambda s: s.get("cumulative_miles", 0))

        actuals_gps    = [a for a in actuals if a["lat"] is not None and a["lng"] is not None]
        actuals_no_gps = [a for a in actuals if a["lat"] is None or a["lng"] is None]

        n_planned    = len(planned_stops)
        n_actual     = len(actuals)
        n_actual_gps = len(actuals_gps)

        visited_count = 0
        for ps in planned_stops:
            fsp = ps["fuel_stop_plan"]
            p_lat, p_lng = fsp.get("lat"), fsp.get("lon")
            if p_lat is None or p_lng is None:
                continue

            visited = any(
                haversine(a["lat"], a["lng"], p_lat, p_lng) <= RADIUS_MILES
                for a in actuals_gps
            )

            if visited:
                visited_count += 1
                status = "Visited"
                color  = "green"
            else:
                status = "Missed"
                color  = "red"

            planned_stop_details.append({
                "load_id":     load_id,
                "driver_id":   driver_id,
                "driver_name": driver_name,
                "lat":         p_lat,
                "lng":         p_lng,
                "city":        fsp.get("city", ""),
                "state":       fsp.get("state", ""),
                "status":      status,
                "color":       color,
                "order":       planned_stops.index(ps) + 1,
                "cum_miles":   ps.get("cumulative_miles", 0),
            })

        for a in actuals_gps:
            in_plan = (
                len(planned_stops) > 0 and
                any(
                    haversine(a["lat"], a["lng"],
                              ps["fuel_stop_plan"].get("lat", 0),
                              ps["fuel_stop_plan"].get("lon", 0)) <= RADIUS_MILES
                    for ps in planned_stops
                )
            )
            actual_stop_details.append({
                "load_id":       load_id,
                "driver_id":     driver_id,
                "driver_name":   driver_name,
                "lat":           a["lat"],
                "lng":           a["lng"],
                "location_name": a["location_name"],
                "city":          a["city"],
                "state":         a["state"],
                "date":          a["date"],
                "amount":        a["amount"],
                "quantity":      a["quantity"],
                "status":        "In-Plan" if in_plan else "Out-of-Network",
                "color":         "green" if in_plan else "orange",
            })

        if n_planned > 0:
            compliance_pct = round(visited_count / n_planned * 100, 1)
        else:
            compliance_pct = None

        if compliance_pct is None:
            compliance_label = "No Plan Data"
        elif compliance_pct == 100:
            compliance_label = "Fully Compliant"
        elif compliance_pct >= 50:
            compliance_label = "Partial"
        else:
            compliance_label = "Non-Compliant"

        load_rows.append({
            "load_id":          load_id,
            "driver_id":        driver_id,
            "driver_name":      driver_name,
            "dispatcher":       meta["dispatcher"],
            "dispatch_team":    meta["dispatch_team"],
            "franchise":        meta["franchise"],
            "contract_name":    meta["contract_name"],
            "load_status":      meta["load_status"],
            "pu_datetime":      meta.get("pu_datetime", None),
            "planned_stops":    n_planned,
            "actual_stops":     n_actual,
            "actual_gps_stops": n_actual_gps,
            "visited_planned":  visited_count,
            "missed_planned":   n_planned - visited_count,
            "oon_stops":        sum(1 for a in actual_stop_details if a["load_id"] == load_id and a["status"] == "Out-of-Network"),
            "compliance_pct":   compliance_pct,
            "compliance_label": compliance_label,
            "stop_delta":       n_actual - n_planned,
        })

    loads_df   = pd.DataFrame(load_rows)
    planned_df = pd.DataFrame(planned_stop_details)
    actual_df  = pd.DataFrame(actual_stop_details)

    assessable_loads = loads_df[loads_df["compliance_pct"].notna()].copy()
    driver_df = (
        assessable_loads.groupby("driver_id")
        .agg(
            driver_name   = ("driver_name",     "first"),
            total_loads   = ("load_id",         "count"),
            total_planned = ("planned_stops",   "sum"),
            total_visited = ("visited_planned", "sum"),
            total_actual  = ("actual_stops",    "sum"),
            total_missed  = ("missed_planned",  "sum"),
            total_oon     = ("oon_stops",       "sum"),
        )
        .reset_index()
    )
    driver_df["compliance_pct"] = (
        driver_df["total_visited"] / driver_df["total_planned"] * 100
    ).round(1).astype(float)
    driver_df = driver_df.sort_values("compliance_pct", ascending=False)

    return loads_df, planned_df, actual_df, driver_df, n_blank_transactions


# ── Build route map for a specific load ───────────────────────────────────────
def build_load_map(load_id, planned_df, actual_df):
    p_rows = planned_df[planned_df["load_id"] == str(load_id)]
    a_rows = actual_df[actual_df["load_id"] == str(load_id)]

    all_lats = list(p_rows["lat"]) + list(a_rows["lat"])
    all_lngs = list(p_rows["lng"]) + list(a_rows["lng"])
    center = [sum(all_lats) / len(all_lats), sum(all_lngs) / len(all_lngs)] if all_lats else [39.5, -98.35]

    m = folium.Map(location=center, zoom_start=6, tiles="CartoDB positron")

    if len(p_rows) > 1:
        route_coords = list(zip(p_rows["lat"], p_rows["lng"]))
        folium.PolyLine(
            locations=route_coords,
            color="#00b4d8",
            weight=3,
            opacity=0.7,
            dash_array="8 4",
            tooltip="Planned Route",
        ).add_to(m)

    for _, r in p_rows.iterrows():
        color     = "green" if r["status"] == "Visited" else "red"
        icon_name = "check" if r["status"] == "Visited" else "times"
        popup_html = f"""
        <b>{'✅ Planned Stop — Visited' if r['status'] == 'Visited' else '🔴 Planned Stop — MISSED'}</b><br>
        <b>Stop #:</b> {r['order']}<br>
        <b>Location:</b> {r['city']}, {r['state']}<br>
        <b>Load ID:</b> {r['load_id']}<br>
        <b>Driver:</b> {r.get('driver_name', r['driver_id'])}<br>
        <b>Coords:</b> {r['lat']:.5f}, {r['lng']:.5f}
        """
        folium.Marker(
            location=[r["lat"], r["lng"]],
            icon=folium.Icon(color=color, icon=icon_name, prefix="fa"),
            popup=folium.Popup(popup_html, max_width=260),
            tooltip=f"{'✅' if r['status'] == 'Visited' else '🔴'} Planned Stop #{r['order']} — {r['city']}, {r['state']}",
        ).add_to(m)

    for _, r in a_rows.iterrows():
        is_oon = r["status"] == "Out-of-Network"
        popup_html = f"""
        <b>{'🟡 Actual Stop — Out-of-Network' if is_oon else '🟢 Actual Stop — In Plan'}</b><br>
        <b>Location:</b> {r['location_name']}<br>
        <b>City/State:</b> {r['city']}, {r['state']}<br>
        <b>Date:</b> {r['date']}<br>
        <b>Amount:</b> ${float(r['amount']):,.2f}<br>
        <b>Gallons:</b> {float(r['quantity']):,.1f}<br>
        <b>Load ID:</b> {r['load_id']}<br>
        <b>Driver:</b> {r.get('driver_name', r['driver_id'])}
        """
        folium.CircleMarker(
            location=[r["lat"], r["lng"]],
            radius=10,
            color="#b8860b" if is_oon else "#155724",
            fill=True,
            fill_color="#ffc107" if is_oon else "#28a745",
            fill_opacity=0.9,
            popup=folium.Popup(popup_html, max_width=270),
            tooltip=f"{'🟡 OON: ' if is_oon else '🟢 '}{r['location_name'] or r['city']}",
        ).add_to(m)

    legend_html = """
    <div style="position:fixed;bottom:30px;left:30px;z-index:1000;
                background:#161b22;color:#e6edf3;
                border:1px solid #30363d;border-radius:10px;padding:14px 18px;
                font-family:'Sora',sans-serif;font-size:12px;
                box-shadow:0 4px 24px rgba(0,0,0,.6);">
      <b style="font-size:13px;color:#00b4d8;">⛽ Map Legend</b><br><br>
      <span style="color:#3fb950;font-size:15px;">●</span>&nbsp; Actual Stop — <b>In Plan</b><br>
      <span style="color:#ffd555;font-size:15px;">●</span>&nbsp; Actual Stop — <b>Out-of-Network</b><br>
      <span style="color:#3fb950;font-size:17px;">✓</span>&nbsp; Planned Stop — <b>Visited</b><br>
      <span style="color:#f85149;font-size:17px;">✗</span>&nbsp; Planned Stop — <b>Missed</b><br>
      <span style="color:#00b4d8;font-size:14px;">╌╌</span>&nbsp; <b>Planned Route</b>
    </div>"""
    m.get_root().html.add_child(folium.Element(legend_html))
    return m


# ── Build overview map ────────────────────────────────────────────────────────
def build_overview_map(planned_df, actual_df):
    m = folium.Map(location=[39.5, -98.35], zoom_start=4, tiles="CartoDB positron")

    cg_visited = MarkerCluster(name="✅ Visited Planned Stops", show=True).add_to(m)
    cg_missed  = MarkerCluster(name="🔴 Missed Planned Stops",  show=True).add_to(m)
    cg_inplan  = MarkerCluster(name="🟢 Actual — In Plan",      show=True).add_to(m)
    cg_oon     = MarkerCluster(name="🟡 Actual — Out-of-Network", show=True).add_to(m)

    for _, r in planned_df.iterrows():
        if pd.isna(r["lat"]) or pd.isna(r["lng"]):
            continue
        color = "green" if r["status"] == "Visited" else "red"
        icon  = "check" if r["status"] == "Visited" else "times"
        popup = f"<b>{'✅ Visited' if r['status']=='Visited' else '🔴 Missed'}</b><br>Load: {r['load_id']}<br>Driver: {r['driver_id']}<br>{r['city']}, {r['state']}"
        folium.Marker(
            [r["lat"], r["lng"]],
            icon=folium.Icon(color=color, icon=icon, prefix="fa"),
            popup=folium.Popup(popup, max_width=220),
            tooltip=f"{'✅' if r['status']=='Visited' else '🔴'} {r['city']}, {r['state']} | Load {r['load_id']}",
        ).add_to(cg_visited if r["status"] == "Visited" else cg_missed)

    for _, r in actual_df.iterrows():
        if pd.isna(r["lat"]) or pd.isna(r["lng"]):
            continue
        is_oon = r["status"] == "Out-of-Network"
        popup  = f"<b>{'🟡 OON' if is_oon else '🟢 In-Plan'}</b><br>{r['location_name']}<br>{r['city']}, {r['state']}<br>Load: {r['load_id']}<br>Driver: {r['driver_id']}<br>${float(r['amount']):,.2f} | {float(r['quantity']):,.1f} gal"
        folium.CircleMarker(
            [r["lat"], r["lng"]],
            radius=7,
            color="#b8860b" if is_oon else "#155724",
            fill=True,
            fill_color="#ffc107" if is_oon else "#28a745",
            fill_opacity=0.85,
            popup=folium.Popup(popup, max_width=230),
            tooltip=f"{'🟡' if is_oon else '🟢'} {r['location_name'] or r['city']}",
        ).add_to(cg_oon if is_oon else cg_inplan)

    folium.LayerControl(collapsed=False).add_to(m)

    legend_html = """
    <div style="position:fixed;bottom:30px;left:30px;z-index:1000;
                background:#161b22;color:#e6edf3;
                border:1px solid #30363d;border-radius:10px;padding:14px 18px;
                font-family:'Sora',sans-serif;font-size:12px;
                box-shadow:0 4px 24px rgba(0,0,0,.6);">
      <b style="font-size:13px;color:#00b4d8;">⛽ FuelSeek Legend</b><br><br>
      <span style="color:#3fb950;font-size:15px;">●</span>&nbsp; Actual Stop — <b>In Plan</b><br>
      <span style="color:#ffd555;font-size:15px;">●</span>&nbsp; Actual Stop — <b>Out-of-Network</b><br>
      <span style="color:#3fb950;font-size:17px;">✓</span>&nbsp; Planned Stop — <b>Visited</b><br>
      <span style="color:#f85149;font-size:17px;">✗</span>&nbsp; Planned Stop — <b>Missed</b>
    </div>"""
    m.get_root().html.add_child(folium.Element(legend_html))
    return m


# ── Plotly layout defaults (dark theme consistent) ────────────────────────────
PLOTLY_BASE = dict(
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="Sora, sans-serif", color="#8b949e"),
    margin=dict(t=30, b=20, l=10, r=10),
    xaxis=dict(
        gridcolor="rgba(48,54,61,0.6)",
        zerolinecolor="rgba(48,54,61,0.8)",
        tickfont=dict(size=11, color="#8b949e"),
    ),
    yaxis=dict(
        gridcolor="rgba(48,54,61,0.6)",
        zerolinecolor="rgba(48,54,61,0.8)",
        tickfont=dict(size=11, color="#8b949e"),
    ),
)

# ── Dataframe cell color helpers ───────────────────────────────────────────────
def color_compliance(val):
    try:
        v = float(val)
        if v == 100: return "background-color:#0d2f17; color:#3fb950; font-weight:700; font-family:DM Mono,monospace"
        if v >= 50:  return "background-color:#2d1f00; color:#d29922; font-weight:700; font-family:DM Mono,monospace"
        return            "background-color:#2d0f0d; color:#f85149; font-weight:700; font-family:DM Mono,monospace"
    except Exception:
        return ""

def color_label(val):
    if val == "Fully Compliant": return "background-color:#0d2f17; color:#3fb950; font-weight:700"
    if val == "Partial":         return "background-color:#2d1f00; color:#d29922; font-weight:700"
    if val == "Non-Compliant":   return "background-color:#2d0f0d; color:#f85149; font-weight:700"
    return ""

def color_stop_status(val):
    if val in ("Visited", "In-Plan"):       return "background-color:#0d2f17; color:#3fb950"
    if val in ("Missed", "Out-of-Network"): return "background-color:#2d0f0d; color:#f85149"
    return ""


# ══════════════════════════════════════════════════════════════════════════════
# MAIN APP
# ══════════════════════════════════════════════════════════════════════════════
def main():
    check_auth()

    loads_df, planned_df, actual_df, driver_df, n_blank_transactions = load_and_process()

    # ── Sidebar ──────────────────────────────────────────────────────────────
    with st.sidebar:
        st.markdown("## ⛽ FuelSeek")
        st.caption("Compliance Dashboard v2.1")
        st.markdown(
            f'<p style="font-family:DM Mono,monospace;font-size:0.72rem;'
            f'color:#484f58;">radius: {RADIUS_MILES} mi</p>',
            unsafe_allow_html=True,
        )
        st.markdown("---")
        st.markdown("### 🔍 Filters")

        driver_name_opts = ["All"] + sorted(
            loads_df["driver_name"].dropna().unique().tolist()
        )
        f_driver = st.selectbox("Driver Name", driver_name_opts)

        f_load  = st.text_input("Load ID", placeholder="e.g. 1385587")
        f_label = st.selectbox("Compliance Status",
                               ["All", "Fully Compliant", "Partial", "Non-Compliant"])

        dispatcher_opts = ["All"] + sorted(
            loads_df["dispatcher"].dropna().replace("", pd.NA).dropna().unique().tolist()
        )
        f_dispatcher = st.selectbox("Dispatcher", dispatcher_opts)

        dispatch_team_opts = ["All"] + sorted(
            loads_df["dispatch_team"].dropna().replace("", pd.NA).dropna().unique().tolist()
        )
        f_dispatch_team = st.selectbox("Dispatch Team", dispatch_team_opts)

        franchise_opts = ["All"] + sorted(
            loads_df["franchise"].dropna().unique().tolist()
        )
        f_franchise = st.selectbox("Franchise", franchise_opts)

        st.markdown("#### 📅 Date Filter (Pickup Date)")
        loads_with_date = loads_df[loads_df["pu_datetime"].notna()]
        if len(loads_with_date) > 0:
            import datetime as _dt
            min_date    = loads_with_date["pu_datetime"].min().date()
            max_date    = loads_with_date["pu_datetime"].max().date()
            today       = _dt.date.today()
            upper_bound = max(today, max_date)
            f_date_from = st.date_input("From", value=min_date, min_value=min_date, max_value=upper_bound, key="date_from")
            f_date_to   = st.date_input("To",   value=max_date, min_value=min_date, max_value=upper_bound, key="date_to")
        else:
            f_date_from = None
            f_date_to   = None
            st.caption("No pickup date data available.")

        st.markdown("---")
        if st.button("🔄 Refresh Data", use_container_width=True,
                     help="Re-fetch latest data from Google Sheets"):
            load_and_process.clear()
            st.rerun()

        if st.button("🚪 Logout", use_container_width=True):
            token = st.session_state.get("_session_token", "")
            _delete_session(token)
            st.session_state["authenticated"] = False
            st.query_params.clear()
            st.rerun()

    show_admin_panel()

    # ── Apply filters ─────────────────────────────────────────────────────────
    fl = loads_df.copy()
    fp = planned_df.copy()
    fa = actual_df.copy()
    fd = driver_df.copy()

    if f_driver != "All":
        fl = fl[fl["driver_name"] == f_driver]
        fp = fp[fp["load_id"].isin(fl["load_id"])]
        fa = fa[fa["load_id"].isin(fl["load_id"])]
        fd = fd[fd["driver_id"].isin(fl["driver_id"])]
    if f_dispatcher != "All":
        fl = fl[fl["dispatcher"] == f_dispatcher]
        fp = fp[fp["load_id"].isin(fl["load_id"])]
        fa = fa[fa["load_id"].isin(fl["load_id"])]
        fd = fd[fd["driver_id"].isin(fl["driver_id"])]
    if f_dispatch_team != "All":
        fl = fl[fl["dispatch_team"] == f_dispatch_team]
        fp = fp[fp["load_id"].isin(fl["load_id"])]
        fa = fa[fa["load_id"].isin(fl["load_id"])]
        fd = fd[fd["driver_id"].isin(fl["driver_id"])]
    if f_franchise != "All":
        fl = fl[fl["franchise"] == f_franchise]
        fp = fp[fp["load_id"].isin(fl["load_id"])]
        fa = fa[fa["load_id"].isin(fl["load_id"])]
        fd = fd[fd["driver_id"].isin(fl["driver_id"])]
    if f_load.strip():
        fl = fl[fl["load_id"] == f_load.strip()]
        fp = fp[fp["load_id"] == f_load.strip()]
        fa = fa[fa["load_id"] == f_load.strip()]
    if f_label != "All":
        fl = fl[fl["compliance_label"] == f_label]
        fp = fp[fp["load_id"].isin(fl["load_id"])]
        fa = fa[fa["load_id"].isin(fl["load_id"])]

    if f_date_from is not None and f_date_to is not None:
        import datetime
        date_mask = (
            fl["pu_datetime"].isna() |
            (
                (fl["pu_datetime"].dt.date >= f_date_from) &
                (fl["pu_datetime"].dt.date <= f_date_to)
            )
        )
        fl = fl[date_mask]
        fp = fp[fp["load_id"].isin(fl["load_id"])]
        fa = fa[fa["load_id"].isin(fl["load_id"])]
        fd = fd[fd["driver_id"].isin(fl["driver_id"])]

    filtered_load_counts = (
        fl.groupby("driver_id")["load_id"].count().rename("total_loads")
    )
    fd = fd.drop(columns=["total_loads"]).join(
        filtered_load_counts, on="driver_id", how="left"
    )
    fd["total_loads"] = fd["total_loads"].fillna(0).astype(int)

    # ── Title bar ─────────────────────────────────────────────────────────────
    st.title("⛽ FuelSeek Compliance Dashboard")

    active_filters = []
    if f_driver != "All":        active_filters.append(f"Driver: **{f_driver}**")
    if f_load:                   active_filters.append(f"Load: **{f_load}**")
    if f_label != "All":         active_filters.append(f"Status: **{f_label}**")
    if f_dispatcher != "All":    active_filters.append(f"Dispatcher: **{f_dispatcher}**")
    if f_dispatch_team != "All": active_filters.append(f"Dispatch Team: **{f_dispatch_team}**")
    if f_franchise != "All":     active_filters.append(f"Franchise: **{f_franchise}**")
    if f_date_from is not None and f_date_to is not None:
        min_d = loads_df[loads_df["pu_datetime"].notna()]["pu_datetime"].min().date() if len(loads_df[loads_df["pu_datetime"].notna()]) > 0 else None
        max_d = loads_df[loads_df["pu_datetime"].notna()]["pu_datetime"].max().date() if len(loads_df[loads_df["pu_datetime"].notna()]) > 0 else None
        if min_d is None or max_d is None or (f_date_from != min_d or f_date_to != max_d):
            active_filters.append(f"Pickup Date: **{f_date_from}** → **{f_date_to}**")
    if active_filters:
        st.info("Filtered by " + " | ".join(active_filters))

    tab1, tab2 = st.tabs(["📊  Summary & Compliance", "🗺️  Route Map & Visualization"])

    # ══════════════════════════════════════════════════════════════════════════
    # TAB 1 — SUMMARY
    # ══════════════════════════════════════════════════════════════════════════
    with tab1:

        assessable   = fl[fl["compliance_pct"].notna()]
        overall_pct  = (
            assessable["visited_planned"].sum() / assessable["planned_stops"].sum() * 100
            if assessable["planned_stops"].sum() > 0 else 0
        )
        total_planned = int(assessable["planned_stops"].sum())
        total_visited = int(assessable["visited_planned"].sum())
        total_missed  = int(assessable["missed_planned"].sum())
        total_oon     = int(fa[fa["status"] == "Out-of-Network"]["load_id"].count())
        n_fully       = int((assessable["compliance_pct"] == 100).sum())
        n_partial     = int(((assessable["compliance_pct"] > 0) & (assessable["compliance_pct"] < 100)).sum())
        n_zero        = int((assessable["compliance_pct"] == 0).sum())

        # ── KPI row 1 ────────────────────────────────────────────────────────
        c1, c2, c3, c4, c5, c6 = st.columns(6)
        c1.metric("Total Loads",            f"{fl['load_id'].nunique():,}")
        c2.metric("Total Planned Stops",    f"{total_planned:,}")
        c3.metric("✅ Visited",              f"{total_visited:,}")
        c4.metric("🔴 Missed Planned",       f"{total_missed:,}")
        c5.metric("Overall Compliance",     f"{overall_pct:.1f}%")
        c6.metric("⚠️ No Fuel Transaction", f"{n_blank_transactions:,}",
                  help="Loads with no transaction data — excluded from analysis")

        st.markdown("---")

        # ── KPI row 2 ────────────────────────────────────────────────────────
        c6, c7, c8, c9 = st.columns(4)
        c6.metric("Fully Compliant (100%)", f"{n_fully:,}")
        c7.metric("Partial (1–99%)",        f"{n_partial:,}")
        c8.metric("Non-Compliant (0%)",     f"{n_zero:,}")
        c9.metric("🟡 Out-of-Network Stops", f"{total_oon:,}")

        st.markdown("---")

        # ── Charts row ───────────────────────────────────────────────────────
        left, right = st.columns(2)

        with left:
            st.subheader("Planned vs. Actual Stop Count")
            fig = go.Figure()
            fig.add_bar(name="Planned Stops",    x=["All Loads"], y=[total_planned], marker_color="#00b4d8")
            fig.add_bar(name="Visited Planned",  x=["All Loads"], y=[total_visited], marker_color="#3fb950")
            fig.add_bar(name="Missed Planned",   x=["All Loads"], y=[total_missed],  marker_color="#f85149")
            fig.add_bar(name="OON Actual",       x=["All Loads"], y=[total_oon],     marker_color="#d29922")
            fig.update_layout(barmode="group", height=320, **PLOTLY_BASE)
            fig.update_layout(legend=dict(
                font=dict(color="#8b949e", size=11),
                bgcolor="rgba(0,0,0,0)",
            ))
            st.plotly_chart(fig, use_container_width=True)

        with right:
            st.subheader("Load Compliance Distribution")
            dist_data = pd.DataFrame({
                "Status": ["Fully Compliant (100%)", "Partial (1-99%)", "Non-Compliant (0%)"],
                "Count":  [n_fully, n_partial, n_zero],
            })
            fig2 = px.pie(
                dist_data, names="Status", values="Count",
                color="Status",
                color_discrete_map={
                    "Fully Compliant (100%)": "#3fb950",
                    "Partial (1-99%)":        "#d29922",
                    "Non-Compliant (0%)":     "#f85149",
                },
                hole=0.45,
            )
            fig2.update_traces(
                textinfo="percent+label",
                textfont=dict(family="Sora, sans-serif", color="#e6edf3", size=11),
            )
            fig2.update_layout(
                showlegend=False, height=320,
                **{k: v for k, v in PLOTLY_BASE.items() if k not in ("xaxis", "yaxis")},
            )
            st.plotly_chart(fig2, use_container_width=True)

        st.markdown("---")

        # ── Per-Load Table ────────────────────────────────────────────────────
        st.subheader("📋 Per-Load Compliance Breakdown")
        st.caption("Each row = 1 load. See exactly how many planned stops were followed vs missed.")

        search_load = st.text_input("🔍 Search loads",
                                    placeholder="Load ID, Driver Name, Contract…",
                                    key="load_search")

        load_display = fl[[
            "load_id", "driver_name", "dispatcher", "dispatch_team", "franchise",
            "contract_name", "load_status",
            "planned_stops", "actual_stops", "visited_planned",
            "missed_planned", "oon_stops", "compliance_pct", "compliance_label"
        ]].rename(columns={
            "load_id":         "Load ID",
            "driver_name":     "Driver Name",
            "dispatcher":      "Dispatcher",
            "dispatch_team":   "Dispatch Team",
            "franchise":       "Franchise",
            "contract_name":   "Contract",
            "load_status":     "Status",
            "planned_stops":   "Planned Stops",
            "actual_stops":    "Actual Stops",
            "visited_planned": "✅ Visited",
            "missed_planned":  "🔴 Missed",
            "oon_stops":       "🟡 OON",
            "compliance_pct":  "Compliance %",
            "compliance_label":"Result",
        }).sort_values("Compliance %", ascending=True)

        if search_load.strip():
            mask = load_display.apply(
                lambda c: c.astype(str).str.contains(search_load.strip(), case=False, na=False)
            ).any(axis=1)
            load_display = load_display[mask]

        styled_loads = (
            load_display.style
            .map(color_compliance, subset=["Compliance %"])
            .map(color_label,      subset=["Result"])
            .format({"Compliance %": lambda v: f"{v:.1f}%" if pd.notna(v) else "N/A"})
        )
        st.dataframe(styled_loads, use_container_width=True, height=420, hide_index=True)
        st.caption(f"Showing {len(load_display):,} loads")

        csv_loads = load_display.to_csv(index=False).encode("utf-8")
        st.download_button("⬇️ Download Load Report (CSV)", csv_loads,
                           "load_compliance.csv", "text/csv")

        st.markdown("---")

        # ── Driver Leaderboard ────────────────────────────────────────────────
        st.subheader("🏆 Driver Compliance Leaderboard")
        st.caption(
            "Based on: Visited Planned Stops ÷ Total Planned Stops across all loads. "
            "**OON** = actual fuel stops NOT in the fuel plan."
        )

        selected_range = st.radio(
            "Filter by Number of Loads:",
            ["All Loads", "1–5 Loads", "6–10 Loads", "10+ Loads"],
            horizontal=True,
            key="leaderboard_load_range",
        )

        fd_filtered = fd.copy()
        if selected_range == "1–5 Loads":
            fd_filtered = fd_filtered[fd_filtered["total_loads"].between(1, 5)]
        elif selected_range == "6–10 Loads":
            fd_filtered = fd_filtered[fd_filtered["total_loads"].between(6, 10)]
        elif selected_range == "10+ Loads":
            fd_filtered = fd_filtered[fd_filtered["total_loads"] > 10]

        if fd_filtered.empty:
            st.info(f"No drivers found with {selected_range.lower()} in the current filter.")
        else:
            dl, dr = st.columns(2)
            _lb_cols = {
                "driver_name":   "Driver Name",
                "driver_id":     "Driver ID",
                "compliance_pct":"Compliance %",
                "total_visited": "✅ Visited",
                "total_planned": "Planned",
                "total_missed":  "🔴 Missed",
                "total_oon":     "🟡 OON",
                "total_loads":   "# Loads",
            }

            with dl:
                st.markdown("#### 🟢 Top 15 — Most Compliant")
                top15 = (
                    fd_filtered.nlargest(15, "compliance_pct")
                    [list(_lb_cols)].rename(columns=_lb_cols)
                )
                st.dataframe(
                    top15.style
                        .map(color_compliance, subset=["Compliance %"])
                        .format({"Compliance %": "{:.1f}%"}),
                    use_container_width=True, hide_index=True,
                )

            with dr:
                st.markdown("#### 🔴 Bottom 15 — Least Compliant")
                bot15 = (
                    fd_filtered.nsmallest(15, "compliance_pct")
                    [list(_lb_cols)].rename(columns=_lb_cols)
                )
                st.dataframe(
                    bot15.style
                        .map(color_compliance, subset=["Compliance %"])
                        .format({"Compliance %": "{:.1f}%"}),
                    use_container_width=True, hide_index=True,
                )

        # ── Driver drill-down ─────────────────────────────────────────────────
        st.markdown("---")
        st.subheader("🔍 Driver Load Breakdown")
        st.caption("Select a driver to see all their individual loads and compliance per load.")

        driver_options = ["— select a driver —"] + [
            f"{row['driver_name']}  |  ID: {row['driver_id']}"
            for _, row in fd.sort_values("driver_name").iterrows()
        ]
        driver_id_lookup = {
            f"{row['driver_name']}  |  ID: {row['driver_id']}": row["driver_id"]
            for _, row in fd.iterrows()
        }

        drill_driver_label = st.selectbox("Select a Driver", options=driver_options,
                                          key="drill_driver")

        if drill_driver_label != "— select a driver —":
            drill_driver = driver_id_lookup.get(drill_driver_label, "")
            driver_loads = fl[fl["driver_id"] == drill_driver][[
                "load_id", "driver_name", "contract_name", "load_status",
                "planned_stops", "actual_stops", "visited_planned",
                "missed_planned", "oon_stops", "compliance_pct", "compliance_label"
            ]].rename(columns={
                "load_id":         "Load ID",
                "driver_name":     "Driver Name",
                "contract_name":   "Contract",
                "load_status":     "Load Status",
                "planned_stops":   "Planned Stops",
                "actual_stops":    "Actual Stops",
                "visited_planned": "✅ Visited",
                "missed_planned":  "🔴 Missed",
                "oon_stops":       "🟡 OON",
                "compliance_pct":  "Compliance %",
                "compliance_label":"Result",
            }).sort_values("Compliance %", ascending=True)

            driver_overall = fd[fd["driver_id"] == drill_driver]
            if len(driver_overall) > 0:
                d = driver_overall.iloc[0]
                da, db, dc, dd = st.columns(4)
                da.metric("Total Loads",       int(d["total_loads"]))
                db.metric("Overall Compliance", f"{d['compliance_pct']:.1f}%")
                dc.metric("Total Missed",       int(d["total_missed"]))
                dd.metric("Total OON Stops",   int(d["total_oon"]))

            st.dataframe(
                driver_loads.style
                    .map(color_compliance, subset=["Compliance %"])
                    .map(color_label,      subset=["Result"])
                    .format({"Compliance %": lambda v: f"{v:.1f}%" if pd.notna(v) else "N/A"}),
                use_container_width=True,
                hide_index=True,
                height=min(400, 38 + len(driver_loads) * 35),
            )
            st.caption(
                "💡 To see the route map for any of these loads, go to the "
                "**🗺️ Route Map** tab and type the Load ID."
            )

        # ── Compliance Trend ──────────────────────────────────────────────────
        st.markdown("---")
        st.subheader("📈 Compliance Trend")
        st.caption("Fleet-wide compliance % over time, based on Pickup Date.")

        wow_df = fl[fl["pu_datetime"].notna() & fl["compliance_pct"].notna()].copy()

        if len(wow_df) == 0:
            st.info("No date data available for the trend chart.")
        else:
            wow_df["week_start"]  = wow_df["pu_datetime"].dt.to_period("W").apply(lambda p: p.start_time)
            wow_df["month_label"] = wow_df["pu_datetime"].dt.strftime("%B %Y")
            wow_df["month_order"] = wow_df["pu_datetime"].dt.to_period("M")

            months_available = (
                wow_df[["month_label", "month_order"]]
                .drop_duplicates()
                .sort_values("month_order")["month_label"]
                .tolist()
            )

            col_filter, col_view = st.columns([3, 1])
            with col_filter:
                selected_months = st.multiselect(
                    "Filter by Month", options=months_available,
                    default=months_available, key="wow_month_filter",
                    placeholder="Select months…",
                )
            with col_view:
                view_mode = st.radio("View", ["Week over Week", "Month over Month"],
                                     key="wow_view_mode")

            if not selected_months:
                st.warning("Select at least one month to display the chart.")
            else:
                filtered_wow = wow_df[wow_df["month_label"].isin(selected_months)]

                if view_mode == "Week over Week":
                    trend = (
                        filtered_wow.groupby("week_start")
                        .apply(lambda g: pd.Series({
                            "compliance_pct": (
                                round(g["visited_planned"].sum() / g["planned_stops"].sum() * 100, 1)
                                if g["planned_stops"].sum() > 0 else None
                            ),
                            "load_count": len(g),
                        }))
                        .reset_index()
                    )
                    trend       = trend.sort_values("week_start")
                    trend["x_label"] = trend["week_start"].dt.strftime("Wk of %b %d")
                    x_title     = "Week"
                    period_word = "weeks"
                else:
                    trend = (
                        filtered_wow.groupby(["month_label", "month_order"])
                        .apply(lambda g: pd.Series({
                            "compliance_pct": (
                                round(g["visited_planned"].sum() / g["planned_stops"].sum() * 100, 1)
                                if g["planned_stops"].sum() > 0 else None
                            ),
                            "load_count": len(g),
                        }))
                        .reset_index()
                    )
                    trend       = trend.sort_values("month_order")
                    trend["x_label"] = trend["month_label"]
                    x_title     = "Month"
                    period_word = "months"

                trend = trend.dropna(subset=["compliance_pct"])

                if len(trend) == 0:
                    st.info("No compliance data for the selected period.")
                else:
                    def _pt_color(v):
                        if v >= 80: return "#3fb950"
                        if v >= 50: return "#d29922"
                        return "#f85149"

                    point_colors = trend["compliance_pct"].apply(_pt_color).tolist()

                    fig_wow = go.Figure()

                    fig_wow.add_hrect(
                        y0=80, y1=105,
                        fillcolor="rgba(63,185,80,0.07)",
                        line_width=0,
                        annotation_text="Target zone (≥80%)",
                        annotation_position="top left",
                        annotation_font_size=11,
                        annotation_font_color="#3fb950",
                    )

                    # Shadow text pass
                    fig_wow.add_trace(go.Scatter(
                        x=trend["x_label"], y=trend["compliance_pct"],
                        mode="text",
                        text=trend["compliance_pct"].apply(lambda v: f"{v:.1f}%"),
                        textposition="top center",
                        textfont=dict(size=13, color="rgba(0,0,0,0.6)", family="DM Mono"),
                        showlegend=False, hoverinfo="skip",
                    ))

                    fig_wow.add_trace(go.Scatter(
                        x=trend["x_label"], y=trend["compliance_pct"],
                        mode="lines+markers+text",
                        line=dict(color="#00b4d8", width=2.5),
                        marker=dict(size=12, color=point_colors,
                                    line=dict(color="#161b22", width=2)),
                        text=trend["compliance_pct"].apply(lambda v: f"{v:.1f}%"),
                        textposition="top center",
                        textfont=dict(size=12, color="#e6edf3", family="DM Mono"),
                        customdata=trend["load_count"],
                        hovertemplate=(
                            "<b>%{x}</b><br>"
                            "Compliance: <b>%{y:.1f}%</b><br>"
                            "Loads: %{customdata}<extra></extra>"
                        ),
                        name="Compliance %",
                    ))

                    fig_wow.add_hline(
                        y=80, line_dash="dot", line_color="#30363d", line_width=1.5,
                        annotation_text="80% threshold",
                        annotation_position="bottom right",
                        annotation_font_color="#484f58",
                        annotation_font_size=10,
                    )

                    fig_wow.update_layout(
                        height=420,
                        yaxis=dict(
                            range=[0, 120], ticksuffix="%",
                            title=dict(text="Compliance %",
                                       font=dict(color="#8b949e", size=11)),
                            **PLOTLY_BASE["yaxis"],
                        ),
                        xaxis=dict(
                            title=dict(text=x_title,
                                       font=dict(color="#8b949e", size=11)),
                            **PLOTLY_BASE["xaxis"],
                        ),
                        **{k: v for k, v in PLOTLY_BASE.items()
                           if k not in ("xaxis", "yaxis")},
                        showlegend=False,
                    )
                    st.plotly_chart(fig_wow, use_container_width=True)
                    st.caption(
                        f"Showing {len(trend)} {period_word}  |  "
                        f"{len(filtered_wow):,} loads included  |  "
                        "🟢 ≥80%  🟡 50–79%  🔴 <50%"
                    )

        # ── Compliance by Group ────────────────────────────────────────────────
        st.markdown("---")
        st.subheader("🏅 Most Compliant — Dispatcher / Team / Franchise")
        st.caption("Average compliance % per group, based on currently filtered loads.")

        group_choice = st.radio(
            "View by:",
            ["Dispatcher", "Dispatch Team", "Franchise"],
            horizontal=True,
            key="group_bar_choice",
        )
        group_col_map = {
            "Dispatcher":    "dispatcher",
            "Dispatch Team": "dispatch_team",
            "Franchise":     "franchise",
        }
        grp_col = group_col_map[group_choice]

        grp_data = (
            fl[fl["compliance_pct"].notna()]
            .groupby(grp_col)
            .agg(
                avg_compliance=("compliance_pct", "mean"),
                total_loads=("load_id", "count"),
            )
            .reset_index()
            .rename(columns={grp_col: "Group"})
            .sort_values("avg_compliance", ascending=False)
        )
        grp_data["avg_compliance"] = grp_data["avg_compliance"].round(1)
        grp_data["color"] = grp_data["avg_compliance"].apply(
            lambda v: "#3fb950" if v >= 80 else ("#d29922" if v >= 50 else "#f85149")
        )

        if grp_data.empty:
            st.info(f"No data available for {group_choice}.")
        else:
            fig_grp = go.Figure(go.Bar(
                x=grp_data["Group"],
                y=grp_data["avg_compliance"],
                marker_color=grp_data["color"],
                text=grp_data["avg_compliance"].apply(lambda v: f"{v:.1f}%"),
                textposition="outside",
                textfont=dict(color="#8b949e", size=11, family="DM Mono"),
                customdata=grp_data["total_loads"],
                hovertemplate=(
                    "<b>%{x}</b><br>"
                    "Avg Compliance: %{y:.1f}%<br>"
                    "Loads: %{customdata}<extra></extra>"
                ),
            ))
            fig_grp.update_layout(
                yaxis=dict(
                    range=[0, 115], ticksuffix="%",
                    title=dict(text="Avg Compliance %",
                               font=dict(color="#8b949e", size=11)),
                    **PLOTLY_BASE["yaxis"],
                ),
                xaxis=dict(
                    title=dict(text=group_choice, font=dict(color="#8b949e", size=11)),
                    tickangle=-35,
                    **PLOTLY_BASE["xaxis"],
                ),
                height=460,
                margin=dict(t=40, b=120, l=60, r=20),
                **{k: v for k, v in PLOTLY_BASE.items()
                   if k not in ("xaxis", "yaxis", "margin")},
            )
            fig_grp.add_hline(
                y=80, line_dash="dot", line_color="#30363d",
                annotation_text="80% target", annotation_position="top right",
                annotation_font_color="#484f58",
            )
            st.plotly_chart(fig_grp, use_container_width=True)
            st.caption(
                f"Showing {len(grp_data)} {group_choice.lower()}(s)  |  "
                "🟢 ≥80%  🟡 50–79%  🔴 <50%"
            )

    # ══════════════════════════════════════════════════════════════════════════
    # TAB 2 — MAP
    # ══════════════════════════════════════════════════════════════════════════
    with tab2:
        st.subheader("🗺️ Route Map & Visualization")

        map_mode = st.radio(
            "View mode",
            ["🔎 Single Load — Route Detail", "🌎 All Loads — Overview"],
            horizontal=True,
        )

        if map_mode == "🔎 Single Load — Route Detail":
            typed_load = st.text_input(
                "🔍 Type a Load ID to inspect",
                placeholder="e.g. 1385587",
                key="map_load_search",
            ).strip()

            all_load_ids = sorted(fl["load_id"].unique())
            matches = [lid for lid in all_load_ids if typed_load in str(lid)] if typed_load else []

            if not typed_load:
                st.info("Type a Load ID above to see its planned route and actual fuel stops on the map.")
                selected_load = None
            elif len(matches) == 0:
                st.warning(f"No load found matching **{typed_load}**.")
                selected_load = None
            elif len(matches) == 1:
                selected_load = matches[0]
            else:
                selected_load = st.selectbox(
                    f"{len(matches)} loads match '{typed_load}' — select one:",
                    options=matches,
                )

            if selected_load is not None:
                load_row = fl[fl["load_id"] == selected_load].iloc[0]
                mc1, mc2, mc3, mc4, mc5, mc6 = st.columns(6)
                mc1.metric("Driver ID",     load_row["driver_id"])
                mc2.metric("Driver Name",   load_row.get("driver_name", load_row["driver_id"]))
                mc3.metric("Planned Stops", int(load_row["planned_stops"]))
                mc4.metric("Actual Stops",  int(load_row["actual_stops"]))
                mc5.metric("✅ Visited",     int(load_row["visited_planned"]))
                mc6.metric("Compliance",    f"{load_row['compliance_pct']:.1f}%" if pd.notna(load_row["compliance_pct"]) else "N/A")

                n_plan   = int(load_row["planned_stops"])
                n_visit  = int(load_row["visited_planned"])
                n_miss   = int(load_row["missed_planned"])
                n_oon    = int(load_row["oon_stops"])
                n_actual = int(load_row["actual_stops"])
                driver   = load_row.get("driver_name", load_row["driver_id"])
                pct      = load_row["compliance_pct"]

                if n_plan == 0:
                    explanation = f"⚠️ Load **{selected_load}** has no fuel plan data."
                elif pct == 100:
                    explanation = (
                        f"✅ **Load {selected_load}** — Driver **{driver}** followed the fuel plan perfectly. "
                        f"All **{n_plan}** planned stop(s) were visited."
                    )
                elif pct == 0:
                    explanation = (
                        f"🚨 **Load {selected_load}** — Driver **{driver}** did NOT follow the fuel plan. "
                        f"Plan required **{n_plan}** stop(s), but **0** were visited within 2 miles. "
                        f"**{n_actual}** actual stop(s) made — all Out-of-Network."
                    )
                else:
                    explanation = (
                        f"⚠️ **Load {selected_load}** — Driver **{driver}** partially followed the plan. "
                        f"**{n_visit} of {n_plan}** planned stops visited ({pct:.0f}%). "
                        f"**{n_miss}** missed, **{n_oon}** Out-of-Network."
                    )

                st.info(explanation)

                p_for_load = fp[fp["load_id"] == str(selected_load)].sort_values("order")
                a_for_load = fa[fa["load_id"] == str(selected_load)]

                if len(p_for_load) > 0 or len(a_for_load) > 0:
                    detail_left, detail_right = st.columns(2)

                    with detail_left:
                        st.markdown("**Planned Stops**")
                        p_show = p_for_load[["order", "city", "state", "status"]].rename(
                            columns={"order": "#", "city": "City", "state": "State", "status": "Status"}
                        )
                        st.dataframe(
                            p_show.style.map(color_stop_status, subset=["Status"]),
                            hide_index=True, use_container_width=True,
                        )

                    with detail_right:
                        st.markdown("**Actual Stops**")
                        a_show = a_for_load[["location_name", "city", "state", "date", "amount", "status"]].rename(
                            columns={"location_name": "Location", "city": "City", "state": "State",
                                     "date": "Date", "amount": "Amount ($)", "status": "Status"}
                        )
                        st.dataframe(
                            a_show.style
                                .map(color_stop_status, subset=["Status"])
                                .format({"Amount ($)": lambda v: f"${float(v):,.2f}" if v else ""}),
                            hide_index=True, use_container_width=True,
                        )

                with st.spinner("🗺️ Rendering route map…"):
                    route_map = build_load_map(selected_load, fp, fa)
                    st_folium(route_map, width=None, height=560, returned_objects=[])

                st.caption(
                    "🔵 Dashed line = planned route  |  "
                    "✅ Green pin = visited  |  🔴 Red pin = missed  |  "
                    "🟢 Circle = in-plan  |  🟡 Circle = out-of-network"
                )

        else:
            n_pts = len(fp) + len(fa[fa["lat"].notna()])
            if n_pts > 3000:
                st.warning(
                    f"⚠️ {n_pts:,} points on overview map — may be slow. "
                    "Filter by Driver or use Single Load mode for faster rendering."
                )
            with st.spinner("🗺️ Rendering overview map…"):
                ov_map = build_overview_map(fp, fa)
                st_folium(ov_map, width=None, height=600, returned_objects=[])

            st.caption("Use the layer control (top right of map) to toggle stop types.")

            st.markdown("---")
            st.subheader("📍 Compliance by State")
            state_data = (
                fa.groupby("state")
                .apply(lambda g: pd.Series({
                    "total":   len(g),
                    "in_plan": (g["status"] == "In-Plan").sum(),
                }))
                .reset_index()
            )
            state_data["compliance_pct"] = (
                state_data["in_plan"] / state_data["total"] * 100
            ).round(1).astype(float)
            state_data = state_data[state_data["total"] >= 2].sort_values(
                "compliance_pct", ascending=False
            )

            if len(state_data) > 0:
                fig_s = px.bar(
                    state_data, x="state", y="compliance_pct",
                    color="compliance_pct",
                    color_continuous_scale=["#f85149", "#d29922", "#3fb950"],
                    range_color=[0, 100],
                    text="compliance_pct",
                    labels={"state": "State", "compliance_pct": "In-Plan %"},
                )
                fig_s.update_traces(
                    texttemplate="%{text:.1f}%", textposition="outside",
                    textfont=dict(family="DM Mono", color="#8b949e", size=10),
                )
                fig_s.update_layout(
                    coloraxis_showscale=False, height=350,
                    xaxis_tickangle=-30,
                    **{k: v for k, v in PLOTLY_BASE.items()
                       if k not in ("margin",)},
                    margin=dict(t=10, b=60, l=10, r=10),
                )
                st.plotly_chart(fig_s, use_container_width=True)


if __name__ == "__main__":
    main()