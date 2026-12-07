"""Windows, sessions and baseline (CLAUDE.md §4). Built in Day 1 step 3; the skeleton only records that."""
from __future__ import annotations


def build(ctx) -> dict:
    ctx.window_info = {"window_s": ctx.window_s, "n_windows": 0, "baseline_start": None, "baseline_end": None,
                       "note": "windows not built yet (Day 1 step 3)"}
    return ctx.window_info
