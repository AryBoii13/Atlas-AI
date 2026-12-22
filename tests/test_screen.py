from pathlib import Path

from PIL import Image

from atlas.actions.windows_os import find_and_open_document
from atlas.config import VoiceConfig
from atlas.vision.screen import image_diff_score
from atlas.voice.stt import LocalListener


def test_image_diff_score_identical_vs_different() -> None:
    black = Image.new("RGB", (200, 100), color=(0, 0, 0))
    white = Image.new("RGB", (200, 100), color=(255, 255, 255))
    assert image_diff_score(black, black) == 0.0
    assert image_diff_score(black, white) > 0.9


def test_find_document_ranks_matching_file(tmp_path: Path) -> None:
    (tmp_path / "cad_gear_specs.md").write_text("Involute gear teeth tolerances", encoding="utf-8")
    (tmp_path / "grocery_list.txt").write_text("milk eggs bread", encoding="utf-8")

    result = find_and_open_document("gear specs", [str(tmp_path)], open_top_match=False)
    assert "cad_gear_specs.md" in result
    assert "grocery_list.txt" not in result


def test_wake_word_stripping() -> None:
    listener = LocalListener(VoiceConfig(wake_word="atlas"))
    assert listener.strip_wake_word("Atlas, open Blender") == (True, "open Blender")
    assert listener.strip_wake_word("hey atlas play lo-fi") == (True, "play lo-fi")
    assert listener.strip_wake_word("what time is it") == (False, "what time is it")
