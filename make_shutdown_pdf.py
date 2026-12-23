#!/usr/bin/env python3
"""Write the free shutdown plan to assets/downloads/worksheets/shutdown-plan.pdf.

    python3 make_shutdown_pdf.py

Two US Letter pages in the site's style. Page one is a plan to fill in (early
signs, triggers, what helps, which kind of shutdown) with a card for the
people around you; page two is a short reference. Every line on page two is
taken from content/posts/40-adhd-shutdown.md ("What helps in the moment",
"What helps afterwards", "Making shutdowns less frequent", "The practical
test", "When to get professional help"); keep the two in step and add no
facts here that the article lacks.

Reuses the fonts, colours and drawing helpers of make_dopamine_pdf.py.
"""

import os

import fitz

from make_dopamine_pdf import CARD, GOLD, H, INK, LINE, M, MUTED, NAVY, W, Doc, header

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "assets", "downloads", "worksheets", "shutdown-plan.pdf")
URL = "https://jmstruijk.com/blog/adhd-shutdown/?utm_source=pdf&utm_medium=footer&utm_campaign=shutdown-plan"

BOXES = [
    ("My early signs", "What you notice first: going quiet, staring, can't choose, scrolling.", 4),
    ("What tends to set mine off", "Usually several things adding up. Note the ones that recur.", 4),
    ("What helps me in the moment", "Fewer demands. What actually brings you back?", 4),
    ("What helps afterwards", "Rest, food, a look back at what built up, without blame.", 4),
]

REFERENCE = [
    ("If it is happening to you", [
        "Stop trying to decide. Pick by a fixed rule, or skip deciding for twenty minutes.",
        "Cut the input. Close the tabs, phone face down, go somewhere quieter.",
        "Do something physical and simple: water, food, a walk, a shower.",
        "Then one tiny, concrete task. \"Open the email\" counts. \"Deal with emails\" does not.",
        "If it helps, ask someone to sit with you.",
    ]),
    ("If you are with someone who is shutting down", [
        "Ask fewer questions, and make them easy to answer, ideally yes or no.",
        "Don't push for an explanation. It can come later.",
        "Take a decision away: \"I'll make dinner\" beats \"what do you want for dinner?\"",
        "Give space if they want it, and stay nearby if that helps.",
    ]),
    ("Afterwards", [
        "Feeling tired, flat or a little embarrassed is common, and it passes.",
        "Once you have recovered, a short note on what built up beforehand is enough.",
        "Patterns show up after a while: a day of the week, a kind of meeting, the hour after a commute.",
    ]),
    ("Making them less frequent", [
        "Fewer open loops: write tasks down and keep the list short enough to look at.",
        "Fewer decisions in the hard parts of the day: decide meals and the first task in advance.",
        "Gaps between demands. Even ten minutes lets the system catch up.",
        "Food, sleep and movement are not cures, but running short lowers the threshold.",
    ]),
]


def footer(d, p):
    y = H - 30
    p.draw_line((M, y - 14), (W - M, y - 14), color=LINE, width=0.6)
    label = "jmstruijk.com/blog/adhd-shutdown"
    lw = d.text(p, M, y, "Free from ", "reg", 8.5, MUTED)
    w = d.text(p, M + lw, y, label, "semi", 8.5, NAVY)
    p.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(M + lw, y - 9, M + lw + w, y + 3), "uri": URL})
    note = "Free to print and share. Not medical advice."
    d.text(p, W - M - d.font["reg"].text_length(note, 8.5), y, note, "reg", 8.5, MUTED)


def card(p, top, height):
    r = fitz.Rect(M, top, W - M, top + height)
    p.draw_rect(r, color=None, fill=CARD)
    p.draw_rect(fitz.Rect(r.x0, r.y0, r.x0 + 4, r.y1), color=None, fill=GOLD)
    return r


def tick(d, p, x, y, s):
    p.draw_rect(fitz.Rect(x, y - 9, x + 10, y + 1), color=NAVY, width=0.8)
    d.text(p, x + 16, y, s, "reg", 10, INK)


