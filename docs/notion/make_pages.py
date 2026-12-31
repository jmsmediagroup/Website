#!/usr/bin/env python3
"""Write the Notion page sources (Markdown) that are imported into the Notion account.

    python3 docs/notion/make_pages.py

budget.md is written by hand. The other pages reuse the site's own content.
"""
import html
import os
import re

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
FREQ = {"daily": "Every cleaning day", "weekly": "Once a week", "monthly": "Once a month"}


def link(path, name):
    return "https://jmstruijk.com%s?utm_source=notion&utm_medium=template&utm_campaign=%s" % (path, name)


def write(filename, text):
    with open(os.path.join(HERE, filename), "w") as f:
        f.write(text.strip() + "\n")


def cleaning():
    rooms = yaml.safe_load(open(os.path.join(ROOT, "content", "cleaning.yaml")))
    rows, minimum, steps = [], [], []
    for room in rooms:
        steps.append("### %s\n" % room["name"])
        for t in room["tasks"]:
            rows.append("| %s | %s | %s | %s | %s | No |" % (
                t["name"], room["name"], "Twice a week" if t.get("times") == 2 else FREQ[t["freq"]], t["minutes"], t["steps"][0]))
            if t.get("min"):
                minimum.append("- [ ] **%s:** %s" % (t["name"], t["min"]))
            steps.append("**%s**\n" % t["name"])
            steps.append("\n".join("- [ ] %s" % s for s in t["steps"]) + "\n")
    c = "cleaning-checklist"
    write("ADHD Cleaning Checklist.md", """
# ADHD Cleaning Checklist

Cleaning is hard to start because every job hides a small planning job: what to do, in what order, with what. This list does that part for you. Every job comes with a first step small enough to begin without thinking.

1. **Delete the rooms and jobs you don't need.** Leave out anything that already looks after itself, or that someone else does.
2. **Pick one job a day** from the list and do its first step.
3. **Tick it when it is done.** When a new week starts, untick everything. Missed jobs do not pile up; they come round again.

## The jobs

| Job | Room | How often | Minutes | First step | Done |
| --- | --- | --- | --- | --- | --- |
%s

## On a bad week, only this

The aim is clean dishes for the next meal, the rubbish out, a usable toilet and something clean to wear. Switching to this list is part of the plan.

%s

---

## Every job, step by step

%s

---

Free from [jmstruijk.com](%s). The online version turns these jobs into a weekly schedule that fits the days and minutes you have.

- [The ADHD Planner](%s)
- [ADHD task paralysis](%s)
""" % ("\n".join(rows), "\n".join(minimum), "\n".join(steps), link("/tools/adhd-cleaning-checklist/", c),
       link("/tools/adhd-planner/", c), link("/blog/adhd-task-paralysis/", c)))


def dopamine():
    page = open(os.path.join(ROOT, "tools", "dopamine-menu", "index.html")).read()
    js = open(os.path.join(ROOT, "assets", "dopamine-menu.js")).read()
    courses = re.findall(r"name: '(\w+)', blurb: '([^']+)',\s*examples: \[(.*?)\]", js, re.S)
    rows = ["| %s | %s |" % (item, name) for name, _, ex in courses for item in re.findall(r"'([^']+)'", ex)]
    ideas = []
    for title, items in re.findall(r"<h3[^>]*>((?:Starter|Main|Side|Dessert|Special) ideas[^<]*)</h3>\s*<ul[^>]*>(.*?)</ul>", page, re.S):
        found = [html.unescape(re.sub(r"<[^>]+>", "", i)).strip() for i in re.findall(r"<li>(.*?)</li>", items, re.S)]
        ideas.append("### %s\n\n%s\n" % (html.unescape(title), "\n".join("- %s" % i for i in found)))
    assert len(courses) == 5 and len(ideas) == 5, (len(courses), len(ideas))
    c = "dopamine-menu"
    write("Dopamine Menu Template.md", """
# Dopamine Menu Template

A dopamine menu is a list of things you enjoy, written in advance and set out like a restaurant menu, so that when you are bored, stuck or about to scroll for an hour, you pick from the list instead of deciding from scratch.

1. **Swap the examples for your own.** Keep the things that actually work for you, not the ones you think ought to.
2. **Make each one concrete.** "Music" is vague. "Put on the playlist called Monday" is something you can do without thinking.
3. **Keep it short.** Five or six in each course is plenty.

## The five courses

%s

## My menu

| On the menu | Course |
| --- | --- |
%s

---

## Ideas to borrow

Take what fits, and skip anything that doesn't suit your body, your budget or your home.

%s

---

Free from [jmstruijk.com](%s). The online version picks something for you when you can't choose.

A dopamine menu is a planning trick, not a treatment. If nothing on the list feels good any more, and that has gone on for weeks, talk to a doctor. If you are having thoughts of ending your life, get help now: call or text 988 in the US, call Samaritans on 116 123 in the UK and Ireland, or see the [crisis lines for other countries](https://jmstruijk.com/resources/#crisis).
""" % ("\n".join("- **%s:** %s" % (n, b) for n, b, _ in courses), "\n".join(rows), "\n".join(ideas),
       link("/tools/dopamine-menu/", c)))


