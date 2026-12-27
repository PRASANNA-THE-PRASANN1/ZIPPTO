"""Zippto Insights — Night Owl Analytics: streamlit run app.py"""
import streamlit as st

from src import design, ui
from src.clean import ROOT

st.set_page_config(
    page_title="Zippto Insights — Night Owl Analytics",
    page_icon="assets/zippto_icon.svg",
    layout="wide",
    initial_sidebar_state="expanded",
)
design.inject_theme()
st.logo(
    str(ROOT / "assets" / "zippto_logo.svg"),
    size="large",
    icon_image=str(ROOT / "assets" / "zippto_icon.svg"),
)

pg = st.navigation(
    {
        "EXECUTIVE": [
            st.Page("views/overview.py", title="Executive Overview", default=True),
            st.Page("views/economics.py", title="Unit Economics"),
            st.Page("views/experiment.py", title="Experiment Analysis"),
        ],
        "CUSTOMER & OPERATIONS": [
            st.Page("views/behaviour.py", title="Customer Retention"),
            st.Page("views/operations.py", title="Operational Performance"),
            st.Page("views/forecast.py", title="Demand Forecast"),
        ],
        "ANALYTICAL TRUST": [
            st.Page("views/data_quality.py", title="Data Quality"),
            st.Page("views/business_questions.py", title="Business Questions"),
            st.Page("views/ask.py", title="Ask the Data"),
        ],
        "DECISION": [
            st.Page("views/cfo_memo.py", title="CFO Memo"),
            st.Page("views/methodology.py", title="Methodology"),
        ],
    },
    position="sidebar",
    expanded=True,
)

pg.run()
ui.dataset_meta_sidebar()
