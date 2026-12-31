#!/usr/bin/env python3
"""Write three free printables to assets/downloads/worksheets/.

    python3 make_printables.py

- bill-tracker-printable.pdf: a monthly bill tracker and a twelve-month grid (no facts, just forms).
- after-work-recovery-plan.pdf: one page. Every line comes from content/posts/38-shut-down-after-work.md
  ("Signs of restraint collapse in adults", "The first hour after you walk in", "When it is more than a
  hard evening"); keep the two in step.
- adhd-paralysis-unstuck.pdf: one page. Every line comes from content/posts/16-task-paralysis.md ("The
  types of ADHD paralysis", "How to get out of ADHD paralysis right now", "When to get help").

- adhd-planner-printable.pdf: a blank daily page and a blank weekly page, the same boxes as
  /tools/adhd-planner/ (no facts, just forms).

- adhd-morning-routine.pdf: one page. The steps and the night-before list come from
  content/posts/64-adhd-morning-routine.md; keep the two in step.

Reuses the fonts, colours and helpers of make_dopamine_pdf.py.
"""

import os

import fitz

from make_dopamine_pdf import CARD, GOLD, H, INK, LINE, M, MUTED, NAVY, W, Doc, header

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DIR = os.path.join(HERE, "assets", "downloads", "worksheets")
SITE = "https://jmstruijk.com"


def footer(d, p, path, campaign):
    y = H - 30
    p.draw_line((M, y - 14), (W - M, y - 14), color=LINE, width=0.6)
    label = "jmstruijk.com" + path.rstrip("/")
    lw = d.text(p, M, y, "Free from ", "reg", 8.5, MUTED)
    w = d.text(p, M + lw, y, label, "semi", 8.5, NAVY)
    uri = "%s%s?utm_source=pdf&utm_medium=footer&utm_campaign=%s" % (SITE, path, campaign)
    p.insert_link({"kind": fitz.LINK_URI, "from": fitz.Rect(M + lw, y - 9, M + lw + w, y + 3), "uri": uri})
    note = "Free to print and share. Not medical or financial advice."
    d.text(p, W - M - d.font["reg"].text_length(note, 8.5), y, note, "reg", 8.5, MUTED)


def card(p, top, height):
    r = fitz.Rect(M, top, W - M, top + height)
    p.draw_rect(r, color=None, fill=CARD)
    p.draw_rect(fitz.Rect(r.x0, r.y0, r.x0 + 4, r.y1), color=None, fill=GOLD)
    return r


def tick(d, p, x, y, s, size=9.8):
    p.draw_rect(fitz.Rect(x, y - 9, x + 10, y + 1), color=NAVY, width=0.8)
    d.text(p, x + 16, y, s, "reg", size, INK)


def bullet(d, p, x, y, s, size=9.8):
    p.draw_circle((x + 2.5, y - 3.2), 1.6, color=None, fill=GOLD)
    d.text(p, x + 10, y, s, "reg", size, INK)


def help_card(d, p, top, text):
    r = card(p, top, 84)
    d.text(p, r.x0 + 16, r.y0 + 19, "When to get help", "bold", 10.5, INK)
    p.insert_textbox(fitz.Rect(r.x0 + 16, r.y0 + 26, r.x1 - 16, r.y1 - 4), text,
                     fontname="reg", fontsize=9, color=INK, lineheight=1.28)
    for hit in p.search_for("jmstruijk.com/resources/#crisis"):
        p.insert_link({"kind": fitz.LINK_URI, "from": hit, "uri": SITE + "/resources/#crisis"})


def save(d, name, title, subject):
    d.doc.set_metadata({"title": title, "author": "J.M. Struijk", "subject": subject, "creator": "jmstruijk.com"})
    d.doc.subset_fonts()
    out = os.path.join(OUT_DIR, name)
    d.doc.save(out, garbage=4, deflate=True)
    print("wrote", out, os.path.getsize(out), "bytes")


# ------------------------------------------------------------------ bill tracker