def page_one(d):
    p = d.page()
    header(d, p, "FREE PRINTABLE  /  JMSTRUIJK.COM", "My Shutdown Plan",
           "Fill it in on a good day. Use it, or hand the card over, on a hard one.")
    col = (W - 2 * M - 28) / 2
    y = M + 104
    for row in range(2):
        bottoms = []
        for i in range(2):
            name, blurb, lines = BOXES[row * 2 + i]
            x = M + i * (col + 28)
            d.text(p, x, y + 16, name, "disp", 14, NAVY)
            d.text(p, x, y + 31, blurb, "ital", 8.8, MUTED)
            ly = y + 31
            for _ in range(lines):
                ly += 24
                p.draw_line((x, ly), (x + col, ly), color=LINE, width=0.7)
            bottoms.append(ly)
        y = max(bottoms) + 22

    d.text(p, M, y + 14, "What brings me back", "disp", 14, NAVY)
    d.text(p, M, y + 29, "What helps is the most useful guide to which kind of overload it is.", "ital", 8.8, MUTED)
    tick(d, p, M, y + 50, "Quiet and being alone. Treat it as sensory overload: less input, low light, no questions.")
    tick(d, p, M, y + 68, "A clear, small next step and some company. Treat it as demand overload.")
    tick(d, p, M, y + 86, "It depends. Try first: ______________________________________________")
    y += 108

    r = card(p, y, min(H - 58 - y, 150))
    d.text(p, r.x0 + 16, r.y0 + 22, "For the people around me", "disp", 13, NAVY)
    d.text(p, r.x0 + 16, r.y0 + 42, "When I go quiet it means I'm overloaded, not upset with you.", "bold", 10.5, INK)
    d.text(p, r.x0 + 16, r.y0 + 60, "What helps me then:", "reg", 10, INK)
    ty = r.y0 + 60
    for s in ["Ask me yes-or-no questions, and fewer of them.",
              "Don't ask me to explain now. I can tell you later.",
              "Take a decision off me (\"I'll make dinner\").",
              "Give me space, or stay nearby. I prefer: ____________________"]:
        ty += 17
        tick(d, p, r.x0 + 16, ty, s)
    footer(d, p)


def page_two(d):
    p = d.page()
    header(d, p, "SHUTDOWN PLAN  /  QUICK REFERENCE", "What tends to help",
           "A shutdown is a capacity problem. Anything that asks for more capacity makes it last longer.")
    y = M + 104
    for title, items in REFERENCE:
        d.text(p, M, y + 12, title, "disp", 13, NAVY)
        y += 14
        for it in items:
            y += 16
            p.draw_circle((M + 2.5, y - 3.2), 1.6, color=None, fill=GOLD)
            d.text(p, M + 10, y, it, "reg", 9.8, INK)
        y += 20

    r = card(p, y, 120)
    d.text(p, r.x0 + 16, r.y0 + 20, "When to get help", "bold", 11, INK)
    note = ("Talk to a doctor if shutdowns happen most days, last for days at a time, get worse, or affect your work, "
            "relationships or ability to look after yourself, or if they come with persistent low mood, loss of "
            "interest or hopelessness. A shutdown-like state can also be part of depression, anxiety and "
            "trauma-related responses. If you are ever in danger or thinking about ending your life, call or text "
            "988 in the US, or call Samaritans free on 116 123 in the UK and Ireland. Other countries: "
            "jmstruijk.com/resources/#crisis.")
    p.insert_textbox(fitz.Rect(r.x0 + 16, r.y0 + 28, r.x1 - 16, r.y1 - 6), note,
                     fontname="reg", fontsize=9.5, color=INK, lineheight=1.3)
    for hit in p.search_for("jmstruijk.com/resources/#crisis"):
        p.insert_link({"kind": fitz.LINK_URI, "from": hit, "uri": "https://jmstruijk.com/resources/#crisis"})
    y = r.y1 + 22
    d.text(p, M, y, "More: ADHD shutdown vs autistic shutdown, and restraint collapse after work,", "reg", 9.5, MUTED)
    d.text(p, M, y + 14, "at jmstruijk.com/blog/adhd-shutdown and jmstruijk.com/blog/why-you-shut-down-after-work.",
           "reg", 9.5, MUTED)
    footer(d, p)


def main():
    d = Doc()
    page_one(d)
    page_two(d)
    d.doc.set_metadata({"title": "My Shutdown Plan (free printable)", "author": "J.M. Struijk",
                        "subject": "A plan for ADHD and autistic shutdowns, with a card for the people around you",
                        "creator": "jmstruijk.com"})
    d.doc.subset_fonts()
    d.doc.save(OUT, garbage=4, deflate=True)
    print("wrote", OUT, os.path.getsize(OUT), "bytes")


if __name__ == "__main__":
    main()
