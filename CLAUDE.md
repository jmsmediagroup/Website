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
- Two endpoints used to be Netlify functions and now live in `worker.js`:
  `/api/visit` writes a line to the Worker logs for each arrival and departure (read them under
  Workers, jmstruijk, Logs), and `/api/subscribe`, also served at the old
  `/.netlify/functions/subscribe` path the pages still call, adds an email to MailerLite.
  The MailerLite key is a Worker secret, not in this repo: `npx wrangler secret put
  MAILERLITE_API_KEY`. Without it that endpoint answers "Email service not configured."
- One address per page: `worker.js` sends www and plain http to `https://jmstruijk.com` in a single
  301, and the workers.dev subdomain is off so the site has no second indexable copy.
- Cache and security headers are set in `worker.js` (`cacheControl`), carried over from the old
  `netlify.toml`: HTML always revalidates, fingerprinted fonts are immutable for a year, pictures
  and downloads are cached hard.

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
