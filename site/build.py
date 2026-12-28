#!/usr/bin/env python3
"""Build the research web site from the Markdown files of the repository.

    python3 site/build.py --out _site

The Markdown under `research/` is the only source: nothing is written twice.
Standard library only. The site loads nothing from another host and runs no
script. The build fails on a link to a file that does not exist.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "research" / "figures"))
import build as figures  # noqa: E402

REPO = "https://github.com/Socold/FidusAchates"
SITE = "https://socold.github.io/FidusAchates/"
AUTHOR = "Socold"
LICENCE = "https://polyformproject.org/licenses/noncommercial/1.0.0"
REPORT = "research/report/README.md"
SUMMARY = "One-page summary"


class BuildError(Exception):
    pass


def sources() -> dict[str, str]:
    """Repository path of each published Markdown file, and its folder on the site."""
    pages = {REPORT: "report/", "research/EVALUATION-PROTOCOL.md": "method/",
             "research/DATA-DICTIONARY.md": "data/", "research/OPEN-SCIENCE.md": "open-science/",
             "research/TRACE-FORMAT.md": "trace-format/", "research/TIMELINE.md": "timeline/"}
    for p in sorted((ROOT / "research/articles").glob("*.md")):
        pages[f"research/articles/{p.name}"] = f"articles/{p.stem}/"
    for p in sorted((ROOT / "research/results").glob("*/README.md")):
        pages[f"research/results/{p.parent.name}/README.md"] = f"results/{p.parent.name}/"
    return pages


# --- Markdown ---------------------------------------------------------------------

def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", re.sub(r"<[^>]+>|&\w+;", "", text).lower()).strip("-")


class Page:
    """Converts one Markdown file. Covers what the repository uses, no more."""

    def __init__(self, src: str, url: str, pages: dict[str, str]):
        self.src, self.url, self.pages = src, url, pages
        self.toc: list[tuple[int, str, str]] = []
        self.figures: list[str] = []

    def up(self, target: str) -> str:
        return os.path.relpath(target or ".", self.url or ".") + ("/" if target.endswith("/") or not target else "")

    def link(self, href: str) -> str:
        if re.match(r"(https?:|mailto:|#)", href):
            return href
        path, _, anchor = href.partition("#")
        repo = os.path.normpath(os.path.join(os.path.dirname(self.src), path))
        if repo.startswith("..") or not (ROOT / repo).exists():
            raise BuildError(f"{self.src}: broken link {href}")
        for cand in (repo, f"{repo}/README.md"):
            if cand in self.pages:
                return self.up(self.pages[cand]) + (f"#{anchor}" if anchor else "")
        kind = "tree" if (ROOT / repo).is_dir() else "blob"
        return f"{REPO}/{kind}/main/{repo}" + (f"#{anchor}" if anchor else "")

    def inline(self, text: str) -> str:
        kept: list[str] = []

        def keep(s: str) -> str:
            kept.append(s)
            return f"\x00{len(kept) - 1}\x00"

        text = re.sub(r"`([^`]+)`", lambda m: keep(f"<code>{html.escape(m[1], quote=False)}</code>"), text)
        text = re.sub(r"<(https?://[^>\s]+)>", lambda m: keep(f'<a href="{html.escape(m[1])}">{html.escape(m[1])}</a>'), text)
        text = html.escape(text, quote=False)
        text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)",
                      lambda m: keep(f'<a href="{html.escape(self.link(html.unescape(m[2])))}">') + m[1] + keep("</a>"), text)
        text = re.sub(r"(?<![\"\w/=])(https?://[^\s<>()\x00]+[^\s<>().,;:\x00])", lambda m: keep(f'<a href="{m[1]}">{m[1]}</a>'), text)
        text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text, flags=re.S)
        text = re.sub(r"(?<![\w*])\*(?=\S)(.+?)(?<=\S)\*(?![\w*])", r"<em>\1</em>", text, flags=re.S)
        text = re.sub(r"(\d) %", "\\1\u00a0%", text)
        while "\x00" in text:
            text = re.sub(r"\x00(\d+)\x00", lambda m: kept[int(m[1])], text)
        return text

    def figure(self, alt: str, href: str, caption: str) -> str:
        repo = os.path.normpath(os.path.join(os.path.dirname(self.src), href))
        path = ROOT / repo
        if not path.exists():
            raise BuildError(f"{self.src}: missing figure {href}")
        self.figures.append(path.stem)
        svg = re.sub(r"<style>.*?</style>", "", path.read_text(encoding="utf-8"), flags=re.S)
        svg = re.sub(r'aria-label="[^"]*"', f'aria-label="{html.escape(alt)}"', svg, count=1)
        cap = f"<figcaption>{caption}</figcaption>" if caption else ""
        return f'<figure><div class="plot">{svg}</div>{cap}</figure>'

    def table(self, rows: list[list[str]]) -> str:
        head = "".join(f'<th scope="col">{self.inline(c)}</th>' for c in rows[0])
        body = "".join("<tr>" + "".join(f"<td>{self.inline(c)}</td>" for c in r) + "</tr>" for r in rows[1:])
        return f'<div class="wide" tabindex="0"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'

    def blocks(self, text: str) -> str:
        lines, out, i = text.strip("\n").split("\n"), [], 0
        item = re.compile(r"(\s*)([-*]|\d+\.)\s+(.*)")
        special = re.compile(r"(#{1,6} |```|\||>|!\[|---+$|\s*([-*]|\d+\.)\s)")
        while i < len(lines):
            line = lines[i]
            if not line.strip():
                i += 1
            elif line.startswith("```"):
                j = i + 1
                while j < len(lines) and not lines[j].startswith("```"):
                    j += 1
                out.append(f'<pre tabindex="0"><code>{html.escape(chr(10).join(lines[i + 1:j]), quote=False)}</code></pre>')
                i = j + 1
            elif line.startswith("    "):
                j = i
                while j < len(lines) and (lines[j].startswith("    ") or not lines[j].strip()):
                    j += 1
                code = "\n".join(x[4:] for x in lines[i:j]).rstrip()
                out.append(f'<pre tabindex="0"><code>{html.escape(code, quote=False)}</code></pre>')
                i = j
            elif m := re.match(r"(#{1,6}) (.*)", line):
                level, body = len(m[1]), self.inline(m[2])
                ident = slugify(body)
                self.toc.append((level, ident, body))
                out.append(f'<h{level} id="{ident}">{body}</h{level}>')
                i += 1
            elif re.match(r"---+$", line):
                i += 1
            elif line.startswith("|"):
                rows = []
                while i < len(lines) and lines[i].startswith("|"):
                    cells = [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", lines[i].strip().strip("|"))]
                    if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                        rows.append(cells)
                    i += 1
                out.append(self.table(rows))
            elif line.startswith(">"):
                j = i
                while j < len(lines) and lines[j].startswith(">"):
                    j += 1
                out.append("<blockquote>" + self.blocks("\n".join(re.sub(r"^> ?", "", x) for x in lines[i:j])) + "</blockquote>")
                i = j
            elif m := re.match(r"!\[([^\]]*)\]\(([^)]+)\)$", line):
                j, cap = i + 1, []
                while j < len(lines) and not lines[j].strip():
                    j += 1
                if j < len(lines) and lines[j].startswith("*Figure "):
                    while j < len(lines) and lines[j].strip():
                        cap.append(lines[j])
                        j += 1
                    i = j
                else:
                    i += 1
                caption = self.inline(" ".join(cap).strip("*"))
                out.append(self.figure(m[1], m[2], re.sub(r"^(Figure \d+\.)", r"<strong>\1</strong>", caption)))
            elif m := item.match(line):
                indent, ordered = len(m[1]), m[2][0].isdigit()
                items, loose = [], False
                while i < len(lines):
                    m = item.match(lines[i])
                    if m and len(m[1]) == indent and m[2][0].isdigit() == ordered:
                        items.append([m[3]])
                        i += 1
                    elif items and lines[i].strip() and (lines[i].startswith(" " * (indent + 2)) or not special.match(lines[i])) \
                            and not (loose and not lines[i].startswith(" ")):
                        items[-1].append(lines[i][indent + 2:] if lines[i].startswith(" " * (indent + 2)) else lines[i])
                        i += 1
                        loose = False
                    elif not lines[i].strip() and i + 1 < len(lines) and (item.match(lines[i + 1]) or lines[i + 1].startswith("  ")):
                        i += 1
                        loose = True
                    else:
                        break
                tag = "ol" if ordered else "ul"
                out.append(f"<{tag}>" + "".join("<li>" + self.item(x) + "</li>" for x in items) + f"</{tag}>")
            else:
                j = i + 1
                while j < len(lines) and lines[j].strip() and not special.match(lines[j]):
                    j += 1
                out.append(f"<p>{self.inline(chr(10).join(lines[i:j]))}</p>")
                i = j
        return "\n".join(out)

    def item(self, lines: list[str]) -> str:
        cut = next((n for n, x in enumerate(lines) if n and re.match(r"\s*([-*]|\d+\.)\s", x)), len(lines))
        head = self.inline("\n".join(x.strip() for x in lines[:cut]))
        return head + (self.blocks("\n".join(lines[cut:])) if cut < len(lines) else "")


# --- pages ------------------------------------------------------------------------

def parse(src: str) -> dict:
    """Title, byline, date, one-page summary and body of a publication."""
    text = (ROOT / src).read_text(encoding="utf-8")
    m = re.match(r"# ([^\n]+)\n+(?:\*(?!\*)(.+?)\*\n)?", text, re.S)
    title, by = m[1], (m[2] or "")
    dates = [dt.datetime.strptime(x, "%d %B %Y").date() for x in re.findall(r"\d{1,2} [A-Z][a-z]+ 20\d\d", by)]
    study, last = (dates[0], dates[-1]) if dates else (None, None)
    # "Study of A, written up on B" was published on B; "First published on A" on A.
    published = study if "First published" in by else last
    body, summary = text[m.end():], {}
    if f"## {SUMMARY}" in body:
        _, _, rest = body.partition(f"## {SUMMARY}\n")
        cut = rest.index("\n## ")
        first, *parts = re.split(r"\n### ", rest[:cut])
        summary = {"kpi": first.strip()}
        for part in parts:
            name, _, content = part.partition("\n")
            summary[name.strip()] = content.strip()
        body = rest[cut:]
    return {"title": title, "by": by, "date": study, "published": published, "last": last, "summary": summary, "body": body}


def plain(md: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[*`]|\[([^\]]+)\]\([^)]+\)", r"\1", md)).strip()


NAV = (("", "Publications"), ("report/", "Report"), ("timeline/", "Timeline"), ("method/", "Method"), ("data/", "Data"), ("open-science/", "Open science"))


def shell(url: str, title: str, desc: str, main: str, extra: str = "", cls: str = "") -> str:
    def up(t: str) -> str:
        return os.path.relpath(t or ".", url or ".") + ("/" if not t or t.endswith("/") else "")

    nav = "".join(f'<a href="{up(t)}"{" aria-current=page" if t == url else ""}>{n}</a>' for t, n in NAV)
    full = title if title.startswith("FidusAchates") else f"{title} · FidusAchates"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'self'; img-src 'self'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<meta name="color-scheme" content="light dark">
<title>{html.escape(full)}</title>
<meta name="description" content="{html.escape(desc)}">
<link rel="canonical" href="{SITE}{url}">
<link rel="icon" href="{up('icon.svg')}" type="image/svg+xml">
<link rel="stylesheet" href="{up('style.css')}">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(desc)}">
<meta property="og:type" content="{'article' if extra else 'website'}">
<meta property="og:url" content="{SITE}{url}">
{extra}</head>
<body class="{cls}">
<a class="skip" href="#main">Skip to content</a>
<header class="top"><a class="brand" href="{up('')}">FidusAchates <span>Research</span></a><nav aria-label="Main">{nav}</nav></header>
<main id="main">
{main}
</main>
<footer class="end">
<p>Working papers, not peer reviewed. Texts, figures, data and code: <a href="{LICENCE}">PolyForm Noncommercial 1.0.0</a>. Figure style adapted from <a href="https://github.com/larashero3-dotcom/lieflat-charts">Lieflat Charts</a>.</p>
<p><a href="{REPO}">Source repository</a> · <a href="{REPO}/issues">Report an error</a> · This site sets no cookie, runs no script and loads nothing from another host.</p>
</footer>
</body>
</html>
"""