def table(d, p, top, cols, rows, row_h=22, head=None):
    """cols: list of (label, width). Draws a header row and empty rows; returns the bottom y."""
    x0 = M
    y = top
    p.draw_rect(fitz.Rect(x0, y, W - M, y + 20), color=None, fill=NAVY)
    x = x0
    for label, w in cols:
        d.text(p, x + 5, y + 14, label, "cond", 9, (1, 1, 1))
        x += w
    y += 20
    for i in range(rows):
        if i % 2:
            p.draw_rect(fitz.Rect(x0, y, W - M, y + row_h), color=None, fill=CARD)
        p.draw_line((x0, y + row_h), (W - M, y + row_h), color=LINE, width=0.5)
        y += row_h
    x = x0
    for _, w in cols[:-1]:
        x += w
        p.draw_line((x, top + 20), (x, y), color=LINE, width=0.5)
    return y


def bill_tracker():
    d = Doc()
    p = d.page()
    header(d, p, "FREE PRINTABLE  /  JMSTRUIJK.COM", "Monthly Bill Tracker",
           "Month: ____________________     List every bill once, then tick it off when it is paid.")
    cols = [("BILL", 150), ("DUE DAY", 52), ("AMOUNT", 66), ("AUTOPAY?", 58), ("PAID", 40), ("DATE PAID", 66),
            ("NOTES", W - 2 * M - 432)]
    y = table(d, p, M + 100, cols, 23)
    r = card(p, y + 16, 54)
    d.text(p, r.x0 + 16, r.y0 + 20, "Total due this month: ______________", "bold", 10.5, INK)
    d.text(p, r.x0 + 280, r.y0 + 20, "Paid so far: ______________", "bold", 10.5, INK)
    d.text(p, r.x0 + 16, r.y0 + 40, "Tip: write the due day, not the date, so the same list works every month.",
           "reg", 9.5, MUTED)
    footer(d, p, "/tools/bill-tracker/", "bill-tracker-printable")

    p = d.page()
    header(d, p, "BILL TRACKER  /  THE WHOLE YEAR", "Twelve-Month Bill Tracker",
           "One row per bill. Tick the box for each month once that bill is paid.")
    months = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
    first = [("BILL", 140), ("DUE", 40)]
    box = (W - 2 * M - 180) / 12
    y = table(d, p, M + 100, first + [(m, box) for m in months], 24, row_h=22)
    d.text(p, M, y + 22, "Year: ____________     Free online version, which shows what is due and overdue: "
           "jmstruijk.com/tools/bill-tracker", "reg", 9.5, MUTED)
    for hit in p.search_for("jmstruijk.com/tools/bill-tracker"):
        p.insert_link({"kind": fitz.LINK_URI, "from": hit, "uri": SITE + "/tools/bill-tracker/"})
    footer(d, p, "/tools/bill-tracker/", "bill-tracker-printable")
    save(d, "bill-tracker-printable.pdf", "Monthly Bill Tracker (free printable)",
         "A monthly bill tracker and a twelve-month bill tracker to print")


# ------------------------------------------------------------------ after-work recovery plan

