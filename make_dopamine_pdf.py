#!/usr/bin/env python3
"""Write the free blank dopamine menu to assets/downloads/dopamine-menu-template.pdf.

    python3 make_dopamine_pdf.py

Two US Letter pages in the site's style: page one is the blank menu (five
courses with lines to write on), page two has ideas to borrow, a short how-to
and the when-to-get-help lines. The ideas are a shortened copy of the lists in
DOPAMINE_EXPLAINER in build.py; keep the two in step.

Needs PyMuPDF (fitz). The fonts are the books' own (Archivo Black, Barlow,
Barlow Condensed, all SIL OFL) from the book build folder; they are embedded
in the PDF, so readers do not need them installed.
"""

import os

import fitz

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "assets", "downloads", "dopamine-menu-template.pdf")
FONT_DIR = os.path.expanduser("~/Projects/03_Books/01_ADHD_and_Autism/00_Build/shared/fonts")
FONTS = {
    "disp": "archivoblack/ArchivoBlack-Regular.ttf",
    "reg": "barlow/Barlow-Regular.ttf",
    "ital": "barlow/Barlow-Italic.ttf",
    "semi": "barlow/Barlow-SemiBold.ttf",
    "bold": "barlow/Barlow-Bold.ttf",
    "cond": "barlowcondensed/BarlowCondensed-SemiBold.ttf",
}
URL = "https://jmstruijk.com/tools/dopamine-menu/?utm_source=pdf&utm_medium=footer&utm_campaign=dopamine-menu"


def rgb(h):
    return tuple(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5))


NAVY, GOLD, INK, MUTED, LINE, CARD = (rgb(c) for c in ("#0f2f45", "#e9c46a", "#15191e", "#565c64", "#c3baa8", "#f6f3ec"))
W, H = fitz.paper_size("letter")
M = 48  # page margin

COURSES = [
    ("Starters", "Quick lifts, five minutes or less.", 6),
    ("Mains", "Longer things you are glad you did afterwards.", 6),
    ("Sides", "Things that make a boring task easier.", 5),
    ("Desserts", "Easy to overdo. Write the limit into each one.", 5),
    ("Specials", "Bigger treats to plan for.", 3),
]

IDEAS = [
    ("Starters", ["Step outside for two minutes", "One song you love, loud", "A glass of cold water",
                  "Stretch, or ten star jumps", "Text a friend something funny", "Make a hot drink, sit down",
                  "Open a window", "Doodle on scrap paper", "Look at photos from a good day"]),
    ("Mains", ["A walk with a podcast", "Cook a meal you like", "An hour on a hobby", "Call or meet a friend",
               "Exercise you enjoy", "Library or bookshop", "Bake something", "A jigsaw or puzzle book",
               "Somewhere with a view"]),
    ("Sides", ["A playlist only for chores", "A podcast saved for tasks", "A friend on a call (body doubling)",
               "Something to fidget with", "Work from a café", "A timer: make it a race",
               "Comfortable clothes or a blanket"]),
    ("Desserts", ["One episode, then stop", "20 minutes of a game, timer on", "Scrolling, 10-minute timer",
                  "One video, not the next one", "A small sweet treat", "Headlines, not the comments"]),
    ("Specials", ["A day trip somewhere new", "A concert, a match or a film", "A meal out", "A weekend away",
                  "A class or a workshop", "Tickets for something months away"]),
]

STEPS = [
    "Write it on a good day, when ideas come easily.",
    "Brainstorm for ten minutes without sorting.",
    "Cross out the shoulds. Keep what actually works for you.",
    "Sort into courses and make each item concrete.",
    "Keep it short: five or six per course is plenty.",
    "Put it where you will see it, and edit it every few weeks.",
]


class Doc:
    def __init__(self):
        self.doc = fitz.open()
        self.font = {k: fitz.Font(fontfile=os.path.join(FONT_DIR, v)) for k, v in FONTS.items()}

    def page(self):
        p = self.doc.new_page(width=W, height=H)
        for k, v in FONTS.items():
            p.insert_font(fontname=k, fontfile=os.path.join(FONT_DIR, v))
        return p

    def text(self, p, x, y, s, f="reg", size=10, color=INK):
        p.insert_text((x, y), s, fontname=f, fontsize=size, color=color)
        return self.font[f].text_length(s, size)

    def spaced(self, p, x, y, s, f="cond", size=9, color=MUTED, track=1.4):
        for ch in s:
            p.insert_text((x, y), ch, fontname=f, fontsize=size, color=color)
            x += self.font[f].text_length(ch, size) + track
        return x


def header(d, p, eyebrow, title, lede):
    d.spaced(p, M, M + 6, eyebrow)
    d.text(p, M, M + 44, title, "disp", 32, NAVY)
    p.draw_rect(fitz.Rect(M, M + 56, M + 64, M + 60), color=None, fill=GOLD)
    d.text(p, M, M + 80, lede, "reg", 11.5, MUTED)


def footer(d, p):
    y = H - 30
    p.draw_line((M, y - 14), (W - M, y - 14), color=LINE, width=0.6)
    label = "jmstruijk.com/tools/dopamine-menu"
    lw = d.text(p, M, y, "Free from ", "reg", 8.5, MUTED)
    w = d.text(p, M + lw, y, label, "semi", 8.5, NAVY)
    p.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(M + lw, y - 9, M + lw + w, y + 3), "uri": URL})
    note = "Free to print and share. Not medical advice."
    d.text(p, W - M - d.font["reg"].text_length(note, 8.5), y, note, "reg", 8.5, MUTED)


