"""Component A: Dataset Analyzer — O(1)/bounded inspection + dynamic worker & chunk allocation."""
from __future__ import annotations

import math
from pathlib import Path

from ... import sysinfo
from .. import reader
from .models import DatasetPlan, FilePlan

DOMAIN_COMPLEXITY = {
    "hdfs": 1.0,
    "bgl": 1.05,
    "syslog": 1.1,
    "openstack": 1.25,
    "csv": 1.3,
    "jsonl": 1.35,
    "generic": 1.45,
}

DOMAIN_LABEL = {
    "hdfs": "HDFS",
    "openstack": "OpenStack",
    "bgl": "BGL",
    "syslog": "Linux/Syslog",
    "jsonl": "JSONL",
    "csv": "CSV",
    "generic": "Generic",
}


def _sample_stats(path: Path, sniff_lines: int) -> tuple[float, int, str | None]:
    """Read at most `sniff_lines` lines to estimate average bytes/line and grab CSV header if any."""
    total_bytes = 0
    count = 0
    first_non_empty: str | None = None
    with reader._open_text(path) as f:
        for raw in f:
            total_bytes += len(raw.encode("utf-8", errors="replace"))
            s = raw.rstrip("\r\n")
            if s.strip():
                if first_non_empty is None:
                    first_non_empty = s
                count += 1
            if count >= sniff_lines:
                break
    avg = (total_bytes / count) if count else 180.0
    return max(24.0, avg), count, first_non_empty


