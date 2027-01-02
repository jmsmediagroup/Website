# jmstruijk.com

A hand-built static site about ADHD and autism: `build.py` renders `content/` into the
committed HTML at the repo root, and the repo root is what gets served.

- Host: Cloudflare Workers (`worker.js`, `wrangler.jsonc`), since 2026-11-18. Deploy with
  `npx wrangler deploy` from this directory. Netlify hosted it until 2026-11-18; that project is
  deleted and its config is out of the repo.
- DNS: Cloudflare (zone `jmstruijk.com`, account Jstruijk@me.com). Namecheap is registrar only,
  and the nameservers are `macy.ns.cloudflare.com` and `nico.ns.cloudflare.com`. Do not remove the
  `google-site-verification` TXT record: the Search Console property is verified through it.
- The site is published whole, so source and private working material must never be served.
  `.assetsignore` keeps `.git`, `docs/`, `content/`, `templates/`, `netlify/` and the `.py` files
  out of the Worker's asset store, and `PRIVATE` in `worker.js` refuses the same paths at request
  time in case something new slips past the list. Check both when adding a directory.
- `/api/visit` (in `worker.js`, formerly a Netlify function) logs a line for each arrival and departure
  (path only, country, device details; no IP, city or query string). Worker logs are OFF (owner's
  decision, kept off for cost), so these lines are only visible during a live `npx wrangler tail`.
- Email sign-up (since 2026-12-21): the forms post straight from the visitor's browser to the public
  endpoint of MailerLite's embedded form "Lead Magnet" (account 2355039, form 187741124946823019), as
  MailerLite's own embed code does; no API key anywhere. That form adds people to the JMStruijk Readers
  group with double opt-in, and joining the group starts the "JMStruijk.com ADHD Survival Kit"
  automation. Change group or opt-in in the form's settings in MailerLite, not in code. Do not move
  this back into the Worker: MailerLite answers 403 to requests from Workers. The old `/api/subscribe`
  endpoint is gone. Never let an email address end up in a URL: GA4 and the beacon would record it.
- One address per page: `worker.js` sends www and plain http to `https://jmstruijk.com` in a single
  301, and the workers.dev subdomain is off so the site has no second indexable copy.
