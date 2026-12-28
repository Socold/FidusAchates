"""The published figures match the committed results, and the web site built from
the Markdown files is complete and self-contained."""

import base64
import hashlib
import importlib.util
import re
import subprocess
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urldefrag

import pytest

ROOT = Path(__file__).resolve().parents[2]


def site_build():
    spec = importlib.util.spec_from_file_location("site_build", ROOT / "site/build.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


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
            self.scripts.append(a.get("src") or a.get("type"))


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
            if path.endswith(".pdf"):  # printed later by site/pdf.py
                assert path == site_build().pdf_name(str(page.parent.relative_to(out)))
                continue
            target = (page.parent / path).resolve() if path else page
            if target.is_dir():
                target /= "index.html"
            assert target.exists(), f"{page.relative_to(out)}: {href}"
            if anchor and target.suffix == ".html":
                assert anchor in pages[target].ids, f"{page.relative_to(out)}: {href}"


def test_the_site_loads_nothing_from_elsewhere(site):
    out, pages = site
    for refs in pages.values():
        assert not [x for x in refs.loads if x.startswith(("http:", "//", "data:"))]
        assert set(refs.scripts) <= {"application/ld+json", "module"}
    css = (ROOT / "site/style.css").read_text(encoding="utf-8")
    assert "url(" not in css and "@import" not in css
    script = (ROOT / "site/share.js").read_text(encoding="utf-8")
    assert not re.search(r"fetch|XMLHttp|sendBeacon|cookie|localStorage|https?:", script)


def test_each_page_carries_its_own_style_and_allows_nothing_else(site):
    out, pages = site
    for page in pages:
        text = page.read_text(encoding="utf-8")
        assert 'rel="stylesheet"' not in text and "<script src" not in text
        inside = re.findall(r'<style>(.*?)</style>|<script type="module">(.*?)</script>', text, re.S)
        allowed = re.findall(r"'sha256-([^']+)'", text.partition("<title>")[0])
        assert allowed == [base64.b64encode(hashlib.sha256((a or b).encode()).digest()).decode() for a, b in inside]


def _english():
    found = [ROOT / "research/HOW.md", ROOT / "research/report/README.md", *(ROOT / "research/articles").glob("*.md")]
    return [p for p in found if not p.name.endswith(".fr.md")]


def test_every_publication_opens_with_a_summary_in_both_languages(site):
    out, _ = site
    for lang in ("", "fr/"):
        pubs = [*(out / lang / "articles").glob("*/index.html"), out / lang / "report/index.html"]
        assert len(pubs) == len(_english()) - 1
        for p in pubs:
            text = p.read_text(encoding="utf-8")
            assert text.count('class="sheet"') == 1 and text.count('class="share"') == 1
            assert text.index('class="sheet"') < text.index('id="full"')


def _numbers(text):
    text = re.sub(r"\]\([^)]*\)|https?://\S+", "]", text)
    text = re.sub(r"\b([1-9]\d*)[, ](?=\d{3}\b)", r"\1", text)
    return Counter(n.replace(",", ".") for n in re.findall(r"\d+(?:[.,]\d+)?", text))


@pytest.mark.parametrize("path", _english(), ids=lambda p: p.parent.name + "/" + p.stem)
def test_both_languages_give_the_same_numbers_and_no_decoration(path):
    english = path.read_text(encoding="utf-8")
    french = path.with_name(path.stem + ".fr.md").read_text(encoding="utf-8")
    assert _numbers(english) == _numbers(french)
    for text in (english, french):
        assert re.findall(r"^#+|^!\[|^\|", text, re.M) == re.findall(r"^#+|^!\[|^\|", english, re.M)
        assert not re.search("[\u2014\u2013\u2192\u2026\u00b7\u2022\u201c\u201d\u2265\u2264]", text)


def test_a_broken_link_stops_the_build(tmp_path):
    mod = site_build()
    page = mod.Page("research/README.md", "", {})
    with pytest.raises(mod.BuildError):
        page.inline("[x](articles/none.md)")
    assert "<script>" not in page.blocks("a <script>alert(1)</script>")


def test_pages_show_the_month_and_keep_the_day_in_the_metadata(site):
    for lang, name in (("", "December 2026"), ("fr/", "Décembre 2026")):
        page = (site[0] / lang / "articles/2026-12-28-transfer/index.html").read_text(encoding="utf-8")
        text = re.sub(r"<[^>]+>", " ", page.split("<body", 1)[1])
        assert name in text and not re.search(r"\b\d{1,2} (December|décembre) 2026", text)
        assert "2026-12-28" in page


def test_a_dated_line_reads_well_without_its_days(site_build):
    f = site_build.months_only
    assert f("Étude du 21 octobre 2026, rédigée le 28 décembre 2026.", "fr") == "Étude d'octobre 2026, rédigée en décembre 2026."
    assert f("Étude du 20 septembre 2026.", "fr") == "Étude de septembre 2026."
    assert f("4 November 2026, revised on 28 December 2026.", "en") == "November 2026, revised in December 2026."
