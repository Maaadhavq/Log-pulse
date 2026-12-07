"""Predictions (transitional: the pre-redesign page until it is rebuilt, docs/UI-PROMPT.md §10)."""
import streamlit as st

from ui import legacy

legacy.refresh()
if legacy.run is None and "Predictions" not in ("Validation", "Live stream"):
    st.info("No analysed run yet: pick a dataset in the top bar and press Run pipeline.")
else:
    legacy.page_predictions()
