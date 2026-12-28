#!/usr/bin/env python3
"""Print each publication of the built site to PDF, next to its page.

    python3 site/pdf.py --site _site --chrome google-chrome

Needs a Chromium browser and the Poppler tools. Fails if a summary does not fit on the
first page, or if a PDF is missing its full study.
"""

from __future__ import annotations

import argparse
import re
import shlex
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build as site  # noqa: E402


def render(chrome: list[str], root: Path, url: str, work: Path) -> str:
    """Empty when the PDF is right, otherwise what is wrong with it."""
    out = root / url / site.pdf_name(url)
    profile = work / url.strip("/").replace("/", "-")
    # Same page, with the links between publications pointing to the web site.
    page = work / f"{profile.name}.html"
    page.write_text(re.sub(r'href="(?!https?:|mailto:|#)([^"]*)"', lambda m: f'href="{urljoin(site.SITE + url, m[1])}"',
                           (root / url / "index.html").read_text(encoding="utf-8")), encoding="utf-8")
    for _ in range(2):  # a browser starting under load sometimes gives nothing
        subprocess.run([*chrome, "--headless=new", "--disable-gpu", f"--user-data-dir={profile}", "--no-pdf-header-footer",
                        f"--print-to-pdf={out}", page.as_uri()], capture_output=True, timeout=60)
        if out.exists():
            break
    else:
        return f"{url}: no PDF"
    text = subprocess.run(["pdftotext", "-layout", out, "-"], capture_output=True, text=True, check=True).stdout
    pages = text.split("\f")
    t = site.TEXT[site.lang_of(url)]
    if len(pages) < 3 or t["summary"][-1] not in pages[0] or not pages[1].lstrip().startswith(t["full"]):
        return f"{url}: the summary is not exactly the first page"
    links = subprocess.run(["pdfinfo", "-url", out], capture_output=True, text=True, check=True).stdout
    return f"{url}: a link to a local file" if "file:" in links else ""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--site", default="_site", type=Path)
    ap.add_argument("--chrome", default="google-chrome", help="browser command")
    args = ap.parse_args()
    urls = [u for u in site.sources().values() if not u.endswith("how/")]
    with tempfile.TemporaryDirectory(dir=args.site.resolve().parent, prefix=".pdf-") as work, ThreadPoolExecutor(4) as pool:
        bad = [m for m in pool.map(lambda u: render(shlex.split(args.chrome), args.site.resolve(), u, Path(work)), urls) if m]
    print("\n".join(bad) or f"{len(urls)} PDF files", file=sys.stderr if bad else sys.stdout)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
