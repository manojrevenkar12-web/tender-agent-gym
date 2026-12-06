# AGENTS.md

tender-agent-gym: an ocean-freight tender agent (workbook and reply readers, validators, pricing, a durable
runtime) and a simulated forwarder that measures it against two analysts and a model acting alone.

## Invariants

1. **The model reads; code decides.** Parsers, validators and pricing are code. The simulated model only reads
   sentences the rules could not, and a lane priced on a model's reading alone is flagged for a person.
2. **No quote is taken on trust.** Every rate line goes through `agent/rates.py`: surcharges (a "subject to BAF"
   line gets the carrier's learned BAF share), currency, validity against the contract start and plausibility
   against the rate index. An expired quote triggers a re-quote, never a bid.
3. **Unclear ports are asked, not guessed.** Below `location_confidence` the agent asks the shipper and waits
   `clarify_wait_h`; only then does it fall back to the best candidate.
4. **Every carrier email goes through the outbox.** One idempotency key per (tender, carrier, attempt). After a
   crash the event log is replayed and only requests the outbox never sent are sent. `tests/test_sim.py` checks
   that the durable agent sends nothing twice under three crashes a day.
5. **The answer key stays in the world.** Messages carry `truth` for scoring only; `lab/study.py` and `lab/sim.py`
   `score` read it, nothing on the agent's side does.
6. **Same seed, same luck.** Randomness is keyed by (split, seed, ids) with crc32; every design meets the same
   tenders, carriers and competitor.
7. **Settings live in config.** World in `configs/world.yml`, agent thresholds in `configs/agent.yml`, designs and
   seeds in `configs/lab.yml`, claims in `configs/evals.yml`.
8. **Generated files are never edited by hand:** `README.md` (from `docs/README.template.md`),
   `web/public/data/report.json`, `reports/*.json`.
9. **Held-out runs once.** `tender heldout --confirm` writes `reports/heldout.lock`. Log every run in
   `docs/HELDOUT_LOG.md`, failures included. `tender check` fails if a decision file changes after the lock.

## Commands

```bash
pip install -e ".[dev]"
pytest -q && ruff check src tests
tender dev && tender report && tender check
cd web && npm ci && npm run fixture && npx tsc -b && npm test && npm run build
```

## Conventions

- Python 3.11+, ruff, line length 120; tests in `tests/`, one file per area.
- Frontend: feature folders under `web/src/features`, tokens in `web/src/shared/theme.css`, every view handles
  loading, error and empty states, motion respects reduced motion; colours mean what happened to a lane.
- Commits: plain imperative subject; author Manoj Kumar Prakash.