def citation(p: dict, url: str) -> str:
    return f'{AUTHOR} ({p["published"].year}). {p["title"]}. FidusAchates research, working paper, version of {p["last"]:%-d %B %Y}.'


def scholar(p: dict, url: str, desc: str) -> str:
    ld = {"@context": "https://schema.org", "@type": "ScholarlyArticle", "headline": p["title"], "description": desc,
          "author": {"@type": "Person", "name": AUTHOR}, "datePublished": p["published"].isoformat(), "dateModified": p["last"].isoformat(), "inLanguage": "en",
          "url": SITE + url, "license": LICENCE, "isAccessibleForFree": True, "creativeWorkStatus": "Working paper, not peer reviewed"}
    return (f'<meta name="citation_title" content="{html.escape(p["title"])}">\n<meta name="citation_author" content="{AUTHOR}">\n'
            f'<meta name="citation_publication_date" content="{p["published"]:%Y/%m/%d}">\n'
            f'<meta name="citation_language" content="en">\n'
            f'<script type="application/ld+json">{json.dumps(ld).replace("</", "<" + chr(92) + "/")}</script>\n')


def contents(toc: list[tuple[int, str, str]]) -> str:
    rows = "".join(f'<li><a href="#{i}">{re.sub(r"</?a[^>]*>", "", t)}</a></li>' for lvl, i, t in toc if lvl == 2)
    return f'<nav class="toc" aria-label="Contents"><h2>Contents</h2><ol>{rows}</ol></nav>' if rows else ""


