#!/usr/bin/env python3
"""Write the free biweekly budget spreadsheet to
assets/downloads/adhd-budget-planner/Biweekly-Budget-Template.xlsx.

    python3 make_paycheck_xlsx.py

Same sums as assets/paycheck-budget.js: a bill belongs to the paycheck that arrives
on or before its due day, and what a later paycheck is short is kept back from the
ones before it. Keep the two in step.
"""

import os

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter as L

from make_budget_xlsx import (BODY, BOLD, CALC, FONT, HEAD_FILL, INPUT, KEY_FILL, LINK, MONEY, NOTE, TITLE, WRAP,
                              header, link, recalculate)

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "downloads", "adhd-budget-planner",
                   "Biweekly-Budget-Template.xlsx")
BILLS, CHECKS, FIRST = 20, 13, 12     # rows, paychecks, first bill row on Setup
DATE = "d mmm yyyy"
KEY = Font(name=FONT, size=11, bold=True)
UTM = "?utm_source=xlsx&utm_medium=sheet&utm_campaign=biweekly-budget"


def setup_sheet(wb):
    ws = wb.active
    ws.title = "Setup"
    ws["A1"], ws["A1"].font = "Biweekly Budget Template", TITLE
    ws["A2"], ws["A2"].font = "Fill in the blue cells, then open the Plan sheet. Not financial advice.", NOTE
    for r, label, value, fmt in ((4, "One paycheck, after tax", None, MONEY), (5, "Your most recent payday", None, DATE),
                                 (6, "Days between paydays (14, or 7)", 14, "0"),
                                 (7, "Set aside from each paycheck", None, MONEY)):
        ws.cell(row=r, column=1, value=label).font = BOLD
        c = ws.cell(row=r, column=2, value=value)
        c.font, c.number_format = INPUT, fmt
    ws["A8"], ws["A8"].font, ws["A8"].alignment = (
        "Paid on the 1st and 15th? Type your own paydays over the dates in row 4 of the Plan sheet.", NOTE, WRAP)
    header(ws, FIRST - 1, ["Bill", "Per month", "Due day (1-31)"], [44, 18, 18])
    for r in range(FIRST, FIRST + BILLS):
        for col in (1, 2, 3):
            ws.cell(row=r, column=col).font = INPUT
        ws.cell(row=r, column=2).number_format = MONEY
    end = FIRST + BILLS + 1
    link(ws, end, "Easier to use on your phone: the online version, which moves the dates for you",
         "https://jmstruijk.com/tools/biweekly-budget-template/" + UTM)
    link(ws, end + 1, "The version on paper: The ADHD Budget Planner by J.M. Struijk",
         "https://jmstruijk.com/books/adhd-budget-planner/" + UTM)
    link(ws, end + 2, "More free tools: jmstruijk.com/tools", "https://jmstruijk.com/tools/" + UTM)


def plan_sheet(wb):
    ws = wb.create_sheet("Plan")
    ws["A1"], ws["A1"].font = "Which paycheck pays what", TITLE
    ws["A2"], ws["A2"].font = "Each column is one paycheck. A bill due on payday comes out of that paycheck.", NOTE
    ws.column_dimensions["A"].width = 34
    a, z = 7, 6 + BILLS
    total, aside, keep, free, short = z + 1, z + 2, z + 3, z + 4, z + 5
    for r, label in ((4, "Payday"), (5, "Has to last until"), (6, "Bills"), (total, "Bills from this paycheck"),
                     (aside, "Set aside"), (keep, "Keep back for the next paycheck"), (free, "Yours to spend"),
                     (short, "Short, needs earlier pay")):
        ws.cell(row=r, column=1, value=label).font = BOLD
    for i in range(CHECKS):
        c, n = L(2 + i), L(3 + i)
        ws.column_dimensions[c].width = 14
        ws["%s4" % c] = ("=IF(Setup!B5=\"\",\"\",Setup!B5)" if i == 0 else "=IF(%s4=\"\",\"\",%s4+Setup!$B$6)" % (L(1 + i), L(1 + i)))
        ws["%s5" % c] = "=IF(%s4=\"\",\"\",%s)" % (c, "%s4" % n if i < CHECKS - 1 else "%s4+Setup!$B$6" % c)
        for r, font in ((4, KEY), (5, CALC)):
            ws["%s%d" % (c, r)].font, ws["%s%d" % (c, r)].number_format = font, DATE
            ws["%s%d" % (c, r)].fill = HEAD_FILL
        for b in range(BILLS):
            s = FIRST + b
            due = ["DATE(YEAR(%s$4),MONTH(%s$4)+%d,MIN(Setup!$C%d,DAY(DATE(YEAR(%s$4),MONTH(%s$4)+%d,0))))"
                   % (c, c, k, s, c, c, k + 1) for k in (0, 1)]
            hits = "+".join("IF(AND(%s>=%s$4,%s<%s$5),1,0)" % (d, c, d, c) for d in due)
            cell = ws["%s%d" % (c, a + b)]
            cell.value = "=IF(OR(%s$4=\"\",N(Setup!$B%d)=0,N(Setup!$C%d)<1),0,Setup!$B%d*(%s))" % (c, s, s, s, hits)
            cell.font, cell.number_format = LINK, MONEY
        ws["%s%d" % (c, total)] = "=" + "+".join("%s%d" % (c, r) for r in range(a, z + 1))
        ws["%s%d" % (c, aside)] = "=N(Setup!$B$7)"
        ws["%s%d" % (c, keep)] = "=%s%d" % (n, short) if i < CHECKS - 1 else 0
        out = "%s%d+%s%d+%s%d" % (c, total, c, aside, c, keep)
        ws["%s%d" % (c, free)] = "=MAX(0,N(Setup!$B$4)-(%s))" % out
        ws["%s%d" % (c, short)] = "=MAX(0,%s-N(Setup!$B$4))" % out
        for r in range(total, short + 1):
            ws["%s%d" % (c, r)].font, ws["%s%d" % (c, r)].number_format = KEY if r == free else CALC, MONEY
        ws["%s%d" % (c, free)].fill = KEY_FILL
    for b in range(BILLS):
        ws.cell(row=a + b, column=1, value='=Setup!A%d&""' % (FIRST + b)).font = BODY
    ws.freeze_panes = "B6"


def build(path, pay=None, payday=None, every=14, aside=None, bills=()):
    wb = Workbook()
    setup_sheet(wb)
    plan_sheet(wb)
    ws = wb["Setup"]
    ws["B4"], ws["B5"], ws["B6"], ws["B7"] = pay, payday, every, aside
    for i, row in enumerate(bills):
        for col, value in enumerate(row, start=1):
            ws.cell(row=FIRST + i, column=col, value=value)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    wb.save(path)
    recalculate(path)


if __name__ == "__main__":
    build(OUT)
    print("wrote", OUT)
