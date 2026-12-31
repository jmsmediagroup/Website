# Pinterest (@jmstruijkauthor)

`pins.py` holds the 24 pins with their Pinterest title, description, link and board. `make_pins.py` renders them to `pins/`.

- Published 2026-12-31: 01, 02, 03, 04, 06 (one per board, five boards).
- Scheduled on 2026-12-31, all at 12:00: 05 (2 Jan), 07 (5), 08 (7), 09 (9), 10 (12), 11 (14), 12 (16), 13 (19), 14 (21), 15 (23 Jan 2027).
- From 2026-12-31 Johan has ChatGPT make and post the pins. Claude makes and schedules no more. The 10 scheduled ones stay; 16 to 24 are finished pictures ChatGPT can use.
- Pinterest takes at most 10 scheduled pins, up to 30 days ahead.
- Later, new pins can publish themselves from an RSS feed on the site (Settings > Bulk create Pins); that needs the site claim confirmed.
- Every pin is marked "AI-Modified" on Pinterest, because the design and wording were partly made with AI.
- Pins link to pages, never to PDFs. The `p:domain_verify` tag in `seo_head` (build.py) claims the site; keep it.
