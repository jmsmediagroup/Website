#!/usr/bin/env python3
"""Build the generated parts of jmstruijk.com.

    python3 build.py            pages, feed, sitemap, llms files, homepage blocks
    python3 build.py --og       also render share images that are missing (needs Chrome)
    python3 build.py --og-all   re-render every share image
    python3 build.py --check-links   also open every directory link and report breakage

Content lives in content/. Output is committed, because the Worker serves this repo
as static files with no build step. Everything is rendered in memory and every
internal link is checked before anything is written, so a broken link fails the
build instead of shipping.
"""

import glob
import html
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

import yaml

ROOT = os.path.dirname(os.path.abspath(__file__))
CONTENT = os.path.join(ROOT, "content")
TEMPLATES = os.path.join(ROOT, "templates")
SITE = "https://jmstruijk.com"
AUTHOR = "J.M. Struijk"
PERSON_ID = SITE + "/#person"
PUBLISHER_ID = SITE + "/#publisher"
WEBSITE_ID = SITE + "/#website"
DEFAULT_OG = SITE + "/og-image.jpg"
AMAZON_AUTHOR = "https://www.amazon.com/stores/J.M.-Struijk/author/B0G1ZFQ5HR"
# Filled from content/profiles.yaml. These become sameAs on the Person, which is
# how a search engine connects the profiles to this site.
PROFILES = []

# What an article, book or glossary term can be "about". Each is a canonical
# Wikipedia article, checked to be a real article and not a redirect, so the
# schema names the right entity. Leave a topic out rather than point it at a
# near match.
WIKI = "https://en.wikipedia.org/wiki/"
ENTITIES = {
    "adhd": ("Attention deficit hyperactivity disorder", "Attention_deficit_hyperactivity_disorder"),
    "autism": ("Autism", "Autism"),
    "executive-dysfunction": ("Executive dysfunction", "Executive_dysfunction"),
    "hyperfocus": ("Hyperfocus", "Hyperfocus"),
    "stimming": ("Stimming", "Stimming"),
    "body-doubling": ("Body doubling", "Body_doubling"),
    "sensory-overload": ("Sensory overload", "Sensory_overload"),
    "monotropism": ("Monotropism", "Monotropism"),
    "interoception": ("Interoception", "Interoception"),
    "masking": ("Masking (behavior)", "Masking_(behavior)"),
    "analysis-paralysis": ("Analysis paralysis", "Analysis_paralysis"),
    "rumination": ("Rumination (psychology)", "Rumination_(psychology)"),
    "arfid": ("Avoidant/restrictive food intake disorder", "Avoidant/restrictive_food_intake_disorder"),
    "neurodiversity": ("Neurodiversity", "Neurodiversity"),
    "spoon-theory": ("Spoon theory", "Spoon_theory"),
    "special-interest": ("Special interest", "Special_interest"),
    "alexithymia": ("Alexithymia", "Alexithymia"),
    "double-empathy": ("Double empathy problem", "Double_empathy_problem"),
    "emotional-dysregulation": ("Emotional dysregulation", "Emotional_dysregulation"),
    "echolalia": ("Echolalia", "Echolalia"),
}

# The library: titles, subtitles, series, groups, roles, pitches and live formats come from
# library.yaml in the book build folder, copied to content/library.json by sync_library.py.
# content/library-site.yaml holds the site's own words about the groups and the reading paths.
LIBRARY = {}
SITE_LIB = {}
FORMAT_LABEL = {"paperback": "Paperback", "hardcover": "Hardcover", "kindle": "Kindle eBook", "audiobook": "Audiobook"}
FORMAT_SCHEMA = {"paperback": "https://schema.org/Paperback", "hardcover": "https://schema.org/Hardcover",
                 "kindle": "https://schema.org/EBook", "audiobook": "https://schema.org/AudiobookFormat"}
# Series the site does not show as a series: Wired Different has one book, and its old back
# matter announced sequels that do not exist, so the site presents it as a guide in its group.
HIDDEN_SERIES = {"Wired Different"}

# How the site describes its author, written once. The author box, the Person in structured
# data, llms.txt and /about/ all read from here. Confirmed by the author on 18 Nov 2026,
# "mostly alone" on 31 Dec 2026
# (00_Channel_Docs/shared-text/about-the-author.md). Publish nothing more about the son.
BIO_PERSON = (
    "J.M. Struijk writes practical books for adults with ADHD, autism, or both. J.M. was diagnosed "
    "as an adult with Asperger's (now part of the autism spectrum) and ADHD, and has raised a son "
    "mostly alone since the boy was about three. The books come from that experience and from published "
    "research. J.M. is not a clinician."
)
BIO_SHORT = ("an author diagnosed as an adult with Asperger's (now part of the autism spectrum) "
             "and ADHD, who writes practical books for adults with ADHD, autism, or both")

DISCLAIMER = (
    "General information from lived experience and published sources, not medical, psychological "
    "or financial advice. J.M. Struijk is not a clinician, and nothing here diagnoses anything or "
    "replaces a doctor, therapist or other qualified professional. The books recommended here are "
    "J.M. Struijk's own, and JMS Media Group LLC earns a royalty when one is bought; no other product, "
    "app or service named on this site pays the author or the publisher. If you are in danger or "
    "thinking about ending your life, call or text 988 in the US, call Samaritans on 116 123 in the UK "
    "and Ireland, or see the crisis lines for other countries."
)
DISCLAIMER_HTML = html.escape(DISCLAIMER).replace(
    "see the crisis lines for other countries", '<a href="/resources/#crisis">see the crisis lines for other countries</a>')


def fail(message):
    sys.exit("build.py: " + message)


def esc(value):
    return html.escape(str(value))


# ---------------------------------------------------------------- markdown

def inline(text):
    """Inline Markdown: links, bold, italic, code. Escapes everything else."""
    placeholders = []

    def stash(markup):
        placeholders.append(markup)
        return "\x00%d\x00" % (len(placeholders) - 1)

    # Pull constructs out before escaping so their punctuation survives.
    text = re.sub(r"`([^`]+)`",
                  lambda m: stash("<code>%s</code>" % html.escape(m.group(1))), text)
    text = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)",
                  lambda m: stash(link(m.group(2), inline(m.group(1)))), text)
    text = re.sub(r"\*\*([^*]+)\*\*",
                  lambda m: stash("<strong>%s</strong>" % inline(m.group(1))), text)
    text = re.sub(r"(?<![*\w])\*([^*]+)\*(?!\w)",
                  lambda m: stash("<em>%s</em>" % inline(m.group(1))), text)

    text = html.escape(text)
    return re.sub(r"\x00(\d+)\x00", lambda m: placeholders[int(m.group(1))], text)


def link(href, label):
    if href.startswith("http"):
        return '<a href="%s" target="_blank" rel="noopener">%s</a>' % (html.escape(href), label)
    return '<a href="%s">%s</a>' % (html.escape(href), label)


def plain(text):
    """Strip inline Markdown down to readable text, for schema and llms files."""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    return re.sub(r"[*`]", "", text).strip()


def slugify(text):
    text = re.sub(r"<[^>]+>", "", text).lower()
    text = re.sub(r"[^a-z0-9\s-]", "", text)
    return re.sub(r"[\s-]+", "-", text).strip("-")


def render_markdown(body):
    """Render the Markdown subset the content uses.

    Returns (html, headings, takeaways, faq). A "Key takeaways" list becomes the
    summary box and a "Common questions" section becomes the FAQ, so the schema
    built from them always matches what is on the page.
    """
    out, headings, takeaways, faq = [], [], [], []
    lines = body.split("\n")
    i = 0
    current_h2 = None

    while i < len(lines):
        line = lines[i].rstrip()

        if not line.strip():
            i += 1
            continue

        m = re.match(r"^(#{2,3})\s+(.*)$", line)
        if m:
            level, text = len(m.group(1)), m.group(2).strip()
            hid = slugify(text)
            if level == 2:
                current_h2 = text.lower()
                headings.append((text, hid))
            if current_h2 and current_h2.startswith("common questions") and level == 3:
                answer, j = [], i + 1
                while j < len(lines) and not re.match(r"^#{2,3}\s", lines[j].rstrip()):
                    if lines[j].strip():
                        answer.append(lines[j].strip())
                    j += 1
                faq.append((text, plain(" ".join(answer))))
                out.append('<details class="post-faq-item"><summary><h3 id="%s">%s</h3></summary>'
                           '<div class="post-faq-answer">%s</div></details>'
                           % (hid, inline(text), "".join("<p>%s</p>" % inline(p) for p in answer)))
                i = j
                continue
            out.append('<h%d id="%s">%s</h%d>' % (level, hid, inline(text), level))
            i += 1
            continue

        # Pipe tables. Comparison tables are the format answer engines and
        # featured snippets quote most readily, so they earn their keep.
        if line.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|$", lines[i + 1].strip()):
            def cells(row):
                return [c.strip() for c in row.strip().strip("|").split("|")]

            head = cells(line)
            i += 2
            body_rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                body_rows.append(cells(lines[i]))
                i += 1
            thead = "".join("<th scope=\"col\">%s</th>" % inline(c) for c in head)
            tbody = "".join(
                "<tr>%s</tr>" % "".join(
                    ("<th scope=\"row\">%s</th>" if n == 0 else "<td>%s</td>") % inline(c)
                    for n, c in enumerate(row))
                for row in body_rows)
            out.append('<div class="table-wrap"><table><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>'
                       % (thead, tbody))
            continue

        if line.startswith("> "):
            quote = []
            while i < len(lines) and lines[i].startswith("> "):
                quote.append(lines[i][2:].strip())
                i += 1
            out.append("<blockquote><p>%s</p></blockquote>" % inline(" ".join(quote)))
            continue

        if re.match(r"^[-*]\s+", line):
            items = []
            while i < len(lines) and re.match(r"^[-*]\s+", lines[i].rstrip()):
                items.append(re.sub(r"^[-*]\s+", "", lines[i].rstrip()))
                i += 1
            if current_h2 and current_h2.startswith("key takeaways"):
                takeaways.extend(plain(it) for it in items)
                out.append('<ul class="post-takeaways-list">%s</ul>'
                           % "".join("<li>%s</li>" % inline(it) for it in items))
            else:
                out.append("<ul>%s</ul>" % "".join("<li>%s</li>" % inline(it) for it in items))
            continue

        if re.match(r"^\d+\.\s+", line):
            items = []
            while i < len(lines) and re.match(r"^\d+\.\s+", lines[i].rstrip()):
                items.append(re.sub(r"^\d+\.\s+", "", lines[i].rstrip()))
                i += 1
            out.append("<ol>%s</ol>" % "".join("<li>%s</li>" % inline(it) for it in items))
            continue

        para = []
        while i < len(lines) and lines[i].strip() and not re.match(r"^(#{2,3}\s|[-*]\s|\d+\.\s|>\s)", lines[i]):
            para.append(lines[i].strip())
            i += 1
        out.append("<p>%s</p>" % inline(" ".join(para)))

    return "\n".join(out), headings, takeaways, faq


# ---------------------------------------------------------------- loading

def read_source(path):
    raw = open(path, encoding="utf-8").read()
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", raw, re.S)
    if not m:
        fail("%s is missing frontmatter." % os.path.relpath(path, ROOT))
    return yaml.safe_load(m.group(1)) or {}, m.group(2).strip()


def require(meta, fields, where):
    for field in fields:
        if meta.get(field) in (None, ""):
            fail("%s is missing '%s'." % (where, field))


def check_about(keys, where):
    for key in keys or []:
        if key not in ENTITIES:
            fail("%s is about unknown topic '%s'. Add it to ENTITIES first." % (where, key))


def mtime_date(path):
    return datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d")


def jpeg_size(path):
    """(width, height) of a JPEG, read from its frame header."""
    data = open(path, "rb").read()
    i = 2
    while i < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack(">HH", data[i + 5:i + 9])
            return w, h
        i += 2 + struct.unpack(">H", data[i + 2:i + 4])[0]
    return 700, 1050


def load_library():
    """content/library.json (from library.yaml, via sync_library.py) and content/library-site.yaml."""
    path = os.path.join(CONTENT, "library.json")
    if not os.path.exists(path):
        fail("content/library.json is missing; run python3 sync_library.py.")
    LIBRARY.update(json.load(open(path, encoding="utf-8")))
    SITE_LIB.update(yaml.safe_load(open(os.path.join(CONTENT, "library-site.yaml"), encoding="utf-8")))
    group_ids = [g["id"] for g in LIBRARY["groups"]]
    if sorted(SITE_LIB["groups"]) != sorted(group_ids):
        fail("content/library-site.yaml groups %s do not match library.yaml groups %s."
             % (sorted(SITE_LIB["groups"]), sorted(group_ids)))
    return LIBRARY


def load_books():
    """One book per library entry. The library gives the facts; content/books/<site_slug>.md
    gives the page's own copy (who it is for, what is inside, FAQ) and search metadata."""
    lib = load_library()
    by_site = {b["site_slug"]: b for b in lib["books"]}
    sources = {os.path.basename(p)[:-3]: p for p in glob.glob(os.path.join(CONTENT, "books", "*.md"))}
    for slug in sorted(set(sources) - set(by_site)):
        fail("content/books/%s.md has no entry in library.yaml (site_slug)." % slug)
    for slug in sorted(set(by_site) - set(sources)):
        fail("library.yaml book %s has no page copy at content/books/%s.md." % (by_site[slug]["title"], slug))

    group_order = [g["id"] for g in lib["groups"]]
    role_order = ["entry", "guide", "companion", "add-on"]
    books = []
    for order, entry in enumerate(lib["books"]):
        slug = entry["site_slug"]
        name = os.path.relpath(sources[slug], ROOT)
        meta, body = read_source(sources[slug])
        require(meta, ("slug", "tagline", "description"), name)
        if meta["slug"] != slug:
            fail("%s has slug '%s'; the library says '%s'." % (name, meta["slug"], slug))
        for key in ("title", "subtitle", "asin", "series", "position"):
            if key in meta:
                fail("%s sets '%s'; that comes from library.yaml now." % (name, key))
        cover = os.path.join(ROOT, "assets", "covers", slug + ".jpg")
        if not os.path.exists(cover):
            fail("%s has no cover at assets/covers/%s.jpg; run python3 sync_library.py." % (name, slug))
        for n in COVER_WIDTHS:
            for ext in ("avif", "webp"):
                if not os.path.exists(os.path.join(ROOT, "assets", "covers", "%s-%d.%s" % (slug, n, ext))):
                    fail("%s is missing its %dpx %s cover; run python3 make_cover_images.py." % (name, n, ext))
        check_about(meta.get("about"), name)
        body_html, _, _, faq = render_markdown(body)
        series = entry["series"] if entry["series"] not in HIDDEN_SERIES else ""
        meta.update(
            title=entry["title"], subtitle=entry["subtitle"], kindle_subtitle=entry["kindle_subtitle"],
            series=series, position=entry["number"] if series else None,
            group=entry["group"], role=entry["role"], formats=entry["formats"], theme=entry["theme"],
            # a pitch in the page source describes the edition on sale while library.yaml's
            # describes the revision; the page must describe what a buyer gets today
            pitch=meta.get("pitch") or entry["pitch"], library_pitch=entry["pitch"],
            order=order, body=body_html, faq=faq, markdown=body, source=name,
            cover_size=jpeg_size(cover), modified=mtime_date(sources[slug]))
        primary = next((f for f in entry["formats"] if f["kind"] == "paperback"), entry["formats"][0])
        meta["asin"] = primary["asin"]
        books.append(meta)
    books.sort(key=lambda b: (group_order.index(b["group"]), role_order.index(b["role"]), b["order"]))

    known = {b["slug"] for b in books}
    for gid, g in SITE_LIB["groups"].items():
        for step in g["path"]:
            if step["book"] not in known:
                fail("library-site.yaml path in %s names unknown book %s." % (gid, step["book"]))
    for slug, items in SITE_LIB["related"].items():
        for item in [{"book": slug}] + items:
            if item["book"] not in known:
                fail("library-site.yaml related names unknown book %s." % item["book"])
    return books


def load_posts(by_book, topic_slugs):
    posts = []
    for path in sorted(glob.glob(os.path.join(CONTENT, "posts", "*.md"))):
        name = os.path.relpath(path, ROOT)
        meta, body = read_source(path)
        require(meta, ("title", "slug", "description", "date", "topics"), name)
        if meta.get("book") and meta["book"] not in by_book:
            fail("%s names unknown book '%s'." % (name, meta["book"]))
        for t in meta["topics"]:
            if t not in topic_slugs:
                fail("%s is filed under unknown topic '%s'." % (name, t))
        if len(meta.get("related") or []) > 3:
            fail("%s has more than three related posts." % name)
        check_about(meta.get("about"), name)
        body_html, headings, takeaways, faq = render_markdown(body)
        words = len(re.sub(r"<[^>]+>", " ", body_html).split())
        meta.update(body=body_html, headings=headings, takeaways=takeaways, faq=faq,
                    words=words, markdown=body, source=os.path.basename(path))
        posts.append(meta)

    slugs = [p["slug"] for p in posts]
    dupes = {s for s in slugs if slugs.count(s) > 1}
    if dupes:
        fail("duplicate post slugs: %s" % ", ".join(sorted(dupes)))
    for p in posts:
        for rel in p.get("related") or []:
            if rel not in slugs:
                fail("%s links to unknown related post '%s'." % (p["source"], rel))

    # Newest first. Posts sharing a date keep their filename order, so the
    # numbered prefixes in content/posts control the running order.
    posts.sort(key=lambda p: p["source"])
    posts.sort(key=lambda p: str(p["date"]), reverse=True)
    return posts


def load_glossary():
    path = os.path.join(CONTENT, "glossary.yaml")
    terms = yaml.safe_load(open(path, encoding="utf-8")) or []
    for t in terms:
        require(t, ("term", "slug", "definition"), "glossary term %r" % t.get("term"))
        if t.get("entity") and t["entity"] not in ENTITIES:
            fail("glossary term '%s' has unknown entity '%s'." % (t["term"], t["entity"]))
    slugs = [t["slug"] for t in terms]
    if len(set(slugs)) != len(slugs):
        fail("duplicate glossary slugs.")
    terms.sort(key=lambda t: re.sub(r"^the\s+", "", t["term"].lower()))
    return terms, mtime_date(path)


def load_profiles():
    entries, _ = load_yaml_list("profiles.yaml")
    for e in entries:
        require(e, ("name", "url"), "profile %r" % e.get("name"))
        if not e["url"].startswith("https://"):
            fail("profile '%s' must use https." % e["name"])
        if "REPLACE" in e["url"]:
            fail("profile '%s' still has a placeholder URL." % e["name"])
    urls = [e["url"] for e in entries]
    if len(set(urls)) != len(urls):
        fail("duplicate profile URLs.")
    return entries


def load_yaml_list(name):
    path = os.path.join(CONTENT, name)
    return yaml.safe_load(open(path, encoding="utf-8")) or [], mtime_date(path)


def load_resources():
    sections, modified = load_yaml_list("resources.yaml")
    ids = [s["id"] for s in sections]
    if len(set(ids)) != len(ids):
        fail("duplicate resource section ids.")
    for s in sections:
        require(s, ("id", "title", "intro", "items"), "resource section %r" % s.get("id"))
        for item in s["items"]:
            require(item, ("name", "url", "description"), "resource %r" % item.get("name"))
            if not item["url"].startswith("https://"):
                fail("resource '%s' must use https." % item["name"])
    return sections, modified


def load_topics(by_book, term_slugs, resource_ids):
    topics = []
    for path in sorted(glob.glob(os.path.join(CONTENT, "topics", "*.md"))):
        name = os.path.relpath(path, ROOT)
        meta, body = read_source(path)
        require(meta, ("slug", "title", "order", "description"), name)
        for b in meta.get("books") or []:
            if b not in by_book:
                fail("%s lists unknown book '%s'." % (name, b))
        for t in meta.get("terms") or []:
            if t not in term_slugs:
                fail("%s lists unknown glossary term '%s'." % (name, t))
        for r in meta.get("resources") or []:
            if r not in resource_ids:
                fail("%s lists unknown resource section '%s'." % (name, r))
        check_about(meta.get("about"), name)
        meta.update(body=render_markdown(body)[0], markdown=body, modified=mtime_date(path))
        topics.append(meta)
    topics.sort(key=lambda t: t["order"])
    return topics


# ---------------------------------------------------------------- shared

PARTIALS = {}
# Filled in by main(): page path -> page title, and topic slug -> topic. Lets any
# page link to any other by path and get the right label.
TITLES = {}
TOPICS = {}
SITUATION_CHIPS = []


AUTOLINK = []  # (compiled pattern, glossary slug), longest term first.
# Tags whose text should never be turned into a link.
NO_LINK_INSIDE = {"a", "h1", "h2", "h3", "h4", "code", "summary", "figcaption"}


def build_autolinks(terms):
    """Patterns for linking the first mention of each glossary term in a body."""
    names = []
    for t in terms:
        if t.get("autolink") is False:
            continue
        for name in [t["term"]] + list(t.get("aka") or []):
            names.append((name, t["slug"]))
    # Longest first, so "sensory overload" wins before a shorter overlapping term.
    names.sort(key=lambda n: -len(n[0]))
    return [(re.compile(r"\b%s\b" % re.escape(name).replace(r"\ ", r"[\s ]+"), re.I), slug)
            for name, slug in names]


def _link_run(text, used, remaining):
    """Link the first mention of each unused term in one run of plain text.

    All matches are found against the original text and spliced in one pass, so
    a later term can never match inside a link this function just inserted.
    """
    spans = []
    for pattern, slug in AUTOLINK:
        if slug in used:
            continue
        m = pattern.search(text)
        if m:
            spans.append((m.start(), m.end(), slug))
    spans.sort()

    chosen, end_of_last = [], 0
    for start, end, slug in spans:
        if start >= end_of_last and slug not in used and len(chosen) < remaining:
            chosen.append((start, end, slug))
            used.add(slug)
            end_of_last = end
    if not chosen:
        return text, 0

    out, prev = [], 0
    for start, end, slug in chosen:
        out.append(text[prev:start])
        out.append('<a class="gloss" href="/glossary/#%s">%s</a>' % (slug, text[start:end]))
        prev = end
    out.append(text[prev:])
    return "".join(out), len(chosen)


def autolink_glossary(body, skip_slug=None, limit=9):
    """Link first mentions of glossary terms, skipping headings and existing links."""
    if not AUTOLINK:
        return body
    used = {skip_slug} if skip_slug else set()
    out, pos, depth, linked = [], 0, 0, 0

    for tag in re.finditer(r"<[^>]+>", body):
        run = body[pos:tag.start()]
        if depth == 0 and linked < limit and run.strip():
            run, n = _link_run(run, used, limit - linked)
            linked += n
        out.append(run)
        out.append(tag.group(0))
        name = re.match(r"</?([a-zA-Z0-9]+)", tag.group(0))
        if name and name.group(1).lower() in NO_LINK_INSIDE:
            if tag.group(0).startswith("</"):
                depth = max(0, depth - 1)
            elif not tag.group(0).endswith("/>"):
                depth += 1
        pos = tag.end()

    tail = body[pos:]
    if depth == 0 and linked < limit:
        tail, _ = _link_run(tail, used, limit - linked)
    out.append(tail)
    return "".join(out)


def internal_link(path, label=None):
    # Anchored paths such as /resources/#money can have their own title.
    title = TITLES.get(path) or TITLES.get(path.split("#")[0])
    if title is None:
        fail("link to unknown page %s" % path)
    return '<a href="%s">%s</a>' % (path, esc(label or title))


def topic_tags(slugs):
    if not slugs:
        return ""
    return ('<div class="topic-tags"><span>Filed under</span>%s</div>'
            % "".join('<a href="/topics/%s/">%s</a>' % (s, esc(TOPICS[s]["title"])) for s in slugs))


def inline_css(path):
    """A stylesheet as an inline <style>, with comments and runs of whitespace removed.

    Pages are served from the edge in one round trip; a linked stylesheet adds a
    second before anything can paint, and on a phone that second trip was the
    largest part of first paint. Both stylesheets together are under 10 KB
    gzipped, so carrying them in every page costs less than waiting for them.
    """
    css = open(os.path.join(ROOT, path), encoding="utf-8").read()
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    css = re.sub(r"\s+", " ", css).strip()
    # Spaces around these never change meaning. Colons are left alone, because
    # "a :hover" and "a:hover" select different things.
    css = re.sub(r"\s*([{};,>])\s*", r"\1", css)
    return "<style>%s</style>" % css


def render(template, **values):
    if not PARTIALS:
        for name in ("head", "header", "footer"):
            PARTIALS[name] = open(os.path.join(TEMPLATES, "partials", name + ".html"),
                                  encoding="utf-8").read().rstrip()
        for href in ("/assets/fonts/fonts.css", "/assets/site.css"):
            link = '<link rel="stylesheet" href="%s">' % href
            if link not in PARTIALS["head"]:
                fail("templates/partials/head.html no longer links %s." % href)
            PARTIALS["head"] = PARTIALS["head"].replace(link, inline_css(href.lstrip("/")))
    for name, markup in PARTIALS.items():
        values.setdefault(name, markup)
    page = open(os.path.join(TEMPLATES, template), encoding="utf-8").read().format(**values)
    # Pages sit in the centred column unless their template asks for full width (book pages).
    page = page.replace('<main id="main">', '<main id="main" class="container">', 1)
    # Mark the current section in the main navigation.
    nav = values.get("nav")
    if nav:
        page = page.replace('<a href="%s">' % nav, '<a href="%s" aria-current="page">' % nav, 1)
    return page


def seo_head(title, description, path, image=None, og_type="website"):
    url = SITE + path
    t, d, image = esc(title), esc(description), image or DEFAULT_OG
    return "\n".join([
        "<title>%s</title>" % t,
        '<meta name="description" content="%s">' % d,
        '<link rel="canonical" href="%s">' % url,
        '<meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1">',
        # Claims jmstruijk.com for the Pinterest account @jmstruijkauthor; removing it unclaims the site.
        '<meta name="p:domain_verify" content="bac3c579667ea74e4c24809bd6ac0c18">',
        '<meta property="og:type" content="%s">' % og_type,
        '<meta property="og:url" content="%s">' % url,
        '<meta property="og:title" content="%s">' % t,
        '<meta property="og:description" content="%s">' % d,
        '<meta property="og:image" content="%s">' % image,
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        '<meta property="og:site_name" content="J.M. Struijk">',
        '<meta property="og:locale" content="en_US">',
        '<meta name="twitter:card" content="summary_large_image">',
        '<meta name="twitter:title" content="%s">' % t,
        '<meta name="twitter:description" content="%s">' % d,
        '<meta name="twitter:image" content="%s">' % image,
    ])


def og_image(kind, slug):
    for ext in ("jpg", "png"):
        rel = "assets/og/%s-%s.%s" % (kind, slug, ext)
        if os.path.exists(os.path.join(ROOT, rel)):
            return "%s/%s" % (SITE, rel)
    return DEFAULT_OG


def post_summary(p):
    """A BlogPosting for listing pages, complete enough for Google's Article checks."""
    return {"@type": "BlogPosting", "headline": p["title"], "url": SITE + "/blog/%s/" % p["slug"],
            "datePublished": str(p["date"]), "dateModified": str(p.get("updated") or p["date"]),
            "image": og_image("post", p["slug"]), "author": {"@id": PERSON_ID}}


def us_date(value):
    d = datetime.strptime(str(value), "%Y-%m-%d")
    return "%s %d, %d" % (d.strftime("%B"), d.day, d.year)


def human_date(value):
    return us_date(value)


def minutes(words):
    return max(1, round(words / 220))


def amazon(asin):
    return "https://www.amazon.com/dp/%s" % asin


def schema(graph):
    text = json.dumps({"@context": "https://schema.org", "@graph": graph}, indent=2, ensure_ascii=False)
    return text.replace("</", "<\\/")


def person_node():
    return {"@type": "Person", "@id": PERSON_ID, "name": AUTHOR, "url": SITE + "/",
            "description": BIO_PERSON,
            "sameAs": [e["url"] for e in PROFILES] or [AMAZON_AUTHOR]}


def publisher_ref():
    return {"@type": "Organization", "@id": PUBLISHER_ID, "name": "JMS Media Group LLC", "url": SITE + "/",
            "logo": {"@type": "ImageObject", "url": SITE + "/assets/images/logo.png",
                     "width": 512, "height": 512}}


def about_nodes(keys):
    return [{"@type": "Thing", "name": ENTITIES[k][0], "sameAs": WIKI + ENTITIES[k][1]}
            for k in keys or []]


def breadcrumbs(*trail):
    return {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": i + 1, "name": name, "item": SITE + path}
        for i, (name, path) in enumerate(trail)]}


def faq_node(url, faq):
    return {"@type": "FAQPage", "@id": url + "#faq", "mainEntity": [
        {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}}
        for q, a in faq]}


def series_label(book):
    """The cover's series line: 'ADHD Money Mastery Series · Book 1', or the book's group."""
    if book["series"]:
        if book.get("position"):
            return "%s · Book %d" % (book["series"], book["position"])
        return book["series"]
    return "%s · %s" % (group_title(book["group"]), role_label(book["role"]))


def group_title(gid):
    return SITE_LIB["groups"][gid]["title"]


def role_label(role):
    return SITE_LIB["roles"].get(role, role.title())


def theme_style(book_or_theme):
    """CSS custom properties for a book's series colours (from covers.yaml via the library)."""
    th = book_or_theme.get("theme", book_or_theme)
    return "--bg:%s;--accent:%s;--soft:%s;" % (th["bg"], th["accent"], th["soft"])


def group_theme(gid, books):
    """A group borrows the colours of its first book's series."""
    first = next(b for b in books if b["group"] == gid)
    return first["theme"]


def amazon_url(fmt):
    return amazon(fmt["asin"])


def isbn_digits(isbn):
    return re.sub(r"[^0-9X]", "", isbn or "")


AUTHOR_BOX = """<section class="author-box">
      <img src="/assets/images/author.jpg" alt="" width="562" height="900" loading="lazy" decoding="async">
      <div>
        <div class="author-label">About the author</div>
        <p><strong>J.M. Struijk</strong> is %s. The books are published by JMS Media Group LLC. <a href="/books/">See the library</a> or read <a href="/about/">more about the author</a>.</p>
      </div>
    </section>""" % BIO_SHORT


def signup_box(heading="The free toolkit", form_id="signup"):
    return """<section class="signup-box" aria-labelledby="{id}-h">
      <div>
        <h2 id="{id}-h">{heading}</h2>
        <p>Printable one-page tools for the weeks when things are hard: a daily check-in, early warning signs of burnout, a weekly energy budget and more. Free, as a PDF by email.</p>
        <p class="fine">We'll email you the toolkit, then occasional emails about ADHD, autism and new books. Every email has a one-click unsubscribe link. <a href="/toolkit/" style="color:#fff;text-decoration:underline">What is in the toolkit</a> · <a href="/privacy/" style="color:#fff;text-decoration:underline">Privacy</a></p>
      </div>
      <div>
        <form class="signup-form" action="https://assets.mailerlite.com/jsonp/2355039/forms/187741124946823019/subscribe" method="post" novalidate>
          <label for="{id}-email">Email address</label>
          <input type="email" id="{id}-email" name="fields[email]" autocomplete="email" placeholder="you@example.com" required>
          <button type="submit">Send me the toolkit</button>
        </form>
        <p class="form-status" role="status" aria-live="polite"></p>
      </div>
    </section>""".format(heading=esc(heading), id=form_id)


# Covers are 1600 x 2560 (1:1.6). Each context gives the widths it shows them at, so a phone
# never downloads more than it needs. AVIF first, then WebP, then JPEG; the variants come
# from make_cover_images.py (run by sync_library.py). Keep these in step with assets/site.css.
COVER_WIDTHS = (160, 260, 320, 400, 700)
SIZES_SHELF = "(max-width: 520px) 44vw, 157px"
SIZES_SMALL = "(max-width: 520px) 44vw, 132px"
SIZES_HERO = "(max-width: 820px) 190px, 300px"
SIZES_PATH = "(max-width: 420px) 84px, 112px"
SIZES_REL = "84px"
SIZES_CTA = "(max-width: 560px) 104px, 124px"
SIZES_TINY = "64px"
SIZES_HOME = "(max-width: 900px) 30vw, 263px"


def cover_frame(book, sizes, alt="", eager=False, badge=""):
    """A cover in a frame that hugs it. alt is empty where the title is already in the link."""
    w, h = book["cover_size"]
    loading = 'fetchpriority="high"' if eager else 'loading="lazy"'
    return '<span class="cover-frame">%s%s</span>' % (
        cover_picture(book["slug"], esc(alt), w, h, sizes, loading), badge)


def cover_picture(slug, alt, w, h, sizes, attrs):
    """<picture> for a cover: AVIF, then WebP, then the JPEG."""
    variants = lambda ext: ", ".join("/assets/covers/%s-%d.%s %dw" % (slug, n, ext, n) for n in COVER_WIDTHS)
    return ('<picture>'
            '<source type="image/avif" srcset="{avif}" sizes="{sizes}">'
            '<source type="image/webp" srcset="{webp}" sizes="{sizes}">'
            '<img src="/assets/covers/{slug}.jpg" '
            'srcset="/assets/covers/{slug}-400.jpg 400w, /assets/covers/{slug}.jpg 700w" sizes="{sizes}" '
            'alt="{alt}" width="{w}" height="{h}" {attrs} decoding="async"></picture>'
            ).format(avif=variants("avif"), webp=variants("webp"), slug=slug, sizes=sizes,
                     alt=alt, w=w, h=h, attrs=attrs)


def book_card(book, heading="h3", small=False, role=True):
    role_line = '<span class="shelf-role">%s</span>' % esc(role_label(book["role"])) if role else ""
    return ('<a class="shelf-book" href="/books/{slug}/">'
            '<span class="shelf-cover">{frame}</span>{role}'
            '<{hd} class="shelf-title">{title}</{hd}><span class="shelf-tagline">{tagline}</span></a>'
            ).format(slug=book["slug"], title=esc(book["title"]), tagline=esc(book["tagline"]), role=role_line,
                     frame=cover_frame(book, SIZES_SMALL if small else SIZES_SHELF), hd=heading)


def post_cards(posts, heading):
    if not posts:
        return ""
    cards = "".join(
        '<a class="related-card" href="/blog/%s/"><span class="related-kicker">Article</span>'
        '<span class="related-title">%s</span><span class="related-desc">%s</span></a>'
        % (p["slug"], esc(p["title"]), esc(p["description"])) for p in posts)
    return '<section class="related"><h2>%s</h2><div class="related-grid">%s</div></section>' % (heading, cards)


def formats_line(book):
    return ", ".join(FORMAT_LABEL[f["kind"]].replace(" eBook", "") for f in book["formats"])


# ---------------------------------------------------------------- articles

def print_format(book):
    """The paperback, or the first format when a book has none."""
    return next((f for f in book["formats"] if f["kind"] == "paperback"), book["formats"][0])


def paper_line(book, text):
    """One line near the top of a tool for readers who would rather have it on paper."""
    f = print_format(book)
    return ('<p class="paper-line">%s The same approach is in my printed book, <a href="/books/%s/">%s</a>: '
            '<a href="%s" rel="noopener" target="_blank">see the %s on Amazon</a>.</p>'
            % (esc(text), book["slug"], esc(book["title"]), amazon_url(f), FORMAT_LABEL[f["kind"]].lower()))


def book_cta(book, label="The book on this"):
    if not book:
        return ""
    buy = print_format(book)
    return """<aside class="book-cta" style="{style}">
      <a class="book-cta-cover" href="/books/{slug}/" tabindex="-1" aria-hidden="true">{frame}</a>
      <div class="book-cta-body">
        <div class="book-cta-label">{label}</div>
        <h2 class="book-cta-title"><a href="/books/{slug}/">{title}</a></h2>
        <p>{pitch}</p>
        <div class="book-cta-actions">
          <a class="btn btn-light" href="/books/{slug}/">About the book</a>
          <a class="btn btn-outline" style="background:transparent;border-color:rgba(255,255,255,.7)" href="{buy_url}" rel="noopener" target="_blank">{buy_label} on Amazon</a>
        </div>
      </div>
    </aside>""".format(slug=book["slug"], title=esc(book["title"]), pitch=esc(book["pitch"]), label=esc(label),
                       style=theme_style(book), buy_url=amazon_url(buy), buy_label=FORMAT_LABEL[buy["kind"]], frame=cover_frame(book, SIZES_CTA))


