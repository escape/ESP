# ESP Dashboard

A single static file: `index.html`. No Node, no npm, no build step, no
bundler, no framework. It is served by the ESP API from the same origin,
so there is no CORS configuration to get wrong.

```bash
make serve
# http://127.0.0.1:8000/
```

## What it does

- Lists registry records from `GET /api/v1/registry/ads`
- Filters by payer, platform and jurisdiction
- Shows spend, cohort size and the declared targeting parameters
- Exports the current view as JSONL or CSV via `GET /api/v1/registry/export`
- Shows ledger status from `GET /api/v1/ledger/verify`

## What it does not do

- No charts yet. Charts are a *planned* deliverable; the prototype
  shows tables and numbers rather than pretending to visualise.
- No authentication. Researcher tokens are *planned*.
- No dark patterns, no tracking, no third-party requests. The page
  loads nothing from outside the origin.

## Design rules

1. **Accessibility first** — semantic HTML, labelled controls, keyboard
   navigable, readable contrast.
2. **No dark patterns** — no pre-ticked boxes, no confirm-shaming, no
   hidden defaults.
3. **Honest empty states** — if there is no data, say so; do not render
   a fake chart.
4. **Read-only** — the dashboard never writes. Writes go through the
   API and the CLI, where they are validated and signed.

## Editing

`index.html` is the whole application. Edit it directly and reload the
page; there is nothing to rebuild.
