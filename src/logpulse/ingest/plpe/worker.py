"""Component C: Parallel Processing Workers & Fault-Tolerant Process Pool.

Workers execute CPU-bound parsing, regex field/telemetry extraction, and stateless Drain3 pre-masking
in isolated processes, persisting chunk results to worker-scoped Parquet files + atomic JSON checkpoints.
Workers never touch DuckDB and never call LLMs.
"""
from __future__ import annotations

import gzip
import json
import os
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, TimeoutError as FutureTimeout, wait
from concurrent.futures.process import BrokenProcessPool
from pathlib import Path
from typing import Any, Callable

import pyarrow as pa
import pyarrow.parquet as pq

from ..drain import mask_content
from ..fields import extract
from ..formats import GENERIC, generic
from .distributor import CONTINUATION_RE, resolve_format
from .models import ChunkResult, ChunkSpec

EVENTS_ARROW_SCHEMA = pa.schema([
    ("line_no", pa.int64()),
    ("source_file", pa.string()),
    ("ts", pa.timestamp("us")),
    ("service", pa.string()),
    ("host", pa.string()),
    ("level", pa.string()),
    ("component", pa.string()),
    ("masked_content", pa.string()),
    ("message", pa.string()),
    ("session_id", pa.string()),
    ("request_id", pa.string()),
    ("instance_id", pa.string()),
    ("latency_ms", pa.float64()),
    ("status_code", pa.int32()),
    ("level_inferred", pa.bool_()),
])

METRICS_ARROW_SCHEMA = pa.schema([
    ("line_no", pa.int64()),
    ("source_file", pa.string()),
    ("ts", pa.timestamp("us")),
    ("service", pa.string()),
    ("host", pa.string()),
    ("name", pa.string()),
    ("value", pa.float64()),
])


def _checkpoint_paths(output_dir: Path, chunk_id: int) -> tuple[Path, Path, Path]:
    return (
        output_dir / f"chunk_{chunk_id:06d}_events.parquet",
        output_dir / f"chunk_{chunk_id:06d}_metrics.parquet",
        output_dir / f"chunk_{chunk_id:06d}.done.json",
    )


def _try_load_checkpoint(spec: ChunkSpec) -> ChunkResult | None:
    ev_p, met_p, done_p = _checkpoint_paths(Path(spec.output_dir), spec.chunk_id)
    if not done_p.exists():
        return None
    try:
        data = json.loads(done_p.read_text(encoding="utf-8"))
        if data.get("fingerprint") != spec.fingerprint():
            return None
        res_dict = data.get("result") or {}
        if res_dict.get("events_path") and not Path(res_dict["events_path"]).exists():
            return None
        if res_dict.get("metrics_path") and not Path(res_dict["metrics_path"]).exists():
            return None
        res_dict["from_checkpoint"] = True
        return ChunkResult(**res_dict)
    except Exception:
        return None


def _write_parquet_atomic(rows: list[dict[str, Any]], schema: pa.Schema, target: Path) -> str | None:
    if not rows:
        return None
    cols = {field.name: [r.get(field.name) for r in rows] for field in schema}
    table = pa.Table.from_pydict(cols, schema=schema)
    tmp = target.with_suffix(".parquet.tmp")
    pq.write_table(table, tmp, compression="snappy")
    os.replace(tmp, target)
    return str(target)


def _open_text_light(path: Path, is_compressed: bool, is_utf16: bool):
    if is_compressed:
        return gzip.open(path, "rt", encoding="utf-8", errors="replace", newline="")
    if is_utf16:
        return open(path, encoding="utf-16", errors="replace", newline="")
    return open(path, encoding="utf-8", errors="replace", newline="")


def _iter_chunk_lines(spec: ChunkSpec):
    path = Path(spec.file_path)
    if spec.byte_end is None or spec.is_compressed or spec.is_utf16:
        with _open_text_light(path, spec.is_compressed, spec.is_utf16) as f:
            for line_no, raw in enumerate(f, spec.start_line_no):
                yield line_no, raw
        return

    with open(path, "rb") as f:
        f.seek(spec.byte_start)
        pos = spec.byte_start
        line_no = spec.start_line_no
        while pos < spec.byte_end:
            raw_bytes = f.readline()
            if not raw_bytes:
                break
            pos += len(raw_bytes)
            yield line_no, raw_bytes.decode("utf-8", errors="replace")
            line_no += 1