- PDFs are extras, pages come first (owner's wish, 2026-12-31: visitors should land on the site, not on a file). `worker.js`
  (`PDF_PAGE`, `pdfPage`) sends a `rel=canonical` header with every PDF naming its page; worksheets default to
  `/books/<slug>/`, which shows them in a "Free printable worksheets" box. Add new non-book PDFs to `PDF_PAGE`.
- Cache and security headers are set in `worker.js` (`cacheControl`), carried over from the old
  `netlify.toml`: HTML always revalidates, fingerprinted fonts are immutable for a year, pictures
  and downloads are cached hard.

## Sharing and embeds (since 2026-12-21)

- `add_share_panels` in build.py puts a share panel above the `<p class="disclaimer">` of every page that has one: plain share
  links (no third-party scripts), copy link, the phone's share sheet, a ready-made HTML link and an APA citation. Tools also get
  an embed code, printable tools and worksheet pages a free-to-print-and-share note. The point is to earn links over time.
- Eight pages have their own tall Pinterest picture (`PIN_TEXT` in build.py, files in `assets/pins/`): the panel shows it with a
  "Save to Pinterest" link in place of the plain Pinterest button. Never load Pinterest's own button script; the privacy page says nothing loads from there.
- `embed_page` writes `/embed/<tool>/` for every `/tools/<tool>/` page: same page minus site header, footer, GA, explainer and
  book ads, `noindex`. `worker.js` lets only `/embed/` be framed (`frame-ancestors *`); everything else stays SAMEORIGIN.
  The privacy page describes both; change it with them.
- `site.css` is inlined into every page. Check its braces balance after editing: an unclosed `@media print {` once hid the
  screen styles of every tool added after it.

## Brain dump tool and Notion page (since 2027-01-02)

- `/tools/brain-dump-template/` (`templates/brain-dump.html`, `assets/brain-dump.js`, `render_brain_dump`): list, sort, three for
  today, blank or filled print sheet. Data stays in localStorage (`brain-dump`). The page says no study of brain dumps in people
  with ADHD was found; keep that unless one turns up.
- `/adhd-notion-templates/` (`NOTION_TEMPLATES` in build.py) shows the five free Notion templates. The matching tool pages link to
  it by anchor from a "Is there a Notion version?" question. If a template's Notion address changes, change it there.

## Adding or changing content

- Articles are `content/posts/NN-name.md`; the number prefix sets the running order, the `slug`
  sets the URL (`/blog/<slug>/`). Copy the front matter of a recent post such as
  `42-autistic-burnout.md`. Body structure the build relies on: an opening answer paragraph,
  `## Key takeaways` (becomes the summary box), topic H2s, `## Sources`, and `## Common questions`
  with `###` questions (becomes the FAQPage schema).
- `about:` only accepts keys from `ENTITIES` in `build.py` (each is a checked Wikipedia article);
  the build fails on anything else. `book:` must be a slug in `content/books/`, `related:` existing
  post slugs. Glossary `see:` links in `content/glossary.yaml` must point at pages that exist, so
  add them in the same change as the page.
- Tools follow a pattern: a template, `assets/*.js`, a render function and the `TOOLS` list in
  `build.py`.
- Release: `python3 build.py` (it link-checks every page and inlines `assets/site.css` into
  every page, so a CSS change rewrites all HTML), `npx wrangler deploy`, check the pages return
  200 (new pages can 404 for ~20 s after a deploy), then `python3 indexnow.py /blog/<slug>/ ...`
  and request indexing in Search Console. Commit the source and the built HTML together.

## Writing rules

- This is a YMYL health site. Every factual claim comes from a source actually read: NHS, NICE,
  National Autistic Society, recognised autism or ADHD organisations, or peer-reviewed papers
  (check DOIs on Crossref). No invented statistics, quotes, studies or durations. Where research
  is thin, the article says so. Not medical advice; each article has a when-to-get-help section.
- Run the humanizer skill on all new copy (there is no copy in this repo; one is at
  `~/Projects/19_SEO_Sites/toolbenchmarks.com/.claude/skills/humanizer/SKILL.md`). It must not
  add facts. No em or en dashes in site copy.

## What ranks (Search Console, Dec 2026)

- The site reaches the top 10 only on narrow, adult-specific ideas (restraint collapse in adults,
  position 8-9) and the free PDF books and worksheets (position 1-9). Broad terms such as autistic
  burnout and spoon theory sit at position 50-97. Pick topics where small sites, forums or Reddit
  already rank; skip terms Healthline and Verywell own (executive dysfunction, ADHD fatigue).
- Printable worksheets earn clicks but each worksheet search is under ~200/month, so they are not
  a growth route on their own.
- Keyword volumes come from `~/Projects/25_Keyword_Research` (`kw.cli run <seeds> -o out/x.csv`).

## Gotchas

- The author photo `assets/images/author.jpg` is a tall portrait. The round `.author-box img`
  needs `object-position: center 40%`; `center top` shows only the forehead.

## Legal and privacy (audit of 2026-12-20)

- `/privacy/` (`content/privacy.md`, `render_privacy`) describes exactly what the site collects: GA4 (kept
  as is at the owner's decision, no consent banner yet), the visit beacon, MailerLite, Cloudflare, and tool
  data in localStorage only. Change it in the same commit as anything that changes data collection.
- The books recommended across the site are J.M. Struijk's own and earn JMS Media Group LLC a royalty.
  Every place that says nothing pays the author must say so (DISCLAIMER, the book-page note, home FAQ,
  about). Never write "this site earns nothing".
- Crisis lines: always US 988 and UK/Ireland Samaritans 116 123, with a link to /resources/#crisis.
- Tools are self-reflection aids: no scores, cut-offs or results that read as a diagnosis.
- Two PDFs were patched by hand (PyMuPDF) on 2026-12-20 because their generators are not in this repo:
  `assets/files/ADHD-Survival-Kit.pdf` (score bands on p.5 replaced with when-to-get-help text and a
  not-medical-advice line; p.6 "interrupts the loop more reliably" softened) and
  `assets/downloads/worksheets/adhd-burnout-recovery.pdf` (p.4 recovery ranges labelled as the author's
  experience, plus see-a-doctor line). If either is regenerated from the book sources, make the same
  changes there. The book manuscript still has the original burnout table text.
- The author bio says J.M. raised a son "mostly alone". Publish nothing else about the son and nothing about the mother.

## Books and their pages (rewritten 2026-12-31 for the November 2026 editions)

- `content/books/*.md` describes the revised editions: page counts, contents and FAQs come from the manuscripts in
  `~/Projects/03_Books/01_ADHD_and_Autism`. When a book changes, change its page in the same go.
- `content/companions.yaml` fills the "Already have the book?" box on each book page (where to start, and which free tool goes
  with which page of the book). The build checks every link. The books print the book-page address, so keep it there.
- The money calculator (`content/calculator.yaml`) uses the same seven category names as Chapter 1 of The ADHD Tax. Keep them equal.
- `HOME_TOOLS` in build.py picks the tools shown on the homepage. `/professionals/` (`content/professionals.md`) is for therapists,
  coaches and groups. Since 2026-12-31 (J.M.'s decision) professionals and groups may print and hand out the book
  worksheets free of charge; not sell them or put them online. The safety plan page is excluded: the Stanley-Brown team asks for
  written permission for adaptations. The notice is on each worksheet PDF's cover, in `build_worksheets.py` of the book repo, and here.
