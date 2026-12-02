import json
from pathlib import Path

from PIL import Image

from scripts import prepare_bop_assets


def test_prepared_bop_pose_assets_can_be_rebuilt(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(prepare_bop_assets, "DESTINATION", tmp_path)
    # The command writes the proof path relative to ROOT. Keep generation in pytest tmp.
    monkeypatch.setattr(prepare_bop_assets, "write_edge_proof", lambda: None)
    prepare_bop_assets.main()

    packaged = prepare_bop_assets.ROOT / "app/bot/visual_assets/bop"
    manifest = json.loads(
        (prepare_bop_assets.LIBRARY / "approved-assets-2026-11-26.json").read_text(
            encoding="utf-8"
        )
    )
    approved = {
        Path(item["filename"]).stem
        for item in manifest["assets"]
        if item["status"] == "approved" and "/poses/" in item["repository_path"]
    }
    assert {path.stem for path in tmp_path.glob("*.png")} == approved
    assert {path.stem for path in packaged.glob("*.png")} == approved
    for pose in sorted(approved):
        with (
            Image.open(tmp_path / f"{pose}.png") as rebuilt,
            Image.open(packaged / f"{pose}.png") as shipped,
        ):
            assert rebuilt.mode == shipped.mode == "RGBA"
            assert rebuilt.size == shipped.size
            assert rebuilt.getchannel("A").getextrema() == (0, 255)
            assert rebuilt.getpixel((0, 0))[3] == rebuilt.getpixel((rebuilt.width - 1, 0))[3] == 0
            assert rebuilt.tobytes() == shipped.tobytes()


def test_bottom_peek_retains_fingertips_without_part_of_the_source_ledge() -> None:
    path = prepare_bop_assets.DESTINATION / "peek-bottom-up.png"
    with Image.open(path) as image:
        alpha = image.getchannel("A")
        assert alpha.getpixel((320, 525)) == 255
        assert alpha.getpixel((320, 535)) == 0
        assert alpha.getpixel((110, 535)) == alpha.getpixel((520, 535)) == 255
