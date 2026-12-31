#!/usr/bin/env python3
"""Write the free ADHD debt payoff spreadsheet to
assets/downloads/adhd-debt-payoff-workbook/ADHD-Debt-Payoff-Spreadsheet.xlsx.

    python3 make_debt_xlsx.py

Same sums as assets/debt-payoff.js: each month interest is added and rounded to
the cent, every debt gets its minimum, and what is left of the monthly total goes
to the first debt in the order that still has a balance. The total paid each month
stays the same, so a cleared debt's minimum rolls on to the next one. Keep the two
in step.

After writing, the file is passed through LibreOffice so that phone previews,
which do not calculate, show the totals.
"""

import os

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter as L
from openpyxl.worksheet.datavalidation import DataValidation

from make_budget_xlsx import (BODY, BOLD, CALC, FONT, INPUT, KEY_FILL, LINK, MONEY, NOTE, TITLE, WRAP, header, link,
                              recalculate)

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "downloads", "adhd-debt-payoff-workbook",
                   "ADHD-Debt-Payoff-Spreadsheet.xlsx")
N = 10          # debts
MONTHS = 120    # ten years
FIRST = 5       # first debt row on the Debts sheet
SMALL, HIGH = "Smallest balance first", "Highest interest first"
KEY = Font(name=FONT, size=11, bold=True)
UTM = "?utm_source=xlsx&utm_medium=sheet&utm_campaign=debt-payoff"


def start_sheet(wb):
    ws = wb.active
    ws.title = "Start here"
    ws.column_dimensions["A"].width = 96
    lines = [
        ("The ADHD Debt Payoff Spreadsheet", TITLE),
        ("Free from jmstruijk.com.", NOTE),
        ("", BODY),
        ("Once", BOLD),
        ("1. Debts: list every debt with its balance, yearly interest rate and minimum payment. Estimates are fine to start.", BODY),
        ("2. Put the minimum payment on every debt on autopay, if your account can cover it.", BODY),
        ("3. Enter what you can pay on top each month, even if it is zero, and choose an order.", BODY),
        ("4. Plan: see which debt to pay extra on now, and when each one clears.", BODY),
        ("", BODY),
        ("Once a month", BOLD),
        ("5. Type the new balances into Debts. The plan works itself out again from there.", BODY),
        ("6. Payment log: write down extra payments if you like seeing them add up. You can leave it empty.", BODY),
        ("", BODY),
        ("If you miss a month", BOLD),
        ("Nothing breaks. Enter today's balances and carry on from the new plan.", BODY),
        ("", BODY),
        ("The plan assumes fixed rates, a fixed minimum payment and no new borrowing. Your lender's figures are the real ones.", NOTE),
        ("If you cannot cover the minimums, or a creditor is threatening court action, get free debt advice first.", NOTE),
        ("Blue text is yours to change. Nothing in this file is sent anywhere. Not financial advice.", NOTE),
        ("", BODY),
    ]
    for i, (text, font) in enumerate(lines, start=1):
        c = ws.cell(row=i, column=1, value=text)
        c.font, c.alignment = font, WRAP
    link(ws, len(lines) + 1, "Free debt advice services by country: jmstruijk.com/resources",
         "https://jmstruijk.com/resources/" + UTM + "#money")
    link(ws, len(lines) + 2, "The version on paper: The ADHD Debt Payoff Workbook by J.M. Struijk",
         "https://jmstruijk.com/books/adhd-debt-payoff-workbook/" + UTM)
    link(ws, len(lines) + 3, "More free tools: jmstruijk.com/tools", "https://jmstruijk.com/tools/" + UTM)


