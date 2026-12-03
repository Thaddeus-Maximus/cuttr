from pathlib import Path

import pytest

from cuttr.api import Cuttr


@pytest.fixture
def root(tmp_path: Path) -> Path:
    (tmp_path / "cuttr.yaml").write_text("unit: lb\n", encoding="utf-8")
    (tmp_path / "sheets").mkdir()
    return tmp_path


@pytest.fixture
def farm(root):
    return Cuttr(root)