def after_work():
    d = Doc()
    p = d.page()
    header(d, p, "FREE PRINTABLE  /  RESTRAINT COLLAPSE", "After-Work Recovery Plan",
           "For the crash after holding it together all day. Fill it in on a calm weekend.")
    y = M + 104
    d.text(p, M, y + 12, "Signs it is happening", "disp", 13, NAVY)
    y += 14
    for s in ["Sitting down \"for a minute\" and being unable to get up again",
              "Unable to start anything, even eating or changing clothes",
              "Finding it hard to talk, or answering in single words",
              "Snapping over very little, or crying without a clear reason",
              "Questions with a choice in them feel impossible to answer"]:
        y += 17
        tick(d, p, M, y, s)
    y += 30
    d.text(p, M, y, "My first hour home", "disp", 13, NAVY)
    rows = [("My gap (20 to 30 minutes, no talk, no decisions):", "car, a walk, a shower, lying on the floor"),
            ("What I tell the people I live with:", "\"I need half an hour before I can talk\""),
            ("Tonight's dinner, decided this morning:", "or a fallback meal that needs no thought"),
            ("The one thing that has to happen tonight:", "small and concrete, chosen before leaving work"),
            ("Less input on the way home:", "headphones, the quieter route, another carriage")]
    for label, hint in rows:
        y += 30
        d.text(p, M, y, label, "semi", 10, INK)
        d.text(p, M, y + 13, hint, "ital", 8.8, MUTED)
        p.draw_line((M + 270, y + 12), (W - M, y + 12), color=LINE, width=0.7)
    y += 40
    d.text(p, M, y, "Heavy days ahead this week", "disp", 13, NAVY)
    d.text(p, M, y + 15, "Plan a lighter evening for each one before you leave the house.", "ital", 8.8, MUTED)
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    bw = (W - 2 * M) / 7
    for i, day in enumerate(days):
        x = M + i * bw
        p.draw_rect(fitz.Rect(x + 2, y + 24, x + bw - 2, y + 64), color=LINE, width=0.7)
        d.text(p, x + 8, y + 37, day, "cond", 9, MUTED)
    help_card(d, p, y + 82,
              "A flat evening after a demanding day is normal. Every evening being like that is different. If "
              "weekends no longer restore you, or things you used to manage are getting hard, that points towards "
              "burnout: speak to a doctor. If you are thinking about ending your life, call or text 988 in the US, "
              "or call Samaritans free on 116 123 in the UK and Ireland. Other countries: jmstruijk.com/resources/#crisis.")
    footer(d, p, "/blog/why-you-shut-down-after-work/", "after-work-recovery-plan")
    save(d, "after-work-recovery-plan.pdf", "After-Work Recovery Plan: restraint collapse in adults (free printable)",
         "A one-page plan for the crash after work")


# ------------------------------------------------------------------ ADHD paralysis

