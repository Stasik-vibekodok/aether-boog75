"""Build from source without a previous HTML bundle or compiled modules."""
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


@pytest.mark.skipif(not shutil.which("node"), reason="UI compilation requires Node.js")
def test_ui_build_from_sources(tmp_path):
    ui = Path(__file__).resolve().parents[1] / "ui"
    source = tmp_path / "runtime_src"
    shutil.copytree(ui / "runtime_src", source,
                    ignore=shutil.ignore_patterns("build", "__pycache__", "node_modules"))
    (tmp_path / "layouts").mkdir()
    shutil.copyfile(ui / "layouts/boog75.json", tmp_path / "layouts/boog75.json")

    subprocess.run([sys.executable, str(source / "build_runtime.py")],
                   cwd=tmp_path, check=True, timeout=120)
    html = (tmp_path / "index_runtime.html").read_text(encoding="utf-8")
    assert html.count("data:font/woff2;base64,") == 6
    assert '<script data-mod="app">' in html
    assert (source / "build/app.js").is_file()
