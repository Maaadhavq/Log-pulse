"""Drain3 template mining with masking (report §8: masking + sim_th 0.7 + depth 5 = 0.811 accuracy)."""
from __future__ import annotations

import logging

from drain3 import TemplateMiner
from drain3.masking import LogMasker, MaskingInstruction
from drain3.template_miner_config import TemplateMinerConfig

logging.getLogger("drain3").setLevel(logging.WARNING)

# Order matters: specific shapes first, plain numbers last. All masks are generic (no dataset names).
MASKS = [
    (r"blk_-?\d+", "BLK"),
    (r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", "UUID"),
    (r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?(?![\d.])", "IP"),
    (r"(?<![\w])(?:/[\w.\-]+){2,}/?", "PATH"),
    (r"\b0x[0-9a-fA-F]+\b", "HEX"),
    (r"(?<![A-Za-z0-9])(?=[0-9a-fA-F]*\d)(?=[0-9a-fA-F]*[a-fA-F])[0-9a-fA-F]{8,}(?![A-Za-z0-9])", "HEX"),
    (r"(?<![A-Za-z0-9])[-+]?\d+(?:\.\d+)?(?![A-Za-z0-9])", "NUM"),
]

_SHARED_MASKER = LogMasker([MaskingInstruction(p, m) for p, m in MASKS], mask_prefix="<", mask_suffix=">")


def mask_content(content: str) -> str:
    """Stateless Drain3 regex masking — safe to run in parallel workers with identical output to DrainMiner."""
    return _SHARED_MASKER.mask(content)


class DrainMiner:
    def __init__(self, sim_th: float = 0.7, depth: int = 5, max_children: int = 100, pre_masked: bool = False):
        cfg = TemplateMinerConfig()
        cfg.drain_sim_th = sim_th
        cfg.drain_depth = depth
        cfg.drain_max_children = max_children
        cfg.masking_instructions = [] if pre_masked else [MaskingInstruction(p, m) for p, m in MASKS]
        cfg.mask_prefix = "<"
        cfg.mask_suffix = ">"
        cfg.profiling_enabled = False
        self.tm = TemplateMiner(config=cfg)
        self.pre_masked = pre_masked

    def add(self, content: str) -> str:
        result = self.tm.add_log_message(content)
        return f"T{result['cluster_id']}"

    def templates(self) -> dict[str, str]:
        return {f"T{c.cluster_id}": c.get_template() for c in self.tm.drain.clusters}