def course_box(d, p, x, y, w, name, blurb, lines, gap=26):
    d.text(p, x, y + 16, name, "disp", 16, NAVY)
    d.text(p, x, y + 32, blurb, "ital", 9.5, MUTED)
    ly = y + 32
    for _ in range(lines):
        ly += gap
        p.draw_line((x, ly), (x + w, ly), color=LINE, width=0.7)
    return ly


def page_one(d):
    p = d.page()
    header(d, p, "FREE PRINTABLE  /  JMSTRUIJK.COM", "My Dopamine Menu",
           "Write it on a good day. Pick from it on a stuck day.")
    col = (W - 2 * M - 28) / 2
    top = M + 104
    a = course_box(d, p, M, top, col, *COURSES[0])
    course_box(d, p, M + col + 28, top, col, *COURSES[1])
    top = a + 26
    a = course_box(d, p, M, top, col, *COURSES[2])
    course_box(d, p, M + col + 28, top, col, *COURSES[3])
    top = a + 26
    a = course_box(d, p, M, top, W - 2 * M, *COURSES[4])
    # the "when I'm stuck" card
    r = fitz.Rect(M, a + 20, W - M, a + 66)
    p.draw_rect(r, color=None, fill=CARD)
    p.draw_rect(fitz.Rect(r.x0, r.y0, r.x0 + 4, r.y1), color=None, fill=GOLD)
    d.text(p, r.x0 + 16, r.y0 + 20, "When I'm stuck:", "bold", 11, INK)
    d.text(p, r.x0 + 16, r.y0 + 37,
           "pick a course, then pick the first thing that looks doable. No need to choose the best one.",
           "reg", 10.5, INK)
    footer(d, p)


def page_two(d):
    p = d.page()
    header(d, p, "DOPAMINE MENU  /  IDEAS TO BORROW", "Ideas and how-to",
           "Borrow what fits. Skip anything that doesn't suit your body, budget or home.")
    col = (W - 2 * M - 2 * 20) / 3
    xs = [M, M + col + 20, M + 2 * (col + 20)]
    y0 = M + 106
    bottoms = []
    for i, (name, items) in enumerate(IDEAS):
        x = xs[i % 3]
        y = y0 if i < 3 else bottoms[i - 3] + 24
        d.text(p, x, y, name, "disp", 13, NAVY)
        y += 6
        for it in items:
            y += 15
            p.draw_circle((x + 2.5, y - 3.2), 1.6, color=None, fill=GOLD)
            d.text(p, x + 10, y, it, "reg", 9.5, INK)
        bottoms.append(y)
    # how-to, right column under Specials' neighbour
    x = xs[2]
    y = bottoms[2] + 24
    d.text(p, x, y, "How to make one", "disp", 13, NAVY)
    y += 6
    for n, s in enumerate(STEPS, 1):
        y += 4
        box = fitz.Rect(x + 14, y, x + col, y + 40)
        d.text(p, x, y + 10, "%d" % n, "bold", 9.5, NAVY)
        used = p.insert_textbox(box, s, fontname="reg", fontsize=9.5, color=INK, lineheight=1.25)
        y += 40 - used if used >= 0 else 40
    # note card
    top = max(bottoms[3], bottoms[4], y) + 26
    r = fitz.Rect(M, top, W - M, top + 92)
    p.draw_rect(r, color=None, fill=CARD)
    p.draw_rect(fitz.Rect(r.x0, r.y0, r.x0 + 4, r.y1), color=None, fill=GOLD)
    d.text(p, r.x0 + 16, r.y0 + 20, "A planning trick, not a treatment", "bold", 11, INK)
    note = ("\"Dopamine\" here is shorthand for \"things that feel good\". The menu takes a decision away when "
            "deciding is hard; it is not designed to change your brain chemistry. If nothing on it has felt good "
            "for weeks, talk to a doctor. If you are thinking about ending your life, call or text 988 in the US, "
            "or call Samaritans on 116 123 in the UK and Ireland. Other countries: jmstruijk.com/resources/#crisis.")
    p.insert_textbox(fitz.Rect(r.x0 + 16, r.y0 + 28, r.x1 - 16, r.y1 - 6), note,
                     fontname="reg", fontsize=9.5, color=INK, lineheight=1.3)
    for hit in p.search_for("jmstruijk.com/resources/#crisis"):
        p.insert_link({"kind": fitz.LINK_URI, "from": hit, "uri": "https://jmstruijk.com/resources/#crisis"})
    footer(d, p)


def main():
    d = Doc()
    page_one(d)
    page_two(d)
    d.doc.set_metadata({"title": "Dopamine Menu Template (free printable)", "author": "J.M. Struijk",
                        "subject": "A blank dopamine menu with ideas to borrow", "creator": "jmstruijk.com"})
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    d.doc.subset_fonts()
    d.doc.save(OUT, garbage=4, deflate=True)
    print("wrote", OUT, os.path.getsize(OUT), "bytes")


if __name__ == "__main__":
    main()