def figure_data(names: list[str], tables: dict, page: Page) -> str:
    out = []
    for n, name in enumerate(names, 1):
        if name in tables:
            out.append(f"<details><summary>Figure {n}: values drawn</summary>{page.table(tables[name])}</details>")
    return ('<h2 id="figure-data">Figure data</h2><p>Every value drawn, as a table.</p>' + "".join(out)) if out else ""


def publication(src: str, url: str, pages: dict, tables: dict) -> str:
    """One A4 sheet with the essentials, then the whole study."""
    p, page = parse(src), Page(src, url, pages)
    s = p["summary"]
    need = ("kpi", "Question", "Method", "Results", "What it means", "Limits")
    if not p["date"] or any(not s.get(k) for k in need):
        raise BuildError(f"{src}: needs a date and a one-page summary with {', '.join(need[1:])}")
    rows = [[c.strip() for c in r.strip("|").split("|")] for r in s["kpi"].split("\n")]
    kpi = "".join(f"<div><dt>{page.inline(b)}</dt><dd>{page.inline(a)}</dd></div>" for a, b in zip(rows[0], rows[2], strict=True))
    parts = {k: page.blocks(s[k]) for k in need[1:]}
    page.toc.clear()

    def sec(name: str) -> str:
        return f'<section><h2>{name}</h2>{parts[name]}</section>'

    if p["published"] != p["date"]:
        dated = f"Study of {p['date']:%-d %B %Y}, written up on {p['last']:%-d %B %Y}"
    elif p["last"] != p["date"]:
        dated = f"Revised on {p['last']:%-d %B %Y}"
    else:
        dated = "First version"
    kind = "Research report" if src == REPORT else "Article"
    sheet = f"""<article class="sheet" aria-label="{SUMMARY}">
<p class="kicker"><span>{kind} · {SUMMARY}</span><time datetime="{p['date']}">{p['date']:%-d %B %Y}</time></p>
<h1>{page.inline(p['title'])}</h1>
<p class="status">{AUTHOR} · Working paper, not peer reviewed · {dated}</p>
<dl class="kpi">{kpi}</dl>
<div class="pair">{sec('Question')}{sec('Method')}</div>
{sec('Results').replace('<section>', '<section class="results">', 1)}
<div class="pair">{sec('What it means')}{sec('Limits')}</div>
<p class="cite">{html.escape(SITE + url)}</p>
</article>
<p class="more"><a href="#full">Read the full study</a></p>"""
    body = page.blocks(p["body"])
    data = figure_data(page.figures, tables, page)
    if data:
        page.toc.append((2, "figure-data", "Figure data"))
    page.toc.append((2, "cite", "How to cite"))
    links = f'<p class="by">{page.inline(p["by"])}</p>' if p["by"] else ""
    cite = (f'<h2 id="cite">How to cite</h2><p>{html.escape(citation(p, url))} <a href="{SITE}{url}">{SITE}{url}</a></p>'
            f'<p>This address is not a persistent identifier. Cite the date, and the <a href="{REPO}/commits/main/{src}">version history</a> of the text if it matters.</p>')
    main = f'{sheet}\n<div class="full" id="full">\n<p class="kicker">Full study</p>{links}{contents(page.toc)}<div class="prose">{body}{data}{cite}</div></div>'
    desc = plain(s["Question"])
    return shell(url, p["title"], desc, main, scholar(p, url, desc), "pub")


