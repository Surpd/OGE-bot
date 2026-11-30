from pathlib import Path

from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

HERE = Path(__file__).parent
SOURCE = HERE.parent / "fonts"
DEST = HERE / "fonts"
DEST.mkdir(exist_ok=True)
for family, weight in (("Oswald", 650), ("Onest", 500), ("Onest", 700)):
    with TTFont(SOURCE / f"{family}.ttf", recalcTimestamp=False) as font:
        instantiateVariableFont(font, {"wght": weight}, inplace=True)
        font.save(DEST / f"{family}-{weight}.ttf")