def debts_sheet(wb):
    ws = wb.create_sheet("Debts")
    ws["A1"], ws["A1"].font = "Your debts", TITLE
    ws["A2"], ws["A2"].font = "Up to ten. Type the interest rate as a number, so 22.9 for 22.9%.", NOTE
    header(ws, 4, ["Debt", "Balance", "Interest % a year", "Minimum a month", "Order", "Sort key"],
           [34, 16, 18, 18, 10, 14])
    last = FIRST + N - 1
    for r in range(FIRST, last + 1):
        ws.cell(row=r, column=1).font = INPUT
        for col in (2, 3, 4):
            ws.cell(row=r, column=col).font = INPUT
            ws.cell(row=r, column=col).number_format = MONEY
        ws.cell(row=r, column=5, value='=IF(N(B%d)>0,RANK(F%d,F$%d:F$%d,1),"")' % (r, r, FIRST, last)).font = CALC
        ws.cell(row=r, column=6, value='=IF(N(B%d)>0,IF($B$19="%s",1000-N(C%d),B%d)+ROW()/1000000,1E+12+ROW())'
                                       % (r, HIGH, r, r)).font = NOTE
    ws.column_dimensions["F"].hidden = True
    positive = DataValidation(type="decimal", operator="greaterThanOrEqual", formula1="0", allow_blank=True,
                              error="Enter a number, without a currency symbol.", showErrorMessage=True)
    ws.add_data_validation(positive)
    positive.add("B%d:D%d" % (FIRST, last))
    positive.add("B18")
    ws["A16"], ws["B16"] = "Total owed", "=SUM(B%d:B%d)" % (FIRST, last)
    ws["A17"], ws["B17"] = "Minimums a month", '=SUMIF(B%d:B%d,">0",D%d:D%d)' % (FIRST, last, FIRST, last)
    ws["A18"] = "Extra a month, on top of the minimums"
    ws["A19"], ws["B19"] = "Which debt gets the extra", SMALL
    for r in (16, 17, 18, 19):
        ws.cell(row=r, column=1).font = BOLD
        ws.cell(row=r, column=1).alignment = WRAP
        ws.cell(row=r, column=2).font = INPUT if r > 17 else KEY
        ws.cell(row=r, column=2).number_format = MONEY
    order = DataValidation(type="list", formula1='"%s,%s"' % (SMALL, HIGH), allow_blank=False)
    ws.add_data_validation(order)
    order.add("B19")
    ws.freeze_panes = "A5"


def workings_sheet(wb):
    ws = wb.create_sheet("Workings")
    ws["A1"], ws["A1"].font = "Workings: nothing to fill in here", BOLD
    last = FIRST + N - 1
    owed, mins, extra, end = 2, 2 + N, 2 + 2 * N, 2 + 3 * N
    pool, interest, total = 2 + 4 * N, 3 + 4 * N, 4 + 4 * N
    for r, label in ((2, "Debt"), (3, "Starting balance"), (4, "Interest a month"), (5, "Minimum")):
        ws.cell(row=r, column=1, value=label)
    ws.cell(row=6, column=1, value="Month")
    for i in range(N):
        c = L(owed + i)
        pick = "INDEX(Debts!$%s$%d:$%s$%d,MATCH(%d,Debts!$E$%d:$E$%d,0))"
        ws["%s2" % c] = '=IFERROR(%s&"","")' % (pick % ("A", FIRST, "A", last, i + 1, FIRST, last))
        ws["%s3" % c] = "=IFERROR(%s,0)" % (pick % ("B", FIRST, "B", last, i + 1, FIRST, last))
        ws["%s4" % c] = "=IFERROR(N(%s)/1200,0)" % (pick % ("C", FIRST, "C", last, i + 1, FIRST, last))
        ws["%s5" % c] = "=IFERROR(N(%s),0)" % (pick % ("D", FIRST, "D", last, i + 1, FIRST, last))
        for start, label in ((owed, "Owed"), (mins, "Minimum paid"), (extra, "Extra paid"), (end, "Left")):
            ws.cell(row=6, column=start + i, value="%s %d" % (label, i + 1))
        ws.cell(row=7, column=end + i, value="=%s3" % c)
    for col, label in ((pool, "Extra available"), (interest, "Interest"), (total, "Total left")):
        ws.cell(row=6, column=col, value=label)
    ws.cell(row=7, column=1, value=0)
    ws.cell(row=7, column=total, value="=SUM(%s7:%s7)" % (L(end), L(end + N - 1)))
    budget = "(Debts!$B$17+N(Debts!$B$18))"
    for m in range(1, MONTHS + 1):
        r = 7 + m
        ws.cell(row=r, column=1, value=m)
        for i in range(N):
            o, mn, x, e, src = (L(owed + i), L(mins + i), L(extra + i), L(end + i), L(owed + i))
            ws["%s%d" % (o, r)] = "=ROUND(%s%d*(1+%s$4),2)" % (e, r - 1, src)
            ws["%s%d" % (mn, r)] = "=MIN(%s%d,%s$5)" % (o, r, src)
            before = "-SUM($%s%d:%s%d)" % (L(extra), r, L(extra + i - 1), r) if i else ""
            ws["%s%d" % (x, r)] = "=MAX(0,MIN(%s%d-%s%d,$%s%d%s))" % (o, r, mn, r, L(pool), r, before)
            ws["%s%d" % (e, r)] = "=ROUND(%s%d-%s%d-%s%d,2)" % (o, r, mn, r, x, r)
        # Written out cell by cell: LibreOffice stored a wrong total for SUM() here on its first pass.
        ws.cell(row=r, column=pool, value="=%s-(%s)" % (budget, "+".join("%s%d" % (L(mins + i), r) for i in range(N))))
        ws.cell(row=r, column=interest, value="=ROUND(SUM(%s%d:%s%d)-SUM(%s%d:%s%d),2)"
                % (L(owed), r, L(owed + N - 1), r, L(end), r - 1, L(end + N - 1), r - 1))
        ws.cell(row=r, column=total, value="=ROUND(SUM(%s%d:%s%d),2)" % (L(end), r, L(end + N - 1), r))
    ws.freeze_panes = "B7"
    return {"end": end, "interest": L(interest), "total": L(total), "owed": owed}