def document(src: str, url: str, pages: dict) -> str:
    text = (ROOT / src).read_text(encoding="utf-8")
    page = Page(src, url, pages)
    title = plain(re.match(r"# (.+)", text)[1])
    body = page.blocks(text)
    toc = contents(page.toc) if sum(t[0] == 2 for t in page.toc) > 3 else ""
    source = f'<p class="by"><a href="{REPO}/blob/main/{src}">Source file</a></p>'
    extra = ""
    if url == "data/":
        rows = "".join(f'<li><a href="../{u}">{plain((ROOT / s).read_text(encoding="utf-8").split(chr(10))[0][2:])}</a>'
                       f' <span class="date">{u.split("/")[1][:10]}</span></li>' for s, u in pages.items() if u.startswith("results/"))
        extra = f'<h2 id="results-by-study">Results by study</h2><p>Conditions, commands, limits and files.</p><ul>{rows}</ul>'
    head, sep, rest = body.partition("</h1>")
    return shell(url, title, f"{title}. FidusAchates research.", f'<div class="full doc"><div class="prose">{head}{sep}{source}{toc}{rest}{extra}</div></div>')


def home(pages: dict) -> str:
    page = Page("research/README.md", "", pages)
    pubs = sorted(((parse(s), u) for s, u in pages.items() if u.startswith("articles/")), key=lambda x: (x[0]["date"], x[1]), reverse=True)
    rep = parse(REPORT)
    kpis = [[c.strip() for c in r.strip("|").split("|")] for r in rep["summary"]["kpi"].split("\n")]
    kpi = "".join(f"<div><dt>{page.inline(b)}</dt><dd>{page.inline(a)}</dd></div>" for a, b in zip(kpis[0], kpis[2], strict=True))
    cards = "".join(f'<li><time datetime="{p["date"]}">{p["date"]:%-d %b %Y}</time><div><h3><a href="{u}">{page.inline(p["title"])}</a></h3>'
                    f'<p>{page.inline(p["summary"]["Question"])}</p></div></li>' for p, u in pubs)
    main = f"""<div class="full home">
<h1>Can a computer tell, on its own, that its user has changed?</h1>
<p class="lead">FidusAchates studies continuous authentication from typing and pointer movements, on one computer, without recording content and without a network. These pages publish what was measured, including what did not work.</p>
<section class="feature"><p class="kicker"><span>Research report</span><time datetime="{rep['date']}">{rep['date']:%-d %B %Y}</time></p>
<h2><a href="report/">{page.inline(rep['title'])}</a></h2>
<dl class="kpi">{kpi}</dl>
<p>{page.inline(rep['summary']['What it means'])}</p></section>
<h2 id="articles">Articles</h2>
<p>Each one opens with a single A4 page holding the essentials, followed by the full study. Dates are those of the studies; the <a href="timeline/">timeline</a> follows the project from its first notes.</p>
<ol class="list">{cards}</ol>
<h2 id="principles">How this research is done</h2>
<ul>
<li><strong>Error rates come from public corpora</strong> that anyone can download. Results from the single-participant pilot are case-study observations and are labelled as such. <a href="method/">Evaluation protocol</a></li>
<li><strong>Every figure is redrawn from committed data</strong>, with seeds and commands. <a href="data/">Data dictionary and results</a></li>
<li><strong>Negative results and limits are published</strong>, and so are the practices not yet in place. <a href="open-science/">Open science plan</a></li>
</ul></div>"""
    return shell("", "FidusAchates research", "Working papers on local, content-free continuous authentication from typing and pointer dynamics.", main)


ICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" rx="6" fill="#081F5C"/>'
        '<path d="M8 23V13M13 23V9M18 23V15M23 23V7" stroke="#BAD6EB" stroke-width="2.6" stroke-linecap="round"/></svg>\n')


def build(out: Path) -> dict[str, str]:
    pages = sources()
    tables = json.loads((ROOT / "research/figures/data.json").read_text(encoding="utf-8"))
    files = {"index.html": home(pages)}
    for src, url in pages.items():
        full = url.startswith(("articles/", "report/"))
        files[url + "index.html"] = publication(src, url, pages, tables) if full else document(src, url, pages)
    files["style.css"] = (ROOT / "site/style.css").read_text(encoding="utf-8") + figures.STYLE
    files["icon.svg"] = ICON
    files["404.html"] = shell("", "Page not found", "Page not found.",
                              f'<div class="full"><h1>Page not found</h1><p><a href="{SITE}">All publications</a></p></div>').replace(
                                  'href="./', f'href="{SITE}').replace('href="style.css"', f'href="{SITE}style.css"')
    urls = "".join(f"<url><loc>{SITE}{u}</loc></url>" for u in ["", *pages.values()])
    files["sitemap.xml"] = f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>\n'
    files["robots.txt"] = f"User-agent: *\nAllow: /\nSitemap: {SITE}sitemap.xml\n"
    files[".nojekyll"] = ""
    for name, content in files.items():
        path = out / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    return files


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default="_site", type=Path)
    args = ap.parse_args()
    if args.out.exists():
        if not (args.out / ".nojekyll").exists():
            print(f"{args.out} exists and was not built by this script", file=sys.stderr)
            return 1
        shutil.rmtree(args.out)
    try:
        files = build(args.out)
    except BuildError as e:
        print(e, file=sys.stderr)
        return 1
    print(f"{len(files)} files written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
