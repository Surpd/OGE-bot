from pathlib import Path

from PIL import Image

from scripts import prepare_bop_assets


def test_prepared_bop_pose_assets_can_be_rebuilt(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(prepare_bop_assets, "DESTINATION", tmp_path)
    # The command writes the proof path relative to ROOT. Keep generation in pytest tmp.
    monkeypatch.setattr(prepare_bop_assets, "write_edge_proof", lambda: None)
    prepare_bop_assets.main()

    packaged = prepare_bop_assets.ROOT / "app/bot/visual_assets/bop"
    for pose in prepare_bop_assets.CLEANED_ORIGINALS:
        with (
            Image.open(tmp_path / f"{pose}.png") as rebuilt,
            Image.open(packaged / f"{pose}.png") as shipped,
        ):
            assert rebuilt.mode == shipped.mode == "RGBA"
            assert rebuilt.size == shipped.size
            assert rebuilt.getchannel("A").getextrema() == (0, 255)
            assert rebuilt.getpixel((0, 0))[3] == rebuilt.getpixel((rebuilt.width - 1, 0))[3] == 0
            assert rebuilt.tobytes() == shipped.tobytes()