def analyze_dataset(path: Path, settings: dict, workers_override: int | None = None) -> DatasetPlan:
    """Inspect files without loading them into memory; choose sequential vs parallel mode, workers, and chunk size."""
    path = Path(path)
    ingest_cfg = settings.get("ingest") or {}
    pcfg = settings.get("parallel") or {}
    sniff_lines = int(ingest_cfg.get("sniff_lines", 200))
    root = path if path.is_dir() else path.parent

    file_plans: list[FilePlan] = []
    domains: list[str] = []
    total_bytes = 0
    estimated_lines = 0
    weighted_complexity = 0.0

    for fp in reader.list_files(path) if path.exists() else []:
        rel = fp.name if path.is_file() else fp.relative_to(root).as_posix()
        stem = reader._stem(fp)
        is_gz = fp.suffix.lower() == ".gz"

        if fp.name.endswith(reader.COMPANION_SUFFIXES) or fp.suffix.lower() in reader.SKIP_SUFFIXES:
            file_plans.append(FilePlan(fp, rel, stem, "skipped", None, 0, 0, 0.0, is_gz, False, True, "not a log file"))
            continue
        if reader.LABEL_NAME_RE.search(fp.name):
            file_plans.append(FilePlan(fp, rel, stem, "skipped", None, 0, 0, 0.0, is_gz, False, True,
                                       "label file: evaluation only, never analysed"))
            continue
        try:
            size = fp.stat().st_size
        except OSError as e:
            file_plans.append(FilePlan(fp, rel, stem, "skipped", None, 0, 0, 0.0, is_gz, False, True, f"unreadable: {e}"))
            continue
        if size == 0:
            file_plans.append(FilePlan(fp, rel, stem, "skipped", None, 0, 0, 0.0, is_gz, False, True, "empty file"))
            continue
        try:
            head = reader._head_bytes(fp)
            is_utf16 = reader._is_utf16(head)
            if not is_utf16 and b"\x00" in head:
                file_plans.append(FilePlan(fp, rel, stem, "skipped", None, size, 0, 0.0, is_gz, False, True, "binary file"))
                continue
            fmt = reader.sniff(fp, sniff_lines)
            avg_b, sample_n, first_line = _sample_stats(fp, sniff_lines)
        except OSError as e:
            file_plans.append(FilePlan(fp, rel, stem, "skipped", None, size, 0, 0.0, is_gz, False, True, f"unreadable: {e}"))
            continue

        # For gzip files, uncompressed size is typically ~4-6x compressed size
        effective_bytes = size * 5 if is_gz else size
        est_lines = sample_n if sample_n < sniff_lines else max(sample_n, int(math.ceil(effective_bytes / avg_b)))
        dom = DOMAIN_LABEL.get(fmt.name, fmt.name)
        if dom not in domains:
            domains.append(dom)

        csv_hdr = first_line if fmt.name == "csv" else None
        file_plans.append(FilePlan(
            path=fp, rel_path=rel, stem=stem, format_name=fmt.name, csv_header=csv_hdr,
            size_bytes=size, estimated_lines=est_lines, avg_line_bytes=avg_b,
            is_compressed=is_gz, is_utf16=is_utf16, skipped=False, domain=dom,
        ))
        total_bytes += effective_bytes
        estimated_lines += est_lines
        weighted_complexity += est_lines * DOMAIN_COMPLEXITY.get(fmt.name, 1.2)

    complexity = (weighted_complexity / estimated_lines) if estimated_lines else 1.0
    cpus = sysinfo.cpu_count()
    avail_mem = sysinfo.available_memory_mb()

    enabled = bool(pcfg.get("enabled", True))
    min_workers = max(1, int(pcfg.get("min_workers", 1)))
    cfg_max_workers = int(pcfg.get("max_workers") or max(1, cpus - 1))
    max_workers = max(min_workers, min(cfg_max_workers, cpus))
    min_bytes = int(pcfg.get("min_bytes_for_parallel", 2_097_152))
    min_lines = int(pcfg.get("min_lines_for_parallel", 5_000))
    cfg_chunk_lines = max(10, int(pcfg.get("chunk_lines", 50_000)))
    max_chunk_bytes = max(2_048, int(pcfg.get("max_chunk_bytes", 16_777_216)))
    mem_budget_mb = max(128.0, float(pcfg.get("memory_budget_mb", 1024)))
    if avail_mem is not None:
        mem_budget_mb = min(mem_budget_mb, max(128.0, avail_mem * 0.5))

    explicit = workers_override if workers_override is not None else pcfg.get("workers")
    active_files = [f for f in file_plans if not f.skipped]

    if not active_files:
        return DatasetPlan(path, file_plans, 0, 0, domains, complexity, "sequential", 1,
                           cfg_chunk_lines, max_chunk_bytes, "no active log files", cpus, avail_mem)

    if not enabled and workers_override is None:
        return DatasetPlan(path, file_plans, total_bytes, estimated_lines, domains, complexity, "sequential", 1,
                           cfg_chunk_lines, max_chunk_bytes, "parallel engine disabled in settings", cpus, avail_mem)

    if explicit is not None:
        req = max(1, int(explicit))
        if req <= 1:
            return DatasetPlan(path, file_plans, total_bytes, estimated_lines, domains, complexity, "sequential", 1,
                               cfg_chunk_lines, max_chunk_bytes, "explicit workers=1 (sequential)", cpus, avail_mem)
        workers = min(req, max(req, cpus))
        # Ensure at least `workers` chunks when explicit workers > 1 is requested (useful for tests & benchmarks)
        chunk_lines = max(10, min(cfg_chunk_lines, max(10, math.ceil(estimated_lines / max(workers * 2, 1)))))
        avg_line = max(48.0, total_bytes / max(1, estimated_lines))
        chunk_bytes = max(2_048, min(max_chunk_bytes, int(chunk_lines * avg_line)))
        return DatasetPlan(path, file_plans, total_bytes, estimated_lines, domains, complexity, "parallel", workers,
                           chunk_lines, chunk_bytes, f"explicit workers={workers}", cpus, avail_mem)

    # Small dataset fast path: avoid process-spawn overhead when sequential is faster
    if total_bytes < min_bytes and estimated_lines < min_lines:
        return DatasetPlan(path, file_plans, total_bytes, estimated_lines, domains, complexity, "sequential", 1,
                           cfg_chunk_lines, max_chunk_bytes,
                           f"small dataset ({estimated_lines:,} est. lines, {total_bytes / 1024:.0f} KB < threshold)",
                           cpus, avail_mem)

    # Adaptive worker allocation based on CPU, memory budget (~120 MB/worker), and workload size
    mem_capped_workers = max(1, int(mem_budget_mb // 120.0))
    # Aim for >= 2 chunks per worker for good load balancing
    size_capped_workers = max(1, int(math.ceil((estimated_lines * complexity) / max(5_000, cfg_chunk_lines * 0.6))))
    workers = max(min_workers, min(max_workers, mem_capped_workers, size_capped_workers, max(1, cpus - 1)))

    # If only 1 non-seekable file exists, more than 1 worker cannot split it
    splittable = sum(1 for f in active_files if not f.is_compressed and not f.is_utf16)
    if splittable == 0:
        workers = min(workers, len(active_files))

    if workers <= 1:
        return DatasetPlan(path, file_plans, total_bytes, estimated_lines, domains, complexity, "sequential", 1,
                           cfg_chunk_lines, max_chunk_bytes, "adaptive allocation chose 1 worker", cpus, avail_mem)

    # Memory-aware chunk sizing: cap chunk memory so (workers * 2 in-flight chunks) stay well within budget
    max_mb_per_chunk = max(2.0, mem_budget_mb / max(4.0, workers * 4.0))
    avg_line = max(48.0, total_bytes / max(1, estimated_lines))
    mem_chunk_bytes = int(max_mb_per_chunk * 1024 * 1024 / 4.0)  # ~4x Python object expansion factor
    target_chunk_bytes = max(262_144, min(max_chunk_bytes, mem_chunk_bytes, int(cfg_chunk_lines * avg_line)))
    # Ensure at least 2 chunks per worker for balanced parallel scheduling
    balanced_bytes = max(65_536, int(math.ceil(total_bytes / max(workers * 2, 1))))
    chunk_bytes = min(target_chunk_bytes, balanced_bytes) if total_bytes > 0 else target_chunk_bytes
    chunk_lines = max(500, int(chunk_bytes / avg_line))

    reason = (f"adaptive: {workers} workers (CPUs={cpus}, availRAM={avail_mem} MB, "
              f"est_lines={estimated_lines:,}, complexity={complexity:.2f})")
    return DatasetPlan(path, file_plans, total_bytes, estimated_lines, domains, complexity, "parallel", workers,
                       chunk_lines, chunk_bytes, reason, cpus, avail_mem)
