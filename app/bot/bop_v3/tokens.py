"""V3 Arc palette and dimensions shared by static and dynamic cards."""

from dataclasses import dataclass
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / "visual_assets" / "v3"
WIDTH = 1000
W, PAD, BODY = 400, 20, 360
MAX_HEIGHT = 1500  # Telegram limits the sum of the two axes to 10,000 output pixels.
SCALE = WIDTH / W
PALETTE = {
    "paper": "#fffefa", "matte": "#e8e9ed", "ink": "#1b1b20", "muted": "#56555f",
    "line": "#d7d6da", "accent": "#ff6d13", "accent-ink": "#9f3600",
    "other": "#ffb978", "unsolved": "#514f5c", "skip": "#d9d8df", "warm": "#fff1e0",
}


@dataclass(frozen=True)
class ScoreArc:
    diameter: float

    @property
    def radius(self) -> float:
        return self.diameter / 2

    @property
    def stroke(self) -> float:
        return self.diameter * .072
