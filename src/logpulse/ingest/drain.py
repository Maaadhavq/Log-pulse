"""Drain3 template mining with masking (report §8: masking + sim_th 0.7 + depth 5 = 0.811 accuracy)."""
from __future__ import annotations

import logging

from drain3 import TemplateMiner
from drain3.masking import MaskingInstruction
from drain3.template_miner_config import TemplateMinerConfig

logging.getLogger("drain3").setLevel(logging.WARNING)

MASKS = [
    (r"blk_-?\d+", "BLK"),
    (r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}", "UUID"),
    (r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?::\d+)?(?![\d.])", "IP"),
    (r"\b0x[0-9a-fA-F]+\b", "HEX"),
    (r"\b[0-9a-fA-F]{16,}\b", "HEX"),
    (r"(?<![\w.])[-+]?\d+(?:\.\d+)?(?![\w.])", "NUM"),
]


class DrainMiner:
    def __init__(self, sim_th: float = 0.7, depth: int = 5, max_children: int = 100):
        cfg = TemplateMinerConfig()
        cfg.drain_sim_th = sim_th
        cfg.drain_depth = depth
        cfg.drain_max_children = max_children
        cfg.masking_instructions = [MaskingInstruction(p, m) for p, m in MASKS]
        cfg.mask_prefix = "<"
        cfg.mask_suffix = ">"
        cfg.profiling_enabled = False
        self.tm = TemplateMiner(config=cfg)

    def add(self, content: str) -> str:
        result = self.tm.add_log_message(content)
        return f"T{result['cluster_id']}"

    def templates(self) -> dict[str, str]:
        return {f"T{c.cluster_id}": c.get_template() for c in self.tm.drain.clusters}
