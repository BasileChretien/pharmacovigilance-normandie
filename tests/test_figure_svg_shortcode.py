"""The figure-svg shortcode (assets/filters/figure-svg.lua), run through Quarto.

Renders a minimal project: the shortcode inlines assets/img/figures/<name>.svg, with the
alternative text as its <title>, from a page at the root and one a folder down. Skipped
where Quarto is not installed, except in CI (tests/test_page_meta_filter.py).
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from test_page_meta_filter import _quarto, _run

ROOT = Path(__file__).resolve().parents[1]
SHORTCODE = ROOT / "assets" / "filters" / "figure-svg.lua"

PROJET = "project:\n  type: default\nformat: html\nshortcodes:\n  - figure-svg.lua\n"
SVG = '<?xml version="1.0"?>\n<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10"/></svg>\n'
PAGE = (
    "---\ntitle: Figure\n---\n\n"
    '{{< figure-svg essai-1 alt="Un carré" legende="Un carré noir." >}}\n'
)


def _projet(root: Path, page: str = PAGE) -> Path:
    root.mkdir()
    shutil.copy(SHORTCODE, root / "figure-svg.lua")
    (root / "_quarto.yml").write_text(PROJET, encoding="utf-8")
    figures = root / "assets" / "img" / "figures"
    figures.mkdir(parents=True)
    (figures / "essai-1.svg").write_text(SVG, encoding="utf-8")
    (root / "page.qmd").write_text(page, encoding="utf-8")
    (root / "sous").mkdir()
    (root / "sous" / "page.qmd").write_text(page, encoding="utf-8")
    return root


def _figure(root: Path, page: str) -> str:
    html = (root / page).with_suffix(".html").read_text(encoding="utf-8")
    debut = html.index("<figure")
    return html[debut : html.index("</figure>", debut)]


def test_the_figure_is_inlined_under_an_odd_folder(tmp_path):
    """Under a folder such as C:/Users/Chrétien/, Quarto 1.10 hands Lua the project
    directory in Latin-1, and on Windows its io.open wrapper made the render fail: the
    shortcode finds the SVG from the page's own path, read literally (no %-decoding, no
    cut at #). Seen on Windows; on Linux CI this guards the path logic only."""
    root = _projet(tmp_path / "Basile Chrétien – site #2 %41")
    _run(["render"], root)
    for page in ("page.qmd", "sous/page.qmd"):
        figure = _figure(root, page)
        assert '<title id="figure-essai-1-titre">Un carré</title>' in figure, page
        assert '<rect width="10" height="10"' in figure, page  # Quarto re-serializes it
        assert "<?xml" not in figure, page


def test_a_missing_figure_stops_the_render_and_names_the_file(tmp_path):
    root = _projet(tmp_path / "Chrétien", PAGE.replace("essai-1", "absente-1"))
    result = subprocess.run(
        [_quarto(), "render"],
        cwd=root,
        check=False,  # the failure is the point: asserted below
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=300,
    )
    assert result.returncode != 0
    printed = result.stdout + result.stderr
    assert (
        "figure-svg : assets/img/figures/absente-1.svg illisible : "
        "No such file or directory"  # io.open's reason, without its path:
    ) in printed
    assert "�" not in printed  # on Windows, the path is in the ANSI code page