def render_post(post, by_post, by_book):
    path = "/blog/%s/" % post["slug"]
    url = SITE + path
    book = by_book.get(post.get("book"))
    image = og_image("post", post["slug"])

    toc = ""
    if len(post["headings"]) > 2:
        toc = ('<nav class="post-toc" aria-label="On this page"><h2>On this page</h2><ol>%s</ol></nav>'
               % "".join('<li><a href="#%s">%s</a></li>' % (hid, esc(text))
                         for text, hid in post["headings"]))

    article = {
        "@type": "BlogPosting",
        "@id": url + "#article",
        "headline": post["title"],
        "description": post["description"],
        "datePublished": str(post["date"]),
        "dateModified": str(post.get("updated") or post["date"]),
        "wordCount": post["words"],
        "timeRequired": "PT%dM" % minutes(post["words"]),
        "inLanguage": "en-US",
        "url": url,
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
        "isPartOf": {"@type": "Blog", "@id": SITE + "/blog/#blog"},
        "author": {"@id": PERSON_ID},
        "publisher": publisher_ref(),
        "image": {"@type": "ImageObject", "url": image, "width": 1200, "height": 630},
        "keywords": post.get("keywords", ""),
        "isAccessibleForFree": True,
    }
    if post.get("about"):
        article["about"] = about_nodes(post["about"])
    if post["takeaways"]:
        article["abstract"] = " ".join(post["takeaways"])
    if book:
        article["mentions"] = {"@type": "Book", "@id": SITE + "/books/%s/#book" % book["slug"],
                               "name": book["title"], "url": SITE + "/books/%s/" % book["slug"],
                               "author": {"@id": PERSON_ID}}
    graph = [article, person_node(),
             breadcrumbs((AUTHOR, "/"), ("Blog", "/blog/"), (post["title"], path))]
    if post["faq"]:
        graph.append(faq_node(url, post["faq"]))

    return render(
        "post.html",
        nav="/blog/",
        # seo_title is an optional shorter <title> for search results; the page keeps the full headline.
        seo=seo_head(post.get("seo_title") or post["title"], post["description"], path, image, "article")
            + '\n<meta property="article:published_time" content="%s">' % post["date"]
            + ('\n<meta property="article:modified_time" content="%s">' % post["updated"] if post.get("updated") else "")
            + '\n<meta property="article:author" content="J.M. Struijk">'
            + '\n<meta property="article:section" content="%s">' % esc(TOPICS[post["topics"][0]]["title"])
            + "".join('\n<meta property="article:tag" content="%s">' % esc(t.strip())
                      for t in post.get("keywords", "").split(",") if t.strip())
            + '\n<meta name="keywords" content="%s">' % esc(post.get("keywords", "")),
        schema=schema(graph),
        title=esc(post["title"]),
        description=esc(post["description"]),
        date_iso=str(post["date"]),
        date_human=human_date(post["date"]),
        reading_time=minutes(post["words"]),
        updated=('<span class="post-dot">·</span><span class="post-updated">Updated %s</span>'
                 % human_date(post["updated"])) if post.get("updated") else "",
        topics=topic_tags(post["topics"]),
        toc=toc,
        body=autolink_glossary(post["body"]),
        book_cta=book_cta(book),
        author_box=AUTHOR_BOX,
        disclaimer=DISCLAIMER_HTML,
        related=post_cards([by_post[s] for s in post.get("related") or []], "Keep reading"),
        signup=signup_box(),
    )


def render_blog_index(posts, by_book):
    cards = []
    for p in posts:
        book = ""
        if p.get("book"):
            book = '<span class="card-book">%s</span>' % esc(by_book[p["book"]]["title"])
        cards.append(
            '<article class="card"><a class="card-link" href="/blog/%s/">'
            '<div class="card-meta"><time datetime="%s">%s</time>'
            '<span class="card-dot">&middot;</span><span>%d min read</span>%s</div>'
            '<h2 class="card-title">%s</h2><p class="card-desc">%s</p>'
            '<span class="card-cta">Read the article &rarr;</span></a></article>'
            % (p["slug"], p["date"], human_date(p["date"]), minutes(p["words"]), book,
               esc(p["title"]), esc(p["description"])))

    graph = [
        {"@type": "Blog", "@id": SITE + "/blog/#blog", "url": SITE + "/blog/",
         "name": "J.M. Struijk on ADHD and autism",
         "description": "Practical writing on ADHD, autism and AuDHD from a late-diagnosed author.",
         "inLanguage": "en-US", "author": {"@id": PERSON_ID}, "publisher": publisher_ref(),
         "blogPost": [post_summary(p) for p in posts]},
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Blog", "/blog/")),
    ]
    return render(
        "blog.html",
        nav="/blog/",
        seo=seo_head("Blog: Writing on ADHD, Autism & AuDHD — J.M. Struijk",
                     "Practical articles on ADHD, autism and AuDHD by a late-diagnosed author: "
                     "the ADHD tax, rejection sensitivity, masking, burnout and task paralysis.", "/blog/"),
        schema=schema(graph), count=len(posts), cards="\n".join(cards),
        topic_chips='<nav class="topic-chips" aria-label="Browse by topic">%s</nav>'
                    % "".join('<a href="/topics/%s/">%s</a>' % (t["slug"], esc(t["title"]))
                              for t in TOPICS.values()))


# ---------------------------------------------------------------- books

def book_node(book, full=True):
    """schema.org Book for a title, with one workExample per live format (ISBN where it has one)."""
    url = SITE + "/books/%s/" % book["slug"]
    examples = []
    for f in book["formats"]:
        ex = {"@type": "Audiobook" if f["kind"] == "audiobook" else "Book",
              "@id": url + "#" + f["kind"], "name": book["title"],
              "bookFormat": FORMAT_SCHEMA[f["kind"]], "url": amazon_url(f),
              "identifier": {"@type": "PropertyValue", "propertyID": "ASIN", "value": f["asin"]},
              "author": {"@id": PERSON_ID}, "publisher": {"@id": PUBLISHER_ID}, "inLanguage": "en"}
        if f.get("isbn"):
            ex["isbn"] = isbn_digits(f["isbn"])
        if f["kind"] in ("paperback", "hardcover") and book.get("pages"):
            ex["numberOfPages"] = book["pages"]
        examples.append(ex)
    node = {"@type": "Book", "@id": url + "#book", "name": book["title"], "url": url,
            "author": {"@id": PERSON_ID}, "publisher": {"@id": PUBLISHER_ID}, "inLanguage": "en",
            "image": "%s/assets/covers/%s.jpg" % (SITE, book["slug"]),
            "sameAs": [amazon_url(f) for f in book["formats"]], "workExample": examples}
    if book["subtitle"]:
        node["alternateName"] = "%s: %s" % (book["title"], book["subtitle"])
    if full:
        node["description"] = book["description"]
        node["abstract"] = book["pitch"]
    if book.get("published"):
        node["datePublished"] = str(book["published"])
    if book["series"]:
        node["isPartOf"] = {"@type": "BookSeries", "name": book["series"]}
        if book.get("position"):
            node["position"] = book["position"]
    if full and book.get("about"):
        node["about"] = about_nodes(book["about"])
    return node


def get_the_book(book):
    rows = []
    for f in book["formats"]:
        label = FORMAT_LABEL[f["kind"]]
        meta = "ISBN %s" % f["isbn"] if f.get("isbn") else "ASIN %s" % f["asin"]
        rows.append('<li class="format"><span class="format-name">%s</span><span class="format-meta">%s</span>'
                    '<a class="btn" href="%s" rel="noopener" target="_blank" aria-label="%s of %s on Amazon">Amazon</a></li>'
                    % (label, esc(meta), amazon_url(f), label, esc(book["title"])))
    notes = []
    if book.get("kindle_subtitle") and any(f["kind"] == "kindle" for f in book["formats"]) \
            and book["kindle_subtitle"].strip() != book["subtitle"].strip():
        notes.append("The Kindle edition is listed with an earlier subtitle: <em>%s</em>." % esc(book["kindle_subtitle"]))
    notes.append("Each button opens the book's Amazon page in a new tab. This is J.M. Struijk's own book, "
                 "published by JMS Media Group LLC, which earns a royalty on each sale. The links carry "
                 "no affiliate tag.")
    n = len(book["formats"])
    return ('<section class="get-book" id="get-the-book" aria-labelledby="get-h"><h2 id="get-h">Get the book</h2>'
            '<p>Available in %s format%s.</p><ul class="formats">%s</ul>%s</section>'
            % (["", "one", "two", "three", "four"][n], "" if n == 1 else "s", "".join(rows),
               "".join('<p class="note">%s</p>' % x for x in notes)))


def series_box(book, books):
    if book["series"]:
        mates = sorted((b for b in books if b["series"] == book["series"]), key=lambda b: b.get("position") or 0)
        heading, num = book["series"], lambda b: str(b.get("position") or "")
    else:
        mates = [b for b in books if b["group"] == book["group"]]
        heading, num = "%s books" % group_title(book["group"]), lambda b: str(mates.index(b) + 1)
    items = []
    for b in mates:
        inner = '<span class="num">%s</span><span>%s</span>' % (num(b), esc(b["title"]))
        if b["slug"] == book["slug"]:
            items.append('<li class="is-current"><span aria-current="page">%s</span></li>' % inner)
        else:
            items.append('<li><a href="/books/%s/">%s</a></li>' % (b["slug"], inner))
    place = SITE_LIB["groups"][book["group"]]
    step = next((s for s in place["path"] if s["book"] == book["slug"]), None)
    where = ("In the library: %s, %s." % (place["title"].lower(), step["step"].lower())) if step else ""
    return ('<section class="series-box" aria-labelledby="series-h"><h2 id="series-h">%s</h2><ol>%s</ol>'
            '<p>%s <a href="/books/#%s">See the reading path</a>.</p></section>'
            % (esc(heading), "".join(items), esc(where), book["group"]))


def related_books(book, by_book):
    items = SITE_LIB["related"].get(book["slug"]) or []
    if not items:
        return ""
    cards = []
    for it in items:
        b = by_book[it["book"]]
        cards.append('<article class="related-book"><a href="/books/%s/" tabindex="-1" aria-hidden="true">%s</a><div>'
                     '<span class="shelf-role">%s</span><h3><a href="/books/%s/">%s</a></h3><p>%s</p></div></article>'
                     % (b["slug"], cover_frame(b, SIZES_REL), esc(group_title(b["group"])), b["slug"],
                        esc(b["title"]), esc(it["reason"])))
    return ('<section class="related" aria-labelledby="related-h"><h2 id="related-h">If you read this, you might want</h2>'
            '<div class="related-books">%s</div></section>' % "".join(cards))


def free_pages(book):
    """The free worksheets that go with a book. worker.js sends searches for the PDF to this page."""
    pdf = "/assets/downloads/worksheets/%s.pdf" % book["slug"]
    if not os.path.exists(ROOT + pdf):
        return ""
    return ('<div class="bud-download" id="free-worksheets"><div><strong>Free printable worksheets</strong> '
            'The worksheets that go with this book, as a PDF. No sign-up. Therapists, coaches and groups may '
            '<a href="/professionals/#worksheets-from-the-books">hand out copies</a>. Already have the book? '
            '<a href="#companion">Find your chapter and the free tools that go with it</a>.</div>'
            '<a class="bud-download-link" href="%s">Open the worksheets (PDF)</a></div>' % pdf)


def load_companions(by_book):
    """content/companions.yaml: for readers who own a book, where to start and which tools match."""
    name = "content/companions.yaml"
    data = yaml.safe_load(open(os.path.join(CONTENT, "companions.yaml"), encoding="utf-8"))
    if set(data) != set(by_book):
        fail("%s and the library differ: %s." % (name, ", ".join(sorted(set(data) ^ set(by_book)))))
    for slug, c in data.items():
        for row in c["start"]:
            if len(row) != 2:
                fail("%s, %s: a start row needs a situation and a place: %r" % (name, slug, row))
        for row in c["tools"]:
            if len(row) != 3 or row[2] not in TITLES:
                fail("%s, %s: a tool row needs a name, a place and a known page: %r" % (name, slug, row))
    return data


def companion(book, companions):
    """The part of a book page for people who already own the book (the QR code in it lands here)."""
    c = companions[book["slug"]]
    start = "".join('<li><span>%s</span><strong>%s</strong></li>' % (esc(a), esc(b)) for a, b in c["start"])
    tools = "".join('<li><a href="%s">%s</a><span>%s · %s</span></li>' % (href, esc(TITLES[href]), esc(tool), esc(where))
                    for tool, where, href in c["tools"])
    return ('<section class="companion" id="companion" aria-labelledby="companion-h">'
            '<span class="eyebrow">For readers</span><h2 id="companion-h">Already have the book?</h2>'
            '<h3>Find your starting point</h3><ul class="companion-start">%s</ul>'
            '<h3>Free tools that go with it</h3><ul class="companion-tools">%s</ul>'
            '<p class="companion-note">These places match copies printed since late November 2026. In an older copy the '
            'chapters are in a different order; look for the topic in the table of contents. The tools work with any copy.</p>'
            '</section>' % (start, tools))


def render_book(book, posts, books, by_book, companions):
    path = "/books/%s/" % book["slug"]
    url = SITE + path
    image = og_image("book", book["slug"])
    # seo_title (content/books/<slug>.md) optionally replaces the <title>; the page keeps the book title as H1.
    title = book.get("seo_title") or "%s: Book by J.M. Struijk" % book["title"]

    facts = []
    if book.get("pages"):
        facts.append("<span>%d pages in print</span>" % book["pages"])
    if book.get("published"):
        facts.append("<span>Published %s</span>" % us_date(book["published"]))
    facts.append("<span>%s</span>" % esc(formats_line(book)))
    facts.append('<span>By <a href="/about/">J.M. Struijk</a></span>')

    graph = [
        {"@type": "WebPage", "@id": url, "url": url, "name": title, "description": book["description"],
         "isPartOf": {"@id": WEBSITE_ID}, "mainEntity": {"@id": url + "#book"}, "inLanguage": "en-US",
         "primaryImageOfPage": "%s/assets/covers/%s.jpg" % (SITE, book["slug"])},
        book_node(book), person_node(), publisher_ref(),
        breadcrumbs((AUTHOR, "/"), ("Books", "/books/"), (book["title"], path)),
    ]
    if book["faq"]:
        graph.append(faq_node(url, book["faq"]))

    on_topic = [p for p in posts if p.get("book") == book["slug"]]
    motif = "/assets/motifs/%s.svg" % book["slug"]
    return render(
        "book.html",
        nav="/books/",
        seo=seo_head(title, book["description"], path, image, "book")
            + '\n<meta property="book:author" content="J.M. Struijk">'
            + ('\n<meta property="book:release_date" content="%s">' % book["published"] if book.get("published") else "")
            + "".join('\n<meta property="book:isbn" content="%s">' % isbn_digits(f["isbn"])
                      for f in book["formats"] if f.get("isbn"))
            + '\n<meta name="keywords" content="%s">' % esc(book.get("keywords", "")),
        schema=schema(graph),
        style=theme_style(book) + "--motif:url(%s);" % motif,
        cover=cover_frame(book, SIZES_HERO, alt="Cover of %s by J.M. Struijk" % book["title"], eager=True),
        title=esc(book["title"]),
        subtitle=('<p class="book-subtitle">%s</p>' % esc(book["subtitle"])) if book["subtitle"] else "",
        pitch=esc(book["pitch"]),
        series_label=esc(series_label(book)),
        group=book["group"], group_title=esc(group_title(book["group"])),
        facts="".join(facts),
        free_pages=free_pages(book),
        companion=companion(book, companions),
        body=autolink_glossary(book["body"]),
        get_book=get_the_book(book),
        series_box=series_box(book, books),
        related=related_books(book, by_book),
        articles=post_cards(on_topic, "Articles on this subject"),
        author_box=AUTHOR_BOX,
        disclaimer=DISCLAIMER_HTML,
    )


def library_map(books):
    cols = []
    for g in LIBRARY["groups"]:
        gid = g["id"]
        th = group_theme(gid, books)
        items = []
        for step in SITE_LIB["groups"][gid]["path"]:
            b = next(x for x in books if x["slug"] == step["book"])
            items.append('<li><a href="/books/%s/"><span class="map-role">%s</span><span>%s</span></a></li>'
                         % (b["slug"], esc(role_label(b["role"])), esc(b["title"].replace("The ", "", 1))))
        cols.append('<div class="map-col" style="%s"><h3><a href="#%s">%s</a></h3><ol>%s</ol></div>'
                    % (theme_style(th), gid, esc(SITE_LIB["groups"][gid]["title"]), "".join(items)))
    return '<div class="library-map">%s</div>' % "".join(cols)


def render_books_index(books, by_book):
    sections = []
    for g in LIBRARY["groups"]:
        gid = g["id"]
        site = SITE_LIB["groups"][gid]
        th = group_theme(gid, books)
        entry = by_book[site["path"][0]["book"]]
        steps = []
        for step in site["path"]:
            b = by_book[step["book"]]
            steps.append(
                '<li class="path-step%s" style="%s"><a href="/books/%s/" tabindex="-1" aria-hidden="true">%s</a><div>'
                '<span class="step-label">%s</span><h3><a href="/books/%s/">%s</a></h3><p>%s</p>'
                '%s<p class="formats-mini">%s</p></div></li>'
                % (" is-entry" if step["step"].lower().startswith("start") else "", theme_style(b),
                   b["slug"], cover_frame(b, SIZES_PATH), esc(step["step"]), b["slug"], esc(b["title"]),
                   esc(b["pitch"]),
                   "" if step["step"].lower().startswith("start") else '<p class="why">%s</p>' % esc(step["why"]),
                   esc(formats_line(b))))
        sections.append(
            '<section class="group" id="%s" style="%s" aria-labelledby="g-%s">'
            '<div class="group-band"><div class="group-band-text"><span class="eyebrow">%d books</span>'
            '<h2 id="g-%s">%s</h2><p>%s</p></div><img src="/assets/motifs/%s.svg" alt="" width="450" height="300" loading="lazy"></div>'
            '<ol class="path">%s</ol></section>'
            % (gid, theme_style(th), gid, len(site["path"]), gid, esc(site["title"]), esc(site["intro"]),
               entry["slug"], "".join(steps)))

    graph = [
        {"@type": "CollectionPage", "@id": SITE + "/books/", "url": SITE + "/books/",
         "name": "Books by J.M. Struijk", "isPartOf": {"@id": WEBSITE_ID}, "inLanguage": "en-US",
         "mainEntity": {"@type": "ItemList", "numberOfItems": len(books),
                        "itemListElement": [{"@type": "ListItem", "position": i + 1,
                                             "url": SITE + "/books/%s/" % b["slug"], "name": b["title"]}
                                            for i, b in enumerate(books)]}},
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Books", "/books/")),
    ]
    return render(
        "books.html",
        nav="/books/",
        seo=seo_head("Books by J.M. Struijk: ADHD, Autism & AuDHD",
                     "All %d books by J.M. Struijk for adults with ADHD, autism or both, in four groups: money, "
                     "mind and body, late diagnosis, and energy and treatment. Where to start in each." % len(books),
                     "/books/"),
        schema=schema(graph), count=len(books), library_map=library_map(books),
        map_note=esc(SITE_LIB["map_note"]), groups="\n".join(sections))


# ---------------------------------------------------------------- glossary

def render_glossary(terms, by_post, by_book):
    path = "/glossary/"
    url = SITE + path
    letters, blocks, current = [], [], None

    for t in terms:
        letter = re.sub(r"^the\s+", "", t["term"], flags=re.I)[0].upper()
        if letter != current:
            if current:
                blocks.append("    </section>")
            current = letter
            letters.append(letter)
            blocks.append('    <section class="az-letter" id="letter-%s"><h2>%s</h2>' % (letter.lower(), letter))

        see = [internal_link(target) for target in t.get("see") or []]

        aka = ""
        if t.get("aka"):
            aka = '<p class="term-aka">Also called: %s</p>' % esc(", ".join(t["aka"]))
        blocks.append(
            '      <div class="term" id="%s"><h3><a href="#%s">%s</a></h3>%s<p>%s</p>%s</div>'
            % (t["slug"], t["slug"], esc(t["term"]), aka, inline(t["definition"]),
               '<p class="term-see">Read more: %s</p>' % " · ".join(see) if see else ""))
    if current:
        blocks.append("    </section>")

    defined = []
    for t in terms:
        node = {"@type": "DefinedTerm", "@id": url + "#" + t["slug"], "name": t["term"],
                "description": plain(t["definition"]), "url": url + "#" + t["slug"],
                "inDefinedTermSet": {"@id": url + "#terms"}}
        if t.get("aka"):
            node["alternateName"] = t["aka"]
        if t.get("entity"):
            node["sameAs"] = WIKI + ENTITIES[t["entity"]][1]
        defined.append(node)

    graph = [
        {"@type": "DefinedTermSet", "@id": url + "#terms",
         "name": "Glossary of ADHD and autism terms", "url": url,
         "description": "Plain-language definitions of ADHD, autism and AuDHD terms.",
         "inLanguage": "en-US", "creator": {"@id": PERSON_ID}, "hasDefinedTerm": defined},
        {"@type": "WebPage", "@id": url, "url": url, "name": "ADHD and Autism Glossary",
         "isPartOf": {"@id": WEBSITE_ID}, "mainEntity": {"@id": url + "#terms"}, "inLanguage": "en-US"},
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Glossary", path)),
    ]
    return render(
        "glossary.html",
        nav="/blog/",
        seo=seo_head("ADHD & Autism Glossary: %d Terms in Plain Words — J.M. Struijk" % len(terms),
                     "Plain definitions of %d ADHD and autism terms: masking, stimming, AuDHD, rejection "
                     "sensitive dysphoria, time blindness, the ADHD tax and more." % len(terms), path),
        schema=schema(graph),
        count=len(terms),
        az="".join('<a href="#letter-%s">%s</a>' % (l.lower(), l) for l in letters),
        terms="\n".join(blocks),
        disclaimer=DISCLAIMER_HTML,
    )


def render_404(posts, books):
    recent = "\n".join('      <li><a href="/blog/%s/">%s</a></li>' % (p["slug"], esc(p["title"]))
                       for p in posts[:6])
    return render("404.html", book_count=len(books), post_count=len(posts), recent=recent,
                  seo="<title>Page not found · J.M. Struijk</title>\n<meta name=\"robots\" content=\"noindex\">")


# ---------------------------------------------------------------- directory

def resource_item(item):
    region = '<span class="res-region">%s</span>' % esc(item["region"]) if item.get("region") else ""
    detail = '<p class="res-detail">%s</p>' % esc(item["detail"]) if item.get("detail") else ""
    return ('<li class="res-item"><div class="res-head"><a class="res-name" href="%s" target="_blank" '
            'rel="noopener">%s</a>%s</div>%s<p class="res-desc">%s</p></li>'
            % (esc(item["url"]), esc(item["name"]), region, detail, esc(item["description"])))


def resource_section(section, heading="h2"):
    see = '<p class="res-see">Related: %s</p>' % internal_link(section["see"]) if section.get("see") else ""
    return ('<section class="res-section%s" id="%s"><%s>%s</%s><p class="res-intro">%s</p>'
            '<ul class="res-list">%s</ul>%s</section>'
            % (" res-crisis" if section["id"] == "crisis" else "", section["id"], heading,
               esc(section["title"]), heading, esc(section["intro"]),
               "".join(resource_item(i) for i in section["items"]), see))


def render_resources(sections):
    path = "/resources/"
    url = SITE + path
    count = sum(len(s["items"]) for s in sections)
    checked_file = os.path.join(CONTENT, "resources-checked.txt")
    checked = ""
    if os.path.exists(checked_file):
        checked = '<p class="res-checked">Links last checked %s.</p>' % human_date(open(checked_file).read().strip())
    items, n = [], 0
    for s in sections:
        for i in s["items"]:
            n += 1
            node = {"@type": "WebPage", "name": i["name"], "url": i["url"], "description": i["description"]}
            items.append({"@type": "ListItem", "position": n, "item": node})
    graph = [
        {"@type": "CollectionPage", "@id": url, "url": url,
         "name": "ADHD and Autism Resources for Adults", "isPartOf": {"@id": WEBSITE_ID},
         "inLanguage": "en-US", "about": about_nodes(["adhd", "autism"]),
         "mainEntity": {"@type": "ItemList", "numberOfItems": count, "itemListElement": items}},
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Resources", path)),
    ]
    return render(
        "resources.html",
        seo=seo_head("ADHD & Autism Resources for Adults: Helplines, Assessment, Work",
                     "A checked directory of ADHD and autism organisations, crisis lines, assessment "
                     "guidance, screeners, peer support, work rights and free debt advice.", path),
        schema=schema(graph), count=count, checked=checked,
        jump="".join('<a href="#%s">%s</a>' % (s["id"], esc(s["title"])) for s in sections),
        sections="\n".join(resource_section(s) for s in sections),
        disclaimer=DISCLAIMER_HTML)


# ---------------------------------------------------------------- start here

def render_start(situations, by_book, books):
    path = "/start/"
    chips = "\n".join('      <a href="#%s">%s</a>' % (s["id"], esc(s["chip"])) for s in situations)
    blocks = []
    for g in LIBRARY["groups"]:
        gid = g["id"]
        here = [s for s in situations if s["group"] == gid]
        if not here:
            continue
        blocks.append('    <h2 class="start-group" style="%s">%s</h2>'
                      % (theme_style(group_theme(gid, books)), esc(SITE_LIB["groups"][gid]["title"])))
        for s in here:
            picks = []
            for i, slug in enumerate(s["books"]):
                b = by_book[slug]
                picks.append('<a class="situation-book" href="/books/%s/">%s<span><span class="situation-book-label">'
                             '%s</span><strong>%s</strong></span></a>'
                             % (b["slug"], cover_frame(b, SIZES_TINY), "The book for this" if i == 0 else "Also useful",
                                esc(b["title"])))
            blocks.append(
                '    <section class="situation" id="%s" aria-labelledby="s-%s"><div class="situation-text"><h3 id="s-%s">%s</h3><p>%s</p>'
                '<ul class="situation-links">%s</ul></div><div class="situation-books">%s</div></section>'
                % (s["id"], s["id"], s["id"], esc(s["question"]), esc(s["answer"]),
                   "".join("<li>%s</li>" % internal_link(l) for l in s["links"]), "".join(picks)))
    graph = [
        {"@type": "WebPage", "@id": SITE + path, "url": SITE + path, "name": "Start here",
         "description": "Where to begin with ADHD, autism or AuDHD, by situation: the article, free tool and book "
                        "for each.", "isPartOf": {"@id": WEBSITE_ID},
         "inLanguage": "en-US", "about": about_nodes(["adhd", "autism"])},
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Start here", path)),
    ]
    return render(
        "start.html",
        nav="/start/",
        seo=seo_head("Start Here: Where to Begin With ADHD, Autism or AuDHD",
                     "Not sure where to start? Pick what is costing you most, from money and burnout to "
                     "overthinking, masking and work, and find the right article, free tool and book.", path),
        schema=schema(graph), chips=chips, situations="\n".join(blocks), disclaimer=DISCLAIMER_HTML)


# ---------------------------------------------------------------- topics

def render_topic(topic, posts, books, by_book, terms_by_slug, resources_by_id):
    path = "/topics/%s/" % topic["slug"]
    url = SITE + path
    articles = [p for p in posts if topic["slug"] in p["topics"]]

    tool = ""
    if topic.get("tool"):
        tool = ('<aside class="tool-cta"><div><span class="tool-cta-label">Free tool</span>'
                '<strong>%s</strong><p>See roughly what late fees, forgotten subscriptions and impulse buys '
                'cost you, by category.</p></div><a class="btn-amazon" href="%s">Open the calculator</a></aside>'
                % (esc(TITLES[topic["tool"]]), topic["tool"]))

    shelf = ""
    if topic.get("books"):
        shelf = ('<section class="related"><h2>Books</h2><div class="shelf-grid shelf-grid-small">%s</div></section>'
                 % "".join(book_card(by_book[b]) for b in topic["books"]))

    terms = ""
    if topic.get("terms"):
        terms = ('<section class="related"><h2>Key terms</h2><dl class="topic-terms">%s</dl></section>'
                 % "".join('<div><dt><a href="/glossary/#%s">%s</a></dt><dd>%s</dd></div>'
                           % (t, esc(terms_by_slug[t]["term"]), esc(first_sentence(terms_by_slug[t]["definition"])))
                           for t in topic["terms"]))

    help_ = ""
    if topic.get("resources"):
        help_ = ('<section class="related topic-resources"><h2>Organisations and help</h2>%s</section>'
                 % "".join(resource_section(resources_by_id[r], "h3") for r in topic["resources"]))

    others = ('<nav class="topic-chips topic-chips-end" aria-label="Other topics"><span>Other topics</span>%s</nav>'
              % "".join('<a href="/topics/%s/">%s</a>' % (t["slug"], esc(t["title"]))
                        for t in TOPICS.values() if t["slug"] != topic["slug"]))

    graph = [
        {"@type": "CollectionPage", "@id": url, "url": url, "name": topic["title"],
         "description": topic["description"], "isPartOf": {"@id": WEBSITE_ID}, "inLanguage": "en-US",
         "about": about_nodes(topic.get("about")),
         "hasPart": [post_summary(p) for p in articles]},
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Topics", "/topics/"), (topic["title"], path)),
    ]
    return render(
        "topic.html",
        nav="/blog/",
        seo=seo_head(topic.get("seo_title") or "%s — J.M. Struijk" % topic["title"], topic["description"], path,
                     og_image("topic", topic["slug"])),
        schema=schema(graph), title=esc(topic["title"]), description=esc(topic["description"]),
        body=autolink_glossary(topic["body"]), tool=tool, articles=post_cards(articles, "Articles"), books=shelf,
        terms=terms, resources=help_, other_topics=others, disclaimer=DISCLAIMER_HTML)


def render_topics_index(topics, posts):
    cards = []
    for t in topics:
        n = sum(1 for p in posts if t["slug"] in p["topics"])
        cards.append('    <a class="topic-card" href="/topics/%s/"><h2>%s</h2><p>%s</p>'
                     '<span class="topic-count">%d article%s · %d book%s</span></a>'
                     % (t["slug"], esc(t["title"]), esc(t["description"]), n, "" if n == 1 else "s",
                        len(t.get("books") or []), "" if len(t.get("books") or []) == 1 else "s"))
    graph = [
        {"@type": "CollectionPage", "@id": SITE + "/topics/", "url": SITE + "/topics/",
         "name": "Topics", "isPartOf": {"@id": WEBSITE_ID}, "inLanguage": "en-US",
         "hasPart": [{"@type": "CollectionPage", "name": t["title"], "url": SITE + "/topics/%s/" % t["slug"]}
                     for t in topics]},
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Topics", "/topics/")),
    ]
    return render(
        "topics.html",
        nav="/blog/",
        seo=seo_head("Topics: ADHD, Autism, Money and Burnout — J.M. Struijk",
                     "Browse articles, books and tools on ADHD and autism by subject: money, everyday ADHD, "
                     "late diagnosis, autism in adults, and burnout.", "/topics/"),
        schema=schema(graph), cards="\n".join(cards))


# ---------------------------------------------------------------- calculator

CALC_PATH = "/tools/adhd-tax-calculator/"

CALC_EXPLAINER = """## What counts as the ADHD tax

The ADHD tax is money that leaves your account because of how your brain works rather than because of anything you chose to buy. Late fees on bills you could afford, subscriptions you meant to cancel, a second charger because the first one is somewhere in the house. None of it is a decision, which is why it rarely shows up as a line in a budget.

The seven categories here come from the ADHD Tax Calculator worksheet in Chapter 1 of [The ADHD Tax](/books/adhd-tax/). If you prefer paper, the same worksheet is in the free [printable worksheets](/adhd-tax-worksheets/).

## What to leave out

Ask one question about each charge: would you willingly pay for it again? If yes, leave it out. A dinner delivery you planned and enjoyed is not ADHD tax. The delivery you ordered because the groceries had gone off in the fridge is.

Count each charge once. If it could go in two places, pick one and move on.

## One month or three

One month is enough to see the pattern, and it is what the worksheet in the book uses. Three months gives a better estimate, because yearly renewals and parking tickets don't turn up every month. Choose the three-month option above, enter the totals for all three, and the calculator divides by three for you.

## Reading your result

The ten-year figure is there to make the number concrete, not to make you feel bad. In my experience the total is often larger than expected and more fixable than feared, because a handful of sources tend to account for most of it.

Start with your top category and nothing else. If it is the forgetting tax, the free [subscription audit](/tools/subscription-audit/) is the next step. For the late tax it is autopay, and for the impulse tax the [impulse spending checklist](/tools/impulse-spending-checklist/). One change that sticks is worth more than a plan to fix everything. The article on [what the ADHD tax costs](/blog/adhd-tax-what-it-costs/) explains each category in more depth.

## Common questions

### What is the ADHD tax?

A community term for the money lost to ADHD-related difficulties: late fees, forgotten subscriptions, replacing things you already own, and paying extra for convenience when the cheaper option had too many steps. It is not an official financial or clinical term.

### Is my information stored or sent anywhere?

Nothing you enter is sent anywhere. The calculation happens in your browser, and your numbers are remembered only on this device, if your browser allows it, so you can come back to them. The Clear button removes them.

### How accurate is the result?

As accurate as your estimates. One month of bank and card statements shows the pattern. Three months gives a fairer monthly figure, and the calculator does the dividing. The yearly and ten-year figures assume every month looks like the ones you entered.

### Where do the categories come from?

From the ADHD Tax Calculator worksheet in Chapter 1 of The ADHD Tax by J.M. Struijk. The calculator uses the same seven categories so the tool and the book give the same answer.

### What should I do with my total?

Pick the single largest category and fix one thing in it, usually autopay for late fees or a subscription audit for forgotten renewals. The tip shown for each of your top categories is a good first move."""


