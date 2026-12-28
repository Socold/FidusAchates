"""The published figures match the committed results, and the web site built from
the Markdown files is complete and self-contained."""

import re
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urldefrag

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _run(script, *args):
    return subprocess.run([sys.executable, str(ROOT / script), *args], capture_output=True, text=True)


class _Refs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.loads, self.ids, self.scripts = [], [], set(), []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if "id" in a:
            assert a["id"] not in self.ids, f"duplicate id {a['id']}"
            self.ids.add(a["id"])
        if tag == "a":
            self.links.append(a["href"])
        elif tag == "link" and a.get("rel") != "canonical":
            self.loads.append(a["href"])
        elif tag in ("img", "iframe", "source", "video"):
            self.loads.append(a.get("src", ""))
        elif tag == "script":
            self.scripts.append(a.get("type"))


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    out = tmp_path_factory.mktemp("web") / "_site"
    r = _run("site/build.py", "--out", str(out))
    assert r.returncode == 0, r.stderr
    pages = {}
    for p in out.rglob("*.html"):
        pages[p] = _Refs()
        pages[p].feed(p.read_text(encoding="utf-8"))
    return out, pages


def test_committed_figures_match_the_results():
    r = _run("research/figures/build.py", "--check")
    assert r.returncode == 0, r.stderr


def test_internal_links_and_anchors_resolve(site):
    out, pages = site
    for page, refs in pages.items():
        if page.name == "404.html":
            continue
        for href in refs.links + refs.loads:
            if re.match(r"(https?|mailto):", href):
                continue
            path, anchor = urldefrag(href)
            target = (page.parent / path).resolve() if path else page
            if target.is_dir():
                target /= "index.html"
            assert target.exists(), f"{page.relative_to(out)}: {href}"
            if anchor and target.suffix == ".html":
                assert anchor in pages[target].ids, f"{page.relative_to(out)}: {href}"


def test_the_site_loads_nothing_from_elsewhere_and_runs_no_script(site):
    out, pages = site
    for refs in pages.values():
        assert not [x for x in refs.loads if x.startswith(("http:", "//", "data:"))]
        assert set(refs.scripts) <= {"application/ld+json"}
    css = (out / "style.css").read_text(encoding="utf-8")
    assert "url(" not in css and "@import" not in css


def test_every_publication_opens_with_a_one_page_summary(site):
    out, _ = site
    pubs = [*(out / "articles").glob("*/index.html"), out / "report/index.html"]
    assert len(pubs) == len(list((ROOT / "research/articles").glob("*.md"))) + 1
    for p in pubs:
        text = p.read_text(encoding="utf-8")
        assert text.count('class="sheet"') == 1
        assert text.index('class="sheet"') < text.index('id="full"')
        assert "not peer reviewed" in text


def test_a_broken_link_stops_the_build(tmp_path):
    sys.path.insert(0, str(ROOT / "site"))
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("site_build", ROOT / "site/build.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.path.remove(str(ROOT / "site"))
    page = mod.Page("research/README.md", "", {})
    with pytest.raises(mod.BuildError):
        page.inline("[x](articles/none.md)")
    assert "<script>" not in page.blocks("a <script>alert(1)</script>")