def paralysis():
    d = Doc()
    p = d.page()
    header(d, p, "FREE PRINTABLE  /  ADHD PARALYSIS", "Get Unstuck",
           "Name the kind of stuck, then make the first step smaller or add a push.")
    y = M + 104
    col = (W - 2 * M - 24) / 3
    kinds = [("Task paralysis", "One task will not start.", "Make the first step tiny and the finish line clear."),
             ("Choice paralysis", "Stuck on the decision.", "Cut the options, time-limit deciding, or pick at random."),
             ("Overload paralysis", "Too much at once.", "Cut the input first, then pick one thing.")]
    for i, (name, what, fix) in enumerate(kinds):
        x = M + i * (col + 12)
        r = fitz.Rect(x, y, x + col, y + 86)
        p.draw_rect(r, color=None, fill=CARD)
        p.draw_rect(fitz.Rect(r.x0, r.y0, r.x1, r.y0 + 3), color=None, fill=GOLD)
        d.text(p, x + 10, y + 22, name, "disp", 11.5, NAVY)
        d.text(p, x + 10, y + 38, what, "semi", 9.5, INK)
        p.insert_textbox(fitz.Rect(x + 10, y + 44, x + col - 8, y + 84), fix, fontname="reg", fontsize=9,
                         color=INK, lineheight=1.25)
    y += 112
    d.text(p, M, y, "My stuck task", "disp", 13, NAVY)
    for label in ["The task:", "The first step, so small it is almost silly:", "What done means:",
                  "Timer set for 5 minutes, then I may stop:"]:
        y += 26
        d.text(p, M, y, label, "semi", 10, INK)
        lw = d.font["semi"].text_length(label, 10)
        p.draw_line((M + lw + 8, y + 2), (W - M, y + 2), color=LINE, width=0.7)
    y += 34
    d.text(p, M, y, "Ways across the gap", "disp", 13, NAVY)
    ways = ["Take whichever option is on top", "Borrow someone's presence (body doubling)",
            "Change something physical: stand up, move room", "Close the tabs, phone in another room",
            "Write every open task on paper, circle one", "Add interest: music, a new place, race a timer",
            "Too stuck? Do a different useful task", "Start the visual timer and watch it drain"]
    half = (W - 2 * M) / 2
    for i, s in enumerate(ways):
        x = M + (i % 2) * half
        yy = y + 18 + (i // 2) * 18
        tick(d, p, x, yy, s, 9.5)
    y += 18 + 4 * 18 + 16
    help_card(d, p, y,
              "Talk to a doctor if the paralysis has spread to almost everything, comes with low mood, hopelessness "
              "or exhaustion that lasts for weeks, or is affecting your work, money or relationships. Not being able "
              "to start anything at all can be depression or burnout, which need different help. If you are having "
              "thoughts of harming yourself, call or text 988 in the US, or call Samaritans free on 116 123 in the UK "
              "and Ireland. Other countries: jmstruijk.com/resources/#crisis.")
    footer(d, p, "/blog/adhd-task-paralysis/", "adhd-paralysis-unstuck")
    save(d, "adhd-paralysis-unstuck.pdf", "Get Unstuck: ADHD paralysis worksheet (free printable)",
         "A one-page worksheet for ADHD task, choice and overload paralysis")


# ------------------------------------------------------------------ ADHD planner

def lines(p, x, y, w, n, gap):
    for _ in range(n):
        y += gap
        p.draw_line((x, y), (x + w, y), color=LINE, width=0.7)
    return y


def planner():
    d = Doc()
    p = d.page()
    header(d, p, "FREE PRINTABLE  /  DAILY PAGE", "ADHD Daily Planner",
           "Date: ______________________     Fixed things first. Then pick three.")
    top = M + 106
    left_w = 250
    d.text(p, M, top, "Hour by hour", "disp", 13, NAVY)
    y = top + 8
    row = 31.5
    for h in range(7, 23):
        label = "%d %s" % ((h - 1) % 12 + 1, "am" if h < 12 else "pm")
        d.text(p, M, y + 20, label, "cond", 10, MUTED)
        p.draw_line((M + 40, y + row - 5), (M + left_w, y + row - 5), color=LINE, width=0.7)
        y += row
    x = M + left_w + 26
    w = W - M - x
    d.text(p, x, top, "Doing now", "disp", 13, NAVY)
    p.draw_rect(fitz.Rect(x, top + 10, x + w, top + 50), color=GOLD, width=1.4)
    yy = top + 78
    d.text(p, x, yy, "Today's top three", "disp", 13, NAVY)
    d.text(p, x, yy + 14, "Give each one an hour on the left.", "ital", 9, MUTED)
    for i in range(3):
        ly = yy + 42 + i * 30
        p.draw_rect(fitz.Rect(x, ly - 11, x + 12, ly + 1), color=NAVY, width=0.9)
        p.draw_line((x + 20, ly + 2), (x + w, ly + 2), color=LINE, width=0.7)
    yy += 142
    d.text(p, x, yy, "Brain dump", "disp", 13, NAVY)
    d.text(p, x, yy + 14, "Everything else. Write it here and go back.", "ital", 9, MUTED)
    lines(p, x, yy + 18, w, 10, 25.5)
    footer(d, p, "/tools/adhd-planner/", "adhd-planner-printable")

    p = d.page()
    header(d, p, "FREE PRINTABLE  /  WEEKLY PAGE", "ADHD Weekly Planner",
           "Week starting: ______________________     Ten minutes, once a week.")
    y = M + 106
    d.text(p, M, y, "Three things that matter this week", "disp", 13, NAVY)
    for i in range(3):
        ly = y + 28 + i * 27
        p.draw_rect(fitz.Rect(M, ly - 11, M + 12, ly + 1), color=NAVY, width=0.9)
        p.draw_line((M + 20, ly + 2), (W - M, ly + 2), color=LINE, width=0.7)
    y += 114
    d.text(p, M, y, "Fixed appointments", "disp", 13, NAVY)
    d.text(p, M, y + 14, "Only things with a time attached, including travel.", "ital", 9, MUTED)
    y += 22
    for i, day in enumerate(["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]):
        if i % 2 == 0:
            p.draw_rect(fitz.Rect(M, y, W - M, y + 41), color=None, fill=CARD)
        d.text(p, M + 8, y + 25, day, "semi", 10.5, INK)
        p.draw_line((M + 84, y + 31), (W - M - 8, y + 31), color=LINE, width=0.7)
        y += 41
    y += 26
    d.text(p, M, y, "Weekly reset", "disp", 13, NAVY)
    for label in ["What worked:", "What slipped (no blame):", "One thing to change next week:"]:
        y += 29
        lw = d.text(p, M, y, label, "semi", 10, INK)
        p.draw_line((M + lw + 8, y + 2), (W - M, y + 2), color=LINE, width=0.7)
    footer(d, p, "/tools/adhd-planner/", "adhd-planner-printable")
    save(d, "adhd-planner-printable.pdf", "ADHD Planner: daily and weekly pages (free printable)",
         "A blank daily planner page and a blank weekly planner page for adults with ADHD")


# ------------------------------------------------------------------ morning routine

def morning():
    d = Doc()
    p = d.page()
    header(d, p, "FREE PRINTABLE  /  ADHD MORNINGS", "My Morning Routine",
           "Same steps, same order. Fill it in on a calm evening and put it where you will see it.")
    y = M + 110
    d.text(p, M, y, "My five steps", "disp", 14, NAVY)
    d.text(p, W - M - 58, y, "MINUTES", "cond", 9, MUTED)
    hints = ["Feet on the floor: alarm across the room, light on", "Medication if you take it, and water",
             "Something easy to eat", "Wash, then the clothes you chose last night", "Shoes, bag, door"]
    for i, hint in enumerate(hints, 1):
        y += 40
        d.text(p, M, y, str(i), "disp", 18, GOLD)
        p.draw_line((M + 26, y + 1), (W - M - 74, y + 1), color=LINE, width=0.8)
        p.draw_line((W - M - 58, y + 1), (W - M, y + 1), color=LINE, width=0.8)
        d.text(p, M + 26, y + 12, "For example: " + hint[0].lower() + hint[1:], "ital", 8.8, MUTED)
    r = card(p, y + 30, 62)
    d.text(p, r.x0 + 16, r.y0 + 24, "I have to be there at ________", "semi", 11, INK)
    d.text(p, r.x0 + 200, r.y0 + 24, "Shoes on at ________", "semi", 11, INK)
    d.text(p, r.x0 + 345, r.y0 + 24, "Out of the door at ________", "semi", 11, INK)
    d.text(p, r.x0 + 16, r.y0 + 46, "Work backwards, and set one alarm for shoes and one for the door.", "reg", 9.5, MUTED)
    y = r.y1 + 32
    half = (W - 2 * M - 28) / 2
    x2 = M + half + 28
    d.text(p, M, y, "The night before", "disp", 13, NAVY)
    d.text(p, x2, y, "Bad-day version", "disp", 13, NAVY)
    d.text(p, x2, y + 15, "Two or three steps. It still counts.", "ital", 9, MUTED)
    yy = y + 6
    for s in ["Clothes in one pile, down to the socks", "Bag packed and by the door", "Keys and wallet with the bag",
              "Breakfast decided", "Tomorrow's leaving time written down", "Phone charging away from the bed"]:
        yy += 21
        tick(d, p, M, yy, s, 10)
    ly = y + 22
    for i in range(1, 4):
        ly += 32
        d.text(p, x2, ly, str(i), "disp", 13, GOLD)
        p.draw_line((x2 + 20, ly + 1), (W - M, ly + 1), color=LINE, width=0.8)
    footer(d, p, "/blog/adhd-morning-routine/", "adhd-morning-routine")
    save(d, "adhd-morning-routine.pdf", "ADHD Morning Routine (free printable)",
         "A one-page morning routine for adults with ADHD, with a bad-day version")


if __name__ == "__main__":
    morning()
    planner()
    bill_tracker()
    after_work()
    paralysis()
