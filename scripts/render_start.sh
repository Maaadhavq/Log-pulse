#!/bin/sh
# Start command for the hosted dashboard (Render): fetch the full OpenStack logs, run all four agents once, serve.
# Falls back to the committed 2k sample if the download or the full run fails (e.g. a small free-tier instance).
python scripts/get_data.py --full > /tmp/get_data.log 2>&1
python -m logpulse run data/raw/OpenStack || python -m logpulse run data/sample/OpenStack_2k.log
exec streamlit run app/dashboard.py --server.address=0.0.0.0 --server.port="${PORT:-10000}" \
    --server.headless=true --browser.gatherUsageStats=false
