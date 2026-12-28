#!/usr/bin/env python3
"""Build the research web site from the Markdown files of the repository.

    python3 site/build.py --out _site

The Markdown under `research/` is the only source: `X.md` in English, `X.fr.md`
in French. Standard library only. The site loads nothing from another host; its
only script is the share menu. The build fails on a link to a file that does not
exist, and on a publication without its French version.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import os
import re
import shutil
import sys
import unicodedata
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "research" / "figures"))
import build as figures  # noqa: E402

REPO = "https://github.com/Socold/FidusAchates"
SITE = "https://socold.github.io/FidusAchates/"
AUTHOR = "Socold"
LICENCE = "https://creativecommons.org/licenses/by-nc-sa/4.0/"
CODE_LICENCE = "https://polyformproject.org/licenses/noncommercial/1.0.0"
REPORT = "research/report/README.md"


class BuildError(Exception):
    pass


def sources() -> dict[str, str]:
    """Repository path of each published Markdown file, and its folder on the site."""
    pages = {REPORT: "report/", "research/HOW.md": "how/"}
    for p in sorted((ROOT / "research/articles").glob("*.md")):
        if not p.name.endswith(".fr.md"):
            pages[f"research/articles/{p.name}"] = f"articles/{p.stem}/"
    for src, url in list(pages.items()):
        fr = src.removesuffix(".md") + ".fr.md"
        if not (ROOT / fr).exists():
            raise BuildError(f"{src}: no French version")
        pages[fr] = "fr/" + url
    return pages


# --- Markdown ---------------------------------------------------------------------

def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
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
        text = re.sub(r"(?<=\S) (?=[%:;?!»](?:\W|$))|(?<=«) ", "\u00a0", text)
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
                out.append(self.figure(m[1], m[2], caption))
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

MONTHS = {"en": "January February March April May June July August September October November December".split(),
          "fr": "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()}
TEXT = {
    "en": {"summary": ("Summary", "Question", "Method", "Results", "Conclusion", "Limits"),
           "home": "Publications", "report": "Report", "how": "How this research is done", "other": "Français", "skip": "Skip to content",
           "brand": "FidusAchates research", "contents": "Contents", "full": "Full study", "cite": "How to cite", "history": "Version history",
           "values": "Values of figure {}", "data": "Figure data", "missing": "Page not found", "all": "All publications",
           "share": "Share", "mail": "E-mail", "copy": "Copy the link", "copied": "Link copied",
           "title": "Continuous authentication from typing and pointer movements",
           "name": "Fidus Achates: the faithful companion of Aeneas. The one who walks alongside, who recognises, and who warns.",
           "lead": "FidusAchates studies whether a computer can tell, on its own, that its user has changed. "
                   "It works on one machine, without a network and without recording what is typed. "
                   "This site publishes the results, including those that did not work.",
           "articles": "Articles", "order": "Each publication starts with a one-page summary, followed by the full study.",
           "about": "Independent research on continuous authentication from behaviour. The articles are not peer reviewed.",
           "site": "Site", "project": "Project", "code": "Source code", "issue": "Report an error", "results": "Results and data",
           "licence": "Licence", "terms": "Texts, figures and results", "software": "Code",
           "nc": "Free to use for research, with attribution. No commercial use.",
           "privacy": "This site uses no cookie and no tracker."},
    "fr": {"summary": ("Résumé", "Question", "Méthode", "Résultats", "Conclusion", "Limites"),
           "home": "Publications", "report": "Rapport", "how": "Comment cette recherche est menée", "other": "English", "skip": "Aller au contenu",
           "brand": "Recherche FidusAchates", "contents": "Sommaire", "full": "Étude complète", "cite": "Comment citer", "history": "Historique des versions",
           "values": "Valeurs de la figure {}", "data": "Données des figures", "missing": "Page introuvable", "all": "Toutes les publications",
           "share": "Partager", "mail": "E-mail", "copy": "Copier le lien", "copied": "Lien copié",
           "title": "Authentification continue par la frappe et les mouvements du pointeur",
           "name": "Fidus Achates : le fidèle compagnon d'Énée. Celui qui marche à ses côtés, qui reconnaît et qui prévient.",
           "lead": "FidusAchates étudie si un ordinateur peut constater seul que son utilisateur a changé. "
                   "Il fonctionne sur une seule machine, sans réseau et sans enregistrer ce qui est tapé. "
                   "Ce site publie les résultats, y compris ceux qui n'ont pas fonctionné.",
           "articles": "Articles", "order": "Chaque publication commence par un résumé d'une page, suivi de l'étude complète.",
           "about": "Recherche indépendante sur l'authentification continue par le comportement. Les articles ne sont pas relus par des pairs.",
           "site": "Site", "project": "Projet", "code": "Code source", "issue": "Signaler une erreur", "results": "Résultats et données",
           "licence": "Licence", "terms": "Textes, figures et résultats", "software": "Code",
           "nc": "Utilisation libre pour la recherche, en citant l'auteur. Pas d'usage commercial.",
           "privacy": "Ce site n'utilise ni cookie ni traceur."},
}


def asset(name: str) -> str:
    """Content of a style or script file."""
    text = (ROOT / "site" / name).read_text(encoding="utf-8")
    return text + figures.STYLE if name == "style.css" else text


def versioned(name: str) -> str:
    """Its address changes with its content, so a browser never pairs a new page with an old file."""
    return f"{name}?v={hashlib.sha256(asset(name).encode()).hexdigest()[:10]}"


def lang_of(url: str) -> str:
    return "fr" if url.startswith("fr/") else "en"


def day(d: dt.date, lang: str) -> str:
    number = "1er" if lang == "fr" and d.day == 1 else d.day
    return f"{number} {MONTHS[lang][d.month - 1]} {d.year}"


def parse(src: str) -> dict:
    """Title, byline, dates, summary and body of a publication."""
    lang = "fr" if src.endswith(".fr.md") else "en"
    text = (ROOT / src).read_text(encoding="utf-8")
    m = re.match(r"# ([^\n]+)\n+\*(?!\*)(.+?)\*\n", text, re.S)
    if not m:
        raise BuildError(f"{src}: needs a title and a dated line")
    dates = [dt.date(int(y), MONTHS[lang].index(mo) + 1, int(d)) for d, mo, y in
             re.findall(rf"(\d{{1,2}}) ({'|'.join(MONTHS[lang])}) (20\d\d)", m[2])]
    name, *parts = TEXT[lang]["summary"]
    before, mark, rest = text[m.end():].partition(f"## {name}\n")
    cut = rest.find("\n## ")
    found = dict(p.partition("\n")[::2] for p in re.split(r"(?:^|\n)### ", rest[:cut])[1:])
    if not dates or not mark or before.strip() or [k for k in found] != parts or not all(v.strip() for v in found.values()):
        raise BuildError(f"{src}: needs a date, then a summary with {', '.join(parts)}")
    written_later = re.search("written up|rédigée", m[2])
    return {"title": m[1], "by": m[2], "date": dates[0], "published": dates[-1] if written_later else dates[0], "last": dates[-1],
            "summary": found, "body": rest[cut:], "lang": lang}


def plain(md: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[*`]|\[([^\]]+)\]\([^)]+\)", r"\1", md)).strip()


def shell(url: str, title: str, desc: str, main: str, extra: str = "", twin: bool = True) -> str:
    lang = lang_of(url)
    t, root = TEXT[lang], "fr/" if lang == "fr" else ""
    path = url.removeprefix("fr/")
    other, other_lang = (path, "en") if lang == "fr" else ("fr/" + path, "fr")

    def up(target: str) -> str:
        return os.path.relpath(target or ".", url or ".") + ("/" if not target or target.endswith("/") else "")

    def item(target: str, name: str) -> str:
        return f'<a href="{up(root + target)}"{" aria-current=page" if target == path else ""}>{name}</a>'

    pages = [item("", t["home"]), item("report/", t["report"]), item("how/", t["how"])]
    switch = f'<a href="{up(other)}" hreflang="{other_lang}" lang="{other_lang}">{t["other"]}</a>'
    alternates = "".join(f'<link rel="alternate" hreflang="{lg}" href="{SITE}{u}">\n' for lg, u in
                         (("en", path), ("fr", "fr/" + path), ("x-default", path))) if twin else ""
    full = title if "FidusAchates" in title else f"{title} | FidusAchates"
    share = f'<script src="{up(versioned("share.js"))}" defer></script>\n' if extra else ""
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'self'; img-src 'self'; script-src 'self'; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer">
<meta name="color-scheme" content="light">
<title>{html.escape(full)}</title>
<meta name="description" content="{html.escape(desc)}">
<link rel="canonical" href="{SITE}{url}">
{alternates}<link rel="icon" href="{up('icon.svg')}" type="image/svg+xml">
<link rel="stylesheet" href="{up(versioned('style.css'))}">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(desc)}">
<meta property="og:type" content="{'article' if extra else 'website'}">
<meta property="og:url" content="{SITE}{url}">
{extra}{share}</head>
<body>
<a class="skip" href="#main">{t['skip']}</a>
<header class="top"><div><a class="brand" href="{up(root)}">FidusAchates</a><nav>{"".join(pages)}{switch}</nav></div></header>
<main id="main">
{main}
</main>
<footer class="end"><div>
<section><h2>FidusAchates</h2><p>{t['about']}</p><p>{t['privacy']}</p></section>
<section><h2>{t['site']}</h2><ul>{"".join(f"<li>{p}</li>" for p in pages)}<li>{switch}</li></ul></section>
<section><h2>{t['project']}</h2><ul><li><a href="{REPO}">{t['code']}</a></li><li><a href="{REPO}/tree/main/research/results">{t['results']}</a></li><li><a href="{REPO}/issues">{t['issue']}</a></li></ul></section>
<section><h2>{t['licence']}</h2><p>{t['nc']}</p><ul><li>{t['terms']}{"&nbsp;" if lang == "fr" else ""}: <a href="{LICENCE}{'deed.fr' if lang == 'fr' else ''}">CC BY-NC-SA 4.0</a></li><li>{t['software']}{"&nbsp;" if lang == "fr" else ""}: <a href="{CODE_LICENCE}">PolyForm Noncommercial 1.0.0</a></li></ul></section>
<p class="copy">Copyright {max(2026, dt.date.today().year)} {AUTHOR}</p>
</div></footer>
</body>
</html>
"""


