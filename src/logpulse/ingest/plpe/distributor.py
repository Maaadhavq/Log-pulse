"""Component B: Chunk Distributor — splits datasets into exact, multiline-safe chunks with stable line numbers."""
from __future__ import annotations

from pathlib import Path
import re

from ..formats import GENERIC, KNOWN, Format, csv_format, generic
from .models import ChunkSpec, DatasetPlan, FilePlan

SCAN_BLOCK = 1024 * 1024  # 1 MB streaming binary scan block
CONTINUATION_RE = re.compile(r"^(\s+\S|at\s|Caused by:|\.\.\.\s*\d+\s+more|Traceback \(|\s*File \")")


def resolve_format(format_name: str, csv_header: str | None) -> Format:
    for f in KNOWN:
        if f.name == format_name:
            return f
    if format_name == "csv" and csv_header:
        c = csv_format(csv_header)
        if c is not None:
            return c
    return GENERIC


def _is_continuation(line: str, fmt: Format) -> bool:
    """Mirror reader.py's exact continuation rule so chunk splits never separate stack traces from their parent event."""
    if not line.strip():
        return True
    rec = fmt.parse(line, "chunk")
    if rec is not None and rec.get("header"):
        return False
    if rec is None or (fmt is GENERIC and rec["ts"] is None):
        g = rec or generic(line, "chunk")
        if g["ts"] is None and (fmt is not GENERIC or CONTINUATION_RE.match(line)):
            return True
    return False


def _split_seekable_file(fp: FilePlan, file_index: int, chunk_bytes: int, max_line_chars: int,
                         output_dir: Path, next_chunk_id: int) -> list[ChunkSpec]:
    """Compute exact (byte_start, byte_end, start_line_no) spans using bounded streaming I/O."""
    stat = fp.path.stat()
    file_size = stat.st_size
    mtime_ns = stat.st_mtime_ns

    if file_size <= chunk_bytes:
        return [ChunkSpec(
            chunk_id=next_chunk_id, file_index=file_index, file_path=str(fp.path),
            rel_path=fp.rel_path, stem=fp.stem, format_name=fp.format_name,
            csv_header=fp.csv_header, byte_start=0, byte_end=file_size,
            start_line_no=1, is_compressed=False, is_utf16=False,
            max_line_chars=max_line_chars, file_size=file_size,
            file_mtime_ns=mtime_ns, output_dir=str(output_dir),
        )]

    fmt = resolve_format(fp.format_name, fp.csv_header)
    specs: list[ChunkSpec] = []
    cid = next_chunk_id

    with open(fp.path, "rb") as f:
        chunk_start = 0
        chunk_start_line = 1
        cur_pos = 0
        cur_line = 1  # 1-based line number of the line starting at cur_pos

        while cur_pos < file_size:
            target = min(file_size, chunk_start + chunk_bytes)
            # Fast-forward in 1 MB binary blocks counting newlines until reaching `target`
            while cur_pos < target:
                to_read = min(SCAN_BLOCK, target - cur_pos)
                buf = f.read(to_read)
                if not buf:
                    break
                cur_line += buf.count(b"\n")
                cur_pos += len(buf)

            if cur_pos >= file_size:
                specs.append(ChunkSpec(
                    chunk_id=cid, file_index=file_index, file_path=str(fp.path),
                    rel_path=fp.rel_path, stem=fp.stem, format_name=fp.format_name,
                    csv_header=fp.csv_header, byte_start=chunk_start, byte_end=file_size,
                    start_line_no=chunk_start_line, is_compressed=False, is_utf16=False,
                    max_line_chars=max_line_chars, file_size=file_size,
                    file_mtime_ns=mtime_ns, output_dir=str(output_dir),
                ))
                cid += 1
                break

            # Finish the line straddling `target` (if we did not land right after a '\n')
            if cur_pos > 0:
                f.seek(cur_pos - 1)
                prev_byte = f.read(1)
                if prev_byte != b"\n":
                    rest = f.readline()
                    cur_pos += len(rest)
                    if rest.endswith(b"\n"):
                        cur_line += 1

            # Advance past any continuation/blank lines so the next chunk always starts on a fresh record
            while cur_pos < file_size:
                pos_before = cur_pos
                raw = f.readline()
                if not raw:
                    break
                line_text = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                if _is_continuation(line_text, fmt):
                    cur_pos += len(raw)
                    if raw.endswith(b"\n"):
                        cur_line += 1
                else:
                    # Rewind to the start of this fresh record for the next chunk
                    f.seek(pos_before)
                    cur_pos = pos_before
                    break

            specs.append(ChunkSpec(
                chunk_id=cid, file_index=file_index, file_path=str(fp.path),
                rel_path=fp.rel_path, stem=fp.stem, format_name=fp.format_name,
                csv_header=fp.csv_header, byte_start=chunk_start, byte_end=cur_pos,
                start_line_no=chunk_start_line, is_compressed=False, is_utf16=False,
                max_line_chars=max_line_chars, file_size=file_size,
                file_mtime_ns=mtime_ns, output_dir=str(output_dir),
            ))
            cid += 1
            chunk_start = cur_pos
            chunk_start_line = cur_line

    return specs


def distribute_chunks(plan: DatasetPlan, output_dir: Path, max_line_chars: int = 20_000) -> list[ChunkSpec]:
    """Produce an ordered list of non-overlapping, multiline-safe ChunkSpecs covering every active file."""
    output_dir.mkdir(parents=True, exist_ok=True)
    chunks: list[ChunkSpec] = []
    next_id = 0

    for f_idx, fp in enumerate(plan.files):
        if fp.skipped:
            continue
        stat = fp.path.stat()
        if fp.is_compressed or fp.is_utf16:
            chunks.append(ChunkSpec(
                chunk_id=next_id, file_index=f_idx, file_path=str(fp.path),
                rel_path=fp.rel_path, stem=fp.stem, format_name=fp.format_name,
                csv_header=fp.csv_header, byte_start=0, byte_end=None,
                start_line_no=1, is_compressed=fp.is_compressed, is_utf16=fp.is_utf16,
                max_line_chars=max_line_chars, file_size=stat.st_size,
                file_mtime_ns=stat.st_mtime_ns, output_dir=str(output_dir),
            ))
            next_id += 1
        else:
            file_chunks = _split_seekable_file(fp, f_idx, plan.chunk_bytes, max_line_chars, output_dir, next_id)
            chunks.extend(file_chunks)
            next_id += len(file_chunks)

    return chunks
