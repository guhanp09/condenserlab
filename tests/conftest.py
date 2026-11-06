import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from condenserlab.config import load_design


@pytest.fixture
def cfg():
    return load_design()