def scholar(p: dict, url: str, desc: str) -> str:
    ld = {"@context": "https://schema.org", "@type": "ScholarlyArticle", "headline": p["title"], "description": desc,
          "author": {"@type": "Person", "name": AUTHOR}, "datePublished": p["published"].isoformat(), "dateModified": p["last"].isoformat(),
          "inLanguage": p["lang"], "url": SITE + url, "license": LICENCE, "isAccessibleForFree": True}
    return (f'<meta name="citation_title" content="{html.escape(p["title"])}">\n<meta name="citation_author" content="{AUTHOR}">\n'
            f'<meta name="citation_publication_date" content="{p["published"]:%Y/%m/%d}">\n'
            f'<meta name="citation_language" content="{p["lang"]}">\n'
            f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False).replace("</", "<" + chr(92) + "/")}</script>\n')


def share_menu(title: str, url: str, t: dict) -> str:
    """Plain links, so it works without the script; the script adds the system menu and the copy button."""
    link, text = quote(SITE + url, safe=""), quote(title, safe="")
    rows = ((f"mailto:?subject={text}&amp;body={link}", t["mail"]), (f"https://www.linkedin.com/sharing/share-offsite/?url={link}", "LinkedIn"),
            (f"https://bsky.app/intent/compose?text={text}%20{link}", "Bluesky"), (f"https://x.com/intent/post?text={text}&amp;url={link}", "X"))
    items = "".join(f'<li><a href="{h}" rel="noopener noreferrer">{n}</a></li>' for h, n in rows)
    return (f'<details class="share"><summary>{t["share"]}</summary><ul>'
            f'<li hidden><button type="button" data-copied="{t["copied"]}">{t["copy"]}</button></li>{items}</ul></details>')


