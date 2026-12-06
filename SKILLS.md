# SKILLS.md

Repeatable tasks in this repository.

## Onboard a new tender template

1. Save a real (anonymised) workbook under `tests/data/` and add a test in `tests/test_parsing.py` that the lanes
   come back with the right ports, equipment and volume.
2. If its headers are new words for known columns, add them to `HEADERS` in `src/tender/parse/workbook.py`. If
   content typing already reads it, add nothing.
3. `tender dev` and compare `manual_maps` and lanes bid before and after.

## Onboard a carrier's reply format

1. Add a renderer for the world in `src/tender/gym/carriers.py` (`render`) and the carrier's habits in
   `configs/world.yml`.
2. Teach `src/tender/parse/replies.py` the format; sentences it cannot read are returned as `unread` and go to the
   model, never guessed.
3. Check `reading.replies.<format>.exact` in the next `tender dev`.

## Add a port or an alias

1. Add the UN/LOCODE, region and aliases to `PORTS` in `src/tender/gym/ports.py`.
2. Add an ambiguous spelling to `tests/test_parsing.py` if one exists (e.g. "LA/LB").

## Add a claim

1. Add a check to `configs/evals.yml` with `id`, `owner`, `claim`, `metric` (dotted path into the report), `op`,
   and `value` or `compare`. Only before the held-out run.

## Refresh the console screenshots

1. `tender report && cd web && npm run fixture && npm run build && npx vite preview --port 4173`.
2. Capture `docs/screenshots/overview.png` at 1280 px wide, and one shot per section.
