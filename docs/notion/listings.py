"""Texts for the Notion Marketplace listings (names may not contain the word "template"; brief max 280)."""
END = "\n\nThis is a planning aid. It does not test for ADHD or diagnose anything. More free tools and articles are at [jmstruijk.com](https://jmstruijk.com/tools/?utm_source=notion&utm_medium=marketplace)."
L = {
"budget": ("ADHD Budget Planner", "A budget with few decisions in it. List your bills and their due days, fill in three flexible categories, and get one number to check each week: what you can spend. Miss a week and nothing breaks.",
"""Many budgets ask for dozens of categories and daily tracking. This one asks for an hour to set up and ten minutes a week.

## What is inside

- **Bills:** each bill with its monthly amount, the day it is due, and whether it is on autopay
- **Money map:** one row for the month. It adds up your bills and works out your weekly money and what is left over
- **Weekly check-in:** type what you spent, and it shows the difference from your weekly money
- **ADHD tax log:** late fees, forgotten subscriptions, impulse buys and replacements, so you can see what they add up to

## How to use it

1. Duplicate the page and type over the example numbers. Any currency works.
2. Fill in your bills and your money map once.
3. Do the weekly check-in when you remember. The weeks are numbered, not dated, so you can start again at the next row."""),
"cleaning": ("ADHD Cleaning Checklist", "A cleaning list for people who find it hard to start. Every job has a room, how often it needs doing, how many minutes it takes and a first step small enough to begin without thinking. Includes a short list for bad weeks.",
"""Cleaning is hard to start because every job hides a small planning job: what to do, in what order, with what. This list does that part for you.

## What is inside

- **The jobs:** a database with the room, how often, minutes, first step and a tick box for each job
- **On a bad week, only this:** the short version, for weeks when the full list is not going to happen
- **Every job, step by step:** each job broken into small steps you can tick

## How to use it

1. Duplicate the page and delete the rooms and jobs you don't need.
2. Pick one job a day and do its first step.
3. When a new week starts, untick everything. Missed jobs do not pile up; they come round again."""),
"dopamine": ("Dopamine Menu", "A list of things you enjoy, written in advance and set out like a restaurant menu. When you are bored, stuck or about to scroll for an hour, pick from the board instead of deciding from scratch.",
"""A dopamine menu is a list of things you enjoy, sorted by how much time they take, ready for the moment you can't think of anything.

## What is inside

- **My menu:** a board with five courses. Starters take five minutes or less, mains are longer, sides go with a boring task, desserts are easy to overdo, and specials are for now and then
- **Ideas to borrow:** lists of ideas for every course

## How to use it

1. Duplicate the page and swap the example cards for your own.
2. Make each one concrete. "Put on the playlist called Monday" is easier to do than "music".
3. Keep it to five or six cards in each course, and write the limit into the desserts."""),
"meal": ("ADHD Meal Planner", "A meal planner that starts from the meals you already eat. List five or six default meals, let them fill the week, and shop from one list. There is a backup meal for the evening when cooking is not going to happen.",
"""Most meal plans fail on decisions: a new recipe, a new shop, and the same question every evening. With this one, dinner is decided once a week.

## What is inside

- **Default meals:** meals you can make when tired, with what to buy for each, plus a backup meal
- **The week:** one dinner a day, on a rotation
- **Grocery list:** a tick list for the whole week, with room for the things you always buy

## How to use it

1. Duplicate the page and type over the example meals with your own.
2. Fill the week and change any day that does not suit you.
3. Tick off what you already have. The rest is the shop.

Next week, untick the list and use it again."""),
"planner": ("ADHD Daily and Weekly Planner", "A planner with very few boxes: three things that matter today, one line for what you are doing right now, the day hour by hour, and a place to empty your head into. The week gets the same treatment.",
"""This planner keeps only the few boxes that help you start, and get back on track when something pulls you away.

## What is inside

- **Doing now:** one line that tells you what to come back to
- **Today's top three:** three things that would make today count
- **Hour by hour:** 7:00 to 22:00
- **Brain dump:** errands, ideas and worries, so you can carry on
- **This week:** three things that matter, fixed appointments and a ten-minute weekly reset

## How to use it

1. Duplicate the page and put the fixed things in first.
2. Pick three things for today and give each one an hour.
3. For a new day, move what is left to the brain dump, clear the hours and choose three again."""),
}
for k, (n, b, f) in L.items():
    assert "template" not in n.lower() and len(b) <= 280, (k, len(b))
    assert not any(c in b + f + END for c in "\u2013\u2014"), k
if __name__ == "__main__":
    import json
    print(json.dumps({k: {"n": n, "b": b, "f": f + END} for k, (n, b, f) in L.items()}))