def contents(toc: list[tuple[int, str, str]], t: dict) -> str:
    rows = "".join(f'<li><a href="#{i}">{re.sub(r"</?a[^>]*>", "", name)}</a></li>' for lvl, i, name in toc if lvl == 2)
    return f'<nav class="toc" aria-label="{t["contents"]}"><h2>{t["contents"]}</h2><ul>{rows}</ul></nav>' if rows else ""


def publication(src: str, url: str, pages: dict, tables: dict) -> str:
    """One A4 page with the essentials, then the whole study."""
    p, page, t = parse(src), Page(src, url, pages), TEXT[lang_of(url)]
    q, m, r, c, li = (f"<section><h3>{k}</h3>{page.blocks(v)}</section>" for k, v in p["summary"].items())
    page.toc.clear()
    title = page.inline(p["title"])
    sheet = f"""<article class="sheet">
<h1>{title}</h1>
<div class="by"><p>{AUTHOR}. {page.inline(p['by'])}</p>{share_menu(p['title'], url, t)}</div>
<h2>{t['summary'][0]}</h2>
<div class="pair">{q}{m}</div>
{r}
<div class="pair">{c}{li}</div>
</article>"""
    body = page.blocks(p["body"])
    shown = [(n, name) for n, name in enumerate(page.figures, 1) if name in tables]
    data = f'<h2 id="figure-data">{t["data"]}</h2>' + "".join(
        f'<details><summary>{t["values"].format(n)}</summary>{page.table(tables[name])}</details>' for n, name in shown) if shown else ""
    page.toc += ([(2, "figure-data", t["data"])] if data else []) + [(2, "cite", t["cite"])]
    cite = (f'<h2 id="cite">{t["cite"]}</h2><p>{AUTHOR} ({p["published"].year}). {title}. FidusAchates, {day(p["last"], p["lang"])}. '
            f'<a href="{SITE}{url}">{SITE}{url}</a></p><p><a href="{REPO}/commits/main/{src}">{t["history"]}</a></p>')
    main = f'{sheet}\n<div class="full" id="full"><h2 class="start">{t["full"]}</h2>{contents(page.toc, t)}{body}{data}{cite}</div>'
    desc = plain(p["summary"]["Question"])
    return shell(url, p["title"], desc, main, scholar(p, url, desc))


