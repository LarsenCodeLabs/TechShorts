from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from techshorts.domain import Category


class StyleBibleError(RuntimeError):
    pass


CATEGORY_MOTIFS: dict[Category, str] = {
    Category.TECH_HISTORY: (
        "Archival solid-state hardware: retro CRT chassis, tape reels, mechanical keyboard "
        "matrices, magnetic core storage, vacuum tube grids."
    ),
    Category.PROGRAMMING: (
        "Massive layered logic systems: volumetric class nodes, compiler pipelines, array "
        "stacks, abstract monospaced buffers, execution trees."
    ),
    Category.WEB_DEVELOPMENT: (
        "Translucent browser viewport wireframes, structural DOM lattices, responsive grid "
        "blocks, layout box hierarchies, cyan packet traces."
    ),
    Category.WEB_DESIGN: (
        "Precise viewport frames, modular layout grids, snapping typographic placeholder bars, "
        "responsive component geometry, and spacing systems."
    ),
    Category.ARTIFICIAL_INTELLIGENCE: (
        "High-dimensional vectors, tensor arrays, neural compute lattices, synapse pathways, "
        "model-weight grids, and compute chip arrays."
    ),
    Category.TECH_FACTS: (
        "One iconic engineered object represented as technical glass, with schematic tracer "
        "lines revealing the surprising mechanism."
    ),
}


@dataclass(frozen=True)
class StyleBible:
    path: Path
    content: str
    sha256: str

    @classmethod
    def load(cls, path: Path) -> StyleBible:
        resolved = path.resolve()
        if not resolved.is_file():
            raise StyleBibleError(f"Style Bible not found: {resolved}")
        content = resolved.read_text(encoding="utf-8").strip()
        required = ("The Navy Void", "Luminous Blueprint Grid Plane", "Negative Constraints")
        missing = [section for section in required if section.casefold() not in content.casefold()]
        if missing:
            raise StyleBibleError(f"Style Bible is missing required sections: {', '.join(missing)}")
        return cls(
            path=resolved, content=content, sha256=hashlib.sha256(content.encode()).hexdigest()
        )

    def prompt_context(self, category: Category) -> str:
        return (
            f"ACTIVE STYLE BIBLE (sha256 {self.sha256[:12]}):\n{self.content}\n\n"
            f"CATEGORY MOTIF:\n{CATEGORY_MOTIFS[category]}\n\n"
            "The video is one continuous 12-second portrait 9:16 shot. Extend the documented "
            "resolve hold to the final 2 seconds (10.0-12.0). Keep the lower caption zone clear "
            "throughout and the upper 40% clear during the final hold. Do not render legible text."
        )