def render_calculator(categories, by_book):
    fieldsets = []
    for cat in categories:
        rows = "".join(
            '<label class="calc-row"><span>%s</span><input type="text" inputmode="decimal" autocomplete="off" '
            'name="%s-%d" data-cat="%s" placeholder="0"></label>' % (esc(item), cat["id"], i, cat["id"])
            for i, item in enumerate(cat["items"]))
        fieldsets.append(
            '        <fieldset class="calc-cat"><legend>%s</legend><p class="calc-blurb">%s</p>'
            '<div class="calc-rows">%s</div><div class="calc-subtotal">Monthly subtotal '
            '<strong data-subtotal="%s">0</strong></div></fieldset>'
            % (esc(cat["name"]), esc(cat["blurb"]), rows, cat["id"]))
        if cat["link"] not in TITLES:
            fail("calculator category '%s' links to unknown page %s." % (cat["id"], cat["link"]))

    data = json.dumps([{"id": c["id"], "name": c["name"], "tip": c["tip"], "link": c["link"]} for c in categories],
                      ensure_ascii=False).replace("</", "<\\/")
    body, _, _, faq = render_markdown(CALC_EXPLAINER)
    url = SITE + CALC_PATH
    graph = [
        {"@type": "WebApplication", "@id": url + "#app", "name": "ADHD Tax Calculator", "url": url,
         "description": "Estimate what late fees, forgotten subscriptions, impulse buys and lost items cost you "
                        "each month, by category, using the worksheet from The ADHD Tax.",
         "applicationCategory": "FinanceApplication", "operatingSystem": "Any",
         "browserRequirements": "Requires JavaScript", "isAccessibleForFree": True,
         "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
         "author": {"@id": PERSON_ID}, "about": about_nodes(["adhd"]),
         "isBasedOn": {"@id": SITE + "/books/adhd-tax/#book"}},
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("ADHD and money", "/topics/adhd-and-money/"), ("ADHD Tax Calculator", CALC_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "calculator.html",
        nav="/tools/",
        seo=seo_head("ADHD Tax Calculator: What Is ADHD Costing You?",
                     "Free ADHD Tax Calculator: add up late fees, forgotten subscriptions, impulse buys and lost "
                     "items to see your monthly, yearly and ten-year cost.", CALC_PATH, og_image("tool", "adhd-tax-calculator")),
        schema=schema(graph), fieldsets="\n".join(fieldsets), explainer=body, data=data,
        book_cta=book_cta(by_book["adhd-tax"]), author_box=AUTHOR_BOX, disclaimer=DISCLAIMER_HTML)


# ---------------------------------------------------------------- about

def render_about(books, posts):
    path = "/about/"
    url = SITE + path
    meta, body = read_source(os.path.join(CONTENT, "about.md"))
    require(meta, ("title", "description"), "content/about.md")
    check_about(meta.get("about"), "content/about.md")
    rendered, _, _, faq = render_markdown(body)

    person = person_node()
    person.update({
        "jobTitle": "Author",
        "image": SITE + "/assets/images/author.jpg",
        "mainEntityOfPage": {"@id": url},
        "worksFor": {"@id": PUBLISHER_ID},
        "knowsAbout": ["ADHD in adults", "Autism in adults", "AuDHD", "Late diagnosis of ADHD",
                       "Late diagnosis of autism", "Executive dysfunction", "Autistic burnout",
                       "Masking", "Sensory overload", "ADHD and personal finance"],
    })
    graph = [
        {"@type": "AboutPage", "@id": url, "url": url, "name": meta["title"],
         "description": meta["description"], "isPartOf": {"@id": WEBSITE_ID},
         "inLanguage": "en-US", "mainEntity": {"@id": PERSON_ID}},
        person, publisher_ref(),
        breadcrumbs((AUTHOR, "/"), ("About", path)),
    ]
    shelf = ('<section class="related"><h2>The books</h2><div class="shelf-grid shelf-grid-small">%s</div></section>'
             % "".join(book_card(b, small=True, role=False) for b in books))
    if len(PROFILES) > 1:
        shelf += ('<section class="related"><h2>Find me elsewhere</h2><ul class="profile-list">%s</ul></section>'
                  % "".join('<li><a href="%s" target="_blank" rel="noopener me">%s</a></li>'
                            % (esc(e["url"]), esc(e["name"])) for e in PROFILES))
    return render(
        "about.html",
        nav="/about/",
        seo=seo_head("About J.M. Struijk, ADHD & Autistic Author", meta["description"], path,
                     og_image("page", "about"), "profile")
            + '\n<meta name="keywords" content="%s">' % esc(meta.get("keywords", "")),
        schema=schema(graph), description=esc(meta["description"]),
        body=autolink_glossary(rendered), shelf=shelf,
        book_count=len(books), post_count=len(posts), disclaimer=DISCLAIMER_HTML)


def render_privacy():
    path = "/privacy/"
    meta, body = read_source(os.path.join(CONTENT, "privacy.md"))
    require(meta, ("title", "description", "updated"), "content/privacy.md")
    rendered, _, _, _ = render_markdown(body)
    graph = [
        {"@type": "WebPage", "@id": SITE + path, "url": SITE + path, "name": meta["title"],
         "description": meta["description"], "isPartOf": {"@id": WEBSITE_ID}, "inLanguage": "en-US"},
        publisher_ref(),
        breadcrumbs((AUTHOR, "/"), ("Privacy", path)),
    ]
    return render(
        "privacy.html",
        nav="",
        seo=seo_head("Privacy Policy | J.M. Struijk", meta["description"], path),
        schema=schema(graph), description=esc(meta["description"]), body=rendered,
        updated=esc(str(meta["updated"])))


# ---------------------------------------------------------------- tools

SUB_PATH = "/tools/subscription-audit/"

SUB_EXPLAINER = """## Why subscriptions are the ADHD tax at its purest

Nothing about a forgotten subscription was ever a decision. You signed up once, for a reason that was good at the time, and the charge kept arriving because cancelling needs you to remember something boring at a moment when nothing is prompting you.

That is why they are also the most recoverable part. Unlike impulse spending, which needs a system and some self-knowledge, this one can often be dealt with in an afternoon. One pass through a statement and a handful of cancellations stops those charges.

## Doing it properly

Work from statements, not memory. Almost everyone underestimates, because the ones you forget are precisely the ones you cannot recall. Check a second card and any payment service you use, since those are where the oldest ones hide.

Watch for annual charges. A yearly renewal will not appear on one month's statement and is often the largest single item people find. If you can, scan a full year.

Treat "unsure" as a real answer rather than a reason to stop. Mark it, finish the list, and come back. Unsure items are often free trials you forgot converted, and the decision is easier once you can see the yearly figure next to it.

Then cancel the same day. This is the part that fails. A list of subscriptions you intend to cancel is just another [doom pile](/blog/adhd-doom-piles/), and it will still be there in six months. If a cancellation needs a phone call, put that call in the calendar before you close the laptop.

## What to do with the money

Something automatic, ideally the same week, or it will quietly be absorbed. Moving the saved amount into a separate account on a standing order is the version most likely to survive, because it does not depend on you deciding again next month.

## Common questions

### How do I find subscriptions I have forgotten about?

Work through bank and credit card statements line by line rather than from memory, including any second card and payment services such as PayPal. Scan a full year if you can, because annual renewals will not show up in a single month and are often the biggest items.

### Is my information stored or sent anywhere?

No. The tool runs entirely in your browser, and your list is kept only on this device, if your browser allows it, so you can come back to it. The Clear button removes it.

### Why do people with ADHD accumulate subscriptions?

Because cancelling requires remembering a boring task with no deadline and no prompt, which is the exact shape of task ADHD finds hardest. Each individual charge is small enough to feel not worth the friction, and they compound for the same reason.

### What counts as a subscription?

Anything that recurs without you deciding again: streaming, music, cloud storage, apps, software, memberships, delivery services, insurance add-ons, phone extras, and donations you set up once. Small recurring charges count, since they are the ones that survive.

### What should I do after the audit?

Cancel the cancels the same day, then move the saved amount somewhere automatically. [The ADHD Tax](/books/adhd-tax/) covers the wider pattern, and the [ADHD Tax Calculator](/tools/adhd-tax-calculator/) adds up the rest of it."""


def render_subscription_audit(by_book):
    url = SITE + SUB_PATH
    body, _, _, faq = render_markdown(SUB_EXPLAINER)
    graph = [
        {"@type": "WebApplication", "@id": url + "#app", "name": "Subscription Audit", "url": url,
         "description": "List recurring charges, mark what to cancel, and see what cancelling is worth "
                        "over a year. Built for finding forgotten subscriptions.",
         "applicationCategory": "FinanceApplication", "operatingSystem": "Any",
         "browserRequirements": "Requires JavaScript", "isAccessibleForFree": True,
         "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
         "author": {"@id": PERSON_ID}, "about": about_nodes(["adhd"])},
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("Subscription Audit", SUB_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "subscription-audit.html",
        nav="/tools/",
        seo=seo_head("Subscription Audit: Find What You Forgot You Pay For",
                     "Free subscription audit tool. List recurring charges, mark what to cancel, and see "
                     "the yearly saving. Nothing leaves your browser.", SUB_PATH,
                     og_image("tool", "subscription-audit")),
        schema=schema(graph), explainer=autolink_glossary(body),
        book_cta=book_cta(by_book["adhd-tax"]), author_box=AUTHOR_BOX, disclaimer=DISCLAIMER_HTML)


# The spreadsheet is written by make_budget_xlsx.py and follows The ADHD Budget
# Planner's own structure, so the online tool, the file and the book agree.
BUDGET_PATH = "/tools/adhd-budget-template/"
BUDGET_XLSX = "/assets/downloads/adhd-budget-planner/ADHD-Budget-Template.xlsx"

BUDGET_EXPLAINER = """## Why budgets fail with ADHD

Most budgets ask for the same thing: record every purchase, in the right category, every day, with no end date. That is a daily memory task with no deadline and nothing prompting it, which is close to the worst possible task to hand an ADHD brain. So the budget lasts a few weeks, a busy week arrives, it falls behind, and catching up starts to feel worse than giving up.

The problem in that story is the design. A budget that only works while you are consistent will fail the first time you are not.

## What this template does differently

There are three flexible categories, and that is deliberate. Each category is a decision you have to make at the till, and decisions tend to run out before the money does.

The number you check is weekly. A month is long enough to lose track of entirely, while one figure for the week is something you can carry in your head from Monday to Sunday.

Bills get a due day and an autopay column in place of a daily spending log. For a lot of people with ADHD the costliest mistakes are bills paid late, so the template points your attention at the dates.

It has a line for the [ADHD tax](/blog/adhd-tax-what-it-costs/). The article on [ADHD and money problems](/blog/adhd-and-money-problems/) explains where it comes from. Late fees, forgotten subscriptions and buying something twice are going to happen, and a plan that pretends otherwise breaks the first time one does. Giving them a figure means one late fee is already accounted for.

And missing a week costs nothing. The spreadsheet numbers its check-ins instead of dating them, so after a gap you carry on at the next row.

## How to use it

Setting it up takes one sitting, about an hour if you work from statements. Enter what arrives each month after tax, then list every bill with its due day. Use statements for this, not memory, because the bills you forget are exactly the ones you cannot recall.

Then move as many bills as you can onto autopay. Each one you move is a date you no longer have to remember.

After that it is ten minutes a week. Look at the weekly number, compare it with what you spent, and if it is off, change one thing and leave the rest alone. Rebuilding the whole system is usually how a budget gets abandoned.

If you are paid every two weeks, the [Biweekly Budget Template](/tools/biweekly-budget-template/) sorts your bills by paycheck.

If there is money left over and you have debts, the free [ADHD Debt Payoff Spreadsheet](/tools/adhd-debt-payoff-spreadsheet/) shows which one to put it towards.

## Using it in Google Sheets or Excel

Download the template and open it in Excel or Numbers directly. For Google Sheets, open Sheets, choose File, then Import, then Upload, and pick the file. Every total is a formula, so it keeps working once it is in your account.

The spreadsheet has two sheets the online version does not: a weekly check-in numbered for 52 weeks, and an ADHD Tax log for writing down late fees and replacement buys as they happen. A few months of that log shows you where the money actually leaks.

## Common questions

### What is an ADHD-friendly budget?

One designed around how ADHD affects follow-through, instead of one that assumes daily consistency. In practice that means few categories, a weekly figure in place of daily tracking, bills on autopay wherever possible, and a structure that survives a missed week without being rebuilt.

### Is there a free ADHD budget template for Google Sheets?

Yes. The template on this page is a free Excel file that imports into Google Sheets through File, Import, Upload, with its formulas intact. There is no sign-up and no email address needed.

### Does the template work in Excel?

Yes. It is a standard .xlsx file and opens directly in Excel and Numbers. The totals are formulas, so they update as you type.

### Why do I keep giving up on budgets?

Usually because the budget needs daily attention, and the first week that attention slips, the budget falls behind and becomes something to avoid. That is a design problem, not a personal failing. A budget built around a weekly check-in and automated bills has far less to fall behind on.

### How often should I check my budget if I have ADHD?

Once a week, for about ten minutes, is a rhythm a lot of people with ADHD can actually keep. In my experience daily checking is hard to keep up, and monthly leaves too long between looks to catch problems early.

### How much should the ADHD tax buffer be?

There is no standard figure, because it depends on your own pattern. The [ADHD Tax Calculator](/tools/adhd-tax-calculator/) adds up what late fees, forgotten subscriptions and replacements actually cost you, which gives a realistic starting number.

### Is there a Notion version?

Yes. There is a free [ADHD budget template for Notion](/adhd-notion-templates/#budget), a single page you can duplicate into your own workspace.

### Is my information stored or sent anywhere?

No. The online tool runs entirely in your browser and keeps your figures only on this device, if your browser allows it, so you can come back to them. The Clear button removes them. The spreadsheet lives wherever you save it."""


def render_budget_template(by_book):
    url = SITE + BUDGET_PATH
    body, _, _, faq = render_markdown(BUDGET_EXPLAINER)
    graph = [
        {"@type": "WebApplication", "@id": url + "#app", "name": "ADHD Budget Template", "url": url,
         "description": "A budget built for ADHD: bills with due days and autopay, three flexible "
                        "categories, an ADHD tax line and one weekly spending figure.",
         "applicationCategory": "FinanceApplication", "operatingSystem": "Any",
         "browserRequirements": "Requires JavaScript", "isAccessibleForFree": True,
         "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
         "author": {"@id": PERSON_ID}, "about": about_nodes(["adhd", "executive-dysfunction"])},
        {"@type": "DigitalDocument", "@id": url + "#spreadsheet", "name": "ADHD Budget Template (.xlsx)",
         "url": SITE + BUDGET_XLSX, "isAccessibleForFree": True, "author": {"@id": PERSON_ID},
         "encodingFormat": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
         "description": "Spreadsheet version for Excel, Numbers and Google Sheets, with a bills list, "
                        "a money map, a 52-week check-in and an ADHD Tax log."},
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("ADHD Budget Template", BUDGET_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "budget-template.html",
        nav="/tools/",
        seo=seo_head("Free ADHD Budget Template for Excel and Google Sheets",
                     "A free ADHD-friendly budget template: bills with due dates and autopay, three flexible "
                     "categories and one weekly number. Use it online or download the spreadsheet.",
                     BUDGET_PATH, og_image("tool", "adhd-budget-template")),
        schema=schema(graph), explainer=autolink_glossary(body),
        paper_line=paper_line(by_book["adhd-budget-planner"], "Would you rather write it down?"),
        book_cta=book_cta(by_book["adhd-budget-planner"]), author_box=AUTHOR_BOX, disclaimer=DISCLAIMER_HTML)


# The spreadsheet is written by make_paycheck_xlsx.py; assets/paycheck-budget.js does the same sums.
PAY_PATH = "/tools/biweekly-budget-template/"
PAY_XLSX = "/assets/downloads/adhd-budget-planner/Biweekly-Budget-Template.xlsx"

PAY_EXPLAINER = """## Why budget by paycheck

Bills come by the month and your pay comes every two weeks, so the two never line up. One paycheck has the rent in it and the next one looks like free money. A monthly budget can balance perfectly and still leave you short in the first week.

A paycheck budget asks a smaller question: what does this money have to cover before the next lot arrives? With ADHD that is easier to work with, because the deadline is close and there is only one number to remember.

## How the template works

Each bill goes to the paycheck that arrives on or before its due day. If rent is due on the 1st and you are paid on the 25th, rent comes out of the paycheck from the 25th.

Then it looks ahead. If a later paycheck has more bills than it can pay, the tool tells you how much to keep back now. This is the step people tend to miss, and the reason a "good" paycheck can disappear just before a bad one.

What is left is yours for groceries, transport and everything else until the next payday. The figure per week is there because two weeks is a long time to make money last.

## An example

Say you get 1,600 every two weeks. Rent is 1,700 and is due on the 1st. Energy is 150 on the 10th, your phone is 40 on the 20th and insurance is 110 on the 28th.

The paycheck from 15 January pays the phone and insurance, 150 in total, so it looks as if 1,450 is yours to spend. The next one, from 29 January, has to pay rent and energy, 1,850 in total. That is 250 more than you get.

So the tool tells you to keep 250 back from the first paycheck, and shows 1,200 as the amount you can spend.

## Months with three paychecks

Paid every two weeks, you get 26 paychecks a year. Twelve months of two makes 24, so two of them are extra, and most years that means two months with three paydays. The tool names the next one for you.

It helps to decide beforehand where that money goes. It could be a month of rent put aside so you stop running behind, a debt, or an annual bill. The [ADHD Debt Payoff Spreadsheet](/tools/adhd-debt-payoff-spreadsheet/) shows what an extra payment does.

## Making it stick with ADHD

Look at it on payday and leave it alone in between. Set one repeating alarm for the morning you get paid.

Move the bill money on that same day. If your bank lets you have a second account, send the bills and the amount to keep back there, so that the balance you see is the balance you can spend.

Ask companies to move due dates. Some will, and having bills land a few days after payday saves a lot of remembering. The [bill tracker](/tools/bill-tracker/) and the article on [paying bills on time with ADHD](/blog/adhd-paying-bills-on-time/) help with the rest.

If you stop using it for three months, nothing breaks. Open the page again and the dates have moved to your current paycheck by themselves.

## Prefer Excel or Google Sheets?

There is a [spreadsheet version (.xlsx)](/assets/downloads/adhd-budget-planner/Biweekly-Budget-Template.xlsx) with the same sums for 13 paychecks. In Google Sheets, choose File, then Import, then Upload. The page you are on is easier on a phone, because it moves the dates for you.

If you are paid once a month, use the [ADHD Budget Template](/tools/adhd-budget-template/) instead.

This is a calculator and does not give financial advice. If you can't cover rent, energy or food, start with [free money advice](/resources/#money).

## Common questions

### How do I make a biweekly budget?

Write down your paydays, then put each bill with the last payday before it is due. Add up the bills for each paycheck and take that away from your pay. What is left has to last until the next payday. The tool above does this for you.

### What if one paycheck can't cover all its bills?

Keep some money back from the paycheck before it. The tool works out how much. If it says your bills come to more than your pay, moving money around won't fix it, and a due date, a bill or your income has to change.

### Does it work if I am paid twice a month?

Yes. Choose "On the 1st and 15th" or "On the 15th and last day". Twice a month is 24 paychecks a year, and every two weeks is 26.

### Is there a biweekly budget template for Google Sheets?

Yes. The free .xlsx file on this page opens in Excel, Numbers and Google Sheets, with its formulas intact. There is no sign-up.

### What do I do with the third paycheck?

Give it a job before it arrives, because unplanned money is easy to spend. Common choices are getting a month ahead on rent, paying off a debt or covering an annual bill.

### Is my information stored or sent anywhere?

No. The tool runs in your browser and keeps your figures only on this device, if your browser allows it. The Clear button removes them."""


def render_paycheck_budget(by_book):
    url = SITE + PAY_PATH
    body, _, _, faq = render_markdown(PAY_EXPLAINER)
    graph = [
        dict(tool_app(url, "Biweekly Budget Template",
                      "A paycheck budget for adults with ADHD: enter your pay and bills, and see which bills come out of "
                      "which paycheck, what to keep back and what is safe to spend until the next payday.",
                      ["adhd"]), applicationCategory="FinanceApplication"),
        {"@type": "DigitalDocument", "@id": url + "#spreadsheet", "name": "Biweekly Budget Template (.xlsx)",
         "url": SITE + PAY_XLSX, "isAccessibleForFree": True, "author": {"@id": PERSON_ID},
         "encodingFormat": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
         "description": "Spreadsheet version for Excel, Numbers and Google Sheets, covering 13 paychecks and 20 bills."},
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("Biweekly Budget Template", PAY_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "paycheck-budget.html",
        nav="/tools/",
        seo=seo_head("Free Biweekly Budget Template: Budget by Paycheck",
                     "A free biweekly budget template that sorts your bills by paycheck and shows what is safe to spend "
                     "until the next payday. Use it online, in Excel or Google Sheets.",
                     PAY_PATH, og_image("tool", "biweekly-budget-template")),
        schema=schema(graph), explainer=autolink_glossary(body),
        paper_line=paper_line(by_book["adhd-budget-planner"], "Would you rather write it down?"),
        book_cta=book_cta(by_book["adhd-budget-planner"]), author_box=AUTHOR_BOX, disclaimer=DISCLAIMER_HTML)


# The spreadsheet is written by make_debt_xlsx.py; assets/debt-payoff.js does the same sums.
DEBT_PATH = "/tools/adhd-debt-payoff-spreadsheet/"
DEBT_XLSX = "/assets/downloads/adhd-debt-payoff-workbook/ADHD-Debt-Payoff-Spreadsheet.xlsx"

DEBT_EXPLAINER = """## What makes it ADHD-friendly

Most payoff spreadsheets expect you to keep them up every month for years. ADHD tends to supply effort in bursts, so the first missed month often ends the plan. The article on [why debt payoff plans keep failing](/blog/adhd-debt-and-payoff-plans/) goes into that.

This one has very little to keep up. You enter today's balances, and it works out the rest from there. If you disappear for three months, you type in the new balances and the plan starts again from that day. There are no empty rows to fill in first.

It also gives you one answer to act on: the name of the debt that gets the extra money now. Every other debt gets its minimum, which can run on autopay.

## How to use it

Set aside one sitting to collect the numbers. For each debt you need the balance, the yearly interest rate and the minimum monthly payment, and all three are normally on the statement. If opening the post is the hard part, put in estimates and correct them later.

Then put every minimum on autopay, if your account can cover it. A late fee costs money and moves the end date back.

Decide what you can pay on top. A small amount you can manage every month is worth more here than a big one you have to cancel. If you are not sure what is left at the end of the month, the free [ADHD Budget Template](/tools/adhd-budget-template/) gives you that figure.

Once a month, or whenever you remember, type in the new balances.

## Smallest balance or highest interest first?

Paying the highest interest rate first, often called the avalanche method, normally costs the least. Paying the smallest balance first, the snowball method, clears a whole debt sooner, so you see a result earlier.

There is some evidence for the second one. A [2012 study of people in a debt settlement programme](https://doi.org/10.1509/jmr.11.0272) found that closing accounts predicted getting out of debt, whatever the size of the balances closed. It did not look at ADHD, and it does not prove that the order caused the result.

You can switch between the two above and compare the dates and the interest. If the difference is small, choose the one you will keep doing.

## An example

Say you owe 500 on a card at 24.9%, 2,200 on another card at 19.9% and 4,500 on a loan at 8%. The minimums are 25, 60 and 120, and you can add 100 a month.

You pay 305 every month. The first card clears in month 5, the second in month 17 and the loan in month 27, with about 954 in interest. If you paid only those minimums, and stopped paying each one as it cleared, it would take 57 months and cost about 2,065 in interest.

Most of the difference comes from two habits: the extra 100, and moving each cleared payment on to the next debt.

## Using it in Google Sheets or Excel

Download the file and open it in Excel or Numbers directly. For Google Sheets, open Sheets, choose File, then Import, then Upload, and pick the file.

Fill in the Debts sheet. The Plan sheet shows the order, the month each debt clears and the total you still owe month by month, for up to ten debts and ten years. The Payment log is optional.

## What it can't tell you

The plan assumes your rates stay the same, your minimums stay the same and you borrow nothing new on these debts. On many credit cards the minimum falls as the balance falls, and lenders often work out interest daily, so your real dates will differ a little. Your lender's figures are the ones that count.

It is a calculator and does not give financial advice. It is also the wrong tool if you can't pay for essentials such as rent, energy or food, if you can't cover the minimums, or if a creditor is threatening court action. In that case get free debt advice first. The [resources page](/resources/#money) lists free services in the US, UK, Ireland, Australia and Canada.

Debt can weigh heavily on your mental health. If you are thinking about ending your life, call or text 988 in the US, call Samaritans free on 116 123 in the UK and Ireland, or see the [crisis lines for other countries](/resources/#crisis).

## Sources

- [Gal D, McShane BB. Can Small Victories Help Win the War? Evidence from Consumer Debt Management. Journal of Marketing Research, 2012](https://doi.org/10.1509/jmr.11.0272).

## Common questions

### Is there a free ADHD debt payoff spreadsheet for Google Sheets?

Yes. The file on this page is a free Excel file that imports into Google Sheets through File, Import, Upload. There is no sign-up and no email address needed.

### Is this a debt snowball spreadsheet?

It can be. Choose "The smallest balance first" for the snowball method or "The highest interest first" for the avalanche method. In both, the minimum from a cleared debt moves on to the next one.

### What if I miss a month?

Type in today's balances and carry on. The plan is worked out from what you owe now, so a gap in the middle doesn't break it. If you missed a payment, contact the lender soon and ask what they can do.

### What if I can't pay anything extra?

Leave the extra at zero. You still get a plan, because each cleared debt's minimum moves on to the next one. If the tool says there is no end date, the payments are barely covering the interest, and a free debt adviser is the right next step.

### Which debts should I pay first?

Bills with serious consequences come before this list: rent or mortgage, energy, and taxes. If you are behind on any of those, talk to a free debt adviser before paying extra on cards or loans.

### Is my information stored or sent anywhere?

No. The online tool runs in your browser and keeps your figures only on this device, if your browser allows it, so you can come back to them. The Clear button removes them. The spreadsheet lives wherever you save it."""


def render_debt_payoff(by_book):
    url = SITE + DEBT_PATH
    body, _, _, faq = render_markdown(DEBT_EXPLAINER)
    graph = [
        dict(tool_app(url, "ADHD Debt Payoff Spreadsheet",
                      "A debt payoff planner for adults with ADHD: list your debts, choose smallest balance or highest "
                      "interest first, and see which one to pay now, when each clears and the total interest.",
                      ["adhd"]), applicationCategory="FinanceApplication"),
        {"@type": "DigitalDocument", "@id": url + "#spreadsheet", "name": "ADHD Debt Payoff Spreadsheet (.xlsx)",
         "url": SITE + DEBT_XLSX, "isAccessibleForFree": True, "author": {"@id": PERSON_ID},
         "encodingFormat": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
         "description": "Spreadsheet version for Excel, Numbers and Google Sheets, with a debt list, a payoff plan "
                        "and a payment log."},
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("ADHD Debt Payoff Spreadsheet", DEBT_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "debt-payoff.html",
        nav="/tools/",
        seo=seo_head("Free ADHD Debt Payoff Spreadsheet for Excel and Google Sheets",
                     "A free debt payoff spreadsheet that survives a missed month. See which debt to pay now, when "
                     "each one clears and the interest. Online, Excel or Google Sheets.",
                     DEBT_PATH, og_image("tool", "adhd-debt-payoff-spreadsheet")),
        schema=schema(graph), explainer=autolink_glossary(body),
        paper_line=paper_line(by_book["adhd-debt-payoff-workbook"], "Would you rather do it on paper?"),
        book_cta=book_cta(by_book["adhd-debt-payoff-workbook"]), author_box=AUTHOR_BOX, disclaimer=DISCLAIMER_HTML)


# The waiting rule from the overspending article, made into a list that
# remembers. The why lives in the article; this page is the how.
IMPULSE_PATH = "/tools/impulse-spending-checklist/"

IMPULSE_EXPLAINER = """## Why a waiting list beats willpower

An impulse buy is decided in seconds, in a state where the reflective part of you has not been consulted. Advice that asks you to pause and think assumes that part is present, which in that moment it usually is not. The [article on why ADHD brains overspend](/blog/why-adhd-brains-overspend/) goes into what is driving it, and [ADHD and money problems](/blog/adhd-and-money-problems/) covers the rest of the picture.

A waiting list does not need you to win the argument in the moment. It only needs you to write the thing down, which is far easier than not buying it. The decision then gets made days later by a version of you who is not bored, tired or recovering from a bad afternoon.

Nothing is banned. If you still want it when the wait is up, you buy it. That matters, because a rule that feels like punishment gets abandoned.

## Choosing your limit and your wait

Look back at the last few months of purchases you regret and set the limit a little below the typical one. Too low and you end up logging every coffee, which nobody keeps up. Too high and the list never catches anything.

For the wait, pick the longest one you will actually keep to. A day is enough to get past a late-night mood. A week gets past a bad week. A rule you drop after a fortnight protects nothing, so err towards one you can live with.

The wait is fixed for each item when you add it. Shortening it later only affects things added afterwards, so the moment of wanting cannot quietly rewrite the rule.

## The situations matter more than the items

Regretted spending often clusters in a few repeating situations rather than spreading evenly across the month: late evenings, payday, the hours after something went badly at work. Tagging each item with its situation turns the list into a record of where your money actually goes.

Once you can see those four or five situations, each can be designed around directly. A different route home, the phone charging in another room after ten, no browsing on payday. That is a much smaller and more solvable problem than being bad with money.

## When the wait is up

Buy what you still want, without guilt. The rule did its job by giving you the choice back.

For everything you let go, the running total is real money. It is worth moving some of it into savings straight away, on the same day, because money that is merely not spent tends to be spent on something else.

## Common questions

### What is an impulse spending checklist?

A short check you run before buying, which names the state you are in, combined with a rule for what happens next. This one pairs a quick check of the usual triggers with a dated waiting list, so anything over your limit waits a fixed time before you decide.

### How do I stop impulse buying with ADHD?

In my experience, adding distance between the impulse and the purchase works better than trying to want things less. Put anything over a set limit on a dated list and decide after a fixed wait, and take saved card details off the two or three sites where most of your spending happens.

### How long should I wait before buying something?

Long enough for the state you were in to pass, and short enough that you keep the rule. A day catches late-night impulses; a week also catches spending that follows a bad day or a bad week. The longest wait you will reliably keep to is the right one.

### What limit should I set?

Slightly below the typical price of the purchases you regret. Looking back over a few months of statements and noticing which buys you wish you had not made usually makes the right figure obvious.

### Does this work for online shopping?

Yes, and that is where it helps most, because online buying has removed almost every natural delay. Pair the list with removing saved card details from the sites you overspend on, so there are a few extra seconds before any purchase.

### What if I still want it after the wait?

Then buy it. The list is not a ban. Things you still want after a proper wait are usually things you genuinely want, and buying them is fine.

### Is my list stored or sent anywhere?

No. Everything runs in your browser and the list is kept only on this device, if your browser allows it, so it is there when the wait is up. Clearing your browser data, or the Clear button, removes it. Saving it as a CSV gives you a copy."""


def render_impulse_checklist(by_book):
    url = SITE + IMPULSE_PATH
    body, _, _, faq = render_markdown(IMPULSE_EXPLAINER)
    graph = [
        {"@type": "WebApplication", "@id": url + "#app", "name": "Impulse Spending Checklist", "url": url,
         "description": "A quick check of the usual impulse-buying triggers and a dated waiting list: anything "
                        "over your limit waits a fixed time before you decide.",
         "applicationCategory": "FinanceApplication", "operatingSystem": "Any",
         "browserRequirements": "Requires JavaScript", "isAccessibleForFree": True,
         "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
         "author": {"@id": PERSON_ID}, "about": about_nodes(["adhd", "emotional-dysregulation"])},
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("Impulse Spending Checklist", IMPULSE_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "impulse-checklist.html",
        nav="/tools/",
        seo=seo_head("Free ADHD Impulse Spending Checklist and Waiting List",
                     "A free impulse buying checklist for ADHD: check your state before you buy, put the item on a "
                     "dated waiting list, and see what waiting saved you. No sign-up.",
                     IMPULSE_PATH, og_image("tool", "impulse-spending-checklist")),
        schema=schema(graph), explainer=autolink_glossary(body),
        book_cta=book_cta(by_book["adhd-tax"]), author_box=AUTHOR_BOX, disclaimer=DISCLAIMER_HTML)


def json_data(value):
    """JSON for an inline <script type="application/json">, safe against a closing tag."""
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def tool_app(url, name, description, about, category="LifestyleApplication", based_on=None):
    node = {"@type": "WebApplication", "@id": url + "#app", "name": name, "url": url,
            "description": description, "applicationCategory": category, "operatingSystem": "Any",
            "browserRequirements": "Requires JavaScript", "isAccessibleForFree": True,
            "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
            "author": {"@id": PERSON_ID}, "about": about_nodes(about)}
    if based_on:
        node["isBasedOn"] = {"@id": SITE + "/books/%s/#book" % based_on}
    return node


# Cleaning tasks live in content/cleaning.yaml: rooms, tasks broken into steps, and a
# bad-week version of the tasks that keep a home usable.
CLEAN_PATH = "/tools/adhd-cleaning-checklist/"
CLEAN_FREQ = {"daily": "Every cleaning day", "weekly": "Once a week", "monthly": "Once a month"}

CLEAN_EXPLAINER = """## Why cleaning is hard with ADHD

Cleaning has no deadline and no finish line. Nobody tells you the kitchen needs doing today, and the moment it is done it starts filling up again. For a brain that runs on urgency and interest, that is close to the worst shape a task can have. The article on [ADHD task paralysis](/blog/adhd-task-paralysis/) goes into why starting is the hardest part.

"Clean the bathroom" is also several jobs under one name. Before you can begin, you have to work out what those jobs are, what order they go in and where the cleaner is, and that bit of planning is exactly what ADHD makes expensive. So the task waits, the room gets worse, and the worse it looks the harder it is to start.

Then there are [doom piles](/blog/adhd-doom-piles/), things moved to one spot to deal with later. They make a room look worse than it is, and they turn a quick tidy into a sorting job.

## What this checklist does differently

Every task is broken into steps small enough that the first one needs no thought. The bathroom starts with squirting cleaner under the toilet rim and leaving it there.

The schedule spreads the bigger jobs over the days you pick and keeps each day inside the time you say you have. Anything that does not fit goes on an "if there is time" list, so a Tuesday never quietly turns into ninety minutes of cleaning. The daily jobs, the dishes and a ten-minute reset, sit underneath for whenever in the day they suit.

It also has a minimum version for the weeks when the normal schedule is not going to happen. On a bad week the aim is clean dishes for the next meal, the rubbish out, a usable toilet and something clean to wear. Switching to it is part of the plan, so a hard week does not mean starting again from nothing.

## How to use the schedule

Pick the rooms you want help with, the days you can do something, and how long you can give the bigger jobs on an ordinary day. Start smaller than feels necessary. Ten minutes is easy to begin, and nothing stops you carrying on past it.

Tick tasks off as you go. The ticks stay on this device, so you can come back to the page during the week. When a new week starts, press New week to clear them. Missed tasks do not pile up; they come round again next week.

If you would rather have it on paper, print the schedule for the fridge, or print the room checklist and keep it with the cleaning things.

## Common questions

### What is an ADHD cleaning checklist?

A list of cleaning jobs broken into small, concrete steps, so you never have to plan a task before you can start it. This one also lets you pick your rooms and turns the list into a weekly schedule that fits the time you have.

### What is a good cleaning schedule for someone with ADHD?

One short enough that you keep it: a few minutes of dishes on most days, one or two bigger jobs a week, and a minimum version for weeks when even that is too much. The schedule on this page builds that from the days and the minutes you give it.

### How do I make a chore chart for adults?

List the jobs in each room, decide how often each one really needs doing, and spread the weekly ones over the days you are home and have some energy. Keep each day short. Pick your rooms above and the tool lays it out for you, ready to print.

### What should be on a bedroom cleaning checklist?

Clothes off the floor and the chair, cups and plates back to the kitchen, the bed changed every week or two, the floor vacuumed, and surfaces dusted now and then. The bedroom list here splits each of those into steps, starting with three piles on the bed: dirty, clean and not sure.

### Is there a free printable ADHD cleaning checklist?

Yes. Pick your rooms, then press Print checklist for the full room-by-room list with every step, or Print schedule for your week laid out by day with tick boxes. Both are free, with no sign-up and no email address.

### What if I fall behind?

Switch to the minimum version until the week gets easier, then go back to the full schedule. There is no backlog to work through, because each week starts fresh.

### Is there a Notion version?

Yes. There is a free [ADHD cleaning checklist for Notion](/adhd-notion-templates/#cleaning), a single page you can duplicate into your own workspace.

### Is anything I enter stored or sent anywhere?

No. The page runs entirely in your browser. Your rooms, days and ticks are kept only on this device, if your browser allows it, and the Clear button removes them."""


def render_cleaning_checklist(rooms, by_book):
    picker, lists = [], []
    for room in rooms:
        require(room, ("id", "name", "tasks"), "cleaning room %r" % room.get("id"))
        picker.append('<label><input type="checkbox" name="room" value="%s"%s> %s</label>'
                      % (room["id"], " checked" if room.get("default") else "", esc(room["name"])))
        items = []
        for t in room["tasks"]:
            require(t, ("id", "name", "freq", "minutes", "steps"), "cleaning task %r" % t.get("id"))
            if t["freq"] not in CLEAN_FREQ:
                fail("cleaning task '%s' has unknown freq '%s'." % (t["id"], t["freq"]))
            freq = "Twice a week" if t.get("times") == 2 else CLEAN_FREQ[t["freq"]]
            items.append('<li><details><summary><span class="cln-task-name">%s</span><span class="cln-freq">%s, about %d min</span></summary>'
                         '<ol class="cln-steps">%s</ol></details></li>'
                         % (esc(t["name"]), freq, t["minutes"], "".join("<li>%s</li>" % esc(s) for s in t["steps"])))
        lists.append('<section class="cln-room" data-room="%s" aria-labelledby="room-%s"><h3 id="room-%s">%s</h3>'
                     '<ul class="cln-tasks">%s</ul></section>'
                     % (room["id"], room["id"], room["id"], esc(room["name"]), "".join(items)))
    data = json_data([{"id": r["id"], "name": r["name"], "tasks": [
        {"id": t["id"], "name": t["name"], "freq": t["freq"], "minutes": t["minutes"], "times": t.get("times", 1),
         "min": t.get("min", ""), "steps": t["steps"]} for t in r["tasks"]]} for r in rooms])

    url = SITE + CLEAN_PATH
    body, _, _, faq = render_markdown(CLEAN_EXPLAINER)
    graph = [
        tool_app(url, "ADHD Cleaning Checklist and Schedule",
                 "Room-by-room cleaning tasks broken into small steps, a weekly schedule that fits the days and "
                 "minutes you have, and a minimum version for bad weeks. Printable.",
                 ["adhd", "executive-dysfunction"]),
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("ADHD Cleaning Checklist", CLEAN_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "cleaning-checklist.html",
        nav="/tools/",
        seo=seo_head("Free ADHD Cleaning Checklist and Schedule (Printable)",
                     "A free ADHD cleaning checklist: pick your rooms, get every task in small steps and a weekly "
                     "cleaning schedule with a minimum version for bad weeks. Print it or use it online.",
                     CLEAN_PATH, og_image("tool", "adhd-cleaning-checklist")),
        schema=schema(graph), rooms="\n".join(picker), room_lists="\n".join(lists), data=data,
        explainer=autolink_glossary(body), book_cta=book_cta(by_book["adhd-decision-reset"], "A related book"),
        author_box=AUTHOR_BOX, disclaimer=DISCLAIMER_HTML)


# Senses and items live in content/sensory.yaml. A self-reflection tool, never a test:
# no score, no cut-off, and the page says plainly that it diagnoses nothing.
SENSORY_PATH = "/tools/sensory-checklist/"
SENSORY_CHOICES = [("bothers", "Bothers me"), ("seeks", "I seek it"), ("low", "Hardly notice"), ("fine", "Fine")]

SENSORY_EXPLAINER = """## What this checklist is for

It is a structured way to look at your own sensory life: what wears you down, what you go looking for, and what you barely register. There is no score, no cut-off and no result that means you have or do not have a condition.

Sensory processing disorder is not a diagnosis in the DSM-5, the diagnostic manual published by the American Psychiatric Association. The DSM-5 does mention sensory differences, as one of the possible features of autism: reacting more or less strongly than usual to sensory input, or an unusual interest in it. No checklist, this one included, can tell you whether you are autistic, have ADHD or have anything else. That takes an assessment with a qualified clinician.

What it can give you is a map. Take it to a GP, an occupational therapist or an assessor, and you will not have to describe your sensory life from memory in a short appointment. Or use it at home and at work to decide what to change first.

## Over-responsive, under-responsive and seeking

Sensory differences come up often in autism, and people with ADHD describe them as well. They rarely run in one direction. The same person can find supermarket lighting unbearable, love a heavy blanket, and not notice they are hungry until they feel ill.

Three patterns are worth telling apart. Over-responsive means a sensation registers too strongly, so a sound other people tune out feels sharp or even painful. Under-responsive means it registers weakly or late, which often shows up with body signals such as hunger, thirst or needing the toilet. Seeking means going after a sensation because it helps you settle, like rocking, humming, chewing or deep pressure. [Stimming](/blog/stimming-and-sensory-overload/) is usually seeking in action.

Most people have a mix, and the mix shifts with tiredness and stress. Something that is fine on a good morning can be too much at the end of a long day, because sensory load builds up over the day. When it gets too high, it can end in a [meltdown or a shutdown](/blog/autistic-meltdown-vs-shutdown/).

## How to fill it in

Go through each sense and mark each line as it is for you on an ordinary day: it bothers me, I seek it, I hardly notice it, or it is fine. Skip anything that does not apply to you. Nothing here adds up to a score.

Then use the box under each sense to note what already helps, such as earplugs, sunglasses, one particular jumper, or eating at set times. These notes are often the most useful part of the printout, because they are adjustments you already know work for you.

The summary shows, sense by sense, whether things there mostly bother you, whether you mostly seek them, or whether you tend not to notice them. Print it, or save it as a PDF from the print dialog, and take it with you.

## Using the results at home and at work

Start with what bothers you in the places where you spend the most hours. Small changes often go furthest: noise-cancelling headphones, a desk away from the door, softer lighting at home, clothes chosen by how they feel. The [stimming and sensory overload article](/blog/stimming-and-sensory-overload/) has more of these.

At work, the printout gives you specific things to ask for, such as a quieter desk, permission to wear headphones, or a lamp in place of the overhead light. A request tied to a named sensation is easier for a manager to act on than a general request for support.

For the signals you hardly notice, use outside reminders: alarms for meals and water, or a check-in at set times of day. When the body's signal arrives late or not at all, a clock can stand in for it.

## Sources

- [Clinical Testing and Diagnosis for Autism Spectrum Disorder](https://www.cdc.gov/autism/hcp/diagnosis/index.html), Centers for Disease Control and Prevention. Lists the DSM-5 autism criteria, including hyper- or hyporeactivity to sensory input.
- [Sensory Integration Therapies for Children With Developmental and Behavioral Disorders](https://doi.org/10.1542/peds.2012-0876), American Academy of Pediatrics, Pediatrics, 2012. Says there is no universally accepted framework for diagnosing sensory processing disorder.

## Common questions

### Is there a sensory checklist for adults?

Yes, this page is one. It covers sound, light, touch, smell, taste, movement and balance, and body signals, with adult situations such as open-plan offices, supermarkets and commuting. It is free, runs in your browser and prints as a summary you can take with you.

### Can this checklist diagnose sensory processing disorder?

No. Sensory processing disorder is not a diagnosis in the DSM-5, and no online checklist can diagnose it or anything else. This is a self-reflection tool. Use the results to describe your experience to a clinician, or to plan changes at home and at work.

### What is a sensory processing checklist for adults used for?

Mostly for seeing your own patterns clearly: which senses cause trouble, which ones you use to calm down, and which signals you tend to miss. Clinicians who assess sensory processing, often occupational therapists, use formal questionnaires. This is not one of those; it is an informal version you can do on your own.

### What is the difference between sensory overload and a meltdown?

Sensory overload is the build-up, more input than you can process. A meltdown or a shutdown is what can happen when it goes past your limit. The [meltdown vs shutdown article](/blog/autistic-meltdown-vs-shutdown/) covers what each looks like and what helps during one, and [ADHD shutdown](/blog/adhd-shutdown/) covers the version driven by too many demands at once.

### Do people with ADHD have sensory issues?

Many people with ADHD describe sensory differences, such as being bothered by noise or needing to move or fidget to focus. In the DSM-5, sensory reactivity is part of the autism criteria and not the ADHD criteria, but the experiences overlap, and the checklist works the same way whichever applies to you.

### Is my information stored or sent anywhere?

No. Everything runs in your browser. Your answers and notes are kept only on this device, if your browser allows it, and the Clear button removes them."""


def render_sensory_checklist(senses, by_book):
    blocks = []
    for sense in senses:
        require(sense, ("id", "name", "blurb", "helps", "items"), "sensory section %r" % sense.get("id"))
        rows = []
        for item_id, text in sense["items"]:
            name = "%s-%s" % (sense["id"], item_id)
            opts = "".join('<label class="sen-opt"><input type="radio" name="%s" value="%s"><span>%s</span></label>'
                           % (name, value, label) for value, label in SENSORY_CHOICES)
            rows.append('<fieldset class="sen-item"><legend>%s</legend><div class="sen-opts">%s</div></fieldset>'
                        % (esc(text), opts))
        blocks.append(
            '        <fieldset class="calc-cat sen-sense" id="sense-%s"><legend>%s</legend><p class="calc-blurb">%s</p>'
            '<div class="sen-items">%s</div><label class="sen-helps"><span>What helps me with %s</span>'
            '<textarea data-sense="%s" rows="2" placeholder="For example: %s"></textarea></label></fieldset>'
            % (sense["id"], esc(sense["name"]), esc(sense["blurb"]), "".join(rows), esc(sense["name"].lower()),
               sense["id"], esc(sense["helps"].lower())))
    data = json_data([{"id": s["id"], "name": s["name"],
                       "items": [{"id": "%s-%s" % (s["id"], i), "text": t} for i, t in s["items"]]} for s in senses])

    url = SITE + SENSORY_PATH
    body, _, _, faq = render_markdown(SENSORY_EXPLAINER)
    graph = [
        tool_app(url, "Sensory Checklist for Adults",
                 "A self-reflection checklist of sensory experiences across seven senses, each marked as bothers me, "
                 "I seek it, hardly notice or fine, with a printable summary. Not a diagnostic test.",
                 ["autism", "sensory-overload", "interoception"]),
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("Sensory Checklist for Adults", SENSORY_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "sensory-checklist.html",
        nav="/tools/",
        seo=seo_head("Sensory Processing Checklist for Adults (Free, Printable)",
                     "A free sensory checklist for adults: mark what bothers you, what you seek and what you hardly "
                     "notice, sense by sense, and print a map of what helps. A self-reflection, not a diagnosis.",
                     SENSORY_PATH, og_image("tool", "sensory-checklist")),
        schema=schema(graph), senses="\n".join(blocks), data=data, explainer=autolink_glossary(body),
        book_cta=book_cta(by_book["late-diagnosed-autistic-workbook"]), author_box=AUTHOR_BOX,
        disclaimer=DISCLAIMER_HTML)


MEAL_PATH = "/tools/adhd-meal-planner/"

MEAL_EXPLAINER = """## Why meal planning falls apart with ADHD

Most meal plans ask for a fresh decision every evening and a new recipe most days. Each recipe brings ingredients bought for one meal, and half of them go off before you use them again. By Wednesday the plan has slipped, the fridge is full of food for meals that did not happen, and dinner is cereal again.

Deciding is the expensive part. The [article on meal paralysis](/blog/adhd-meal-paralysis-forgetting-to-eat/) explains why being hungry with food in the house can still end in not eating: every choice at the fridge costs something, and by the evening there is not much left to spend.

## What this planner does differently

It starts from meals you already eat. You know how to make them, and you know you will eat them. Five or six is plenty.

The week reuses them on a rotation, so the question at six o'clock was answered on Sunday. Cooking once and eating twice is built in if you want it, and one night can be your backup meal, the thing you make when you cannot face cooking.

The grocery list comes straight from the week. Because the meals repeat, the list repeats too, and the same ingredients get used up before they go off.

It is not a diet and it does not tell you what to eat. [The ADHD Eating Reset](/books/adhd-eating-reset/) has no meal plans either. This is a way to write down what already works, so you do not have to decide it again every night.

## How to use it

Add your default meals, with the ingredients you need to buy for each. Plan dinners only, or add breakfasts and lunches if those are the meals you tend to skip. Press Fill the week, then change any day that does not suit you: a late night at work, a meal out, a takeaway you know you will have anyway.

Tick off anything on the grocery list you already have, and what is left is the shop. Print the week and the list together, or keep the page open on your phone in the shop.

Next week, the same meals in the same order are usually fine. Swap one out when you get bored of it.

## Common questions

### What is an ADHD meal planner?

A meal planner built to cut down how many food decisions you make in a week. In place of new recipes, it uses a short list of meals you already eat, repeats them across the week, and makes the shopping list for you.

### How do I meal plan with ADHD?

Start with five or six meals you already eat and can make when tired. Put them on a rotation, add a backup meal for bad days, and shop from a list made from that week. Keep the plan the same from week to week until something actually needs changing.

### What should be on an ADHD grocery list?

Everything for the week's meals, the ingredients for your backup meal, and the few things you run out of every week. Fewer, repeated ingredients make the list shorter and mean less food goes off. The planner here builds the list from your meals and shows how many meals each item is for.

### Is it okay to eat the same meals every week?

Plenty of households already do. If you want more variety, swap one meal at a time instead of starting the plan again. For questions about your diet or nutrition, a doctor or a dietitian is the right person to ask.

### What if I forget to eat altogether?

A plan only helps if something tells you it is time to eat, so pair it with an alarm at a fixed meal time. The [meal paralysis article](/blog/adhd-meal-paralysis-forgetting-to-eat/) covers forgetting to eat and what makes it easier.

### Is there a Notion version?

Yes. There is a free [ADHD meal planner for Notion](/adhd-notion-templates/#meal), a single page you can duplicate into your own workspace.

### Is anything I enter stored or sent anywhere?

No. The planner runs entirely in your browser. Your meals and your week are kept only on this device, if your browser allows it, and the Clear button removes them."""


def render_meal_planner(by_book):
    url = SITE + MEAL_PATH
    body, _, _, faq = render_markdown(MEAL_EXPLAINER)
    graph = [
        tool_app(url, "ADHD Meal Planner",
                 "A low-decision meal planner: a short list of meals you already eat, a week that reuses them, "
                 "a backup meal for bad days, and a grocery list made from the week. Printable.",
                 ["adhd", "executive-dysfunction"]),
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("ADHD Meal Planner", MEAL_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "meal-planner.html",
        nav="/tools/",
        seo=seo_head("Free ADHD Meal Planner and Grocery List (Printable)",
                     "A free ADHD meal planner: list the meals you already eat, fill the week with them, and get "
                     "a grocery list made from the week. Fewer decisions, no recipes, no sign-up.",
                     MEAL_PATH, og_image("tool", "adhd-meal-planner")),
        schema=schema(graph), explainer=autolink_glossary(body),
        book_cta=book_cta(by_book["adhd-eating-reset"]), author_box=AUTHOR_BOX, disclaimer=DISCLAIMER_HTML)


EAT_PATH = "/tools/what-can-i-eat/"

EAT_EXPLAINER = """## How it works

"What should I eat?" is a big question when you're hungry. What do I have, what do I want, what's healthy, what will I regret? Each question leads to more. This tool swaps it for smaller ones and gives you a single answer at a time.

It follows the Food Funnel from [The ADHD Eating Reset](/books/adhd-eating-reset/). First comes something you already know you like, which is why your own five foods are offered before anything else. After that comes the easiest thing you could manage. If you get through the whole list, have whatever you ate the last time you were stuck.

If you pick "past hungry", it only suggests food you can open and eat. That is on purpose. A sandwich with four steps is too much when you're shaky.

## Fill in your own five on a good day

Write down five foods you've eaten in the last two weeks that were fine. They don't have to be healthy, cooked or impressive. On a bad day you are then choosing from five things you know, which is much less work.

Press Print to put the list on the fridge. The page also has the three questions on it, for when your phone is in another room.

## Why ten minutes

After a long gap without food you'll often still feel hungry right after eating. The ten-minute timer is a pause before you decide what's next: a proper meal, or carrying on with your day. It is a practical pause and says nothing about how fast anyone digests food.

## When it keeps happening

This page is for the moment itself. If you're here most days, the thing to fix is earlier: reminders to eat, food within reach, fewer decisions. The article on [meal paralysis and forgetting to eat](/blog/adhd-meal-paralysis-forgetting-to-eat/) covers that, and the free [ADHD meal planner](/tools/adhd-meal-planner/) fills a week with meals you already eat.

## Getting help

If you have diabetes and feel shaky, sweaty, dizzy or confused, it may be low blood sugar. The NHS says to check your blood sugar if you can and to have something that raises it quickly, such as a small glass of fruit juice, then check again after 10 to 15 minutes. If you don't have diabetes and you get those symptoms, the NHS advises seeing a GP.

Talk to a doctor if you're losing weight without trying, if your list of foods keeps getting shorter, or if you eat much less since starting a medicine. Don't change the dose yourself.

If eating feels out of control, frightening or secret, please talk to someone who works with eating disorders. In the US, the National Alliance for Eating Disorders helpline is 1-866-662-1235 (weekdays, 9 a.m. to 7 p.m. Eastern). In a crisis, call or text 988 in the US or call Samaritans on 116 123 in the UK and Ireland, or see the [crisis lines](/resources/#crisis).

## Sources

- [Low blood sugar (hypoglycaemia)](https://www.nhs.uk/conditions/low-blood-sugar-hypoglycaemia/), NHS: symptoms, what to do and when to see a GP.
- The Food Funnel, the 90-Second Food Rescue and the Fridge Five are practical tools from [The ADHD Eating Reset](/books/adhd-eating-reset/). They have not been tested in studies.

## Common questions

### What should I eat when I can't decide?

Something you know you like and can have in front of you within a few minutes. Repeating yesterday's lunch counts, and so does cereal for dinner. Set a two-minute limit and take the first answer that will do.

### What is meal paralysis?

An informal name for being hungry, having food in the house, and still not being able to choose or start. It isn't a diagnosis. Many people with ADHD describe it, and the [meal paralysis article](/blog/adhd-meal-paralysis-forgetting-to-eat/) explains why it happens.

### Are these foods healthy?

The list is about getting something eaten, and it makes no health claims. For advice about what to eat, ask a doctor or a dietitian.

### Is anything I enter stored or sent anywhere?

No. The tool runs in your browser. Your five foods are kept only on this device, if your browser allows it, and the Clear button removes them."""


def render_what_can_i_eat(by_book):
    url = SITE + EAT_PATH
    body, _, _, faq = render_markdown(EAT_EXPLAINER)
    graph = [
        tool_app(url, "What Can I Eat Right Now?",
                 "A free tool for meal paralysis: say how much you can manage and get one easy food at a time, starting "
                 "with five foods you already know are fine. Prints as a list for the fridge.",
                 ["adhd", "executive-dysfunction"], based_on="adhd-eating-reset"),
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("What Can I Eat Right Now?", EAT_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "what-can-i-eat.html",
        nav="/tools/",
        seo=seo_head("What Can I Eat Right Now? A Free Tool for ADHD Meal Paralysis",
                     "Hungry and can't decide? Say how much you can manage and get one easy food at a time, starting with "
                     "your own five. For ADHD meal paralysis. No recipes, no sign-up.",
                     EAT_PATH, og_image("tool", "what-can-i-eat")),
        schema=schema(graph), explainer=autolink_glossary(body),
        book_cta=book_cta(by_book["adhd-eating-reset"]), author_box=AUTHOR_BOX, disclaimer=DISCLAIMER_HTML)


DUMP_PATH = "/tools/brain-dump-template/"

DUMP_EXPLAINER = """## What is a brain dump?

A brain dump is writing down everything that is on your mind, in any order, without deciding anything about it yet. Tasks, worries, ideas and things to buy all go on the same list. Sorting comes afterwards, as a separate step.

Keeping those two steps apart matters with ADHD. If you judge each thought as it comes up, you end up planning the first one and forgetting the other nine.

## Does a brain dump help with ADHD?

There seems to be no study of brain dumps in people with ADHD. Three findings from nearby research suggest why many people find them useful.

Holding things in your head is harder with ADHD. A [2013 review of 38 studies](https://doi.org/10.1037/a0032371) found that adults with ADHD did worse on working memory tasks than adults without it, by a moderate amount on average. A list on paper doesn't rely on working memory.

Unfinished things interrupt you. In a [series of experiments from 2011](https://doi.org/10.1037/a0024192), unfinished goals caused intrusive thoughts while people were trying to read. Making a specific plan for those goals took the effect away. That is why step 3 asks for a first step and a time.

It may help at bedtime. In a [2018 sleep lab study](https://doi.org/10.1037/xge0000374) of 57 healthy young adults, people who spent five minutes writing down what they had to do in the next few days fell asleep faster than people who wrote about what they had already done. The more specific the list, the faster they fell asleep. They weren't people with ADHD or insomnia, so take it as a cheap thing to try.

## How to do a brain dump

1. Set five minutes. A short limit makes it easier to begin, and you can always go on.
2. Write one thing per line, as it comes. "Mum's birthday" and "the noise the car makes" are both fine.
3. When you run dry, use the button that asks you something. It goes through the usual hiding places: messages, dates, things by the door, things you are waiting for.
4. Stop and sort. Ask of each line whether it has to happen today. If it doesn't, it goes to Later.
5. Choose three things at most for today, and write down the first small step and when you will do it.

Sorting too much effort right now? Stop after the writing. The list will still be here when you come back on this device.

## Brain dump example

| What came out | Where it goes | First step, and when |
| --- | --- | --- |
| Dentist, been putting it off | Today | Find the number, 10:00 |
| Reply to Sam | Today | Two lines, on the bus |
| Electricity bill | Today | Open the letter, after lunch |
| New curtains for the bedroom | Later | |
| Learn Italian | Later | |
| Did I sound rude on Tuesday? | Only a thought | |
| Sort ten years of photos | Let it go | |

## When to do one

- Before bed, when your head starts up as soon as the light goes off. The article on [overthinking at night](/blog/adhd-overthinking-2am-spiral/) has more for that hour.
- When everything feels urgent and you can't start anything. [ADHD task paralysis](/blog/adhd-task-paralysis/) explains that stuck feeling.
- At the end of the working day, so that work stays on the paper.
- Once a week, together with a look at the week ahead. The [ADHD planner](/tools/adhd-planner/) has a page for that.

## Printing a blank sheet

Press Print a blank brain dump sheet for a one-page template with lines for everything in your head, three places for today, and room for later and for thoughts. It fits A4 and US Letter. To keep it as a PDF, choose Save as PDF in the print window.

## When writing it down isn't enough

A list helps with things you can act on or put away. If the same worry comes back every night however often you write it down, or your thoughts frighten you, talk to a doctor. If you are thinking about harming yourself, call or text 988 in the US, call Samaritans free on 116 123 in the UK and Ireland, or see the [crisis lines for other countries](/resources/#crisis).

## Sources

- [Alderson RM, Kasper LJ, Hudec KL, Patros CHG. Attention-deficit/hyperactivity disorder (ADHD) and working memory in adults: a meta-analytic review. Neuropsychology, 2013](https://doi.org/10.1037/a0032371).
- [Masicampo EJ, Baumeister RF. Consider it done! Plan making can eliminate the cognitive effects of unfulfilled goals. Journal of Personality and Social Psychology, 2011](https://doi.org/10.1037/a0024192).
- [Scullin MK, Krueger ML, Ballard HK, Pruett N, Bliwise DL. The effects of bedtime writing on difficulty falling asleep: a polysomnographic study comparing to-do lists and completed activity lists. Journal of Experimental Psychology: General, 2018](https://doi.org/10.1037/xge0000374).

## Common questions

### What should I write in a brain dump?

Anything that is taking up room: tasks, appointments, messages to answer, worries, ideas, things to buy, things you are waiting for. If you catch yourself deciding whether something belongs on the list, write it down and carry on.

### How long should a brain dump take?

Five minutes is enough to begin with. Some people go on for fifteen. Stop when the same things start coming round again.

### How often should I do a brain dump?

Whenever your head is full. Some people do a short one every evening, others once a week. Missing one doesn't matter, because each one starts from an empty page.

### What is the difference between a brain dump and a to-do list?

A to-do list holds things you plan to do. A brain dump holds everything, including worries and ideas you will never act on. The to-do list comes out of it after sorting, and here it has three things on it.

### What do I do with the list afterwards?

Keep Today where you can see it, and look through Later once a week. Cross out whatever has sorted itself out. Thoughts can stay on the paper, since there is nothing to do about them.

### Is this brain dump template free, and is anything sent anywhere?

It is free, with no sign-up. What you write is kept in your own browser on this device and isn't sent anywhere. Clear removes it."""


def render_brain_dump(by_book):
    url = SITE + DUMP_PATH
    body, _, _, faq = render_markdown(DUMP_EXPLAINER)
    graph = [
        tool_app(url, "Brain Dump Template",
                 "A free brain dump template for ADHD: write down everything in your head, sort it into today, later, only "
                 "a thought or let it go, and give up to three things a first step and a time. Prints filled in or blank.",
                 ["adhd", "executive-dysfunction"]),
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("Brain Dump Template", DUMP_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "brain-dump.html",
        nav="/tools/",
        seo=seo_head("Free ADHD Brain Dump Template (Online and Printable)",
                     "A free brain dump template that works with ADHD: empty your head, sort it into today, later or let it "
                     "go, and keep three things for today. Online or as a blank printable sheet. No sign-up.",
                     DUMP_PATH, og_image("tool", "brain-dump-template")),
        schema=schema(graph), explainer=autolink_glossary(body),
        book_cta=book_cta(by_book["adhd-overthinking-reset"]), author_box=AUTHOR_BOX, disclaimer=DISCLAIMER_HTML)


# Free Notion templates, published from the J.M. Struijk workspace (docs/notion/README.md).
NOTION_PATH = "/adhd-notion-templates/"
NOTION_TEMPLATES = [
    ("planner", "ADHD planner for Notion", "ADHD-Planner-44799721246f800db37bd68a54087b0f",
     "For days that disappear. Three things that matter today, one line for what you are doing right now, the day hour by "
     "hour, and a brain dump for everything else.",
     ["A daily page with hours from 7:00 to 22:00", "A weekly page with three things and your fixed appointments",
      "A ten-minute weekly reset"], "/tools/adhd-planner/", "online ADHD planner"),
    ("budget", "ADHD budget template for Notion", "ADHD-Budget-Template-44799721246f80b58086fe6e38de3fd9",
     "For money that leaves without saying where it went. List your bills, give three flexible categories a figure, and "
     "check one number a week.",
     ["Bills with amount, due day and autopay", "A money map that works out your weekly money",
      "Weekly check-ins, numbered so you can skip one", "A log for the ADHD tax"],
     "/tools/adhd-budget-template/", "budget template for Excel and Google Sheets"),
    ("cleaning", "ADHD cleaning checklist for Notion", "ADHD-Cleaning-Checklist-44799721246f80f7b628fdb7d6edf337",
     "For rooms you can't start on. Every job has a room, a number of minutes and a first step small enough to begin "
     "without thinking.",
     ["A table of jobs by room and how often", "Each job split into small steps", "A short list for bad weeks"],
     "/tools/adhd-cleaning-checklist/", "online cleaning checklist and schedule"),
    ("meal", "ADHD meal planner for Notion", "ADHD-Meal-Planner-44799721246f80e8a911d894ca3f8285",
     "For the same question every evening. Start from five or six meals you already eat and let them fill the week.",
     ["Default meals with what to buy for each", "A week on a rotation, plus a backup meal", "One grocery list to tick off"],
     "/tools/adhd-meal-planner/", "online meal planner"),
    ("dopamine", "Dopamine menu for Notion", "Dopamine-Menu-Template-44799721246f80469540feacc9fd49c2",
     "For when you are bored or stuck and about to scroll for an hour. Things you enjoy, set out like a restaurant menu, "
     "ready to pick from.",
     ["A board with five courses, from starters to specials", "Lists of ideas for each course"],
     "/tools/dopamine-menu/", "dopamine menu builder"),
]

NOTION_EXPLAINER = """## Which one should I start with?

Start with whatever went wrong this week. If it was a late bill, take the budget. If it was dinner, take the meal planner. If you can't tell, take the planner, because it has the brain dump in it.

One is enough. Setting up five pages in one evening is fun, and then you have five pages to keep up.

## Why these are single pages

Many Notion templates for ADHD are complete systems: dashboards, linked databases, habit trackers, a page for every part of your life. They look good, and setting one up can take a whole weekend of [hyperfocus](/blog/hyperfocus-vs-hyperfixation-vs-special-interest/). Then a busy week comes and the system needs more looking after than you have to give.

These do less. Each has one job, and nothing breaks if you don't open it for two weeks. The weeks are numbered or reusable, so there is no row of empty dates waiting for you.

## When Notion isn't the right place

Notion is good if you already have it open all day. If you don't, a template there is one more thing to remember. All five also exist as free tools on this site that work in your browser with no account, and most of them print. The links are under each template.

Paper works too. The [brain dump template](/tools/brain-dump-template/) and the [ADHD planner](/tools/adhd-planner/) both print as blank sheets you can keep on your desk.

## Common questions

### Are these ADHD Notion templates free?

Yes, all five, with no email address needed. You do need a Notion account to make your own copy.

### How do I copy a template into my Notion?

Open the template, choose Duplicate at the top of the page and pick the workspace it should go to. Your copy is separate from the original, so you can change or delete anything in it.

### Can other people see what I write in my copy?

Your copy lives in your own Notion workspace. People can see it only if you share it or your workspace with them. I can't see it.

### Can I use them on my phone?

They open in the Notion app once you have duplicated them. Wide tables, such as the cleaning jobs and the bills, are easier to set up on a computer first.

### Is Notion good for ADHD?

It depends on the person. Everything is in one place and you can search it, which helps if you lose paper. It is also easy to spend more time building than using it. Try one page for two weeks before you add a second.

### Can I share these templates?

Yes. Please share this page rather than your own copy, so people get the clean version."""


def render_notion_templates(by_book):
    url = SITE + NOTION_PATH
    body, _, _, faq = render_markdown(NOTION_EXPLAINER)
    cards = []
    for i, (key, name, link, blurb, points, tool, tool_name) in enumerate(NOTION_TEMPLATES):
        cards.append(
            '<section class="nt-card" id="%s"><img src="/assets/images/notion/%s.webp" width="1100" height="687" alt="%s"%s>'
            '<div class="nt-body"><h2>%s</h2><p>%s</p><ul>%s</ul><div class="nt-actions">'
            '<a class="btn" href="https://jmstruijk.notion.site/%s" target="_blank" rel="noopener">Open the template in Notion</a>'
            '<a class="textlink" href="%s">No Notion? Use the %s</a></div></div></section>'
            % (key, key, esc("Screenshot of the " + name), "" if i == 0 else ' loading="lazy"', esc(name), esc(blurb),
               "".join("<li>%s</li>" % esc(p) for p in points), link, tool, esc(tool_name)))
    graph = [
        {"@type": "CollectionPage", "@id": url, "url": url, "name": "Free ADHD Notion templates",
         "isPartOf": {"@id": WEBSITE_ID}, "inLanguage": "en-US", "about": about_nodes(["adhd"]),
         "mainEntity": {"@type": "ItemList", "numberOfItems": len(NOTION_TEMPLATES),
                        "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": x[1],
                                             "url": url + "#" + x[0]} for i, x in enumerate(NOTION_TEMPLATES)]}},
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("ADHD Notion templates", NOTION_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "notion-templates.html",
        nav="/tools/",
        seo=seo_head("5 Free ADHD Notion Templates (No Sign-Up)",
                     "Five free Notion templates for ADHD adults: planner, budget, cleaning checklist, meal planner and "
                     "dopamine menu. One simple page each, nothing to set up first. Duplicate and use.",
                     NOTION_PATH),
        schema=schema(graph), cards="\n".join(cards), explainer=autolink_glossary(body),
        book_cta=book_cta(by_book["late-diagnosed-adhd-workbook"]), author_box=AUTHOR_BOX, disclaimer=DISCLAIMER_HTML)


AUDHD_PATH = "/tools/audhd-routine-planner/"

AUDHD_EXPLAINER = """## Why routines fail in two directions

If you are autistic and ADHD ([AuDHD](/blog/audhd-autistic-and-adhd/)), a routine can fail because it is too rigid and also because it is too loose. Many AuDHD adults describe the same cycle: they build a careful routine, it works for a couple of weeks, it starts to feel like a cage, and they drop it. Then the days get chaotic, and they build another careful routine.

Advice for one side tends to break the other. "Stick to the plan" is hard on the ADHD side, and "just be flexible" is hard on the autistic side.

## Same frame, new content

One way out is to split each part of the day in two. The frame stays the same: the time, the place, the order of the steps. The content inside it can change.

Breakfast is always at 7:30 at the kitchen table, and you rotate between three breakfasts you like. Work always starts with the same three steps, with a different playlist. You walk the same route to the bus and choose another podcast.

This is the Menu Routine from [The Late-Diagnosed AuDHD Workbook](/books/late-diagnosed-audhd-workbook/). It keeps to three options per slot on purpose, because a long list turns every slot into a decision.

## How to use it

Start with one part of the day, the one that breaks most often. Write what has to stay the same, then two or three things that can change. Leave the options empty if you want that part completely fixed.

Decide the options while you're calm. On the day, press Pick for me, or press one of the picks to change it. Use it for two weeks before you change the frame. If a slot gets boring, swap an option and leave the frame alone.

## When switching is the hard part

The ADHD side may want to jump to something new before the last thing is done, while the autistic side can't let go of what it's doing. It helps to:

- decide beforehand when the switch happens and what comes next
- put something short and easy in between, like refilling your water or a song you always play
- set two warnings, one about 15 minutes before and one at the switch

The free [visual timer](/tools/visual-timer/) can show the last fifteen minutes. If getting stuck in one thing is the bigger problem, read about [autistic inertia](/blog/autistic-inertia/).

## What the research says

Being both is common. A 2021 meta-analysis of 63 articles put current ADHD at about 38.5 in 100 autistic people, though the figure changes a lot with age and how it was measured. Research on what helps adults who have both is only beginning. This planner comes from what AuDHD adults commonly describe, and no study has tested it.

## When to get help

If routines keep collapsing because you're exhausted, or you're losing skills you used to have, look at [AuDHD burnout](/blog/audhd-burnout/) first and make the day smaller. Talk to a doctor if low mood or exhaustion has lasted for weeks. If you're thinking about ending your life, call or text 988 in the US, call Samaritans on 116 123 in the UK and Ireland, or see the [crisis lines](/resources/#crisis).

## Sources

- [Rong Y and others. Prevalence of attention-deficit/hyperactivity disorder in individuals with autism spectrum disorder: a meta-analysis. Research in Autism Spectrum Disorders, 2021](https://doi.org/10.1016/j.rasd.2021.101759).
- The Menu Routine is a practical tool from [The Late-Diagnosed AuDHD Workbook](/books/late-diagnosed-audhd-workbook/), Chapter 3.

## Common questions

### What is a good routine for AuDHD?

One with a fixed frame and some choice inside it. Keep the time, the place and the order the same, and let the content change between two or three things you already like. That gives you predictability and something new at the same time.

### Why do I need routine and hate it at the same time?

Many people who are autistic and ADHD describe exactly that. Sameness is steadying, and doing the same thing every day gets boring. Neither need is wrong, so the routine has to feed both.

### How many parts of the day should I plan?

One to begin with. Add a second once the first has lasted two weeks.

### Can I use this if I only have ADHD, or only autism?

Yes. With ADHD you may want looser frames, and if you're autistic you may prefer to leave most options empty. The [ADHD planner](/tools/adhd-planner/) is there for planning tasks and hours.

### Is anything I enter stored or sent anywhere?

No. The planner runs in your browser. Your routine is kept only on this device, if your browser allows it, and the Clear button removes it."""


def render_audhd_routine(by_book):
    url = SITE + AUDHD_PATH
    body, _, _, faq = render_markdown(AUDHD_EXPLAINER)
    graph = [
        tool_app(url, "AuDHD Routine Planner",
                 "A free routine planner for adults who are autistic and ADHD: a fixed frame for each part of the day and up "
                 "to three options that can change inside it. Interactive and printable.",
                 ["autism", "adhd"], based_on="late-diagnosed-audhd-workbook"),
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("AuDHD Routine Planner", AUDHD_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "audhd-routine-planner.html",
        nav="/tools/",
        seo=seo_head("AuDHD Routine Planner (Free, Printable)",
                     "A free AuDHD routine planner for when routine calms you and bores you: keep a fixed frame for each part "
                     "of the day and swap what happens inside it. Printable, no sign-up.",
                     AUDHD_PATH, og_image("tool", "audhd-routine-planner")),
        schema=schema(graph), explainer=autolink_glossary(body),
        book_cta=book_cta(by_book["late-diagnosed-audhd-workbook"]), author_box=AUTHOR_BOX, disclaimer=DISCLAIMER_HTML)


# Who may use what, for clinics, coaches, schools and groups. It only states permissions that the
# share panels and the PDFs give. J.M. widened the book worksheets from personal use to clients and groups on 2026-12-31;
# the safety plan page is left out, because its authors ask for written permission.
PRO_PATH = "/professionals/"


def render_professionals():
    meta, body = read_source(os.path.join(CONTENT, "professionals.md"))
    require(meta, ("title", "description"), "content/professionals.md")
    printable = "".join('<li><a href="%s">%s</a></li>' % (p, esc(n)) for p, n, _, k in TOOLS if p.startswith("/tools/") and "printable" in k.lower())
    rendered, _, _, faq = render_markdown(body)
    rendered = rendered.replace("<p>PRINTABLE_TOOLS</p>", '<ul>%s</ul>' % printable)
    url = SITE + PRO_PATH
    graph = [
        {"@type": "WebPage", "@id": url, "url": url, "name": meta["title"], "description": meta["description"],
         "isPartOf": {"@id": WEBSITE_ID}, "inLanguage": "en-US"},
        person_node(), publisher_ref(),
        breadcrumbs((AUTHOR, "/"), ("For professionals", PRO_PATH)),
        faq_node(url, faq),
    ]
    return render("professionals.html", nav="", seo=seo_head(meta["title"], meta["description"], PRO_PATH),
                  schema=schema(graph), body=rendered, disclaimer=DISCLAIMER_HTML)


TIMER_PATH = "/tools/visual-timer/"

TIMER_EXPLAINER = """## Why a visual timer helps with ADHD

Many people with ADHD find time hard to feel. Ten minutes and forty minutes can seem the same until suddenly they are gone, which is what people mean by [time blindness](/blog/adhd-time-blindness/). A number on a screen has to be read and turned into "how long is that", and that step often doesn't happen when you are absorbed or stuck.

A visual timer shows the time as a shape. The coloured part is the time you have left, and you can see it shrinking from across the room without stopping to read anything. Analogue clocks work on the same idea, which is why some people with ADHD prefer them to digital ones.

## Ways to use it

To get started, set five minutes and agree with yourself that you can stop when it runs out. Starting is usually the hard part of [ADHD paralysis](/blog/adhd-task-paralysis/), and a short timer makes the start feel small enough to do.

To keep a task contained, give a dull job twenty minutes and stop when the colour is gone. A visible end point makes boring work easier to face, because you can see it will not go on forever.

To come back up for air during [hyperfocus](/blog/adhd-hyperfocus-without-burnout/), set a timer every thirty minutes or so. It is a regular check on the time, so an afternoon does not disappear without water, food or the thing you were meant to do at four.

Transitions get easier too: leaving the house, ending a game, getting off the phone. Seeing ten minutes run down makes the switch less of a shock than an alarm out of nowhere.

With someone else, run it in full screen during a [body doubling](/blog/adhd-body-doubling/) session, so you both work to the same clock.

## The Pomodoro technique for ADHD

The Pomodoro technique is working in fixed blocks with short breaks between them. The usual version is 25 minutes of work and a 5-minute break. Turn on "Focus and break cycles" and the timer runs that for you: when the focus time ends it chimes and starts a five-minute break, then starts the next focus block.

Plenty of people with ADHD find 25 minutes too long to begin with. Choose 10 or 15 and lengthen it once starting gets easier. If you are deep in something and the break chime is an interruption, turn the cycles off; the method is there to help you start and stop, and you don't owe it anything.

## Common questions

### What is a visual timer?

A timer that shows the time left as a shape, usually a coloured disc that shrinks, instead of only as numbers. You can tell how much time is left at a glance.

### Are visual timers good for ADHD?

Many people with ADHD say they find them helpful, because they make time something you can see. They are a practical aid, not a treatment, and they suit some people better than others. Try it for a week on the tasks you usually avoid.

### How do I use the timer in full screen?

Press Full screen under the dial. The disc fills the screen, which makes it easy to see from a desk or across a room. Press Escape to leave full screen. The space bar starts and pauses the timer.

### Will it keep running if I switch tabs?

Yes. The end time is fixed when you press Start, so it finishes on time even in a background tab, and the browser tab title shows the time left. Some phones pause web pages when the screen locks, so keep the screen on for long timers.

### Can I set a custom length?

Yes. Type any number of minutes from 1 to 180, or add ?m=7 (for seven minutes) to the address to open the page with that length ready.

### Is anything sent or stored?

No. The timer runs entirely in your browser. Your settings are kept only on this device, if your browser allows it."""


def render_visual_timer(by_book):
    url = SITE + TIMER_PATH
    body, _, _, faq = render_markdown(TIMER_EXPLAINER)
    graph = [
        tool_app(url, "Visual Timer for ADHD",
                 "A free online visual timer: a coloured disc that shrinks as time runs out, with presets, "
                 "full screen, an end chime and optional focus and break cycles.",
                 ["adhd", "executive-dysfunction"], category="UtilitiesApplication"),
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("Visual Timer", TIMER_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "visual-timer.html",
        nav="/tools/",
        seo=seo_head("Free Visual Timer for ADHD: Online, Full Screen, No Sign-up",
                     "A free online visual timer for ADHD: a shrinking coloured disc you can read at a glance. "
                     "Presets from 1 to 60 minutes, full screen, an end chime and Pomodoro cycles.",
                     TIMER_PATH, og_image("tool", "visual-timer")),
        schema=schema(graph), explainer=autolink_glossary(body),
        book_cta=book_cta(by_book["adhd-decision-reset"]), author_box=AUTHOR_BOX, disclaimer=DISCLAIMER_HTML)


DOPAMINE_PATH = "/tools/dopamine-menu/"

DOPAMINE_EXPLAINER = """## What is a dopamine menu?

A dopamine menu is a list of activities that you know lift your mood or your energy, set out like the courses on a restaurant menu: starters, mains, sides, desserts and specials. You write it on a good day, so that on a flat or stuck day you only have to pick from it. It is a planning trick, and the "dopamine" part is shorthand for "things that feel good". It is not a treatment, and it is not meant to change your brain chemistry.

The idea is simple. When you are bored, flat or stuck, you are in the worst state to think of something good to do, so you reach for whatever is nearest, which is usually the phone. A list you wrote on a better day does the thinking for you.

## Where the dopamine menu idea comes from

The idea is usually traced to a 2020 video on How to ADHD, Jessica McCabe's YouTube channel. [ADDitude](https://www.additudemag.com/dopamenu-dopamine-menu-adhd-brain/) credits two people with it: Eric Tivers, an ADHD coach, who described it as a way to "separate the planning from the choosing", and McCabe, who suggested laying it out like a restaurant menu with courses. You will also see it written as one word, "dopamenu". By December 2023 a version had gone viral on social media, as two UK professors noted in [The Conversation](https://theconversation.com/dopamine-menus-the-science-behind-the-trend-and-how-it-might-help-people-with-adhd-218970).

Those professors also pointed out that the name rests on a hypothesis, namely that people with ADHD have lower background levels of dopamine. Their own answer to whether there is evidence for dopamine menus was "maybe", and they reasoned from research on the brain's reward system, not from studies of the menu. There appears to be no study that has tested a dopamine menu itself. So treat it as a practical list that saves you a decision, and judge it by whether it helps you.

## How to make a dopamine menu, step by step

1. **Pick a good moment.** Write it on a day when you have some energy, because ideas come more easily then than in a slump.
2. **Brainstorm without sorting.** For ten minutes, write down everything that has made you feel a bit better: alone or with people, indoors or outside, free or paid. Last week is a good place to look. When did you feel most like yourself?
3. **Cross out the shoulds.** Keep the things that actually work for you, not the ones you think ought to. If something usually leaves you feeling worse afterwards, leave it off.
4. **Sort what is left into courses.** Quick things are starters and longer ones are mains. Anything that makes a dull job easier is a side, anything easy to overdo is a dessert, and the bigger plans are specials.
5. **Make each item concrete.** "Music" is vague. "Put on the playlist called Monday" is something you can do without thinking. For desserts, write the limit into the item.
6. **Keep it short.** Five or six in each course is plenty. A very long menu turns back into a choice you have to make.
7. **Put it where you will see it.** The fridge, the wall beside your desk, or a photo on your phone's lock screen.
8. **Use it, then edit it.** Every few weeks, cross out what stopped working and add what you found.

You can do all of this in the builder above, or print the [blank dopamine menu template (PDF)](/assets/downloads/dopamine-menu-template.pdf) and fill it in by hand.

## The five courses

Starters are quick lifts of five minutes or less: a song, a stretch, stepping outside. They are for the moment you notice yourself drifting.

Mains take longer and leave you better off afterwards: a walk, cooking, a hobby, seeing a friend. Put the things here that you are glad you did once they are over.

Sides go with something else. Music, a podcast or a body double on a call can make a boring task bearable, so this course pairs with the chores you put off.

Desserts are the things that are enjoyable but easy to overdo: scrolling, TV, games. They belong on the menu, because pretending you will never do them doesn't work. Write the limit into the item, as in "one episode" or "twenty minutes, timer on".

Specials are bigger treats you plan for: a day out, a concert, a meal somewhere new. Having them written down makes them easier to plan.

## Dopamine menu ideas and examples

These lists are there to borrow from. Take what fits: the ones that belong on your menu are the ones that work for you, so skip anything that doesn't suit your body, your budget or your home.

### Starter ideas (five minutes or less)

- Step outside and look at the sky for two minutes
- One song you love, played loud
- A glass of cold water
- Stretch, or do ten star jumps
- Text a friend something funny
- Splash your face with cold water
- Make a hot drink and drink it sitting down
- Stroke the cat or the dog
- Open a window and stand by it
- Doodle on scrap paper
- Read one poem or one page of a book
- Look through photos from a good day
- Water the plants
- Smell something you like, such as coffee, a candle or fresh herbs
- Clear one small surface

### Main ideas (longer, and worth it)

- A walk with a podcast or an audiobook
- Cook a meal you like
- An hour on a hobby: drawing, knitting, building, music
- Call or meet a friend
- Exercise you actually enjoy, like a class, a swim, a bike ride or dancing in the kitchen
- Go to the library or a bookshop
- Garden, or repot a plant
- Play an instrument
- Bake something
- A jigsaw or a puzzle book
- Write in a journal
- Go somewhere with a view
- A long bath or shower with music on
- Take photos on a walk
- Learn something small: a few chords, words or stitches

### Side ideas (to pair with a boring task)

- A playlist you keep only for chores
- A podcast or audiobook you only allow yourself during tasks
- A friend on a call while you both work, or a [body doubling session](/tools/body-doubling/)
- Something to fidget with
- Work from a café or a different room
- A favourite drink beside you
- A timer, so the task becomes a race
- Soap that smells good for the washing up
- Walk around while you are on the phone
- Comfortable clothes or a blanket
- A box to tick or a sticker to move at the end
- A familiar TV series in the background, one you know by heart

### Dessert ideas (with the limit written in)

- One episode, then stop
- Twenty minutes of a game, timer on
- Scrolling with a ten-minute timer
- One video, not the next one
- A small sweet treat
- Fifteen minutes on a hobby forum
- The news headlines, not the comments
- One round of a phone puzzle game

### Special ideas (bigger treats to plan for)

- A day trip somewhere new
- A concert, a match or a film at the cinema
- A meal out
- A book or a game you have been waiting for
- A weekend away
- A class or a workshop
- A museum or a gallery
- A picnic with friends
- A haircut or a massage
- Tickets for something months away, so there is something to look forward to

## Free printable dopamine menu template (PDF)

If you prefer paper, download the [blank dopamine menu template](/assets/downloads/dopamine-menu-template.pdf). It is a free two-page PDF in US Letter size. Page one has the five courses with lines to write on, and page two has ideas to borrow and a short how-to. Choose "fit to page" in the print dialog to print it on A4. The builder above prints a finished menu as well, laid out on one page.

## How to use your dopamine menu

Keep it where you will see it at the moment it matters. When you notice you are stuck, press a course in the panel and let it pick, so choosing doesn't become one more decision. Pairing a starter with the [visual timer](/tools/visual-timer/) gives it a natural end.

A dopamine menu can help with [ADHD paralysis](/blog/adhd-task-paralysis/) and [choice paralysis](/blog/adhd-decision-paralysis/), because it takes a decision away. When you have spare time and no idea what to do with it, it gives you somewhere to start.

## When a dopamine menu isn't enough

If nothing on the list feels good any more, and that has gone on for weeks, talk to a doctor. The [NHS](https://www.nhs.uk/mental-health/conditions/depression-in-adults/symptoms/) lists losing interest in things you used to enjoy as a symptom of depression, and says to see a GP if symptoms of depression last for most of the day, every day, for more than two weeks. It can also be a sign of [burnout](/blog/autistic-burnout-vs-adhd-burnout-vs-depression/), and a menu won't fix either. If you are having thoughts of ending your life, get help now: call or text 988 in the US, call Samaritans on 116 123 in the UK and Ireland, or see the [crisis lines for other countries](/resources/#crisis).

## Sources

- [Using a Dopamine Menu to Stimulate Your ADHD Brain](https://www.additudemag.com/dopamenu-dopamine-menu-adhd-brain/), Melanie Wolkoff Wachsman, ADDitude. Credits the idea to Eric Tivers and Jessica McCabe.
- [Dopamine menus: the science behind the trend, and how it might help people with ADHD](https://theconversation.com/dopamine-menus-the-science-behind-the-trend-and-how-it-might-help-people-with-adhd-218970), Colin Davidson and Claire Hutchinson, The Conversation, 11 December 2023.
- [Symptoms of depression in adults](https://www.nhs.uk/mental-health/conditions/depression-in-adults/symptoms/), NHS.

## Common questions

### What should I put on a dopamine menu?

Activities that reliably make you feel a bit better and that you can actually do where you live, with the time and money you have. Movement, music, being outside, making something, talking to someone and small sensory comforts are common choices. Leave off anything that usually leaves you feeling worse afterwards. The idea lists above have more than fifty to borrow from.

### What does a dopamine menu look like?

A single page with five headings and a few short lines under each. A small example: starters, "one song, loud" and "step outside"; mains, "walk with a podcast"; sides, "chore playlist"; desserts, "one episode, then stop"; specials, "cinema on Friday". The [template](/assets/downloads/dopamine-menu-template.pdf) gives you the layout ready to fill in.

### Is there a free dopamine menu template or PDF?

Yes. The [blank dopamine menu template](/assets/downloads/dopamine-menu-template.pdf) on this page is a free printable PDF, with no sign-up. You can also build your menu in the tool above and print that.

### Who came up with the dopamine menu?

It is usually credited to ADHD coach Eric Tivers and Jessica McCabe of How to ADHD, from a 2020 video on her channel. Tivers framed it as separating the planning from the choosing, and McCabe suggested the restaurant menu layout.

### Is a dopamine menu just for ADHD?

The idea spread through ADHD communities, but anyone can use one. It suits anyone who finds it hard to choose what to do with spare time, or who loses hours to the phone without enjoying them.

### Why are scrolling and TV on it?

Because you will do them anyway, and listing them as desserts with a limit is more honest than leaving them off. The menu works when it fits how you actually live.

### Does a dopamine menu increase dopamine?

The name is a figure of speech. There appears to be no test of whether the menu changes dopamine levels. What it does is remove a decision at a moment when decisions are hard.

### Is there a Notion version?

Yes. There is a free [dopamine menu for Notion](/adhd-notion-templates/#dopamine), a single page you can duplicate into your own workspace.

### Is anything I enter stored or sent anywhere?

No. The builder runs entirely in your browser. Your menu is kept only on this device, if your browser allows it, and the Clear button removes it."""


def render_dopamine_menu(by_book):
    url = SITE + DOPAMINE_PATH
    body, _, _, faq = render_markdown(DOPAMINE_EXPLAINER)
    graph = [
        tool_app(url, "Dopamine Menu Builder",
                 "Build a dopamine menu in five courses (starters, mains, sides, desserts, specials), let it "
                 "pick for you when choosing is hard, and print it as a one-page menu, or download a blank "
                 "printable template.",
                 ["adhd", "executive-dysfunction"]),
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("Dopamine Menu Builder", DOPAMINE_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "dopamine-menu.html",
        nav="/tools/",
        seo=seo_head("Dopamine Menu: Free Template (PDF), Ideas and Examples",
                     "Make an ADHD dopamine menu: a free printable template, 60 ideas for starters, mains, sides, "
                     "desserts and specials, and a builder that picks for you when you can't choose.",
                     DOPAMINE_PATH, og_image("tool", "dopamine-menu")),
        schema=schema(graph), explainer=autolink_glossary(body),
        book_cta=book_cta(by_book["adhd-decision-reset"]), author_box=AUTHOR_BOX, disclaimer=DISCLAIMER_HTML)


BILLS_PATH = "/tools/bill-tracker/"

BILLS_EXPLAINER = """## Why a bill tracker helps

Bills often get missed even when the money is there, because the due date lives in your head and your head is busy. The [article on paying bills on time with ADHD](/blog/adhd-paying-bills-on-time/) goes through why bills in particular slip, and why one missed bill makes the next one harder to face.

A tracker puts every bill in one place with the day it is due, so you can see at a glance what is paid, what is next, and what has slipped. Ticking a bill off also gives you a clear finish, which is easy to miss when bills are paid in scattered moments through the month.

## How to use it

Add every bill once: the name, the amount, and the day of the month it is due. Tick Autopay for anything that leaves your account by itself. The tracker treats an autopay bill as paid once its due day has passed. If a payment fails, untick it, because autopay only removes the job of remembering when the payment actually goes through.

Each month starts fresh. Open the page, tick what you have paid, and the panel shows what is still due, in date order, with anything past its day marked as overdue. Use the arrows to look back at earlier months or ahead to the next one.

Print the year if you prefer paper. The printout has one row per bill and a box for each month, with the bills you have already ticked marked. A sheet on the fridge works for some people precisely because it is always in view.

## Make the list shorter

The best bill to track is one you never have to think about. Every fixed amount you move to autopay is one less due date to remember, and the panel counts how many bills still depend on you. Some companies will also let you move a due date, so several bills can land just after payday and you can pay what is left in one sitting.

If you are already behind, the [ADHD and money problems](/blog/adhd-and-money-problems/) article covers what to do first, and the [resources directory](/resources/#money) lists free, not-for-profit debt advice services. For a full monthly budget around your bills, use the free [ADHD Budget Template](/tools/adhd-budget-template/).

## Common questions

### What is a bill tracker?

A list of every regular bill with its amount and due date, and a way to mark each one paid each month. It can be a printable sheet, a spreadsheet or an online tool like this one.

### How do I keep track of bills with ADHD?

Need to remember as little as possible. Put every bill on one list, move fixed bills to autopay, and check the list on one fixed day a month. The tracker shows what is left so you do not have to hold it in your head.

### Is there a free printable bill tracker?

Yes. Add your bills and press Print the year for a twelve-month bill tracker with one row per bill and one box per month. If you print it before adding anything, you get a blank sheet to fill in by hand. There is also a ready-made [printable bill tracker PDF](/assets/downloads/worksheets/bill-tracker-printable.pdf) with a monthly sheet and a twelve-month grid.

### What if a bill is due on the 29th, 30th or 31st?

In shorter months the tracker uses the last day of the month. Your bill or contract says what your company actually does.

### Does it connect to my bank?

No. It never sees your bank account, and you tick bills off yourself. Everything you enter stays in your browser on this device, if your browser allows it, and the Clear button removes it."""


def render_bill_tracker(by_book):
    url = SITE + BILLS_PATH
    body, _, _, faq = render_markdown(BILLS_EXPLAINER)
    graph = [
        tool_app(url, "Monthly Bill Tracker",
                 "List bills once with due days and autopay, tick them off each month, see what is still due "
                 "or overdue, and print a twelve-month bill tracker.",
                 ["adhd"], category="FinanceApplication", based_on="adhd-budget-planner"),
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("Monthly Bill Tracker", BILLS_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "bill-tracker.html",
        nav="/tools/",
        seo=seo_head("Free Monthly Bill Tracker (Online and Printable)",
                     "A free monthly bill tracker: list bills with due days, tick them off as you pay, see what "
                     "is still due or overdue, and print a 12-month bill tracker. No sign-up.",
                     BILLS_PATH, og_image("tool", "bill-tracker")),
        schema=schema(graph), explainer=autolink_glossary(body),
        book_cta=book_cta(by_book["adhd-budget-planner"]), author_box=AUTHOR_BOX, disclaimer=DISCLAIMER_HTML)


SPOON_PATH = "/tools/spoon-planner/"

SPOON_EXPLAINER = """## What is spoon theory?

Spoon theory is a way of describing limited energy. You start the day with a set number of spoons, and everything costs some: getting up, showering, the commute, a meeting, a phone call, cooking. When the spoons run out you stop, or you borrow from tomorrow and start the next day short. Christine Miserandino came up with it in 2003 to explain living with lupus, and many disabled, autistic and ADHD people now use it. The [article on spoon theory](/blog/spoon-theory/) tells the original story and explains why it fits autism and ADHD.

## How to use the planner

Start with your spoons for the day. There is no correct number. What matters is that it is roughly right for you, and that you lower it on bad days. If you have no idea, start at twelve and adjust after a week.

Then list the day, including the small things. Most people leave out the costs that don't look like work: getting ready, travelling, being around people, a call you have been dreading. Those are often the ones that run you out.

Give each thing a cost from one upwards, and use half spoons if it helps. The cost is how draining it is for you today, which may be quite different from how hard it looks. A short meeting with people you don't know can cost more than an afternoon of work you enjoy.

Mark anything that restores you as giving spoons back. Time alone, a special interest, a walk or lunch somewhere quiet count. This is the part of energy accounting that the National Autistic Society suggests for autistic fatigue: noting what drains you and what restores you, and planning to stay inside a limit.

If the plan is over, change it before the day starts. Drop something, make it smaller or move it to a day with more room. Deciding in the morning is easier than finding out at seven in the evening, which is often how [restraint collapse](/blog/why-you-shut-down-after-work/) begins.

## Using it over a week

A single day is useful. A week of them is more useful, because patterns show up: the meeting that always costs four, the commute that costs more on Mondays, the friend who leaves you with more spoons than you started with. Print a blank sheet for each day, or keep the planner open and adjust it each morning.

If you plan carefully and the spoons keep shrinking anyway, or nothing gives any back, that is worth taking seriously. It can be a sign of [autistic burnout](/blog/autistic-burnout/), ADHD burnout or depression, and the article on [telling those apart](/blog/autistic-burnout-vs-adhd-burnout-vs-depression/) is a place to start. A doctor can help if it doesn't lift.

## Sources

- [The Spoon Theory](https://butyoudontlooksick.com/articles/written-by-christine/the-spoon-theory/), Christine Miserandino, But You Don't Look Sick, 2003.
- [Autistic fatigue: a guide for autistic adults](https://www.autism.org.uk/advice-and-guidance/topics/mental-health/autistic-fatigue/autistic-adults), National Autistic Society. Describes energy accounting.

## Common questions

### How many spoons should I have in a day?

There is no standard number. In Miserandino's original story her friend counted twelve, which makes a reasonable place to start. Set a number that matches a normal day for you, and lower it when you are tired, ill or already stretched.

### How many spoons does an activity cost?

Whatever it costs you, on that day. The same activity can cost one spoon on a good day and three on a bad one. Rough numbers are fine. The point is to compare the day with what you have, not to measure it exactly.

### Can activities give spoons back?

Many people find some do: time alone, a special interest, rest somewhere quiet, a walk, or time with people who don't need you to perform. Counting them makes the plan more realistic, and it is a reminder to put them in the day on purpose.

### Is this the same as energy accounting?

They are close relatives. Energy accounting, which the National Autistic Society suggests for autistic fatigue, also sets a limit and counts what drains and restores you. Spoon theory is the more widely known metaphor for the same kind of planning.

### Is spoon theory for autism and ADHD?

It began in the chronic illness community, and many autistic and ADHD adults use it too, because masking, sensory load, social contact and starting tasks cost energy that is hard to see. The article on [social battery](/blog/social-battery/) covers the social side of the same idea.

### Is anything I enter stored or sent anywhere?

No. The planner runs entirely in your browser. Your plan is kept only on this device, if your browser allows it, and the Clear button removes it."""


def render_spoon_planner(by_book):
    url = SITE + SPOON_PATH
    body, _, _, faq = render_markdown(SPOON_EXPLAINER)
    graph = [
        tool_app(url, "Spoon Theory Planner",
                 "Plan your day with spoon theory: set your spoons, list what each activity costs and what "
                 "gives energy back, see whether the day fits, and print a one-page spoon worksheet.",
                 ["spoon-theory", "autism", "adhd"]),
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("Spoon Theory Planner", SPOON_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "spoon-planner.html",
        nav="/tools/",
        seo=seo_head("Spoon Theory Planner: Free Spoon Worksheet for Your Day (Printable)",
                     "Plan your day with spoon theory. Set your spoons, give each activity a cost, count what "
                     "gives energy back and see if the day fits. Prints as a spoon worksheet. Free.",
                     SPOON_PATH, og_image("tool", "spoon-planner")),
        schema=schema(graph), explainer=autolink_glossary(body),
        book_cta=book_cta(by_book["adhd-burnout-recovery"]), author_box=AUTHOR_BOX, disclaimer=DISCLAIMER_HTML)

PLANNER_PATH = "/tools/adhd-planner/"

PLANNER_EXPLAINER = """## Why ordinary planners stop working

Most paper planners and planner apps ask for a lot every day: goals, habits, a long to-do list, notes, water, mood. On the first morning that feels motivating. A week or two later the pages are a record of what you didn't do, and the planner ends up in a drawer with the others.

ADHD makes that pattern more likely. The NHS lists finding it hard to organise your time, and being easily distracted or forgetful, among the signs of ADHD in adults. A 2013 meta-analysis of 38 studies found that working memory problems in ADHD carry on into adulthood, with differences of moderate size compared with adults without ADHD. In everyday terms, a plan made at breakfast can be gone by eleven.

Then there is [time blindness](/blog/adhd-time-blindness/), the community term for having little felt sense of time passing. A 2021 review argued that differences in time perception are a central symptom of adult ADHD and should not be treated as a side issue. The differences it describes include a feeling that time moves faster and less accurate estimates of how long things take.

A planner with forty boxes leans on all of these at once. Every extra field is another decision in the morning and another gap to feel bad about by Friday.

## What this planner does instead

The daily page has four parts.

- Top three: the three things that would make today count. A fourth idea goes in the brain dump.
- Doing now: one line for what you are doing at this moment. When you get pulled away, it tells you what to go back to.
- Hour by hour: the day as a column of hours. The current hour is highlighted and fills up as it passes, and the panel beside it shows the time now, how long is left of your planned day and what comes next.
- Brain dump: a box for whatever else turns up in your head. Once it is written down you can stop holding on to it.

The weekly page has fixed appointments for each day, the three things that matter this week, and a short reset to fill in at the end of the week.

Outside structure is also what some psychological help for adult ADHD works on. Meta-cognitive therapy teaches time management, organisation and planning skills. In a 2010 randomised trial with 88 adults it reduced inattention symptoms more than supportive therapy did. The NHS also lists having help from another person to plan and structure your tasks among the adjustments that can help at work. Nobody has tested this particular planner, and a page is not a treatment, but it gives you somewhere to keep that kind of structure outside your head.

## How to use it each day

Do it in the morning, or the evening before if mornings are hard. Start with the fixed things: appointments, travel time, getting ready, collecting someone. Put them in their hours first, because those are the parts of the day that will happen whatever you plan.

Then choose your top three and give each one an hour. If a top-three item has no hour, there is a good chance the day will fill up around it. Write the first one in the doing-now line.

During the day, look at the panel when you lose track. When something comes into your head that isn't the thing you are doing, put it in the brain dump and go back. Tick a top-three item when it is done and change the doing-now line.

At the end of the day, or the next morning, press Start a new day. Anything from the top three you didn't tick moves into the brain dump, so nothing is lost, and you choose again tomorrow instead of copying the whole list forward. The [article on time blindness](/blog/adhd-time-blindness/) has more on alarms for leaving and padding your estimates, which go well with the hour column.

## How to use it each week

Pick one regular time, such as Sunday evening or Monday morning, and give it ten minutes.

Write the fixed appointments into each day. Then choose the three things that matter this week, and look at the reset box from the week before. Write down what worked so you keep doing it, and what slipped without blaming yourself for it. The one change for next week should be small enough to actually do.

Go through the brain dump while you are there. Cross out what no longer matters and move one or two items into the week. If the dump has grown into a list you avoid looking at, it has become the paper version of a [doom pile](/blog/adhd-doom-piles/), and the same approach works on it: a little at a time, with no need to clear it all at once.

## Printing it

Print day and Print week give you today's page or this week's page with what you have filled in. Print blank sheets gives you an empty daily page and an empty weekly page to copy or print as often as you like. They fit A4 and US Letter, and you can save them as a PDF from the print dialog. There is also a ready-made [printable ADHD planner PDF](/assets/downloads/worksheets/adhd-planner-printable.pdf) with a blank daily page and a blank weekly page. Some people find paper easier than a screen, because it stays on the desk where they can see it.

## When a planner is not enough

If the top three never get started, however well they are planned, the problem is starting, which is a different thing from planning. The article on [task paralysis](/blog/adhd-task-paralysis/) covers why that happens, and the free [task initiation worksheet](/tools/task-initiation-worksheet/) walks one stuck task through to a first step. [Body doubling](/blog/adhd-body-doubling/), working with someone else present, is another way many people get started.

This planner is a planning aid. It does not test for ADHD or diagnose anything. If trouble with time and organising is affecting your work, studies or relationships, the NHS advises making an appointment with a GP, who can tell you what support is available.

## Sources

- [ADHD in adults](https://www.nhs.uk/conditions/adhd-adults/), NHS: symptoms, support at work and when to see a GP.
- [Alderson RM, Kasper LJ, Hudec KL, Patros CHG. ADHD and working memory in adults: a meta-analytic review. Neuropsychology, 2013](https://doi.org/10.1037/a0032371), a meta-analysis of 38 studies.
- [Weissenberger S, Schonova K, Büttiker P, et al. Time perception is a focal symptom of attention-deficit/hyperactivity disorder in adults. Medical Science Monitor, 2021](https://doi.org/10.12659/MSM.933766), a review.
- [Solanto MV, Marks DJ, Wasserstein J, et al. Efficacy of meta-cognitive therapy for adult ADHD. American Journal of Psychiatry, 2010](https://doi.org/10.1176/appi.ajp.2009.09081123), a randomised trial with 88 adults.

## Common questions

### What is the best planner for ADHD?

I have not found any research comparing planners for ADHD, so I can't point to a best one. The one that helps is the one you are still using in a month. For many people that means few fields, time you can see, and a place to put everything that isn't today's priority. This planner is built around those three.

### Is this ADHD planner free?

Yes. It is free with no sign-up and no account. It runs in your browser, and you can print as many daily and weekly sheets as you like.

### Can I print the ADHD planner?

Yes. The free [printable planner PDF](/assets/downloads/worksheets/adhd-planner-printable.pdf) has a blank daily page and a blank weekly page. You can also print today's page or this week's page with your plan filled in. The pages fit both A4 and US Letter.

### Why only three priorities a day?

Three is a deliberate limit, and it doesn't come from a study. A list that short fits in one glance, and it leaves room in the day for the things that come up anyway. Everything else still has a place, in the brain dump, so limiting the list doesn't mean losing anything.

### Is a daily or weekly planner better for ADHD?

They do different jobs, so this one has both. The weekly page shows the fixed points and the few things that matter, so they don't arrive as a surprise. The daily page turns today into hours. Many people use the weekly page once a week and the daily page every day.

### What is time blocking, and does it help with ADHD?

Time blocking means giving a task a particular hour of the day instead of keeping it on a list. I have not found research testing it in ADHD specifically. It makes the day visible, and it shows quickly when there are more tasks than hours, which helps if your estimates tend to run short. The [time blindness article](/blog/adhd-time-blindness/) has tips on padding those estimates.

### Can this planner tell me if I have ADHD?

No. It is a planning aid, not a test or a diagnosis. If you think you might have ADHD, [how to get an adult ADHD assessment](/blog/adult-adhd-autism-assessment/) explains the process.

### Is there a Notion version?

Yes. There is a free [ADHD planner for Notion](/adhd-notion-templates/#planner), a single page you can duplicate into your own workspace.

### Is anything I enter stored or sent anywhere?

No. The planner runs entirely in your browser. Your plan is kept only on this device, if your browser allows it, and the Clear button removes it."""


def render_adhd_planner(by_book):
    url = SITE + PLANNER_PATH
    body, _, _, faq = render_markdown(PLANNER_EXPLAINER)
    graph = [
        tool_app(url, "ADHD Planner",
                 "A free daily and weekly planner for adults with ADHD: a top three, a doing-now line, the day hour "
                 "by hour with the time left on screen, a brain dump, a weekly reset, and printable daily and weekly "
                 "sheets.",
                 ["adhd", "executive-dysfunction"]),
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("ADHD Planner", PLANNER_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "adhd-planner.html",
        nav="/tools/",
        seo=seo_head("Free ADHD Planner for Adults: Daily, Weekly and Printable",
                     "A free ADHD planner with few boxes: top three, doing now, the day hour by hour with the time "
                     "left on screen, and a brain dump. Daily and weekly, printable.",
                     PLANNER_PATH, og_image("tool", "adhd-planner")),
        schema=schema(graph), explainer=autolink_glossary(body),
        book_cta=book_cta(by_book["late-diagnosed-adhd-workbook"]), author_box=AUTHOR_BOX, disclaimer=DISCLAIMER_HTML)


INITIATION_PATH = "/tools/task-initiation-worksheet/"

INITIATION_EXPLAINER = """## What task initiation means

Task initiation is getting started: the step between deciding to do something and actually beginning it. It is one of the executive functions, the mental skills that plan, organise and begin things. For a lot of adults with ADHD it is the hardest part of any task. The NHS lists finding it hard to organise your time and to finish tasks among the signs of ADHD in adults.

When starting won't happen at all, people often call it [task paralysis](/blog/adhd-task-paralysis/). That article covers what it feels like, the types people describe and the full set of ways out. This worksheet takes the methods that work on a single stuck task and puts them in order on one page.

## Why some tasks won't start

Most of the research on not starting is about procrastination in general, not ADHD. A 2007 meta-analysis that pooled 691 correlations found that among the strongest and most consistent predictors of procrastination were how unpleasant the task feels (task aversiveness), how far away the deadline or reward is, how confident people are that they can do it, and impulsiveness.

Research on ADHD itself is thin. A small 2014 study of 54 university students found that inattention, and not hyperactivity or impulsivity, was linked with procrastination in general, and its authors called the finding preliminary.

In practice, the reason one particular task won't start is often specific to that task. A boring task needs some interest added. An unclear one needs a first move. A big one needs to look smaller, and one you are afraid of getting wrong needs permission to be rough. That is why the worksheet asks what makes this task hard before it asks for a plan, and shows a suggestion for each reason you tick.

## How to fill it in

1. Name the task in a few words, specific enough that you would know whether you had started.
2. Tick what makes it hard to start. Switching cost means stopping whatever you are in the middle of, which can be harder than the task itself.
3. Shrink it to a first step that takes under two minutes and that you can see or touch, like "open the drawer where the tax documents might be". Two minutes is a rule of thumb, not a number from a study. The point is a step so small that refusing it feels silly. If you like, also write what counts as done for today, so the task has an end.
4. Choose when you will start: a clock time, or something you already do every day, such as "right after I make my morning coffee". The panel turns it into one sentence.
5. Pick one thing that will help. A short timer, a [body double](/blog/adhd-body-doubling/), music, a different room or your phone somewhere else are the usual ones. The [visual timer](/tools/visual-timer/) works for the timer.
6. Come back afterwards and note whether you started and what helped or got in the way.

## Why the start trigger matters

Step 4 is what psychologists call an implementation intention, an if-then plan: "if it is two o'clock, then I open the envelope". A 2006 meta-analysis of 94 tests found that plans spelling out when, where and how to act had a medium-to-large effect on reaching goals, and that they helped people get started. That research was not about ADHD, so treat it as promising rather than proven for ADHD, though it only costs one line on the worksheet.

## Using it more than once

The after-note is easy to skip, but it is the part that adds up over time. After a few worksheets you can usually see a pattern: the tasks that stall are mostly the unclear ones, or the ones with a phone call in them, or the ones you try to start at four in the afternoon. That tells you which fix to reach for first next time. Print a few blank copies and keep them where the stuck tasks tend to live.

If the trouble is too many tasks at once, empty your head into the [brain dump template](/tools/brain-dump-template/) first. For planning a whole day around the tasks you do start, the free [ADHD planner](/tools/adhd-planner/) has a top three, the day hour by hour, and a brain dump for everything else.

## When to get help

Getting stuck on some tasks is common with ADHD, and a worksheet like this is a self-help aid. It does not diagnose anything. Talk to a doctor if:

- almost nothing will start, including things you used to enjoy
- it comes with low mood, hopelessness or exhaustion that has lasted for weeks
- it is affecting your work, studies, money or relationships and the usual tricks no longer help

Not being able to start anything at all, especially with low mood, can be a sign of depression or [burnout](/blog/autistic-burnout-vs-adhd-burnout-vs-depression/), which need different help. The NHS advises making an appointment with a GP if ADHD symptoms are affecting your studies, work or relationships.

## Sources

- [ADHD in adults](https://www.nhs.uk/conditions/adhd-adults/), NHS: symptoms in adults and when to see a GP.
- [Steel P. The nature of procrastination: a meta-analytic and theoretical review of quintessential self-regulatory failure. Psychological Bulletin, 2007](https://doi.org/10.1037/0033-2909.133.1.65), a meta-analysis of 691 correlations.
- [Niermann HC, Scheres A. The relation between procrastination and symptoms of attention-deficit hyperactivity disorder (ADHD) in undergraduate students. International Journal of Methods in Psychiatric Research, 2014](https://doi.org/10.1002/mpr.1440), a study of 54 students.
- [Gollwitzer PM, Sheeran P. Implementation intentions and goal achievement: a meta-analysis of effects and processes. Advances in Experimental Social Psychology, 2006](https://doi.org/10.1016/S0065-2601%2806%2938002-1), a meta-analysis of 94 tests.

## Common questions

### What is task initiation in ADHD?

It is the ability to start a task once you have decided to do it. Starting is one of the executive functions, and many adults with ADHD find it the hardest step: the task is clear, the time is there, and the start still doesn't happen. Being stuck there is often called [task paralysis](/blog/adhd-task-paralysis/).

### Is there a task initiation worksheet for adults?

Yes, this page is one. You fill it in for one stuck task: what makes it hard, a first step under two minutes, when you will start, what will help, and a note afterwards. It works on screen or as a one-page printable, and it is free.

### Why can't I start tasks I actually want to do?

Wanting to do a task and being able to start it are separate things, and ADHD tends to affect the starting. Tasks that are dull, unclear, big or emotionally loaded are usually the hardest to begin. The worksheet asks which of those applies, because each one has a different fix.

### Why a first step under two minutes?

A step that small is hard to argue with. Two minutes is a rule of thumb, and I don't know of research on that exact number. Once the first step is done the task has started, and you can decide whether to carry on.

### What is an if-then plan?

It is a plan that names the moment you will act: "if it is two o'clock, then I open the envelope", or "after I make coffee, I open the laptop". A 2006 meta-analysis of 94 tests found these plans helped people start and reach goals. That research was not specific to ADHD.

### Is this a test for ADHD?

No. It is a self-help worksheet, not a screening test or a diagnosis. If you think you might have ADHD, [how to get an adult ADHD assessment](/blog/adult-adhd-autism-assessment/) explains the process.

### Is anything I enter stored or sent anywhere?

No. The worksheet runs entirely in your browser. What you write is kept only on this device, if your browser allows it, and the Clear button removes it."""


def render_task_initiation(by_book):
    url = SITE + INITIATION_PATH
    body, _, _, faq = render_markdown(INITIATION_EXPLAINER)
    graph = [
        tool_app(url, "ADHD Task Initiation Worksheet",
                 "A free worksheet for one stuck task: what makes it hard to start, a first step under two minutes, "
                 "a start time or trigger, a support, and a note afterwards. Interactive and printable.",
                 ["adhd", "executive-dysfunction"]),
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("Task Initiation Worksheet", INITIATION_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "task-initiation-worksheet.html",
        nav="/tools/",
        seo=seo_head("ADHD Task Initiation Worksheet (Free, Printable)",
                     "A free ADHD task initiation worksheet: name what makes a task hard to start, shrink it to a "
                     "two-minute first step, choose when to start. Printable.",
                     INITIATION_PATH, og_image("tool", "task-initiation-worksheet")),
        schema=schema(graph), explainer=autolink_glossary(body),
        book_cta=book_cta(by_book["adhd-decision-reset"]), author_box=AUTHOR_BOX, disclaimer=DISCLAIMER_HTML)


ER_PATH = "/tools/emotional-regulation-worksheet/"
# Chips for the worksheet. Ids are stored in the reader's browser, so do not rename them once published.
ER_BODY = [("hot-face", "Hot face"), ("tight-chest", "Tight chest"), ("racing-heart", "Racing heart"),
           ("clenched", "Clenched jaw or fists"), ("shoulders", "Tense shoulders"), ("shaking", "Shaking"),
           ("tears", "Tears"), ("stomach", "Stomach dropping"), ("breathing", "Fast breathing"),
           ("get-out", "Wanting to get out"), ("loud", "Voice getting louder"), ("blank", "Going blank or numb")]
ER_FEELINGS = [("angry", "Angry"), ("frustrated", "Frustrated"), ("hurt", "Hurt"), ("ashamed", "Ashamed"),
               ("embarrassed", "Embarrassed"), ("anxious", "Anxious"), ("overwhelmed", "Overwhelmed"),
               ("sad", "Sad"), ("rejected", "Rejected"), ("jealous", "Jealous"), ("panicky", "Panicky"),
               ("numb", "Numb")]
ER_HELPED = [("left", "Left the room"), ("waited", "Waited before replying"), ("moved", "Walked or moved"),
             ("cold-water", "Cold water"), ("breathing", "Slow breathing"), ("ate", "Ate or drank something"),
             ("quiet", "Somewhere quieter"), ("named", "Named the feeling"), ("talked", "Talked to someone"),
             ("wrote", "Wrote it down"), ("music", "Music"), ("slept", "Slept on it")]

ER_EXPLAINER = """## What this worksheet is for

It is a record of one moment when a feeling got bigger than you wanted it to: what set it off, how it showed up in your body, how strong it was, what you felt like doing and what you did. Fill one in afterwards, once you have calmed down. Over a few weeks the entries show patterns that are hard to see from inside a single bad afternoon.

It is a self-reflection tool. It does not diagnose or treat anything, and it is not taken from DBT, CBT or any other named therapy. If you see a therapist, they may have their own forms, and you can bring this one along as well.

## Emotional dysregulation in adult ADHD

Emotional dysregulation means difficulty managing how strong a feeling gets, how fast it arrives and how long it stays. It is not part of the formal diagnostic criteria for ADHD, but the overlap has been recognised for a long time. A 2014 review in the American Journal of Psychiatry by Shaw and colleagues described it as reactions that are bigger than the situation calls for, quick and poorly controlled swings in mood, and attention that gets pulled towards emotional things in unusual ways. The review found it common in ADHD at every age and a major source of difficulty, and estimated that between 30 and 70 percent of adults with ADHD are affected.

A 2019 practitioner review by Faraone and colleagues found emotional symptoms common and persistent in adults with ADHD as well as in young people. It also set out a live debate about whether emotional impulsivity and deficient emotional self-regulation should count as core symptoms of ADHD. Two experiences many ADHD adults describe fit here: [ADHD rage](/blog/adhd-rage/), where the feeling turns outwards as anger, and [rejection sensitive dysphoria](/blog/rejection-sensitive-dysphoria/), where it lands as hurt.

Research on what helps is thinner. Shaw's review reported that in several studies of adults, ADHD medication improved emotional symptoms along with the core symptoms, though not every trial found a benefit. Group therapy for adults that builds emotion regulation skills looked promising, but the results still needed repeating. Nobody has studied this worksheet. It is a way of paying closer attention to what already happens.

## How to fill it in

Wait until you are calm. Filling it in mid-feeling usually turns into a second round of the argument.

Write what happened as a camera would have recorded it: who said what, where you were, what time it was. The story you told yourself about it can go later in the sheet, or nowhere.

Tick the body signals you noticed. Many people feel a hot face, a tight jaw or a racing heart before they can put a name to the feeling. Those early signals are worth learning, because they come while there is still time to step away.

Name the feeling, or several. Angry and ashamed often turn up together. If you cannot name it at all, tick whatever comes closest. Difficulty naming feelings has its own name, [alexithymia](/glossary/#alexithymia), and a blank here is worth noting too.

Rate the feeling from 0 to 10 at its peak, and again now. The numbers are yours. There is no standard scale, and your 7 is not anyone else's 7. They become useful when you compare your own entries.

Then the gap: what you felt like doing, and what you actually did. Sometimes the two are the same. When they differ, write down what made the difference, because that is something you already know how to do.

Last, note what brought it down, even a little, and one thing you would try next time.

## The plan card for when you are at 7 or more

Near the top of your scale is a bad time to work out what to do. The card makes those decisions in advance, on a calm day: the signs that you are getting close, the first thing you will do, what calms your body, what you will say to the people around you, and what waits until you are back down.

Seven is only a starting point, so move the line to wherever suits you. Keep the card short enough to read in ten seconds, and keep it where you will see it: a photo on your phone, a copy in your wallet, one on the fridge. Tell the people you live with what is on it, so that "I need ten minutes" is understood as the plan and not as storming off.

## Spotting patterns over time

Each time you save an entry it goes into a log on this device, and the summary shows which body signals, feelings and helps come up most often. After a few weeks, read the entries together and look for clusters. Time of day, hunger, poor sleep, too many demands at once, one particular person or one kind of interruption are all worth checking for.

If the same thing keeps setting you off, either the situation can change or you can plan for it. When the trigger is overload, the [spoon theory planner](/tools/spoon-planner/) helps you see a too-full day coming, and the articles on [ADHD shutdown](/blog/adhd-shutdown/) and [restraint collapse](/blog/why-you-shut-down-after-work/) cover what happens when a day asks too much.

## When to get help

Talk to a doctor if your feelings are damaging your work or relationships, if anger has led to broken things or to anyone getting hurt, if people around you are frightened, or if low mood lasts for weeks. The NHS advises seeing a GP if ADHD symptoms are affecting your studies, work or relationships, and says talking therapies such as CBT may be recommended for adults with ADHD. NICE guidance says that when adults with ADHD need non-drug treatment, they should be offered at least a structured supportive psychological intervention focused on ADHD, with regular follow-up.

If you take ADHD medication and your mood or temper changed after starting, stopping or changing it, tell your prescriber. If you have never been assessed, the [adult assessment guide](/blog/adult-adhd-autism-assessment/) explains the routes.

If you are thinking about harming yourself or anyone else, contact a [crisis line](/resources/#crisis) or emergency services now.

## Sources

- [Shaw P, Stringaris A, Nigg J, Leibenluft E. Emotion dysregulation in attention deficit hyperactivity disorder. American Journal of Psychiatry, 2014](https://doi.org/10.1176/appi.ajp.2013.13070966).
- [Faraone SV, Rostain AL, Blader J, et al. Practitioner Review: Emotional dysregulation in attention-deficit/hyperactivity disorder, implications for clinical recognition and intervention. Journal of Child Psychology and Psychiatry, 2019](https://doi.org/10.1111/jcpp.12899).
- [Attention deficit hyperactivity disorder: diagnosis and management (NG87)](https://www.nice.org.uk/guidance/ng87), NICE.
- [ADHD in adults](https://www.nhs.uk/conditions/adhd-adults/), NHS.

## Common questions

### What is an emotional regulation worksheet?

A form for looking back at a moment when a feeling took over: what set it off, what you noticed in your body, how strong the feeling was, what you did and what helped. Filled in regularly, it shows patterns. This one is free, works in your browser and prints on one or two pages.

### Is emotional dysregulation part of ADHD?

It is not in the formal diagnostic criteria. Reviews of the research find it common and persistent in adults with ADHD, and researchers are debating whether it should count as a core symptom. Shaw's 2014 review called it a major source of the difficulties people with ADHD face.

### Is this a DBT worksheet?

No. It is not taken from DBT, CBT or any other named therapy, and it does not replace one. It is a plain record of what happened and what helped. If you are in therapy, show it to your therapist and use whichever form suits the two of you.

### What do the numbers from 0 to 10 mean?

Whatever they mean to you. 0 is no feeling at all and 10 is the strongest you can imagine. The scale becomes useful when you compare your own entries: how high things go, and how far they have come down by the time you write about them.

### Can I use it for ADHD rage or rejection sensitivity?

Yes. Both come on fast and strong, which is exactly when a plan made in advance is worth having. The articles on [ADHD rage](/blog/adhd-rage/) and [rejection sensitive dysphoria](/blog/rejection-sensitive-dysphoria/) cover what helps in the moment and longer term.

### Can I print a blank emotional regulation worksheet?

Yes. Print blank sheet gives you an empty worksheet with space for a plan card. Print gives you the worksheet and plan card as you have filled them in.

### Is anything I write stored or sent anywhere?

No. Everything runs in your browser. Your worksheet, plan card and log are kept only on this device, if your browser allows it, and the Clear button removes them."""


def er_chips(name, options):
    return "".join('<label class="er-chip"><input type="checkbox" name="%s" value="%s"><span>%s</span></label>'
                   % (name, value, esc(label)) for value, label in options)


def render_emotional_regulation(by_book):
    url = SITE + ER_PATH
    body, _, _, faq = render_markdown(ER_EXPLAINER)
    data = json_data({"body": [{"id": i, "label": l} for i, l in ER_BODY],
                      "feelings": [{"id": i, "label": l} for i, l in ER_FEELINGS],
                      "helped": [{"id": i, "label": l} for i, l in ER_HELPED]})
    graph = [
        tool_app(url, "Emotional Regulation Worksheet",
                 "A free emotional regulation worksheet for adults with ADHD: what happened, body signals, the "
                 "feeling and its intensity before and after, the urge and what you did, what helped, and a plan "
                 "card for high moments. Printable. Not a diagnosis or a treatment.",
                 ["adhd", "emotional-dysregulation"]),
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("Emotional Regulation Worksheet", ER_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "emotional-regulation.html",
        nav="/tools/",
        seo=seo_head("Emotional Regulation Worksheet for Adults with ADHD (Free)",
                     "Free emotional regulation worksheet for adults with ADHD: what happened, body signals, "
                     "intensity before and after, what helped, and a plan for 7 and up.",
                     ER_PATH, og_image("tool", "emotional-regulation-worksheet")),
        schema=schema(graph), body_chips=er_chips("body", ER_BODY), feeling_chips=er_chips("feeling", ER_FEELINGS),
        helped_chips=er_chips("helped", ER_HELPED), data=data, explainer=autolink_glossary(body),
        book_cta=book_cta(by_book["adhd-overthinking-reset"]), author_box=AUTHOR_BOX, disclaimer=DISCLAIMER_HTML)


# Areas and items live in content/executive-function.yaml. A self-reflection tool, never a test:
# no score, no cut-off, and the page says plainly that it diagnoses nothing.
EF_PATH = "/tools/executive-function-checklist/"
EF_CHOICES = [("often", "Often hard"), ("sometimes", "Sometimes"), ("rarely", "Rarely hard")]

EF_EXPLAINER = """## This is not a test

There is no score here, no cut-off and no result that says you have executive dysfunction, ADHD or anything else. Most people who search for an executive dysfunction test want to know whether what they struggle with is real and what to call it. A checklist cannot settle that. What it can do is give you a specific account of where everyday life gets hard and what already helps, and that is what an assessment will ask you about.

Mark each line as often hard, sometimes or rarely hard, note what helps in each area, and print the result. In a short appointment it is far easier to hand over a page than to come up with examples on the spot.

## What executive functions are

Executive functions are the mental skills you use to act on purpose: thinking before you act, holding ideas in mind and working with them, and adapting when things change. In a 2013 review in the Annual Review of Psychology, Adele Diamond named three core ones. Inhibition covers self-control, resisting acting on impulse, and keeping your attention where you want it. Working memory is holding information in mind and working with it. Cognitive flexibility is seeing things from another angle and adjusting quickly when circumstances change.

In daily life those skills show up in the areas this checklist covers: starting, planning, time, working memory, switching, organisation, emotional control and noticing how you are doing. ADHD affects many of them. The NHS lists finding it hard to organise your time, finding it hard to follow instructions or finish tasks, and losing things often among the signs of ADHD in adults.

Diamond's review also notes that stress, lack of sleep, loneliness and lack of exercise each impair executive functions. That is one reason the checklist asks when things get worse and when they get better.

## What clinicians actually use

Clinical and neuropsychological assessments commonly measure executive function in two ways. Performance-based tests are tasks done under controlled conditions, on a computer or with pen and paper. Rating scales are questionnaires about everyday life, filled in by you and sometimes by someone who knows you well.

Two published rating scales for adults are the BRIEF2A (Behavior Rating Inventory of Executive Function, Second Edition, Adult Version), which has a self-report form and an informant form for ages 18 to 99, and the Barkley Deficits in Executive Functioning Scale (BDEFS), which has self and other reports and covers time management, organisation and problem solving, self-restraint, self-motivation and emotional self-regulation. Both are copyrighted questionnaires, and this checklist does not reproduce their items.

The two kinds of measure often disagree. A 2013 review by Toplak, West and Stanovich looked at 20 studies that used both and found that only 24 percent of the correlations between them were statistically significant, with a median correlation of 0.19. The authors concluded that they measure different things: tests capture how efficiently your mental abilities work, and ratings capture how well you reach your goals in everyday life. A good result on one does not guarantee a good result on the other.

For ADHD itself, NICE guidance is clear that a questionnaire is not enough. A diagnosis should come from a specialist with training in ADHD, after a full clinical and psychosocial assessment covering your behaviour in different parts of your everyday life, your developmental and psychiatric history, and reports from people who know you. NICE says a diagnosis should not be made on rating scales or observation alone. The article on [online ADHD and autism tests](/blog/online-adhd-autism-tests/) explains why self-tests mislead in both directions, and the [assessment guide](/blog/adult-adhd-autism-assessment/) walks through the process.

## How to fill it in

Go area by area and mark each line as it is in an ordinary week, not your best or your worst. Skip anything that does not apply. Nothing adds up to a score. The summary only shows where your "often hard" marks cluster.

Use the box under each area for what already helps: an alarm, a list, a person, a routine. These notes are often the most useful part of the printout, because a clinician or a manager can build on something that already works for you.

At the end, note when things get worse and when they get better. Sleep, stress, busy periods, illness, one particular job or the time of day all belong there.

## Using the map

At a GP appointment the printout gives you specific examples. The NHS says the GP will ask about your symptoms and how they affect your life, may consider other conditions that could explain them, such as autism, Tourette's or anxiety, and may refer you for a specialist assessment.

At work, the areas you marked often hard can become requests. The NHS gives examples of reasonable adjustments for ADHD: a quiet workspace, written as well as spoken instructions, and help from another person to plan and structure tasks. The [ADHD at work article](/blog/adhd-at-work/) has more.

At home, start with the area that costs you most. If starting is the hard part, the article on [task paralysis](/blog/adhd-task-paralysis/) has ways in, and the [visual timer](/tools/visual-timer/) shows time draining away. If time is the hard part, read about [time blindness](/blog/adhd-time-blindness/). For organisation, the [cleaning checklist](/tools/adhd-cleaning-checklist/) breaks household jobs into small steps. If emotional control stands out, the [emotional regulation worksheet](/tools/emotional-regulation-worksheet/) helps you look at one moment at a time.

## When to get help

The NHS advises seeing a GP if ADHD symptoms are affecting your studies, work or relationships. The same applies if you have never been assessed and this map looks familiar.

See a doctor sooner if the difficulties are new or have suddenly got worse, or if they come with low mood, loss of interest or exhaustion lasting weeks. Stress and poor sleep wear executive functions down, and low mood or exhaustion can have causes such as depression or burnout that need different help. The article on [telling burnout and depression apart](/blog/autistic-burnout-vs-adhd-burnout-vs-depression/) is a place to start.

If you are thinking about harming yourself, contact a [crisis line](/resources/#crisis) or emergency services now.

## Sources

- [Diamond A. Executive functions. Annual Review of Psychology, 2013](https://doi.org/10.1146/annurev-psych-113011-143750).
- [Toplak ME, West RF, Stanovich KE. Practitioner Review: Do performance-based measures and ratings of executive function assess the same construct? Journal of Child Psychology and Psychiatry, 2013](https://doi.org/10.1111/jcpp.12001).
- [Soto EF, Kofler MJ, Singh LJ, et al. Executive functioning rating scales: Ecologically valid or construct invalid? Neuropsychology, 2020](https://doi.org/10.1037/neu0000681).
- [Attention deficit hyperactivity disorder: diagnosis and management (NG87)](https://www.nice.org.uk/guidance/ng87), NICE.
- [ADHD in adults](https://www.nhs.uk/conditions/adhd-adults/), NHS.
- [BRIEF2A](https://www.parinc.com/BRIEF2A), PAR, the publisher.
- [Barkley Deficits in Executive Functioning Scale (BDEFS for Adults)](https://www.guilford.com/books/Barkley-Deficits-Executive-Functioning-Scale-BDEFS-Adults/Russell-Barkley/9781606239346), Guilford Press, the publisher.

## Common questions

### Is there a test for executive dysfunction?

Not a single one, and not online. In clinical assessments, executive function is measured with performance-based tasks and rating scales, and research shows the two often disagree. This checklist is neither. It is a self-reflection you can take to an appointment.

### How is this different from an executive function test?

Clinical measures are scored. The BRIEF2A, for example, compares your answers with norms drawn from other adults. This checklist compares you with nobody. It records your own view of your everyday life, area by area, with your own notes on what helps.

### Can this checklist tell me if I have ADHD?

No. NICE says ADHD should be diagnosed by a specialist after a full assessment, and not on rating scales alone. Other things make executive functions harder too, stress and lack of sleep among them. Use the printout to describe your experience to a clinician.

### What are the executive functions?

Adele Diamond's 2013 review names three core ones: inhibition, working memory and cognitive flexibility. In everyday life they show up as starting tasks, planning, managing time, keeping track of things, switching between tasks, managing feelings and noticing how you are doing.

### What is an executive function worksheet for?

For seeing where things go wrong and planning around it. The printout from this checklist works as a worksheet: the areas where things are often hard, what already helps, and when it gets worse or better, with space for your own questions.

### Is my information stored or sent anywhere?

No. Everything runs in your browser. Your answers and notes are kept only on this device, if your browser allows it, and the Clear button removes them."""


def render_executive_function_checklist(areas, by_book):
    blocks = []
    for area in areas:
        require(area, ("id", "name", "blurb", "helps", "items"), "executive function area %r" % area.get("id"))
        rows = []
        for item_id, text in area["items"]:
            name = "%s-%s" % (area["id"], item_id)
            opts = "".join('<label class="sen-opt"><input type="radio" name="%s" value="%s"><span>%s</span></label>'
                           % (name, value, label) for value, label in EF_CHOICES)
            rows.append('<fieldset class="sen-item"><legend>%s</legend><div class="sen-opts ef-opts">%s</div></fieldset>'
                        % (esc(text), opts))
        blocks.append(
            '        <fieldset class="calc-cat sen-sense" id="area-%s"><legend>%s</legend><p class="calc-blurb">%s</p>'
            '<div class="sen-items">%s</div><label class="sen-helps"><span>What helps me with %s</span>'
            '<textarea data-area="%s" rows="2" placeholder="For example: %s"></textarea></label></fieldset>'
            % (area["id"], esc(area["name"]), esc(area["blurb"]), "".join(rows), esc(area["name"].lower()),
               area["id"], esc(area["helps"].lower())))
    data = json_data([{"id": a["id"], "name": a["name"],
                       "items": [{"id": "%s-%s" % (a["id"], i), "text": t} for i, t in a["items"]]} for a in areas])

    url = SITE + EF_PATH
    body, _, _, faq = render_markdown(EF_EXPLAINER)
    graph = [
        tool_app(url, "Executive Function Checklist for Adults",
                 "A self-reflection checklist of everyday executive function across eight areas, each line marked "
                 "often hard, sometimes or rarely hard, with notes on what helps and a printable map. Not a test.",
                 ["executive-dysfunction", "adhd"]),
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("Executive Function Checklist for Adults", EF_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "executive-function-checklist.html",
        nav="/tools/",
        seo=seo_head("Executive Dysfunction Test? A Free Checklist for Adults",
                     "Looking for an executive dysfunction test? This free checklist maps where everyday tasks get "
                     "hard and what helps. Not a test: no score, no verdict.",
                     EF_PATH, og_image("tool", "executive-function-checklist")),
        schema=schema(graph), areas="\n".join(blocks), data=data, explainer=autolink_glossary(body),
        book_cta=book_cta(by_book["late-diagnosed-adhd-workbook"]), author_box=AUTHOR_BOX,
        disclaimer=DISCLAIMER_HTML)


DECOMP_PATH = "/tools/decompression-planner/"

DECOMP_EXPLAINER = """## What restraint collapse is

Restraint collapse is the crash that comes after holding yourself together all day. The term comes from parenting. Andrea Loewen Nair, a counsellor and parenting educator, came up with it for children who manage at school and then let out their pent-up emotions once they get home, usually in the place they feel safest. Understood, a US nonprofit for people who learn and think differently, says it is especially common in children with ADHD, autism or both. It adds that teens and adults who have been working, socialising and masking all day may feel an intense need to decompress once they are home.

It is not a diagnosis, and research on it in adults is thin. The term comes from writing for parents, and the closest studies look at masking and autistic burnout. The article on [restraint collapse in adults](/blog/why-you-shut-down-after-work/) goes through the signs and how it differs from ADHD paralysis, shutdown and ordinary tiredness.

## Why an ordinary working day costs so much

Some of this has been studied. In a 2017 study, 92 autistic adults described camouflaging their autistic traits, and exhaustion was by far the most consistent consequence they reported. Many said they needed time to recover afterwards. The National Autistic Society says masking can lead to mental and physical exhaustion and to [autistic burnout](/blog/autistic-burnout/), and suggests allowing time to recover after social interactions. Its guide to autistic fatigue lists sensory overload and dealing with social situations alongside masking among the causes autistic adults have suggested.

That is why the drains section of the planner has groups for masking, noise and people, along with decisions and the commute. Marking them shows you where the evening's bill comes from, and which days to expect it to be large. The articles on your [social battery](/blog/social-battery/) and [spoon theory](/blog/spoon-theory/) look at the same cost from two other angles.

## How to use the planner

Fill in your collapse window first: when you usually get home, when the crash tends to start, how long it lasts and what it looks like. Rough answers are fine.

Then mark what drains you during the day, and build the buffer. Pick what you will do in the first stretch after walking in and give each step rough minutes. The planner adds them up, and if you gave a time you get home, it shows when the buffer ends. That time is useful to give the people you live with.

Decide the evening's one thing and a fallback dinner before you leave work, so the evening has fewer decisions in it. Then write what you will say at home, and log the week before bed. After a week or two, the panel compares the evenings with a buffer and the ones without.

## What goes in a buffer

Understood's advice to parents is to plan decompression time as soon as a child gets home, offer a snack, give them quiet space and calming things, and hold off on asking about problems. It was written for children, and most of it carries over to adults: something to eat, quiet, and no questions about the day until later.

In the 2020 study that first defined autistic burnout, the things autistic adults said helped included decompression time and sensory breaks. The National Autistic Society suggests building time into your day for things like stimming.

Low-demand means nothing in it needs a reply or a decision: sitting in the car, a shower, lying on the floor. Sensory options turn the input down, with headphones, low light, soft clothes or a closed door. Use the same buffer every day if you can, so the routine itself needs no deciding.

## When it is more than a hard evening

If every evening is lost, if weekends no longer restore you, or if things you used to manage are getting harder, that points towards burnout rather than a hard day. The [autistic burnout recovery planner](/tools/autistic-burnout-recovery-planner/) is built for that, and the [autistic shutdown](/blog/autistic-shutdown/) guide covers the shutdowns that often come with it. If low mood is setting in as well, talk to a doctor.

## Sources

- [Restraint collapse: Why kids fall apart after school](https://www.understood.org/en/articles/restraint-collapse-why-kids-fall-apart-after-school), Understood.
- [Hull L, Petrides KV, Allison C, et al. "Putting on My Best Normal": Social Camouflaging in Adults with Autism Spectrum Conditions. Journal of Autism and Developmental Disorders, 2017](https://doi.org/10.1007/s10803-017-3166-5).
- [Masking](https://www.autism.org.uk/advice-and-guidance/behaviour/masking), National Autistic Society.
- [Autistic fatigue: a guide for autistic adults](https://www.autism.org.uk/advice-and-guidance/mental-health/autistic-fatigue/autistic-adults), National Autistic Society.
- [Raymaker DM, Teo AR, Steckler NA, et al. "Having All of Your Internal Resources Exhausted Beyond Measure and Being Left with No Clean-Up Crew": Defining Autistic Burnout. Autism in Adulthood, 2020](https://doi.org/10.1089/aut.2019.0079).

## Common questions

### What is restraint collapse in adults?

The crash after holding it together all day: home from work and unable to talk, decide or start anything. The term was coined for children who fall apart after school, and Understood notes that adults who spend the day working, socialising and masking may feel the same need to decompress at home. It is not a diagnosis.

### How do I decompress after work?

Protect the first stretch at home from demands. Pick a short routine with nothing in it that needs a reply or a decision, such as a shower, lying down in a quiet room or time with headphones, and tell the people you live with about it in advance. Lowering the input on the way home can help too.

### How long should I decompress after work?

There is no research on the right length. Twenty or thirty minutes is a reasonable place to start. Log a week or two in the tracker and see whether a longer buffer changes how the evening goes.

### What should I say to my partner about needing time after work?

Something short, said at a calm moment rather than in the middle of a crash. Say how long you need, that the quiet is about the day and not about them, and when you will be back. The planner writes a starting point you can change until it sounds like you.

### Is restraint collapse the same as burnout?

No. Restraint collapse is the crash at the end of a demanding day. Burnout, as a 2020 study defined it, is long-term exhaustion, loss of skills and lower tolerance for stimulus, typically lasting three months or more. If the evenings are getting worse and weekends no longer help, read about [autistic burnout](/blog/autistic-burnout/) and consider talking to a doctor.

### Is anything I enter stored or sent anywhere?

No. The planner runs entirely in your browser. Your plan and your week are kept only on this device, if your browser allows it, and the Clear button removes them."""


def render_decompression_planner(by_book):
    url = SITE + DECOMP_PATH
    body, _, _, faq = render_markdown(DECOMP_EXPLAINER)
    graph = [
        tool_app(url, "After-Work Decompression Planner",
                 "Plan a buffer for restraint collapse after work: note when the crash comes and what drains you, "
                 "build a timed decompression routine, write what to tell the people at home, and track a week.",
                 ["autism", "adhd", "masking"]),
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("After-Work Decompression Planner", DECOMP_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "decompression-planner.html",
        nav="/tools/",
        seo=seo_head("After-Work Decompression Planner for Restraint Collapse in Adults",
                     "A free planner for restraint collapse in adults: plan how to decompress after work, what to "
                     "tell the people at home, and track a week. Prints on two pages.",
                     DECOMP_PATH, og_image("tool", "decompression-planner")),
        schema=schema(graph), explainer=autolink_glossary(body),
        book_cta=book_cta(by_book["adhd-burnout-recovery"]), author_box=AUTHOR_BOX, disclaimer=DISCLAIMER_HTML)


BURNOUT_PATH = "/tools/autistic-burnout-recovery-planner/"

BURNOUT_EXPLAINER = """## What autistic burnout is

Autistic burnout is a long stretch of exhaustion, lost skills and lower tolerance for sensory input. The term came from autistic people before researchers took it up. The first study of it, published in 2020, described it as the result of chronic life stress and a mismatch between what is expected of you and what you can do, without enough support, typically lasting three months or more. In a 2021 study, autistic adults who had been through it agreed a definition: exhaustion, withdrawal, problems with executive function, generally reduced functioning, and autistic traits becoming more obvious. It is not a formal diagnosis.

The signs in the planner come from those two studies and from the National Autistic Society. You don't need all of them, and ticking them gives no score. The [guide to autistic burnout](/blog/autistic-burnout/) covers the signs and causes in more depth, and [AuDHD burnout](/blog/audhd-burnout/) covers it for people who are ADHD as well.

## The research is young

The 2020 study describes itself as the first empirical study of autistic burnout, and its authors call it a small qualitative study from a convenience sample. The 2021 definition came from 23 people. A 2023 survey of 141 autistic adults could not settle how long burnout lasts or how often it comes back, because people described both short and long episodes.

So nobody can give you a recovery timeline, and this planner doesn't try. It works in weeks because a week is a manageable unit to plan, and each step can last as long as you need.

## Why the plan starts by taking things away

In the 2020 study, the things autistic adults linked to recovery were acceptance and social support, time off or lower expectations, and doing things in an autistic way, including unmasking. They also named knowing yourself better, formal supports such as adjustments at work, and decompression time and sensory breaks. The National Autistic Society says time off from work and other high-stress activities is key to managing stress levels. It also suggests energy accounting: estimating what drains you and what gives you energy, setting a limit, and planning to stay inside it.

The planner follows that order. Take load off first, set a floor with the minimum day, and put what restores you into the plan on purpose. The people section is there because acceptance and support came up in that research, and because handing a job to someone else takes load off quickly. For day-to-day energy accounting, the [spoon theory planner](/tools/spoon-planner/) does one day on a page.

## Coming back slowly

The National Autistic Society's summary of the 2020 study notes that participants found setting boundaries, asking for help, and looking after sleep, diet and exercise helped once they had enough energy to do them. The return plan works the same way: start from the minimum day and add back one small thing at a time. If a week brings the signs back, go back a step.

If work is part of the load, the National Autistic Society suggests keeping track of your workload, telling your manager when it becomes unmanageable, and taking regular breaks. [Autistic at work](/blog/autism-at-work/) covers adjustments you can ask for. [Masking](/blog/autistic-masking-and-what-it-costs/) less where it is safe is part of doing things in an autistic way, and the [decompression planner](/tools/decompression-planner/) helps with the crash after a working day once you are back.

## When to get help

Talk to a doctor if you are not improving after a few months with a lighter load, if you are struggling to look after yourself, or if low mood, hopelessness or loss of interest are taking hold. Participants in the 2020 study described burnout leading to self-injury, suicidal thoughts and suicide attempts. If you are having thoughts of ending your life, get help now: call or text 988 in the US, or see the [crisis lines for other countries](/resources/#crisis).

The 2021 study warns that psychological treatments for depression could potentially make autistic burnout worse, so tell whoever you see that you are autistic and what burnout looks like for you. Take the printed plan with you. If you are not sure whether it is burnout or depression, the article on [telling them apart](/blog/autistic-burnout-vs-adhd-burnout-vs-depression/) may help before the appointment.

## Sources

- [Raymaker DM, Teo AR, Steckler NA, et al. "Having All of Your Internal Resources Exhausted Beyond Measure and Being Left with No Clean-Up Crew": Defining Autistic Burnout. Autism in Adulthood, 2020](https://doi.org/10.1089/aut.2019.0079).
- [Higgins JM, Arnold SR, Weise J, Pellicano E, Trollor JN. Defining autistic burnout through experts by lived experience: Grounded Delphi method investigating #AutisticBurnout. Autism, 2021](https://doi.org/10.1177/13623613211019858).
- [Arnold SRC, Higgins JM, Weise J, Desai A, Pellicano E, Trollor JN. Confirming the nature of autistic burnout. Autism, 2023](https://doi.org/10.1177/13623613221147410).
- [Understanding autistic burnout](https://www.autism.org.uk/advice-and-guidance/professional-practice/autistic-burnout), Dora Raymaker, National Autistic Society.
- [Autistic fatigue: a guide for autistic adults](https://www.autism.org.uk/advice-and-guidance/mental-health/autistic-fatigue/autistic-adults), National Autistic Society.

## Common questions

### How do you recover from autistic burnout?

By lowering the load. Autistic adults in research linked recovery to acceptance and support, time off or lower expectations, and doing things in an autistic way, including unmasking. Decompression time, sensory breaks and energy accounting are among the other things suggested. Add things back slowly, and talk to a doctor if it isn't lifting.

### How long does autistic burnout recovery take?

Nobody can say for a given person. The 2020 definition describes burnout as typically lasting three months or more, and a 2023 survey found both short and long episodes and could not settle a typical length. Plan in small steps rather than to a deadline.

### What should I stop doing during autistic burnout?

Whatever can be dropped, reduced, put off or handed to someone else for a while. Optional social plans, extra work and anything that needs a lot of masking are good places to look first. List everything, then decide one thing at a time.

### What is a minimum day?

The few basics a day needs on the worst days, such as eating something, drinking water, any prescribed medication and rest somewhere quiet. Anything beyond it is a bonus. Having it written down means a bad day has a plan too.

### Is this an autistic burnout test?

No. There is no score and no result. The signs come from published descriptions of autistic burnout, and ticking them is a way to notice and record what is happening, not to diagnose it. A doctor can help if you are unsure what you are dealing with.

### Is anything I enter stored or sent anywhere?

No. The planner runs entirely in your browser. Your plan is kept only on this device, if your browser allows it, and the Clear button removes it."""


def render_burnout_recovery_planner(by_book):
    url = SITE + BURNOUT_PATH
    body, _, _, faq = render_markdown(BURNOUT_EXPLAINER)
    graph = [
        tool_app(url, "Autistic Burnout Recovery Planner",
                 "Plan autistic burnout recovery: note the signs, decide what to drop, set a minimum day, list what "
                 "restores you and who can help, plan a slow week-by-week return, and know when to get help.",
                 ["autism", "masking", "sensory-overload"]),
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("Autistic Burnout Recovery Planner", BURNOUT_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "burnout-recovery-planner.html",
        nav="/tools/",
        seo=seo_head("Autistic Burnout Recovery Planner: Free Printable Plan",
                     "A free autistic burnout recovery planner: the signs, what to drop, a minimum day, what restores "
                     "you and a slow return, week by week. Not a test. Printable.",
                     BURNOUT_PATH, og_image("tool", "autistic-burnout-recovery-planner")),
        schema=schema(graph), explainer=autolink_glossary(body),
        book_cta=book_cta(by_book["autism-masking-reset"]), author_box=AUTHOR_BOX, disclaimer=DISCLAIMER_HTML)


CARDS_PATH = "/tools/communication-cards/"

CARDS_EXPLAINER = """## Why speech can go

Some autistic adults who talk most of the time lose speech for a while: in a shutdown, around a meltdown, or somewhere that is simply too much. Ambitious about Autism lists going quiet or being unable to speak among the signs of a shutdown. In a 2026 study, autistic adults described their shutdowns with images such as "being frozen", "a computer crash" and "going inside myself". The guides to [autistic shutdown](/blog/autistic-shutdown/) and to [meltdowns and shutdowns](/blog/autistic-meltdown-vs-shutdown/) cover what is going on and what helps.

Autism Space, an information site from Leicestershire Partnership NHS Trust, notes that this is sometimes called "situational mutism" or "speech shutdown". People in it usually want to speak and can't at that moment, and they may use gestures, writing or typing on a phone instead. The page says so directly: "This is not a choice. It is a body response." It adds that being pressured or criticised for not speaking can make it harder the next time.

In a 2019 paper in Autism in Adulthood, Alyssa Hillary Zisk and Elizabeth Dalton describe speech in autistic people who talk as sometimes intermittent, unreliable or not enough for what needs saying. Illness and stress can cause a temporary inability to speak, and some people treat speech as a limited resource they ration so it doesn't run out in an emergency.

## Cards are a form of AAC

AAC stands for augmentative and alternative communication: anything that adds to speech or stands in for it. A National Autistic Society article by a specialist speech and language therapist covers the range, from gestures and pointing to paper-based tools and electronic apps, and notes that electronic AAC can support autistic adults without a learning disability by reducing social demand and anxiety.

Zisk and Dalton list communication cards and colour-coded badges among the tools speaking autistic adults use, alongside texting, typing something in advance and showing it, apps and sign language. They also take on the belief that AAC is only for people who can't speak at all. Most adult AAC users also speak, using AAC does not get in the way of speech, and being able to communicate by whatever route works matters more than speech for its own sake.

The research here is thin, and the authors say so: there is little academic work on AAC use by autistic adults, and most of it is about nonspeaking children. A small 2021 study of six speaking autistic adults who use AAC found that the participants came to AAC as adults after using speech in childhood, and that they wanted AAC treated as a normal way to communicate. A 2026 review of 18 studies on how autistic people communicate when distressed found that little is known, and that a calm, supportive setting and communication aids were among the things that made communicating easier.

## Cards for other people to read

Some cards are written for strangers rather than for people who know you. The National Autistic Society sells a business-card-sized "I am autistic" card for your wallet and offers a free download of it. A 2025 study in the journal Autism looked at an Australian autism alert card. Of the people who had used theirs, most got mostly positive reactions. Some were doubted, some found that police or health staff barely glanced at the card, and some were spoken to in a condescending way. The authors concluded that how well a card works depends heavily on what the person reading it knows and believes about autism.

So a card that asks for one concrete thing ("Please write it down", "Please ask yes or no questions") may do more than one that only explains. And who sees a card is always your choice.

## How to use the cards

Make them on a good day. In a shutdown, finding the words is the hard part, so the words need to exist already. Keep the set small and the sentences short, and change the wording until each one sounds like you.

On your phone, tap a card to show it full screen in large type, with arrows to move between cards. The Yes / No / Not now card shows the three answers as big buttons, and tapping one fills the screen with it. If a bright screen is too much, the Dark button switches to white text on black. To reach the cards fast, bookmark this page with #show on the end or add it to your home screen: it then opens straight to your first card.

On paper, print the set at actual size and cut along the dashed lines. Single cards are credit card size. Fold-over cards put a front and a back side by side, so you can carry a short explanation and your contact on the back. A paper card works when the phone is flat, and a card in the wallet or phone case is easier to hand over than an unlocked phone.

Show the cards to the people close to you before you need them, and agree what helps. Autism Space suggests that people around someone who can't speak offer pen and paper or a phone, ask simple choice questions rather than open ones, and don't speak for the person without checking what they want. Ambitious about Autism suggests avoiding lots of questions and giving extra processing time.

## When to get help

These cards are a communication aid. They don't diagnose anything, and they are not a replacement for support. Talk to a GP or doctor if you are losing speech more often or for longer than you used to, if it isn't coming back the way it did, or if speech, movement or looking after yourself are slipping gradually. The guide to [autistic shutdown](/blog/autistic-shutdown/) explains why that last pattern needs checking.

If you want to explore AAC beyond cards, the National Autistic Society article recommends involving a speech and language therapist for a full assessment. Autism Space notes that support for selective mutism through adult mental health services usually needs a GP referral. If you think you may be autistic and have never been assessed, the [adult assessment guide](/blog/adult-adhd-autism-assessment/) explains the routes.

## Sources

- [Meltdowns and shutdowns](https://www.ambitiousaboutautism.org.uk/understanding-autism/behaviour/meltdowns-and-shutdowns), Ambitious about Autism.
- [Autism and selective mutism](https://www.inclusivespace.co.uk/autism/autism-and-situational-mutism/), Autism Space, Leicestershire Partnership NHS Trust.
- [Paris K, Lodestone AZ, Houser M, Lewis LF. "Shutdowns Are Like You're Stuck on the Blue Screen of Death": A Metaphor Analysis of Autistic Shutdowns. Autism in Adulthood, 2026](https://doi.org/10.1089/aut.2024.0193).
- [Zisk AH, Dalton E. Augmentative and Alternative Communication for Speaking Autistic Adults: Overview and Recommendations. Autism in Adulthood, 2019](https://doi.org/10.1089/aut.2018.0007).
- [Donaldson AL, corbin e, McCoy J. "Everyone Deserves AAC": Preliminary Study of the Experiences of Speaking Autistic Adults Who Use Augmentative and Alternative Communication. Perspectives of the ASHA Special Interest Groups, 2021](https://doi.org/10.1044/2021_PERSP-20-00220).
- [Oldenburg K, Gibbons T, Welch C, Tint A, Albin M. Describing the communication of autistic people during experiences of distress: A scoping review. Autism, 2026](https://doi.org/10.1177/13623613261417933).
- [Edwards C, Love AMA, Flower RL, Cai RY, Gibbs V. "Just knowing it's there gives me comfort": Exploring the benefits and challenges of autism alert cards. Autism, 2025](https://doi.org/10.1177/13623613241286025).
- [What is Augmentative and Alternative Communication and how can it benefit autistic people?](https://www.autism.org.uk/learn/knowledge-hub/professional-practice/aug-alt-comm), National Autistic Society.
- [I am autistic card](https://www.autism.org.uk/shop/products/merchandise/alert-card), National Autistic Society.

## Common questions

### What are nonverbal communication cards?

Short written messages you can show instead of speaking, such as "I can't talk right now. I'm OK." or "Please text me instead." They can be printed and carried in a wallet, or shown on a phone screen. They are one of the simplest kinds of AAC, augmentative and alternative communication.

### Why would an autistic adult who can talk need communication cards?

Because speech isn't always available. Some autistic adults lose speech for a while in a shutdown, around a meltdown or in overwhelming places, while still wanting to communicate. Researchers describe speech in some speaking autistic people as intermittent or unreliable, and stress and illness can take it away for a time.

### Are communication cards a type of AAC?

Yes. AAC covers anything that adds to speech or replaces it, from gestures and cards to text-to-speech apps. A 2019 overview of AAC for speaking autistic adults lists communication cards among the tools they use.

### Will using cards make my speech worse?

The authors of that overview write that using AAC does not get in the way of speech, and that being able to communicate matters more than whether it happens through speech. Research on AAC in autistic adults is still limited.

### Should I show a card to the police or at a doctor's?

That is your choice. In a study of an autism alert card, most people who used theirs had mostly positive reactions, but some were doubted or dismissed, including by police and health staff. A card that asks for something specific, such as yes or no questions or writing things down, gives the reader something to do.

### How big are the printed cards?

Single cards are 85.6 by 54 mm, the size of a bank card, when printed at 100%. Fold-over cards print as a strip twice that width that folds in half to the same size. Turn off "fit to page" in the print settings so they come out at actual size.

### How do I get to my cards quickly?

Bookmark this page with #show at the end of the address, or add that bookmark to your phone's home screen. Opening it goes straight to your first card in full screen. Your cards are saved in this browser on this device.

### Is anything I type stored or sent anywhere?

No. The cards and your contact stay in your browser on this device, if your browser allows it, and nothing is sent to a server. The Clear button removes everything."""


def render_communication_cards(by_book):
    url = SITE + CARDS_PATH
    body, _, _, faq = render_markdown(CARDS_EXPLAINER)
    graph = [
        tool_app(url, "Nonverbal Communication Cards",
                 "Communication cards for autistic adults who lose speech in a shutdown or meltdown: choose and "
                 "edit cards, add an emergency contact, show a card full screen or print wallet-sized cards.",
                 ["autism", "sensory-overload"]),
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("Nonverbal Communication Cards", CARDS_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "communication-cards.html",
        nav="/tools/",
        seo=seo_head("Nonverbal Communication Cards for Autistic Adults (Printable)",
                     "Free nonverbal communication cards for autistic adults who lose speech in a shutdown. "
                     "Edit them, show one full screen on your phone or print wallet cards.",
                     CARDS_PATH, og_image("tool", "communication-cards")),
        schema=schema(graph), explainer=autolink_glossary(body),
        book_cta=book_cta(by_book["late-diagnosed-autistic-workbook"]), author_box=AUTHOR_BOX,
        disclaimer=DISCLAIMER_HTML)


DOUBLING_PATH = "/tools/body-doubling/"

DOUBLING_EXPLAINER = """## What body doubling means

Body doubling means doing a task while someone else is present, without them helping. Usually they are getting on with their own work. Researchers who surveyed 220 people in 2024 describe it as a practice used mainly by neurodivergent people, which the community defines roughly as using the presence of others to start, stay focused on, or finish a task. The other person can be in the same room or somewhere else, live or recorded, someone you know or a stranger. People used it for studying and work, washing up, cleaning and exercise, and many had been doing it for years before they heard the name.

The [article on body doubling](/blog/adhd-body-doubling/) explains why so many ADHD adults find it helps, and when it may not suit you.

## Why this is a timer and not a body double

A web page can't be a person. What this page does is the organising: what you are each going to do, one clock you both work to, breaks, and a check-out at the end. You bring the person.

That can be someone in the room, a friend on a video call, or a colleague in a quiet meeting room. Cleveland Clinic suggests that a video session works best if everyone keeps their camera on. If you can't be on a call, sending the link and a message at the start and the end is the lightest version, and only trying it will tell you whether it is enough.

## What the research says

There is very little so far. Understood.org puts it plainly: "There isn't much research yet to prove whether or not it's effective." The 2024 survey described how and why people body double; it didn't test whether it works. I couldn't find a clinical trial of body doubling for ADHD.

So treat it as a practical strategy that many people say helps, not a treatment. It also doesn't suit everyone. Understood notes that some people find another person distracting, or worry about coming to depend on someone being there.

## How to set up a session

Agree a time, and make it a habit if it helps: Cleveland Clinic suggests planning regular set times with a partner or a group.

Check in specifically. "I'm going to open the three letters from the bank" gives you a clear start in a way that "admin" doesn't. Write it in the check-in box and say it out loud.

Pick a length that suits the task. Cleveland Clinic says sessions usually run from 20 to 90 minutes, and that body doubling can be paired with the Pomodoro technique of 25 minutes of work and a five-minute break. Turn on short breaks and the timer works the blocks out for you, never ending on a break.

Keep the talking short while you work. Understood notes that chatting can help with tedious tasks, as long as it doesn't pull you off yours. For focused work, a few words at the start and the end are usually enough.

Check out when the time is up. Go through what you said you would do. "Some of it" is a fine answer, and so is "not this time", which may tell you the task was too big or too vague to start.

If starting tasks is a struggle most days, the articles on [ADHD paralysis](/blog/adhd-task-paralysis/) and [time blindness](/blog/adhd-time-blindness/) cover other things that help. A plain countdown without the session plan is on the [visual timer](/tools/visual-timer/).

## When to get help

This timer is a planning aid. It doesn't diagnose or treat anything. If difficulty starting or finishing things is affecting your work, money or home most days, it is worth raising with a GP or doctor, and the [adult assessment guide](/blog/adult-adhd-autism-assessment/) explains the routes to an ADHD assessment.

## Sources

- [Eagle T, Baltaxe-Admony LB, Ringland KE. "It Was Something I Naturally Found Worked and Heard About Later": An Investigation of Body Doubling with Neurodivergent Participants. ACM Transactions on Accessible Computing, 2024](https://doi.org/10.1145/3689648).
- [Body doubling for ADHD: What it is and how it works](https://www.understood.org/articles/body-doubling-for-adhd-what-it-is-and-how-it-works), Understood.
- [Body doubling for ADHD](https://health.clevelandclinic.org/body-doubling-for-adhd), Cleveland Clinic.

## Common questions

### What does body doubling mean?

Doing a task while another person is present, in the room, on a call or online, without them helping. The other person is usually doing their own thing. Many people with ADHD find it easier to start and keep going this way, especially with boring or avoided tasks.

### Does body doubling work for ADHD?

Many people with ADHD say it helps them start and stay on a task, but there is not much research yet to show whether it works. A 2024 survey described how people use it without testing its effect. It is best seen as a practical strategy to try, not a treatment.

### What is virtual body doubling?

Body doubling at a distance: a video call where both people work quietly, a phone call while you each clean, or an online co-working session. Cleveland Clinic suggests keeping cameras on. This timer gives a virtual session a shared start, a shared clock and a check-in and check-out.

### Can this page be my body double?

No. A body double is a person, and a timer on its own is just a timer. The page runs the session for you and the person you are working with, whether they are next to you, on a call or in another country.

### How long should a body doubling session be?

Whatever suits the task. Cleveland Clinic says sessions usually run 20 to 90 minutes. A short session is easier to start, and breaks every 25 minutes or so make a longer one more manageable.

### How does the shared link work?

The link carries the whole plan: the start time, the length, the breaks and the tasks. When your body double opens it, their page counts down to the same moment, shown in their own time zone. If you change the plan, send the new link. Nothing goes through a server.

### Is anything stored or sent anywhere?

No. The plan and your check-out are kept only in your browser on this device, if your browser allows it. The only copy that leaves your device is the link you choose to send. The Clear button removes everything."""


def render_body_doubling(by_book):
    url = SITE + DOUBLING_PATH
    body, _, _, faq = render_markdown(DOUBLING_EXPLAINER)
    graph = [
        tool_app(url, "Body Doubling Timer",
                 "A session kit for body doubling with a friend, colleague or online partner: check in, a shared "
                 "countdown sent as a link, optional short breaks, a check-out and a printable session sheet.",
                 ["body-doubling", "adhd"], category="UtilitiesApplication"),
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/"), ("Body Doubling Timer", DOUBLING_PATH)),
        faq_node(url, faq),
    ]
    return render(
        "body-doubling.html",
        nav="/tools/",
        seo=seo_head("Body Doubling Timer: Free Tool for ADHD Focus Sessions",
                     "A free body doubling timer: check in, share one countdown by link, take short breaks and "
                     "check out together. For ADHD focus sessions. No sign-up.",
                     DOUBLING_PATH, og_image("tool", "body-doubling")),
        schema=schema(graph), explainer=autolink_glossary(body),
        book_cta=book_cta(by_book["late-diagnosed-adhd-workbook"]), author_box=AUTHOR_BOX,
        disclaimer=DISCLAIMER_HTML)


TOOLS = [
    (BUDGET_PATH, "ADHD Budget Template",
     "Bills with due days and autopay, three flexible categories and one weekly number. Use it online "
     "or download it for Excel and Google Sheets.", "Interactive and .xlsx"),
    (PAY_PATH, "Biweekly Budget Template",
     "Enter your pay and your bills, and see which paycheck covers which bill and what is safe to spend until "
     "the next payday.", "Interactive and .xlsx"),
    (DEBT_PATH, "ADHD Debt Payoff Spreadsheet",
     "List what you owe and see which debt to pay extra on now, when each one clears and the interest. Use it "
     "online or download it for Excel and Google Sheets.", "Interactive and .xlsx"),
    (CALC_PATH, "ADHD Tax Calculator",
     "Add up what late fees, forgotten subscriptions, impulse buys and lost things cost you, by category, "
     "and see it over a year and over ten.", "Interactive"),
    (IMPULSE_PATH, "Impulse Spending Checklist",
     "A ten-second check before you buy, and a dated waiting list for anything over your limit. Shows what "
     "waiting saved you and which situations your spending clusters in.", "Interactive"),
    (BILLS_PATH, "Monthly Bill Tracker",
     "List your bills once with due days and autopay, tick them off each month, and print a twelve-month "
     "tracker.", "Interactive and printable"),
    (SUB_PATH, "Subscription Audit",
     "List every recurring charge, mark what goes, and see what cancelling is worth over a year.",
     "Interactive"),
    (CLEAN_PATH, "ADHD Cleaning Checklist",
     "Pick your rooms and get every cleaning task in small steps, a weekly schedule that fits the time you "
     "have, and a minimum version for bad weeks.", "Interactive and printable"),
    (MEAL_PATH, "ADHD Meal Planner",
     "List the meals you already eat, fill the week with them, and get the grocery list made for you.",
     "Interactive and printable"),
    (EAT_PATH, "What Can I Eat Right Now?",
     "For when you're hungry and can't choose. Say how much you can manage and get one food at a time, starting with "
     "your own five.", "Interactive and printable"),
    (TIMER_PATH, "Visual Timer",
     "A coloured disc that shrinks as time runs out. Presets, full screen, an end chime and focus and break "
     "cycles.", "Interactive"),
    (DOPAMINE_PATH, "Dopamine Menu Builder",
     "Write down what lifts you, in five courses, and let it pick for you when choosing is the hard part. "
     "Prints as a one-page menu, with a blank PDF template and 60 ideas.", "Interactive and printable"),
    (SPOON_PATH, "Spoon Theory Planner",
     "Set your spoons for the day, give each activity a cost, count what gives energy back and see whether "
     "the day fits. Prints as a spoon worksheet.", "Interactive and printable"),
    (PLANNER_PATH, "ADHD Planner",
     "A daily and weekly planner with few boxes: a top three, a doing-now line, the day hour by hour with the "
     "time left on screen, and a brain dump. Prints as daily and weekly sheets.", "Interactive and printable"),
    (DUMP_PATH, "Brain Dump Template",
     "Write down everything in your head, then sort it into today, later, only a thought or let it go. Room for three "
     "things today. Prints filled in or blank.", "Interactive and printable"),
    (AUDHD_PATH, "AuDHD Routine Planner",
     "A fixed frame for each part of the day, with up to three options inside it, for when routine calms you and "
     "bores you. Prints on one page.", "Interactive and printable"),
    (INITIATION_PATH, "Task Initiation Worksheet",
     "For one task that won't start: what makes it hard, a first step under two minutes, when you will start and "
     "what will help. Prints as a one-page worksheet.", "Interactive and printable"),
    (ER_PATH, "Emotional Regulation Worksheet",
     "Look back at one moment when a feeling took over: body signals, intensity before and after, what "
     "helped. Keeps a log and prints with a plan card for when you are at 7 or more.", "Interactive and printable"),
    (DECOMP_PATH, "After-Work Decompression Planner",
     "For restraint collapse: note when the crash comes and what drains you, plan a buffer for when you get "
     "home, write what to tell the people you live with, and track a week.", "Interactive and printable"),
    (BURNOUT_PATH, "Autistic Burnout Recovery Planner",
     "Note the signs, decide what to drop, set a minimum day, list what restores you and plan a slow return, "
     "week by week. Not a test.", "Interactive and printable"),
    (CARDS_PATH, "Nonverbal Communication Cards",
     "Cards for when speech goes in a shutdown or meltdown. Edit them, add a contact, show one full screen on "
     "your phone or print wallet-sized cards.", "Interactive and printable"),
    (DOUBLING_PATH, "Body Doubling Timer",
     "Check in, share one countdown with your body double by link, take short breaks and check out. Prints "
     "as a session sheet.", "Interactive and printable"),
    (SENSORY_PATH, "Sensory Checklist for Adults",
     "Go sense by sense and mark what bothers you, what you seek and what you hardly notice. Prints as a map "
     "to take to a clinician. Not a diagnosis.", "Interactive and printable"),
    (EF_PATH, "Executive Function Checklist for Adults",
     "Mark where everyday tasks are often hard, from starting and planning to time and switching, and note "
     "what helps. Prints as a map to take to a clinician. Not a test.", "Interactive and printable"),
    (NOTION_PATH, "ADHD Notion templates",
     "Five free one-page templates for Notion: a planner, a budget, a cleaning checklist, a meal planner and a dopamine "
     "menu.", "For Notion"),
    ("/adhd-tax-worksheets/", "The ADHD Tax printable worksheets",
     "Six printable worksheets from the book: the ADHD Tax Calculator, a trigger map, a subscription sweep, bills "
     "and payment days, a 3-bucket calculator and a restart page.", "Printable PDF"),
]


def render_tools_index():
    cards = "\n".join(
        '    <a class="topic-card" href="%s"><span class="topic-count">%s</span><h2>%s</h2><p>%s</p></a>'
        % (path, esc(kind), esc(name), esc(blurb)) for path, name, blurb, kind in TOOLS)
    graph = [
        {"@type": "CollectionPage", "@id": SITE + "/tools/", "url": SITE + "/tools/",
         "name": "Free ADHD tools", "isPartOf": {"@id": WEBSITE_ID}, "inLanguage": "en-US",
         "about": about_nodes(["adhd"]),
         "mainEntity": {"@type": "ItemList", "numberOfItems": len(TOOLS),
                        "itemListElement": [{"@type": "ListItem", "position": i + 1,
                                             "url": SITE + p, "name": n}
                                            for i, (p, n, _, _) in enumerate(TOOLS)]}},
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Tools", "/tools/")),
    ]
    return render(
        "tools.html",
        nav="/tools/",
        seo=seo_head("Free ADHD Tools: Budget Template, Cleaning Checklist and More",
                     "Free tools for adults with ADHD and autism: a visual timer, a dopamine menu, a bill tracker, "
                     "a budget template, a cleaning checklist, a meal planner and more. No sign-up.",
                     "/tools/"),
        schema=schema(graph), cards=cards)


# ---------------------------------------------------------------- homepage

# ---------------------------------------------------------------- toolkit

TOOLKIT_PATH = "/toolkit/"
KIT_PDF = "/assets/files/ADHD-Survival-Kit.pdf"
KIT_ITEMS = ["A daily check-in", "Early warning signs of burnout", "A weekly energy budget",
             "A card for interrupting overthinking", "A spending-spiral tracker", "A Sunday reset routine"]
# Printable worksheets from the books. Drop a PDF at assets/downloads/worksheets/<site_slug>.pdf
# and the book appears on /toolkit/ and on its book page, open to everyone. Nothing is promised
# for a book until its PDF exists.
WORKSHEETS_DIR = os.path.join(ROOT, "assets", "downloads", "worksheets")


def worksheet_books(books):
    out = []
    for b in books:
        pdf = os.path.join(WORKSHEETS_DIR, b["slug"] + ".pdf")
        if os.path.exists(pdf):
            out.append((b, "/assets/downloads/worksheets/%s.pdf" % b["slug"], os.path.getsize(pdf)))
    return out


def toolkit_intro():
    """The toolkit text from library.yaml, minus the sentence that only makes sense inside a book."""
    first = LIBRARY["toolkit"]["text"].split("\n\n")[0].strip()
    return re.sub(r"\s*It also has printable copies of the worksheets in this book[^.]*\.", "", first)


def render_toolkit(books):
    sheets = worksheet_books(books)
    items = "".join("<li>%s</li>" % esc(i) for i in KIT_ITEMS)
    sheet_section = ""
    if sheets:
        rows = "".join('<li>%s<div><strong>%s</strong><a href="%s">Open the worksheets</a><span>PDF, %d KB · '
                       '<a href="/books/%s/">About the book</a></span></div></li>'
                       % (cover_frame(b, SIZES_TINY), esc(b["title"]), href, round(size / 1024), b["slug"])
                       for b, href, size in sheets)
        sheet_section = ('<section class="section" id="worksheets" aria-labelledby="ws-h"><h2 id="ws-h">Printable worksheets from the books</h2>'
                         '<p class="lede">The worksheets from %d books, free to print as often as you need. No sign-up, '
                         'and you can use them without owning the book. Therapists, coaches and groups may '
                         '<a href="/professionals/#worksheets-from-the-books">hand out copies</a> too.</p><ul class="worksheet-list">%s</ul></section>'
                         % (len(sheets), rows))
    graph = [
        {"@type": "WebPage", "@id": SITE + TOOLKIT_PATH, "url": SITE + TOOLKIT_PATH, "name": "The free ADHD survival kit",
         "description": toolkit_intro(), "isPartOf": {"@id": WEBSITE_ID}, "inLanguage": "en-US"},
        {"@type": "DigitalDocument", "@id": SITE + TOOLKIT_PATH + "#kit", "name": "The ADHD Survival Kit",
         "encodingFormat": "application/pdf", "isAccessibleForFree": True, "author": {"@id": PERSON_ID},
         "description": "Six printable one-page tools: " + ", ".join(i.lower() for i in KIT_ITEMS) + "."},
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("The free toolkit", TOOLKIT_PATH)),
    ]
    return render(
        "toolkit.html",
        nav="/toolkit/",
        seo=seo_head("Free ADHD Survival Kit: Printable One-Page Tools (PDF) · J.M. Struijk",
                     "A free set of printable one-page tools for hard weeks: a daily check-in, burnout warning signs, "
                     "a weekly energy budget, an overthinking card and more. PDF by email.", TOOLKIT_PATH,
                     og_image("page", "toolkit")),
        schema=schema(graph), intro=esc(toolkit_intro()), items=items, kit_pdf=KIT_PDF,
        sheet_section=sheet_section, disclaimer=DISCLAIMER_HTML)


# ---------------------------------------------------------------- printable worksheets (The ADHD Tax)

def render_tax_worksheets(by_book):
    path = "/adhd-tax-worksheets/"
    graph = [
        {"@type": "WebPage", "@id": SITE + path, "url": SITE + path, "name": "The ADHD Tax printable worksheets",
         "isPartOf": {"@id": WEBSITE_ID}, "inLanguage": "en-US",
         "isBasedOn": {"@id": SITE + "/books/adhd-tax/#book"}},
        person_node(),
        breadcrumbs((AUTHOR, "/"), ("Free tools", "/tools/"), ("The ADHD Tax worksheets", path)),
    ]
    return render(
        "worksheets.html",
        nav="/tools/",
        seo=seo_head("The ADHD Tax Printable Worksheets (Free PDF, A4 and US Letter)",
                     "Free printable worksheets from The ADHD Tax by J.M. Struijk: the ADHD Tax Calculator, a trigger map, "
                     "a subscription sweep, bills and payment days, and a 3-bucket calculator.", path),
        schema=schema(graph), book_cta=book_cta(by_book["adhd-tax"], "The book these come from"),
        disclaimer=DISCLAIMER_HTML)


# ---------------------------------------------------------------- homepage

HOME_SITUATIONS = ["money", "head", "exhausted", "just-diagnosed", "autistic", "audhd", "masking", "debt"]
# The homepage shows a few tools, one or two per problem; /tools/ has them all.
HOME_TOOLS = [BUDGET_PATH, CALC_PATH, EAT_PATH, PLANNER_PATH, INITIATION_PATH, TIMER_PATH, CARDS_PATH, SPOON_PATH]
HOME_COVERS = ["adhd-tax", "late-diagnosed-autistic-workbook", "adhd-overthinking-reset"]


def render_home(posts, books, by_book, situations):
    home = yaml.safe_load(open(os.path.join(CONTENT, "home.yaml"), encoding="utf-8"))
    groups = []
    for g in LIBRARY["groups"]:
        gid = g["id"]
        site = SITE_LIB["groups"][gid]
        entry = by_book[site["path"][0]["book"]]
        groups.append(
            '<a class="group-card" href="/books/#%s" style="%s"><img class="motif" src="/assets/motifs/%s.svg" alt="" '
            'width="450" height="300" loading="lazy"><div class="group-card-body"><span class="eyebrow">%d books</span>'
            '<h3>%s</h3><p>%s</p><span class="start-with"><span>Start with</span>%s</span></div></a>'
            % (gid, theme_style(group_theme(gid, books)), entry["slug"], len(site["path"]), esc(site["title"]),
               esc(site["blurb"]), esc(entry["title"])))
    by_sit = {s["id"]: s for s in situations}
    sits = "".join('<a class="situation-link" href="/start/#%s">%s</a>' % (i, esc(by_sit[i]["question"]))
                   for i in HOME_SITUATIONS)
    covers = "".join('<a href="/books/%s/">%s</a>' % (s, cover_picture(
        s, "Cover of " + esc(by_book[s]["title"]), *by_book[s]["cover_size"], SIZES_HOME,
        'fetchpriority="high"' if i == 2 else 'loading="eager"')) for i, s in enumerate(HOME_COVERS))
    by_tool = {t[0]: t for t in TOOLS}
    tools = "".join('<li><a href="%s">%s<span>%s</span></a></li>' % (p, esc(by_tool[p][1]), esc(by_tool[p][3])) for p in HOME_TOOLS)
    featured = sorted((p for p in posts if p.get("featured")), key=lambda p: p["featured"])
    chosen = (featured + [p for p in posts if not p.get("featured")])[:6]
    post_list = "".join('<a href="/blog/%s/"><span class="meta">%d min read</span><strong>%s</strong>'
                        '<span class="desc">%s</span></a>' % (p["slug"], minutes(p["words"]), esc(p["title"]),
                                                             esc(p["description"])) for p in chosen)
    faq = [(f["q"], f["a"].strip()) for f in home["faq"]]
    faq_html = "".join('<details class="faq-item"%s><summary><h3>%s</h3></summary><div class="faq-answer"><p>%s</p></div></details>'
                       % (" open" if i == 0 else "", esc(q), inline(a)) for i, (q, a) in enumerate(faq))

    person = person_node()
    person.update({"jobTitle": "Author", "worksFor": {"@id": PUBLISHER_ID}, "image": SITE + "/assets/images/author.jpg",
                   "knowsAbout": ["ADHD in adults", "Autism in adults", "AuDHD", "Late diagnosis of ADHD",
                                  "Late diagnosis of autism", "Executive dysfunction", "ADHD burnout", "Autistic burnout",
                                  "ADHD and personal finance", "Masking", "Sensory overload", "Analysis paralysis"]})
    graph = [
        {"@type": "WebSite", "@id": WEBSITE_ID, "url": SITE + "/", "name": "J.M. Struijk", "inLanguage": "en-US",
         "publisher": {"@id": PUBLISHER_ID}, "author": {"@id": PERSON_ID}},
        {"@type": "WebPage", "@id": SITE + "/#webpage", "url": SITE + "/", "name": home["title"],
         "description": home["description"], "isPartOf": {"@id": WEBSITE_ID}, "about": {"@id": PERSON_ID},
         "primaryImageOfPage": DEFAULT_OG, "inLanguage": "en-US"},
        person, publisher_ref(),
    ] + [book_node(b, full=False) for b in books] + [
        {"@type": "ItemList", "@id": SITE + "/#books", "name": "Books by J.M. Struijk", "numberOfItems": len(books),
         "itemListElement": [{"@type": "ListItem", "position": i + 1, "url": SITE + "/books/%s/" % b["slug"],
                              "name": b["title"]} for i, b in enumerate(books)]},
        {"@type": "FAQPage", "@id": SITE + "/#faq", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": plain(a)}} for q, a in faq]},
    ]
    return render(
        "home.html",
        seo=seo_head(home["title"], home["description"], "/"),
        schema=schema(graph), covers=covers, groups="".join(groups), situations=sits, tools=tools, tool_count=len(TOOLS),
        kit_items="".join("<li>%s</li>" % esc(i) for i in KIT_ITEMS), posts=post_list, post_count=len(posts),
        book_count=len(books), faq=faq_html, bio=esc(BIO_PERSON))


# ------------------------------------------------- feeds, sitemap, llms

def render_feed(posts):
    items = []
    for p in posts:
        url = "%s/blog/%s/" % (SITE, p["slug"])
        pub = datetime.strptime(str(p["date"]), "%Y-%m-%d").replace(tzinfo=timezone.utc)
        body = re.sub(r'href="/', 'href="%s/' % SITE, p["body"]).replace("]]>", "]]&gt;")
        items.append(
            "    <item>\n"
            "      <title>%s</title>\n"
            "      <link>%s</link>\n"
            '      <guid isPermaLink="true">%s</guid>\n'
            "      <pubDate>%s</pubDate>\n"
            "      <dc:creator>J.M. Struijk</dc:creator>\n"
            "      <description>%s</description>\n"
            "      <content:encoded><![CDATA[%s]]></content:encoded>\n"
            "    </item>"
            % (esc(p["title"]), url, url, pub.strftime("%a, %d %b %Y %H:%M:%S +0000"),
               esc(p["description"]), body))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" '
            'xmlns:content="http://purl.org/rss/1.0/modules/content/" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
            "  <channel>\n"
            "    <title>J.M. Struijk on ADHD and autism</title>\n"
            "    <link>%s/blog/</link>\n"
            '    <atom:link href="%s/blog/feed.xml" rel="self" type="application/rss+xml"/>\n'
            "    <description>Practical writing on ADHD, autism, and AuDHD from a late-diagnosed author.</description>\n"
            "    <language>en-us</language>\n%s\n  </channel>\n</rss>\n"
            % (SITE, SITE, "\n".join(items)))


def render_sitemap(posts, books, glossary_date, extra):
    """extra: (path, lastmod, changefreq, priority) for pages outside posts and books."""
    home_date = mtime_date(os.path.join(TEMPLATES, "home.html"))
    newest_post = max(str(p.get("updated") or p["date"]) for p in posts)
    newest_book = max(b["modified"] for b in books)

    def entry(path, lastmod, freq, priority, images=()):
        imgs = "".join("\n    <image:image><image:loc>%s</image:loc></image:image>" % i for i in images)
        return ("  <url>\n    <loc>%s%s</loc>\n    <lastmod>%s</lastmod>\n"
                "    <changefreq>%s</changefreq>\n    <priority>%s</priority>%s\n  </url>"
                % (SITE, path, lastmod, freq, priority, imgs))

    cover = lambda b: "%s/assets/covers/%s.jpg" % (SITE, b["slug"])
    urls = [entry("/", max(home_date, newest_post, newest_book), "weekly", "1.0", [cover(b) for b in books]),
            entry("/books/", newest_book, "monthly", "0.9", [cover(b) for b in books])]
    urls += [entry("/books/%s/" % b["slug"], b["modified"], "monthly", "0.9", [cover(b)]) for b in books]
    urls.append(entry("/blog/", newest_post, "weekly", "0.9"))
    urls += [entry("/blog/%s/" % p["slug"], str(p.get("updated") or p["date"]), "monthly", "0.8",
                   [og_image("post", p["slug"])] if og_image("post", p["slug"]) != DEFAULT_OG else [])
             for p in posts]
    urls.append(entry("/glossary/", glossary_date, "monthly", "0.8"))
    urls += [entry(path, lastmod, freq, priority) for path, lastmod, freq, priority in extra]
    urls.append(entry("/adhd-tax-worksheets/", mtime_date(os.path.join(TEMPLATES, "worksheets.html")), "yearly", "0.5"))
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"\n'
            '        xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n'
            + "\n".join(urls) + "\n</urlset>\n")


def first_sentence(text):
    text = plain(text)
    m = re.match(r"(.+?[.!?])(\s|$)", text)
    return m.group(1) if m else text


def render_llms(posts, books, terms, topics, resources):
    groups = []
    for g in LIBRARY["groups"]:
        site = SITE_LIB["groups"][g["id"]]
        lines = ["### " + site["title"], "", site["intro"], ""]
        for step in site["path"]:
            b = next(x for x in books if x["slug"] == step["book"])
            sub = ": " + b["subtitle"] if b["subtitle"] else ""
            lines.append("- [%s%s](%s/books/%s/) (%s; %s): %s Formats: %s."
                         % (b["title"], sub, SITE, b["slug"], series_label(b), step["step"][0].lower() + step["step"][1:], b["pitch"],
                            ", ".join("%s%s" % (FORMAT_LABEL[f["kind"]], " ISBN " + f["isbn"] if f.get("isbn") else "")
                                      for f in b["formats"])))
        groups.append("\n".join(lines))
    books_md = "## Books\n\n" + "\n\n".join(groups)
    articles_md = "\n".join("- [%s](%s/blog/%s/): %s. Published %s."
                            % (p["title"], SITE, p["slug"], p["description"].rstrip("."), p["date"])
                            for p in posts)
    glossary_md = "\n".join("- [%s](%s/glossary/#%s): %s" % (t["term"], SITE, t["slug"], first_sentence(t["definition"]))
                            for t in terms)
    topics_md = "\n".join("- [%s](%s/topics/%s/): %s" % (t["title"], SITE, t["slug"], t["description"])
                          for t in topics)
    resources_md = "\n".join("- [%s](%s/resources/#%s): %d entries, including %s."
                             % (s["title"], SITE, s["id"], len(s["items"]),
                                ", ".join(i["name"] for i in s["items"][:3]))
                             for s in resources)
    tpl = open(os.path.join(TEMPLATES, "llms.md"), encoding="utf-8").read()
    situations_md = ", ".join(SITUATION_CHIPS)
    profiles_md = "\n".join("- %s: %s" % (e["name"], e["url"]) for e in PROFILES)
    return tpl.format(profiles=profiles_md, bio=BIO_PERSON, situations=situations_md,
                      toolkit=toolkit_intro(),
                      book_count=len(books), post_count=len(posts), term_count=len(terms),
                      books=books_md, articles=articles_md, glossary=glossary_md,
                      topics=topics_md, resources=resources_md,
                      resource_count=sum(len(s["items"]) for s in resources))


def absolute_links(markdown):
    return re.sub(r"\]\(/", "](%s/" % SITE, markdown)


def render_llms_full(llms, posts, books, terms, topics, resources):
    parts = [llms.rstrip(), "", "---", "", "# Full text", ""]
    for t in topics:
        parts += ["## Topic: %s" % t["title"], "", "URL: %s/topics/%s/" % (SITE, t["slug"]), "",
                  absolute_links(t["markdown"]), ""]
    parts += ["## Tool: ADHD Tax Calculator", "", "URL: %s%s" % (SITE, CALC_PATH), "",
              absolute_links(CALC_EXPLAINER).replace("\n## ", "\n### "), ""]
    parts += ["## Tool: ADHD Budget Template", "", "URL: %s%s" % (SITE, BUDGET_PATH),
              "Spreadsheet: %s%s" % (SITE, BUDGET_XLSX), "",
              absolute_links(BUDGET_EXPLAINER).replace("\n## ", "\n### "), ""]
    parts += ["## Tool: Biweekly Budget Template", "", "URL: %s%s" % (SITE, PAY_PATH),
              "Spreadsheet: %s%s" % (SITE, PAY_XLSX), "",
              absolute_links(PAY_EXPLAINER).replace("\n## ", "\n### "), ""]
    parts += ["## Tool: ADHD Debt Payoff Spreadsheet", "", "URL: %s%s" % (SITE, DEBT_PATH),
              "Spreadsheet: %s%s" % (SITE, DEBT_XLSX), "",
              absolute_links(DEBT_EXPLAINER).replace("\n## ", "\n### "), ""]
    parts += ["## Tool: Impulse Spending Checklist", "", "URL: %s%s" % (SITE, IMPULSE_PATH), "",
              absolute_links(IMPULSE_EXPLAINER).replace("\n## ", "\n### "), ""]
    parts += ["## Tool: ADHD Cleaning Checklist", "", "URL: %s%s" % (SITE, CLEAN_PATH), "",
              absolute_links(CLEAN_EXPLAINER).replace("\n## ", "\n### "), ""]
    parts += ["## Tool: ADHD Meal Planner", "", "URL: %s%s" % (SITE, MEAL_PATH), "",
              absolute_links(MEAL_EXPLAINER).replace("\n## ", "\n### "), ""]
    parts += ["## Tool: Sensory Checklist for Adults", "", "URL: %s%s" % (SITE, SENSORY_PATH), "",
              absolute_links(SENSORY_EXPLAINER).replace("\n## ", "\n### "), ""]
    parts += ["## Resource directory", "", "URL: %s/resources/" % SITE, ""]
    for s in resources:
        parts += ["### %s" % s["title"], "", s["intro"], ""]
        for i in s["items"]:
            region = " (%s)" % i["region"] if i.get("region") else ""
            detail = " %s." % i["detail"] if i.get("detail") else ""
            parts.append("- %s%s: %s%s %s" % (i["name"], region, i["description"], detail, i["url"]))
        parts.append("")
    for b in books:
        parts += ["## Book: %s" % b["title"], "",
                  "URL: %s/books/%s/" % (SITE, b["slug"]),
                  "Subtitle: %s" % b["subtitle"],
                  "Series: %s" % series_label(b),
                  "In one line: %s" % b["pitch"],
                  "Formats: %s" % "; ".join("%s %s" % (FORMAT_LABEL[f["kind"]], amazon_url(f)) for f in b["formats"]),
                  ""] + (["Published: %s" % b["published"], ""] if b.get("published") else []) + [
                  
                  absolute_links(b["markdown"]).replace("\n## ", "\n### "), ""]
    for p in posts:
        parts += ["## Article: %s" % p["title"], "",
                  "URL: %s/blog/%s/" % (SITE, p["slug"]),
                  "Published: %s" % p["date"],
                  "Summary: %s" % p["description"], "",
                  absolute_links(p["markdown"]).replace("\n## ", "\n### "), ""]
    parts += ["## Glossary", ""]
    for t in terms:
        parts += ["### %s" % t["term"], "", plain(t["definition"]), ""]
    return "\n".join(parts).rstrip() + "\n"


# ---------------------------------------------------------------- checks

def check_links(pages, known, anchors):
    """Every root-relative href must resolve to a page or a file on disk."""
    errors = []
    for page_path, page in pages.items():
        for href in set(re.findall(r'href="(/[^"]*)"', page)):
            target, _, anchor = href.partition("#")
            if target in known:
                if anchor and target in anchors and anchor not in anchors[target]:
                    errors.append("%s links to missing anchor %s" % (page_path, href))
                continue
            on_disk = os.path.join(ROOT, target.lstrip("/"))
            if target.endswith("/"):
                on_disk = os.path.join(on_disk, "index.html")
            if not os.path.exists(on_disk):
                errors.append("%s links to missing %s" % (page_path, href))
    if errors:
        fail("broken internal links:\n  " + "\n  ".join(sorted(errors)))


def check_external(resources):
    """Open every directory link and report anything moved, gone or unreachable.

    Sites marked blocked refuse automated requests, so a 403 from them is
    reported as unverifiable rather than broken. On a clean run the date is
    recorded and shown on the directory page.
    """
    import urllib.error
    import urllib.request

    ua = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")
    broken, unverifiable, ok = [], [], 0
    for section in resources:
        for item in section["items"]:
            request = urllib.request.Request(item["url"], headers={"User-Agent": ua, "Accept-Language": "en-US,en;q=0.9"})
            try:
                with urllib.request.urlopen(request, timeout=25) as response:
                    final = response.geturl().rstrip("/")
                    if final != item["url"].rstrip("/"):
                        broken.append("%s redirects to %s (update the url)" % (item["url"], response.geturl()))
                    else:
                        ok += 1
            except urllib.error.HTTPError as e:
                if item.get("blocked") and e.code in (403, 429, 503):
                    unverifiable.append(item["url"])
                else:
                    broken.append("%s returned HTTP %d" % (item["url"], e.code))
            except Exception as e:  # DNS failure, timeout, TLS error, dropped connection
                # Sites marked blocked also refuse bots by hanging up instead of answering 403.
                if item.get("blocked") and e.__class__.__name__ in ("RemoteDisconnected", "ConnectionResetError", "TimeoutError", "URLError"):
                    unverifiable.append(item["url"])
                else:
                    broken.append("%s could not be reached (%s)" % (item["url"], e.__class__.__name__))

    print("external links: %d ok, %d unverifiable (bot protection), %d need attention"
          % (ok, len(unverifiable), len(broken)))
    for u in unverifiable:
        print("  unverifiable: " + u)
    for b in broken:
        print("  ATTENTION: " + b)
    if not broken:
        with open(os.path.join(CONTENT, "resources-checked.txt"), "w") as f:
            f.write(datetime.now().strftime("%Y-%m-%d") + "\n")
    return not broken


# ---------------------------------------------------------------- sharing, linking and embedding
#
# Every page with a disclaimer gets a share panel just above it: plain share links (no third-party
# scripts, so nothing loads from the networks until a reader clicks), a copy-link button, the phone's
# own share sheet, a ready-made HTML link and a citation. Tools also offer an embed code: an iframe of
# /embed/<tool>/ with a credit link underneath, which is the link that counts for the site.

from urllib.parse import quote

SHARE_NETWORKS = [
    ("Facebook", "https://www.facebook.com/sharer/sharer.php?u={u}"),
    ("Pinterest", "https://www.pinterest.com/pin/create/button/?url={u}&media={img}&description={t}"),
    ("Reddit", "https://www.reddit.com/submit?url={u}&title={t}"),
    ("WhatsApp", "https://wa.me/?text={t}%20{u}"),
    ("Bluesky", "https://bsky.app/intent/compose?text={t}%20{u}"),
    ("X", "https://twitter.com/intent/tweet?url={u}&text={t}"),
    ("LinkedIn", "https://www.linkedin.com/sharing/share-offsite/?url={u}"),
    ("Email", "mailto:?subject={t}&body={t}%0A%0A{u}"),
]
# Pages with their own tall Pinterest picture: assets/pins/<slug>.jpg (1000x1500) and <slug>-260.jpg.
# The value is the pin's description. Pictures come from docs/pinterest/; the other pages share their og image.
PIN_TEXT = {
    "/tools/dopamine-menu/": 'Dopamine Menu Ideas for ADHD (Free Menu Builder)',
    "/tools/adhd-cleaning-checklist/": 'ADHD Cleaning Checklist for a Bad Week',
    "/tools/biweekly-budget-template/": 'Biweekly Budget Template: Which Paycheck Pays Which Bill',
    "/blog/adhd-morning-routine/": 'ADHD Morning Routine for Adults: 5 Simple Steps',
    "/tools/adhd-budget-template/": 'ADHD Budget Template (Free, Online or Spreadsheet)',
    "/tools/adhd-meal-planner/": 'ADHD Meal Planner: Decide Dinner Once a Week',
    "/tools/adhd-planner/": 'ADHD Daily Planner for Adults (Free)',
    "/tools/adhd-debt-payoff-spreadsheet/": 'ADHD Debt Payoff Spreadsheet: Snowball or Avalanche?',
}
SHARE_NOUN = {"article": "article", "tool": "tool", "book": "book", "worksheets": "page", "page": "page"}
EMBED_HEIGHT = 760


def share_kind(path):
    if path.startswith("/blog/") and path != "/blog/":
        return "article"
    if path.startswith("/tools/") and path != "/tools/":
        return "tool"
    if path.startswith("/books/") and path != "/books/":
        return "book"
    if path in ("/adhd-tax-worksheets/", TOOLKIT_PATH):
        return "worksheets"
    return "page"


def copy_field(fid, label, value, rows=3):
    return ('<div class="share-field"><label for="%s">%s</label>'
            '<textarea id="%s" readonly rows="%d" spellcheck="false">%s</textarea>'
            '<button type="button" class="share-copy" data-copy="#%s">Copy</button></div>'
            % (fid, label, fid, rows, esc(value), fid))


def pin_card(path):
    """The page's tall pin with a save button. A plain link: nothing loads from Pinterest here."""
    base = "/assets/pins/" + path.strip("/").split("/")[-1]
    for f in (base + ".jpg", base + "-260.jpg"):
        if not os.path.exists(os.path.join(ROOT, f.lstrip("/"))):
            fail("pin picture missing: %s" % f)
    q = lambda v: quote(v, safe="")
    href = dict(SHARE_NETWORKS)["Pinterest"].format(u=q(SITE + path), t=q(PIN_TEXT[path]), img=q(SITE + base + ".jpg"))
    return ('<div class="share-pin"><img src="%s-260.jpg" alt="" width="260" height="390" loading="lazy" decoding="async">'
            '<div><p>Want to find this again? Save the picture to a Pinterest board. It links back here.</p>'
            '<a class="share-net share-pin-save" href="%s" target="_blank" rel="noopener" data-net="pinterest">Save to Pinterest</a>'
            '</div></div>' % (base, esc(href)))


def share_panel(path, title, image, kind, date=None, printable=False):
    url = SITE + path
    noun = SHARE_NOUN[kind]
    q = lambda v: quote(v, safe="")
    links = "".join(
        '<a class="share-net" href="%s" target="_blank" rel="noopener" data-net="%s">%s</a>'
        % (esc(tpl.format(u=q(url), t=q(title), img=q(image))), name.lower(), name)
        for name, tpl in SHARE_NETWORKS if not (name == "Pinterest" and path in PIN_TEXT))
    pin = pin_card(path) if path in PIN_TEXT else ""
    when = "n.d."
    if date:
        d = datetime.strptime(str(date)[:10], "%Y-%m-%d")
        when = "%d, %s %d" % (d.year, d.strftime("%B"), d.day)
    citation = "Struijk, J. M. (%s). %s. J.M. Struijk. %s" % (when, title, url)
    fields = copy_field("share-url", "The address", url, 1)
    fields += copy_field("share-html", "An HTML link for a website or blog",
                         '<a href="%s">%s</a> by J.M. Struijk' % (url, title), 2)
    fields += copy_field("share-cite", "A citation (APA style)", citation, 2)
    embed = ""
    if kind == "tool":
        slug = path.strip("/").split("/")[-1]
        code = ('<iframe src="%s/embed/%s/" title="%s" width="100%%" height="%d" loading="lazy" '
                'allow="fullscreen; clipboard-write" style="border:1px solid #dcd5c6;border-radius:10px;max-width:860px">'
                '</iframe>\n<p style="font-size:14px">Free <a href="%s">%s</a> by J.M. Struijk</p>'
                % (SITE, slug, title, EMBED_HEIGHT, url, title))
        embed = ('<details class="share-more"><summary>Embed this tool on your website</summary>'
                 '<p>Free for schools, clinics, coaches, support groups and bloggers. Paste this code into your page; '
                 'the tool runs inside it and keeps what people type on their own device. '
                 'The frame sends jmstruijk.com a short visit note with no cookies (the page, the address of your page, and device details), '
                 'as described at <a href="/privacy/">jmstruijk.com/privacy/</a>. Please keep the credit line.</p>%s</details>'
                 % copy_field("share-embed", "Embed code", code, 5))
    note = ""
    if printable or kind == "worksheets":
        note = ('<p class="share-note">Free to print, copy and hand out: to clients, students, a class or a support group. '
                'Sharing it online? Please link to this page rather than to a file, so people always get the newest version.</p>')
    return ('<section class="share" aria-labelledby="share-h">'
            '<h2 id="share-h">Share this %s</h2>%s%s'
            '<div class="share-row"><button type="button" class="share-native" hidden>Share</button>'
            '<button type="button" class="share-copy share-copy-link" data-copy-text="%s">Copy link</button>%s</div>'
            '<p class="share-status" role="status" aria-live="polite"></p>'
            '<details class="share-more"><summary>Link to this %s or cite it</summary>%s</details>%s'
            '</section>'
            % (noun, note, pin, esc(url), links, noun, fields, embed))


def add_share_panels(pages, by_post, printable_tools, lastmod):
    for path, page in pages.items():
        anchor = '<p class="disclaimer">'
        if anchor not in page:
            continue
        kind = share_kind(path)
        m = re.search(r'<meta property="og:image" content="([^"]+)"', page)
        h1 = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
        title = re.sub(r"<[^>]+>|\s+", lambda m: " " if m.group(0).strip() == "" else "", h1.group(1)).strip() if h1 else ""
        title = title or TITLES.get(path) or re.search(r"<title>(.*?)</title>", page).group(1)
        date = lastmod.get(path)  # the sitemap's date for the page, so a citation never says "n.d."
        if kind == "article":
            date = by_post[path.strip("/").split("/")[1]].get("updated") or by_post[path.strip("/").split("/")[1]]["date"]
        panel = share_panel(path, html.unescape(title), m.group(1) if m else DEFAULT_OG, kind, date,
                            path in printable_tools)
        pages[path] = page.replace(anchor, panel + "\n" + anchor, 1)


def embed_page(page, path):
    """The tool page cut down for an iframe on someone else's site: no site header, footer, ads for
    the books or Google Analytics, noindex, and a bar that links to the full page."""
    title = TITLES[path]
    page = page.replace('<meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1, max-video-preview:-1">',
                        '<meta name="robots" content="noindex, follow">', 1)
    start = page.find("<!-- Google tag (gtag.js)")
    if start < 0:
        fail("embed %s: Google tag not found in the head partial." % path)
    end = page.find("</script>", page.find("</script>", start) + 9) + len("</script>")
    page = page[:start] + page[end:]
    bar = ('<div class="embed-bar"><a href="%s%s" target="_blank" rel="noopener"><strong>%s</strong> · a free tool by '
           'J.M. Struijk</a><a href="%s%s" target="_blank" rel="noopener">Open full page</a></div>'
           % (SITE, path, esc(title), SITE, path))
    # The header partial carries aria-current for the page's section, so cut by its fixed ends.
    script = '<script src="/assets/site.js" defer></script>'
    for first, last, repl in (('<a class="skip"', "</header>", bar),
                              ('<footer class="site-footer">', script, script)):
        a = page.find(first)
        b = page.find(last, a)
        if a < 0 or b < 0:
            fail("embed %s: could not find %s ... %s." % (path, first, last))
        page = page[:a] + repl + page[b + len(last):]
    return page.replace("<body>", '<body class="is-embed">', 1)


# ---------------------------------------------------------------- share images

def find_chrome():
    for candidate in (os.environ.get("CHROME"),
                      "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                      shutil.which("google-chrome"), shutil.which("chromium"),
                      shutil.which("chromium-browser")):
        if candidate and os.path.exists(candidate):
            return candidate
    return None


def topic_label(keys):
    keys = keys or []
    if "adhd" in keys and "autism" in keys:
        return "ADHD & autism"
    return "Autism" if "autism" in keys else "ADHD"


def render_og_images(posts, books, topics, force):
    chrome = find_chrome()
    if not chrome:
        print("share images skipped: Chrome not found (set CHROME to its path)")
        return
    out_dir = os.path.join(ROOT, "assets", "og")
    os.makedirs(out_dir, exist_ok=True)
    tpl = open(os.path.join(TEMPLATES, "og.html"), encoding="utf-8").read()
    css = "file://" + os.path.join(TEMPLATES, "og.css")

    jobs = [("post", p["slug"], p["title"], "Article · " + topic_label(p.get("about")), p.get("book"))
            for p in posts]
    jobs += [("book", b["slug"], b["title"], series_label(b), b["slug"]) for b in books]
    jobs += [("topic", t["slug"], t["title"], "Topic · " + topic_label(t.get("about")), (t.get("books") or [None])[0])
             for t in topics]
    jobs.append(("tool", "adhd-tax-calculator", "The ADHD Tax Calculator", "Free tool", "adhd-tax"))
    jobs.append(("tool", "subscription-audit", "The Subscription Audit", "Free tool", "adhd-tax"))
    jobs.append(("tool", "adhd-budget-template", "The ADHD Budget Template", "Free tool", "adhd-budget-planner"))
    jobs.append(("tool", "biweekly-budget-template", "Biweekly Budget Template", "Free tool", "adhd-budget-planner"))
    jobs.append(("tool", "adhd-debt-payoff-spreadsheet", "ADHD Debt Payoff Spreadsheet", "Free tool",
                 "adhd-debt-payoff-workbook"))
    jobs.append(("tool", "impulse-spending-checklist", "The Impulse Spending Checklist", "Free tool", "adhd-tax"))
    jobs.append(("tool", "adhd-cleaning-checklist", "The ADHD Cleaning Checklist", "Free tool", "adhd-decision-reset"))
    jobs.append(("tool", "adhd-meal-planner", "The ADHD Meal Planner", "Free tool", "adhd-eating-reset"))
    jobs.append(("tool", "sensory-checklist", "A Sensory Checklist for Adults", "Free tool",
                 "late-diagnosed-autistic-workbook"))
    jobs.append(("tool", "visual-timer", "A Visual Timer for ADHD", "Free tool", "adhd-decision-reset"))
    jobs.append(("tool", "dopamine-menu", "The Dopamine Menu Builder", "Free tool", "adhd-decision-reset"))
    jobs.append(("tool", "bill-tracker", "The Monthly Bill Tracker", "Free tool", "adhd-budget-planner"))
    jobs.append(("tool", "spoon-planner", "The Spoon Theory Planner", "Free tool", "adhd-burnout-recovery"))
    jobs.append(("tool", "adhd-planner", "The ADHD Planner", "Free tool", "late-diagnosed-adhd-workbook"))
    jobs.append(("tool", "task-initiation-worksheet", "The Task Initiation Worksheet", "Free tool", "adhd-decision-reset"))
    jobs.append(("tool", "emotional-regulation-worksheet", "An Emotional Regulation Worksheet", "Free tool",
                 "adhd-overthinking-reset"))
    jobs.append(("tool", "executive-function-checklist", "An Executive Function Checklist for Adults", "Free tool",
                 "late-diagnosed-adhd-workbook"))
    jobs.append(("tool", "decompression-planner", "The After-Work Decompression Planner", "Free tool",
                 "adhd-burnout-recovery"))
    jobs.append(("tool", "autistic-burnout-recovery-planner", "The Autistic Burnout Recovery Planner", "Free tool",
                 "autism-masking-reset"))
    jobs.append(("tool", "communication-cards", "Nonverbal Communication Cards", "Free tool",
                 "late-diagnosed-autistic-workbook"))
    jobs.append(("tool", "body-doubling", "The Body Doubling Timer", "Free tool", "late-diagnosed-adhd-workbook"))
    jobs.append(("tool", "what-can-i-eat", "What Can I Eat Right Now?", "Free tool", "adhd-eating-reset"))
    jobs.append(("tool", "brain-dump-template", "The Brain Dump Template", "Free tool", "adhd-overthinking-reset"))
    jobs.append(("tool", "audhd-routine-planner", "The AuDHD Routine Planner", "Free tool", "late-diagnosed-audhd-workbook"))
    jobs.append(("page", "about", "J.M. Struijk", "About the author", "late-diagnosed-adhd-workbook"))
    jobs.append(("page", "toolkit", "The free toolkit", "Free printable tools", "adhd-burnout-recovery"))
    jobs.append(("page", "home", "Practical books for the brain you actually have", "Books for adults with ADHD, autism, or both", "adhd-overthinking-reset"))

    by_slug = {b["slug"]: b for b in books}
    made = 0
    for kind, slug, title, kicker, cover_slug in jobs:
        out = os.path.join(out_dir, "%s-%s.jpg" % (kind, slug))
        if os.path.exists(out) and not force:
            continue
        b = by_slug.get(cover_slug) or by_slug["adhd-overthinking-reset"]
        cover = os.path.join(ROOT, "assets", "covers", "%s.jpg" % b["slug"])
        motif = os.path.join(ROOT, "assets", "motifs", "%s.svg" % b["slug"])
        size = 72 if len(title) < 30 else 62 if len(title) < 48 else 54 if len(title) < 70 else 46 if len(title) < 95 else 40
        doc = tpl.format(css=css, kicker=esc(kicker), title=esc(title), size=size, cover="file://" + cover,
                         motif="file://" + motif, style=theme_style(b))
        with tempfile.TemporaryDirectory() as tmp:
            src, png = os.path.join(tmp, "og.html"), os.path.join(tmp, "og.png")
            open(src, "w", encoding="utf-8").write(doc)
            subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                            "--force-device-scale-factor=1", "--virtual-time-budget=9000",
                            "--window-size=1200,630", "--screenshot=" + png, "file://" + src],
                           capture_output=True, timeout=120)
            if not os.path.exists(png):
                print("share image failed: %s-%s" % (kind, slug))
                continue
            if kind == "page" and slug == "home":
                subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "84",
                                png, "--out", os.path.join(ROOT, "og-image.jpg")], capture_output=True)
            if shutil.which("sips"):
                subprocess.run(["sips", "-s", "format", "jpeg", "-s", "formatOptions", "82",
                                png, "--out", out], capture_output=True)
            else:
                shutil.copy(png, out[:-4] + ".png")
        made += 1
    print("share images rendered: %d" % made)


# ---------------------------------------------------------------- main

def tool_date(script, data=None):
    """A tool page changes when its script or its content file does."""
    dates = [mtime_date(os.path.join(ROOT, "assets", script))]
    if data:
        dates.append(mtime_date(os.path.join(CONTENT, data)))
    return max(dates)


def write(rel_path, content):
    path = os.path.join(ROOT, rel_path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8").write(content)


def prune(section, keep):
    """Remove generated directories whose source has been deleted."""
    base = os.path.join(ROOT, section)
    if not os.path.isdir(base):
        return
    for name in os.listdir(base):
        path = os.path.join(base, name)
        if os.path.isdir(path) and name not in keep and os.listdir(path) == ["index.html"]:
            shutil.rmtree(path)
            print("removed stale /%s/%s/" % (section, name))


def main():
    args = set(sys.argv[1:])

    # Load in dependency order: topics reference books, terms and resources;
    # posts reference books and topics.
    books = load_books()
    by_book = {b["slug"]: b for b in books}
    terms, glossary_date = load_glossary()
    terms_by_slug = {t["slug"]: t for t in terms}
    resources, resources_date = load_resources()
    resources_by_id = {s["id"]: s for s in resources}
    PROFILES.extend(load_profiles())
    AUTOLINK.extend(build_autolinks(terms))
    topics = load_topics(by_book, set(terms_by_slug), set(resources_by_id))
    TOPICS.update((t["slug"], t) for t in topics)
    posts = load_posts(by_book, set(TOPICS))
    by_post = {p["slug"]: p for p in posts}
    situations, start_date = load_yaml_list("start.yaml")
    for s in situations:
        require(s, ("id", "group", "chip", "question", "answer", "links", "books"), "start situation %r" % s.get("id"))
        if s["group"] not in SITE_LIB["groups"]:
            fail("start situation '%s' has unknown group '%s'." % (s["id"], s["group"]))
        for slug in s["books"]:
            if slug not in by_book:
                fail("start situation '%s' names unknown book '%s'." % (s["id"], slug))
    SITUATION_CHIPS.extend(s["chip"].lower() for s in situations)
    calculator, calculator_date = load_yaml_list("calculator.yaml")
    cleaning, _ = load_yaml_list("cleaning.yaml")
    senses, _ = load_yaml_list("sensory.yaml")
    ef_areas, _ = load_yaml_list("executive-function.yaml")

    TITLES.update({"/": "Home", "/blog/": "All articles", "/books/": "All books", "/topics/": "Topics",
                   "/glossary/": "Glossary", "/start/": "Start here", "/resources/": "Resources directory",
                   "/about/": "About J.M. Struijk", "/tools/": "Free tools",
                   CALC_PATH: "ADHD Tax Calculator", SUB_PATH: "Subscription Audit",
                   BUDGET_PATH: "ADHD Budget Template", DEBT_PATH: "ADHD Debt Payoff Spreadsheet", PAY_PATH: "Biweekly Budget Template", IMPULSE_PATH: "Impulse Spending Checklist",
                   CLEAN_PATH: "ADHD Cleaning Checklist", MEAL_PATH: "ADHD Meal Planner",
                   SENSORY_PATH: "Sensory Checklist for Adults", TIMER_PATH: "Visual Timer",
                   DOPAMINE_PATH: "Dopamine Menu Builder", BILLS_PATH: "Monthly Bill Tracker", SPOON_PATH: "Spoon Theory Planner",
                   PLANNER_PATH: "ADHD Planner", INITIATION_PATH: "Task Initiation Worksheet",
                   ER_PATH: "Emotional Regulation Worksheet", EF_PATH: "Executive Function Checklist for Adults",
                   DECOMP_PATH: "After-Work Decompression Planner", BURNOUT_PATH: "Autistic Burnout Recovery Planner",
                   CARDS_PATH: "Nonverbal Communication Cards", DOUBLING_PATH: "Body Doubling Timer",
                   EAT_PATH: "What Can I Eat Right Now?", DUMP_PATH: "Brain Dump Template", NOTION_PATH: "ADHD Notion templates", AUDHD_PATH: "AuDHD Routine Planner", PRO_PATH: "For professionals and groups",
                   "/adhd-tax-worksheets/": "ADHD Tax printable worksheets", TOOLKIT_PATH: "The free toolkit"})
    TITLES.update(("/blog/%s/" % p["slug"], p["title"]) for p in posts)
    TITLES.update(("/books/%s/" % b["slug"], b["title"]) for b in books)
    TITLES.update(("/topics/%s/" % t["slug"], t["title"]) for t in topics)
    TITLES.update(("/resources/#%s" % s["id"], s["title"]) for s in resources)

    companions = load_companions(by_book)

    if "--check-links" in args:
        check_external(resources)
    if "--og" in args or "--og-all" in args:
        render_og_images(posts, books, topics, force="--og-all" in args)

    pages = {"/blog/%s/" % p["slug"]: render_post(p, by_post, by_book) for p in posts}
    pages["/blog/"] = render_blog_index(posts, by_book)
    pages.update({"/books/%s/" % b["slug"]: render_book(b, posts, books, by_book, companions) for b in books})
    pages["/books/"] = render_books_index(books, by_book)
    pages["/glossary/"] = render_glossary(terms, by_post, by_book)
    pages.update({"/topics/%s/" % t["slug"]: render_topic(t, posts, books, by_book, terms_by_slug, resources_by_id)
                  for t in topics})
    pages["/topics/"] = render_topics_index(topics, posts)
    pages["/start/"] = render_start(situations, by_book, books)
    pages[TOOLKIT_PATH] = render_toolkit(books)
    pages["/adhd-tax-worksheets/"] = render_tax_worksheets(by_book)
    pages["/resources/"] = render_resources(resources)
    pages[CALC_PATH] = render_calculator(calculator, by_book)
    pages[SUB_PATH] = render_subscription_audit(by_book)
    pages[BUDGET_PATH] = render_budget_template(by_book)
    pages[DEBT_PATH] = render_debt_payoff(by_book)
    pages[PAY_PATH] = render_paycheck_budget(by_book)
    pages[IMPULSE_PATH] = render_impulse_checklist(by_book)
    pages[CLEAN_PATH] = render_cleaning_checklist(cleaning, by_book)
    pages[MEAL_PATH] = render_meal_planner(by_book)
    pages[SENSORY_PATH] = render_sensory_checklist(senses, by_book)
    pages[TIMER_PATH] = render_visual_timer(by_book)
    pages[DOPAMINE_PATH] = render_dopamine_menu(by_book)
    pages[BILLS_PATH] = render_bill_tracker(by_book)
    pages[SPOON_PATH] = render_spoon_planner(by_book)
    pages[PLANNER_PATH] = render_adhd_planner(by_book)
    pages[INITIATION_PATH] = render_task_initiation(by_book)
    pages[ER_PATH] = render_emotional_regulation(by_book)
    pages[EF_PATH] = render_executive_function_checklist(ef_areas, by_book)
    pages[DECOMP_PATH] = render_decompression_planner(by_book)
    pages[BURNOUT_PATH] = render_burnout_recovery_planner(by_book)
    pages[CARDS_PATH] = render_communication_cards(by_book)
    pages[DOUBLING_PATH] = render_body_doubling(by_book)
    pages[EAT_PATH] = render_what_can_i_eat(by_book)
    pages[DUMP_PATH] = render_brain_dump(by_book)
    pages[NOTION_PATH] = render_notion_templates(by_book)
    pages[AUDHD_PATH] = render_audhd_routine(by_book)
    pages[PRO_PATH] = render_professionals()
    pages["/tools/"] = render_tools_index()
    pages["/about/"] = render_about(books, posts)
    pages["/privacy/"] = render_privacy()
    home = render_home(posts, books, by_book, situations)
    not_found = render_404(posts, books)

    newest_topic = max(t["modified"] for t in topics)
    sitemap = render_sitemap(posts, books, glossary_date, [
        ("/start/", start_date, "monthly", "0.9"),
        (TOOLKIT_PATH, mtime_date(os.path.join(TEMPLATES, "toolkit.html")), "monthly", "0.8"),
        ("/topics/", newest_topic, "monthly", "0.8"),
    ] + [("/topics/%s/" % t["slug"], t["modified"], "monthly", "0.8") for t in topics] + [
        ("/resources/", resources_date, "monthly", "0.8"),
        ("/about/", mtime_date(os.path.join(CONTENT, "about.md")), "monthly", "0.8"),
        ("/tools/", calculator_date, "monthly", "0.8"),
        (CALC_PATH, calculator_date, "monthly", "0.9"),
        (SUB_PATH, mtime_date(os.path.join(ROOT, "assets", "subscription-audit.js")), "monthly", "0.9"),
        (BUDGET_PATH, mtime_date(os.path.join(ROOT, "assets", "budget-template.js")), "monthly", "0.9"),
        (DEBT_PATH, tool_date("debt-payoff.js"), "monthly", "0.9"),
        (PAY_PATH, tool_date("paycheck-budget.js"), "monthly", "0.9"),
        (IMPULSE_PATH, mtime_date(os.path.join(ROOT, "assets", "impulse-checklist.js")), "monthly", "0.9"),
        (CLEAN_PATH, tool_date("cleaning-checklist.js", "cleaning.yaml"), "monthly", "0.9"),
        (MEAL_PATH, tool_date("meal-planner.js"), "monthly", "0.9"),
        (SENSORY_PATH, tool_date("sensory-checklist.js", "sensory.yaml"), "monthly", "0.9"),
        (TIMER_PATH, tool_date("visual-timer.js"), "monthly", "0.9"),
        (DOPAMINE_PATH, tool_date("dopamine-menu.js"), "monthly", "0.9"),
        (BILLS_PATH, tool_date("bill-tracker.js"), "monthly", "0.9"),
        (SPOON_PATH, tool_date("spoon-planner.js"), "monthly", "0.9"),
        (PLANNER_PATH, tool_date("adhd-planner.js"), "monthly", "0.9"),
        (INITIATION_PATH, tool_date("task-initiation.js"), "monthly", "0.9"),
        (ER_PATH, tool_date("emotional-regulation.js"), "monthly", "0.9"),
        (EF_PATH, tool_date("executive-function-checklist.js", "executive-function.yaml"), "monthly", "0.9"),
        (DECOMP_PATH, tool_date("decompression-planner.js"), "monthly", "0.9"),
        (BURNOUT_PATH, tool_date("burnout-recovery-planner.js"), "monthly", "0.9"),
        (CARDS_PATH, tool_date("communication-cards.js"), "monthly", "0.9"),
        (DOUBLING_PATH, tool_date("body-doubling.js"), "monthly", "0.9"),
        (EAT_PATH, tool_date("what-can-i-eat.js"), "monthly", "0.9"),
        (DUMP_PATH, tool_date("brain-dump.js"), "monthly", "0.9"),
        (NOTION_PATH, mtime_date(os.path.join(TEMPLATES, "notion-templates.html")), "monthly", "0.8"),
        (AUDHD_PATH, tool_date("audhd-routine.js"), "monthly", "0.9"),
        (PRO_PATH, mtime_date(os.path.join(CONTENT, "professionals.md")), "monthly", "0.6"),
    ])
    lastmod = dict(re.findall(r"<loc>%s(.*?)</loc>\s*<lastmod>(.*?)</lastmod>" % re.escape(SITE), sitemap))
    printable_tools = {t[0] for t in TOOLS if "printable" in t[3].lower()}
    add_share_panels(pages, by_post, printable_tools, lastmod)
    embeds = {p: embed_page(pages[p], p) for p in pages if share_kind(p) == "tool"}

    known = set(pages) | {"/", "/blog/feed.xml", "/llms.txt", "/llms-full.txt"}
    anchors = {"/glossary/": set(terms_by_slug) | {"letter-" + c for c in "abcdefghijklmnopqrstuvwxyz"},
               "/resources/": set(resources_by_id),
               "/start/": {s["id"] for s in situations},
               "/books/": {g["id"] for g in LIBRARY["groups"]}}
    check_links(dict(pages, **{"/": home, "/404.html": not_found}), known, anchors)

    for path, page in pages.items():
        write(path.lstrip("/") + "index.html", page)
    for path, page in embeds.items():
        write("embed/%s/index.html" % path.strip("/").split("/")[-1], page)
    write("index.html", home)
    write("404.html", not_found)
    write("blog/feed.xml", render_feed(posts))
    write("sitemap.xml", sitemap)
    llms = render_llms(posts, books, terms, topics, resources)
    write("llms.txt", llms)
    write("llms-full.txt", render_llms_full(llms, posts, books, terms, topics, resources))
    prune("blog", set(by_post))
    prune("books", set(by_book))
    prune("topics", set(TOPICS))

    words = sum(p["words"] for p in posts)
    print("%d articles (%d words), %d book pages, %d topics, %d glossary terms, %d directory entries"
          % (len(posts), words, len(books), len(topics), len(terms), sum(len(s["items"]) for s in resources)))
    gloss_links = sum(p.count('class="gloss"') for p in pages.values())
    print("glossary cross-links inserted: %d" % gloss_links)
    print("%d pages link-checked; FAQ questions: %d in articles, %d on book pages"
          % (len(pages) + 2, sum(len(p["faq"]) for p in posts), sum(len(b["faq"]) for b in books)))


if __name__ == "__main__":
    main()