def document(src: str, url: str, pages: dict) -> str:
    text = (ROOT / src).read_text(encoding="utf-8")
    page = Page(src, url, pages)
    title, lead = plain(re.match(r"# (.+)", text)[1]), plain(text.split("\n\n")[1])
    return shell(url, title, lead, f'<div class="full">{page.blocks(text)}</div>')


def home(url: str, pages: dict) -> str:
    lang = lang_of(url)
    t = TEXT[lang]
    page = Page("research/README.md", url, pages)
    mine = {u.removeprefix(url): parse(s) for s, u in pages.items() if lang_of(u) == lang and not u.endswith("how/")}
    order = sorted((u for u in mine if u != "report/"), key=lambda u: (mine[u]["date"], u), reverse=True)

    def entry(u: str) -> str:
        p = mine[u]
        return (f'<li><h3><a href="{u}">{page.inline(p["title"])}</a></h3><p class="by"><time datetime="{p["date"]}">{day(p["date"], lang)}</time></p>'
                f'<p>{page.inline(p["summary"]["Question"].strip())}</p></li>')

    main = f"""<div class="full">
<h1>{t['title']}</h1>
<p class="name">{page.inline(t['name'])}</p>
<p class="lead">{t['lead']}</p>
<h2 id="report">{t['report']}</h2>
<ul class="list">{entry('report/')}</ul>
<h2 id="articles">{t['articles']}</h2>
<p>{t['order']}</p>
<ul class="list">{"".join(entry(u) for u in order)}</ul>
</div>"""
    return shell(url, t["brand"], t["lead"], main)


ICON = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32"><rect width="32" height="32" fill="#081F5C"/>'
        '<path d="M11 25V7h12M11 16h9" stroke="#fff" stroke-width="3.4" fill="none"/></svg>\n')


def build(out: Path) -> dict[str, str]:
    pages = sources()
    data = {"en": "data.json", "fr": "fr/data.json"}
    tables = {k: json.loads((ROOT / "research/figures" / v).read_text(encoding="utf-8")) for k, v in data.items()}
    files = {"index.html": home("", pages), "fr/index.html": home("fr/", pages)}
    for src, url in pages.items():
        files[url + "index.html"] = document(src, url, pages) if url.endswith("how/") else publication(src, url, pages, tables[lang_of(url)])
    files["style.css"] = asset("style.css")
    files["share.js"] = asset("share.js")
    files["icon.svg"] = ICON
    lost = "".join(f'<h1 lang="{k}">{TEXT[k]["missing"]}</h1><p lang="{k}"><a href="{SITE}{r}">{TEXT[k]["all"]}</a></p>' for k, r in (("en", ""), ("fr", "fr/")))
    page = shell("", "Page not found", "Page not found.", f'<div class="full">{lost}</div>', twin=False)
    files["404.html"] = re.sub(r'href="(?!https?:|#|mailto:)(?:\./)?', f'href="{SITE}', page)
    urls = "".join(f"<url><loc>{SITE}{u}</loc></url>" for u in ["", "fr/", *pages.values()])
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