def process_chunk(spec_dict: dict[str, Any]) -> dict[str, Any]:
    """Top-level multiprocessing worker entrypoint (Windows spawn-safe)."""
    spec = ChunkSpec(**spec_dict)
    cached = _try_load_checkpoint(spec)
    if cached is not None:
        return cached.to_dict()

    t0 = time.perf_counter()
    fmt = resolve_format(spec.format_name, spec.csv_header)
    max_chars = spec.max_line_chars
    out_dir = Path(spec.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    events: list[dict[str, Any]] = []
    metrics: list[dict[str, Any]] = []
    last: dict[str, Any] | None = None

    lines_n = 0
    continuation_n = 0
    skipped_n = 0
    blank_n = 0
    truncated_n = 0
    ts_found_n = 0

    for line_no, raw in _iter_chunk_lines(spec):
        line = raw.rstrip("\r\n")
        if not line.strip():
            blank_n += 1
            continue
        lines_n += 1
        if len(line) > max_chars:
            line = line[:max_chars]
            truncated_n += 1
        if "\ufffd" in line and line.count("\ufffd") > 0.3 * len(line):
            skipped_n += 1
            continue
        rec = fmt.parse(line, spec.stem)
        if rec is not None and rec.get("header"):
            skipped_n += 1
            continue
        if rec is None or (fmt is GENERIC and rec["ts"] is None):
            g = rec or generic(line, spec.stem)
            if (g["ts"] is None and last is not None
                    and (fmt is not GENERIC or CONTINUATION_RE.match(line))):
                if len(last["message"]) < max_chars:
                    last["message"] += "\n" + line
                continuation_n += 1
                continue
            rec = g

        fx = extract(line)
        content = (rec["content"] or line)[:2000]
        ev = {
            "line_no": int(line_no),
            "source_file": spec.rel_path,
            "ts": rec["ts"],
            "service": rec["service"] or spec.stem,
            "host": rec.get("host"),
            "level": rec["level"],
            "component": rec.get("component"),
            "masked_content": mask_content(content),
            "message": line,
            "session_id": fx["session_id"],
            "request_id": fx["request_id"],
            "instance_id": fx["instance_id"],
            "latency_ms": fx["latency_ms"],
            "status_code": fx["status_code"],
            "level_inferred": bool(rec.get("level_inferred", False)),
        }
        if rec["ts"] is not None:
            ts_found_n += 1
        for name, value in fx["metrics"]:
            metrics.append({
                "line_no": int(line_no),
                "source_file": spec.rel_path,
                "ts": rec["ts"],
                "service": ev["service"],
                "host": ev["host"],
                "name": name,
                "value": float(value),
            })
        events.append(ev)
        last = ev

    ev_p, met_p, done_p = _checkpoint_paths(out_dir, spec.chunk_id)
    events_path = _write_parquet_atomic(events, EVENTS_ARROW_SCHEMA, ev_p)
    metrics_path = _write_parquet_atomic(metrics, METRICS_ARROW_SCHEMA, met_p)
    elapsed = round(time.perf_counter() - t0, 4)

    result = ChunkResult(
        chunk_id=spec.chunk_id,
        file_index=spec.file_index,
        rel_path=spec.rel_path,
        format_name=spec.format_name,
        events_path=events_path,
        metrics_path=metrics_path,
        lines=lines_n,
        events=len(events),
        continuation=continuation_n,
        skipped=skipped_n,
        blank=blank_n,
        truncated=truncated_n,
        ts_found=ts_found_n,
        parse_seconds=elapsed,
        from_checkpoint=False,
        worker_pid=os.getpid(),
    )

    tmp_done = done_p.with_suffix(".done.json.tmp")
    tmp_done.write_text(json.dumps({"fingerprint": spec.fingerprint(), "result": result.to_dict()}), encoding="utf-8")
    os.replace(tmp_done, done_p)
    return result.to_dict()


def _spawn_guard_needed(worker_fn: Callable) -> bool:
    main_mod = sys.modules.get("__main__")
    fn_mod = getattr(worker_fn, "__module__", "")
    return bool(
        sys.platform == "win32"
        and main_mod is not None
        and fn_mod != "__main__"
        and getattr(main_mod, "__spec__", None) is None
        and hasattr(main_mod, "__file__")
    )


def execute_pool(
    chunks: list[ChunkSpec],
    workers: int,
    cfg: dict[str, Any],
    worker_fn: Callable[[dict[str, Any]], dict[str, Any]] = process_chunk,
) -> tuple[list[ChunkResult], dict[str, int]]:
    """Run chunks with bounded in-flight backpressure, per-chunk timeouts, crash recovery, and retries."""
    if not chunks:
        return [], {"completed": 0, "failed": 0, "retried": 0, "resumed": 0}

    max_retries = max(0, int(cfg.get("max_retries", 2)))
    timeout_s = float(cfg.get("chunk_timeout_s", 120.0))
    max_in_flight = max(workers, workers * max(1, int(cfg.get("max_in_flight_multiplier", 2))))

    completed: dict[int, ChunkResult] = {}
    attempts: dict[int, int] = {c.chunk_id: 0 for c in chunks}
    retried_total = 0
    resumed_total = 0

    # Pre-check checkpoints in the main process to skip already completed chunks immediately
    pending: list[ChunkSpec] = []
    for spec in chunks:
        cached = _try_load_checkpoint(spec)
        if cached is not None:
            completed[spec.chunk_id] = cached
            resumed_total += 1
        else:
            pending.append(spec)

    if not pending:
        ordered = [completed[c.chunk_id] for c in chunks]
        return ordered, {"completed": len(ordered), "failed": 0, "retried": 0, "resumed": resumed_total}

    main_mod = sys.modules.get("__main__")
    guard_active = _spawn_guard_needed(worker_fn)
    saved_main_file = getattr(main_mod, "__file__", None) if guard_active else None
    if guard_active and main_mod is not None:
        delattr(main_mod, "__file__")

    pool: ProcessPoolExecutor | None = ProcessPoolExecutor(max_workers=workers)
    in_flight: dict[Any, tuple[ChunkSpec, float]] = {}

    def _restart_pool() -> ProcessPoolExecutor:
        nonlocal pool
        if pool is not None:
            try:
                pool.shutdown(wait=False, cancel_futures=True)
            except Exception:
                pass
        pool = ProcessPoolExecutor(max_workers=workers)
        return pool

    try:
        while pending or in_flight:
            while pending and len(in_flight) < max_in_flight:
                spec = pending.pop(0)
                attempts[spec.chunk_id] += 1
                try:
                    fut = pool.submit(worker_fn, spec.to_dict())
                except BrokenProcessPool:
                    pool = _restart_pool()
                    fut = pool.submit(worker_fn, spec.to_dict())
                in_flight[fut] = (spec, time.perf_counter())

            if not in_flight:
                break

            done, not_done = wait(in_flight.keys(), timeout=0.25, return_when=FIRST_COMPLETED)

            # Enforce per-chunk timeouts on long-running futures
            now = time.perf_counter()
            for fut in list(not_done):
                spec, started_at = in_flight[fut]
                if now - started_at > timeout_s:
                    del in_flight[fut]
                    fut.cancel()
                    if attempts[spec.chunk_id] <= max_retries:
                        retried_total += 1
                        pending.append(spec)
                        pool = _restart_pool()
                        # Re-queue other interrupted in-flight chunks safely
                        for other_f, (other_spec, _) in list(in_flight.items()):
                            other_f.cancel()
                            pending.append(other_spec)
                        in_flight.clear()
                        break
                    raise TimeoutError(f"Chunk {spec.chunk_id} ({spec.rel_path}) timed out after {timeout_s}s")

            for fut in done:
                if fut not in in_flight:
                    continue
                spec, _ = in_flight.pop(fut)
                try:
                    res_dict = fut.result(timeout=0)
                    res = ChunkResult(**res_dict)
                    res.retries = max(0, attempts[spec.chunk_id] - 1)
                    completed[spec.chunk_id] = res
                except BrokenProcessPool as exc:
                    # Worker crashed violently (e.g., os._exit / segfault): rebuild pool and retry
                    pool = _restart_pool()
                    requeue = [spec]
                    for other_f, (other_spec, _) in list(in_flight.items()):
                        other_f.cancel()
                        requeue.append(other_spec)
                    in_flight.clear()
                    for rq in requeue:
                        if rq.chunk_id in completed:
                            continue
                        if attempts[rq.chunk_id] <= max_retries:
                            retried_total += 1
                            pending.append(rq)
                        else:
                            raise RuntimeError(
                                f"Chunk {rq.chunk_id} ({rq.rel_path}) failed after {max_retries} retries: {exc}"
                            ) from exc
                    break
                except (Exception, FutureTimeout) as exc:
                    if attempts[spec.chunk_id] <= max_retries:
                        retried_total += 1
                        pending.append(spec)
                    else:
                        raise RuntimeError(
                            f"Chunk {spec.chunk_id} ({spec.rel_path}) failed after {max_retries} retries: {exc}"
                        ) from exc
    finally:
        if pool is not None:
            pool.shutdown(wait=True, cancel_futures=True)
        if guard_active and main_mod is not None and saved_main_file is not None:
            main_mod.__file__ = saved_main_file

    missing = [c.chunk_id for c in chunks if c.chunk_id not in completed]
    if missing:
        raise RuntimeError(f"Missing chunk results after pool execution: {missing}")

    ordered = [completed[c.chunk_id] for c in chunks]
    return ordered, {
        "completed": len(ordered),
        "failed": 0,
        "retried": retried_total,
        "resumed": resumed_total,
    }
