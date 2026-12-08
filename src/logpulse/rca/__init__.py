"""Root cause diagnosis (Aarthi's contribution): domain rules, investigator, prevention measures and report export.

LogPulse feeds it from the Correlation agent through `rca.bridge`: every incident gets a diagnosis (what kind of
failure, with a confidence level, matched rules, evidence lines and prevention measures) next to the earliest-component
root cause that correlate.py already finds.
"""
from .bridge import diagnose, log_family, report_from_db, run_report
from .investigator import UNKNOWN_ROOT_CAUSE, investigate_incident

__all__ = ["UNKNOWN_ROOT_CAUSE", "diagnose", "investigate_incident", "log_family", "report_from_db", "run_report"]