def plan_sheet(wb, w):
    ws = wb.create_sheet("Plan", 2)
    for col, width in zip("ABCDE", (34, 18, 20, 4, 44)):
        ws.column_dimensions[col].width = width
    ws["A1"], ws["A1"].font = "Your plan", TITLE
    a, z = 8, 7 + MONTHS
    months = "MATCH(0,Workings!%s%d:%s%d,0)" % (w["total"], a, w["total"], z)
    rows = [
        (3, "Pay the extra on this one now", '=IF(Debts!B16=0,"Enter your debts first",Workings!%s2)' % L(w["owed"])),
        (4, "Total to pay each month", "=Debts!B17+N(Debts!B18)"),
        (5, "Months until debt free", '=IF(Debts!B16=0,"",IFERROR(%s,"Over 10 years"))' % months),
        (6, "Interest you will pay by then",
         '=IF(ISNUMBER(B5),SUM(Workings!%s%d:%s%d),"")' % (w["interest"], a, w["interest"], z)),
    ]
    for r, label, formula in rows:
        ws.cell(row=r, column=1, value=label).font = BOLD
        c = ws.cell(row=r, column=2, value=formula)
        c.font, c.fill = KEY, KEY_FILL
        c.number_format = "0" if r == 5 else MONEY
    ws["E5"], ws["E5"].font = ('=IF(B5="Over 10 years","At this monthly total the debts last more than ten years, or keep '
                               'growing. Free debt advice can help.","")'), NOTE
    ws["E5"].alignment = WRAP
    header(ws, 8, ["The order", "Balance now", "Cleared in month"], [34, 18, 20])
    for i in range(N):
        r, src, e = 9 + i, L(w["owed"] + i), L(w["end"] + i)
        ws.cell(row=r, column=1, value='=Workings!%s2&""' % src).font = LINK
        c = ws.cell(row=r, column=2, value='=IF(Workings!%s3>0,Workings!%s3,"")' % (src, src))
        c.font, c.number_format = LINK, MONEY
        ws.cell(row=r, column=3, value='=IF(Workings!%s3>0,IFERROR(MATCH(0,Workings!%s%d:%s%d,0),"Over 10 years"),"")'
                                       % (src, e, a, e, z)).font = CALC
    header(ws, 21, ["Month", "Total still owed"], [34, 18])
    for m in range(1, MONTHS + 1):
        r = 21 + m
        ws.cell(row=r, column=1, value='=IF(OR(Debts!$B$16=0,Workings!%s%d=0),"",%d)' % (w["total"], 6 + m, m)).font = CALC
        c = ws.cell(row=r, column=2, value='=IF(A%d="","",Workings!%s%d)' % (r, w["total"], 7 + m))
        c.font, c.number_format = LINK, MONEY


def log_sheet(wb):
    ws = wb.create_sheet("Payment log", 3)
    ws["A1"], ws["A1"].font = "Payment log", TITLE
    ws["A2"], ws["A2"].font = "Optional. Extra payments only, whenever one happens.", NOTE
    header(ws, 4, ["Date", "Debt", "Extra paid", "Note"], [16, 34, 16, 44])
    for r in range(5, 105):
        for col in (1, 2, 4):
            ws.cell(row=r, column=col).font = BODY
        c = ws.cell(row=r, column=3)
        c.font, c.number_format = INPUT, MONEY
    ws["F4"], ws["F5"] = "Extra paid so far", "=SUM(C5:C104)"
    ws["F4"].font, ws["F5"].font, ws["F5"].number_format, ws["F5"].fill = BOLD, KEY, MONEY, KEY_FILL
    ws.column_dimensions["F"].width = 20
    ws.freeze_panes = "A5"


def build(path, debts=(), extra=None, method=SMALL):
    wb = Workbook()
    start_sheet(wb)
    debts_sheet(wb)
    w = workings_sheet(wb)
    plan_sheet(wb, w)
    log_sheet(wb)
    ws = wb["Debts"]
    for i, row in enumerate(debts):
        for col, value in enumerate(row, start=1):
            ws.cell(row=FIRST + i, column=col, value=value)
    ws["B18"], ws["B19"] = extra, method
    wb.active = 0
    os.makedirs(os.path.dirname(path), exist_ok=True)
    wb.save(path)
    recalculate(path)


if __name__ == "__main__":
    build(OUT)
    print("wrote", OUT)
