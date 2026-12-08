"""Components D & E: Result Aggregator + Centralized Deterministic Drain3 Coordinator.

Collects worker-scoped Parquet chunks in strict deterministic (file_index, chunk_id) order,
feeds pre-masked content through a single centralized DrainMiner (guaranteeing bit-for-bit
identical template IDs, frequencies, timestamps, and session sequences vs sequential execution),
and writes into DuckDB via the single writer connection.
"""
from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq

from ... import schema
from .. import reader
from ..drain import DrainMiner
from .models import ChunkResult, ChunkSpec, DatasetPlan

EVENT_COLS = schema.columns("events")
METRIC_COLS = schema.columns("metrics")


def _insert_arrow(con, table_name: str, arrow_table: pa.Table, cols: list[str]) -> int:
    if arrow_table is None or arrow_table.num_rows == 0:
        return 0
    selected = arrow_table.select(cols)
    con.register("_lp_arrow_in", selected)
    try:
        col_sql = ", ".join(cols)
        con.execute(f"INSERT INTO {table_name} ({col_sql}) SELECT {col_sql} FROM _lp_arrow_in")
    finally:
        con.unregister("_lp_arrow_in")
    return selected.num_rows


def aggregate_chunks(
    plan: DatasetPlan,
    expected_chunks: list[ChunkSpec],
    results: list[ChunkResult],
    ctx,
) -> tuple[dict[str, Any], float, float]:
    """Deterministically merge worker Parquet outputs into DuckDB.

    Returns (dataset_profile, drain_seconds, total_aggregation_seconds).
    """
    t_agg0 = time.perf_counter()

    # Verify chunk completeness and absence of duplicate chunk IDs
    expected_ids = [c.chunk_id for c in expected_chunks]
    by_id: dict[int, ChunkResult] = {}
    for r in results:
        if r.chunk_id in by_id:
            raise RuntimeError(f"Duplicate chunk result detected for chunk_id={r.chunk_id}")
        by_id[r.chunk_id] = r
    missing = [cid for cid in expected_ids if cid not in by_id]
    if missing:
        raise RuntimeError(f"Missing chunk results during aggregation: {missing}")

    ordered_results = sorted(results, key=lambda r: (r.file_index, r.chunk_id))

    dcfg = ctx.settings["drain"]
    miner = DrainMiner(dcfg["sim_th"], dcfg["depth"], dcfg["max_children"], pre_masked=True)
    drain_seconds = 0.0

    # Prepare files_info list preserving original file discovery order
    files_info: list[dict[str, Any]] = []
    info_by_rel: dict[str, dict[str, Any]] = {}
    for fp in plan.files:
        entry = {
            "file": fp.rel_path,
            "format": "skipped" if fp.skipped else fp.format_name,
            "lines": 0,
            "events": 0,
            "continuation": 0,
            "skipped": 0,
            "blank": 0,
            "truncated": 0,
            "ts_found": 0,
            "note": fp.skip_note,
        }
        files_info.append(entry)
        info_by_rel[fp.rel_path] = entry

    # Stream one chunk Parquet at a time: bounded memory, deterministic Drain3 order, single DuckDB writer
    for res in ordered_results:
        fi = info_by_rel[res.rel_path]
        fi["lines"] += res.lines
        fi["events"] += res.events
        fi["continuation"] += res.continuation
        fi["skipped"] += res.skipped
        fi["blank"] += res.blank
        fi["truncated"] += res.truncated
        fi["ts_found"] += res.ts_found

        if res.events_path and Path(res.events_path).exists():
            ev_table = pq.read_table(res.events_path)
            if ev_table.num_rows > 0:
                t_d0 = time.perf_counter()
                masked_list = ev_table.column("masked_content").to_pylist()
                tids = [miner.add(m or "") for m in masked_list]
                drain_seconds += time.perf_counter() - t_d0

                # Attach canonical template_id and drop temporary masked_content column
                ev_table = ev_table.append_column("template_id", pa.array(tids, type=pa.string()))
                _insert_arrow(ctx.con, "events", ev_table, EVENT_COLS)

        if res.metrics_path and Path(res.metrics_path).exists():
            met_table = pq.read_table(res.metrics_path)
            if met_table.num_rows > 0:
                _insert_arrow(ctx.con, "metrics", met_table, METRIC_COLS)

    reader._fill_timestamps(ctx)
    reader._build_templates(ctx.con, miner)
    profile = reader._profile(ctx, files_info)
    agg_seconds = time.perf_counter() - t_agg0
    return profile, round(drain_seconds, 4), round(agg_seconds, 4)
