"""Data models for the Parallel Log Processing Engine (PLPE)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class FilePlan:
    path: Path
    rel_path: str
    stem: str
    format_name: str
    csv_header: str | None
    size_bytes: int
    estimated_lines: int
    avg_line_bytes: float
    is_compressed: bool
    is_utf16: bool
    skipped: bool = False
    skip_note: str | None = None
    domain: str = "generic"


@dataclass
class DatasetPlan:
    input_path: Path
    files: list[FilePlan]
    total_bytes: int
    estimated_lines: int
    domains: list[str]
    complexity_score: float
    mode: str  # "sequential" | "parallel"
    workers: int
    chunk_lines: int
    chunk_bytes: int
    reason: str
    cpu_count: int
    available_memory_mb: float | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "input_path": str(self.input_path),
            "n_files": len(self.files),
            "active_files": sum(1 for f in self.files if not f.skipped),
            "skipped_files": sum(1 for f in self.files if f.skipped),
            "total_bytes": self.total_bytes,
            "estimated_lines": self.estimated_lines,
            "domains": self.domains,
            "complexity_score": round(self.complexity_score, 3),
            "mode": self.mode,
            "workers": self.workers,
            "chunk_lines": self.chunk_lines,
            "chunk_bytes": self.chunk_bytes,
            "reason": self.reason,
            "cpu_count": self.cpu_count,
            "available_memory_mb": self.available_memory_mb,
        }


@dataclass
class ChunkSpec:
    chunk_id: int
    file_index: int
    file_path: str
    rel_path: str
    stem: str
    format_name: str
    csv_header: str | None
    byte_start: int
    byte_end: int | None  # None = read until EOF (used for .gz / utf-16 / whole-file chunks)
    start_line_no: int
    is_compressed: bool
    is_utf16: bool
    max_line_chars: int
    file_size: int
    file_mtime_ns: int
    output_dir: str

    def fingerprint(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "rel_path": self.rel_path,
            "format_name": self.format_name,
            "byte_start": self.byte_start,
            "byte_end": self.byte_end,
            "start_line_no": self.start_line_no,
            "file_size": self.file_size,
            "file_mtime_ns": self.file_mtime_ns,
        }

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ChunkResult:
    chunk_id: int
    file_index: int
    rel_path: str
    format_name: str
    events_path: str | None
    metrics_path: str | None
    lines: int
    events: int
    continuation: int
    skipped: int
    blank: int
    truncated: int
    ts_found: int
    parse_seconds: float
    from_checkpoint: bool = False
    retries: int = 0
    worker_pid: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ValidationReport:
    ok: bool
    checks: dict[str, bool] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    validation_seconds: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class PLPEMetrics:
    mode: str
    workers: int
    total_records: int
    total_events: int
    total_chunks: int
    completed_chunks: int
    failed_chunks: int
    retried_chunks: int
    resumed_chunks: int
    analyze_seconds: float
    distribute_seconds: float
    parse_seconds: float
    avg_chunk_parse_seconds: float
    drain_seconds: float
    aggregation_seconds: float
    validation_seconds: float
    total_seconds: float
    records_per_second: float
    peak_memory_mb: float | None
    cpu_utilization_pct: float | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
