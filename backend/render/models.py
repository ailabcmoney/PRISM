from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class RenderResult:
    output_path: Path
    warnings: list[str] = field(default_factory=list)
