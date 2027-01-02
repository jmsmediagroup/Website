# Notion templates

Five free templates in the J.M. Struijk Notion workspace, published to the web on 2026-12-31 with
"Duplicate as template" on and search engine indexing off (so they do not compete with the site).

| Template | Public link |
| --- | --- |
| ADHD Budget Template | https://jmstruijk.notion.site/ADHD-Budget-Template-44799721246f80b58086fe6e38de3fd9 |
| ADHD Cleaning Checklist | https://jmstruijk.notion.site/ADHD-Cleaning-Checklist-44799721246f80f7b628fdb7d6edf337 |
| Dopamine Menu Template | https://jmstruijk.notion.site/Dopamine-Menu-Template-44799721246f80469540feacc9fd49c2 |
| ADHD Meal Planner | https://jmstruijk.notion.site/ADHD-Meal-Planner-44799721246f80e8a911d894ca3f8285 |
| ADHD Planner | https://jmstruijk.notion.site/ADHD-Planner-44799721246f800db37bd68a54087b0f |

- `make_pages.py` writes the Markdown from the site's own content; `budget.md` is written by hand.
- Each page is pasted into Notion as Markdown. Cleaning jobs, the dopamine menu and the budget tables were then
  turned into databases by hand, so later changes are made in Notion, not by pasting again.
- Empty to-dos paste as a literal "[ ]" and have to be cleared by hand.
- Links to the site carry `utm_source=notion&utm_medium=template`.
- Submitted to the Notion Marketplace on 2026-12-31 (free, creator profile J.M. Struijk): ADHD Budget Planner, ADHD Cleaning
  Checklist, Dopamine Menu, ADHD Meal Planner, ADHD Daily and Weekly Planner. Status is at app.notion.com/profile/templates and
  Notion emails on approval; it publishes no review time. Texts are in `listings.py`, pictures in `images/`.
- The workspace address changed from ossified-gong-078 to jmstruijk.notion.site on 2026-12-31.
- Biweekly budget and debt payoff were left out: Notion handles the sums badly.

## On the site (2027-01-02)

All five templates are shown at https://jmstruijk.com/adhd-notion-templates/ (`NOTION_TEMPLATES` in `build.py`, pictures in `assets/images/notion/`). When a template is added, renamed or moved in Notion, update that list too.