def meals():
    js = open(os.path.join(ROOT, "assets", "meal-planner.js")).read()
    start = js.index("const EXAMPLES")
    block = js[start:js.index("];", start)]
    ex = re.findall(r"\['([^']+)', '([^']+)', '([^']+)'\]", block)
    slot = {"dinner": "Dinner", "any": "Any meal", "breakfast": "Breakfast"}
    rows = ["| %s | %s | %s |" % (n, i, slot[s]) for n, i, s in ex] + ["| Toast and eggs | bread, eggs | Backup |"]
    week = ["Pasta with pesto and peas", "Rice bowl with a fried egg", "Baked potato with beans and cheese", "Chicken wraps",
            "Soup and bread", "Toast and eggs (backup night)", "Pasta with pesto and peas"]
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    need = {n: i for n, i, _ in ex}
    need["Toast and eggs"] = "bread, eggs"
    shop = []
    for meal in week:
        for item in need[meal.replace(" (backup night)", "")].split(", "):
            if item not in shop:
                shop.append(item)
    c = "meal-planner"
    write("ADHD Meal Planner.md", """
# ADHD Meal Planner

Most meal plans fail on decisions: a new recipe, a new shop, and the same question every evening. This one starts from the meals you already eat, so dinner is decided once a week instead of every night.

> The meals below are examples. Type over them with your own.

1. **List your default meals.** Five or six you already eat and can make when tired, with what you need to buy for each.
2. **Fill the week.** The meals go round on a rotation. Change any day that does not suit you.
3. **Take the list shopping.** Tick off what you already have; the rest is the shop.

## Default meals

Meals you already eat, not meals you think you should. Leave out things you always have, like salt and oil. The backup meal is the thing you can make when cooking is not going to happen.

| Meal | What to buy | When |
| --- | --- | --- |
%s

## The week

| Day | Dinner |
| --- | --- |
%s

## Grocery list

Everything for the week above, including the backup meal, so it is there when you need it.

%s

**Things you buy every week anyway**

- [ ] 
- [ ] 

Next week, the same meals in the same order are usually fine. Untick the list and swap one meal out when you get bored of it.

---

Free from [jmstruijk.com](%s). The online version fills the week and writes the grocery list for you.

- [ADHD meal paralysis and forgetting to eat](%s)
""" % ("\n".join(rows), "\n".join("| %s | %s |" % p for p in zip(days, week)), "\n".join("- [ ] %s" % s for s in shop),
       link("/tools/adhd-meal-planner/", c), link("/blog/adhd-meal-paralysis-forgetting-to-eat/", c)))


def planner():
    hours = ["%d:00" % h for h in range(7, 23)]
    c = "adhd-planner"
    write("ADHD Planner.md", """
# ADHD Planner

A daily and weekly planner with very few boxes. Each day has three things that matter, one line for what you are doing right now, the day laid out hour by hour, and a place to empty your head into.

1. **Put the fixed things in first:** appointments, travel and getting ready go in their hours.
2. **Pick three things for today** and give each one an hour. Anything else goes in the brain dump.
3. **Write what you are doing now.** When something pulls you away, that line tells you what to come back to.

# Today

## Doing now

> One thing, the one in front of you.

## Today's top three

Three things that would make today count. If you want to add a fourth, put it in the brain dump.

- [ ] First
- [ ] Second
- [ ] Third

## Hour by hour

| Time | What |
| --- | --- |
%s

## Brain dump

Errands, ideas, worries, the thing you just remembered. Write it here and go back to what you were doing.

- 

**Starting a new day:** move anything you didn't tick into the brain dump, clear the hours, and choose three again.

---

# This week

## Three things that matter this week

Not a to-do list. The three things you would be glad to have done by the end of the week.

- [ ] First
- [ ] Second
- [ ] Third

## Fixed appointments

Only things with a time attached: appointments, calls, school runs, travel.

| Day | Time and what |
| --- | --- |
%s

## Weekly reset

Ten minutes at the end of the week. Short answers are fine.

**What worked**

- 

**What slipped** (no blame, just what happened)

- 

**One thing to change next week**

- 

---

Free from [jmstruijk.com](%s). The online version shows the time left in your day while you work, and there is a printable one too.

- [ADHD time blindness](%s)

This planner is a planning aid. It does not test for ADHD or diagnose anything.
""" % ("\n".join("| %s | |" % h for h in hours),
       "\n".join("| %s | |" % d for d in ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]),
       link("/tools/adhd-planner/", c), link("/blog/adhd-time-blindness/", c)))


for make in (cleaning, dopamine, meals, planner):
    make()
