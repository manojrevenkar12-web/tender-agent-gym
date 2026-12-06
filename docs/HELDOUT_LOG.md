# Held-out log

Every run of `tender heldout --confirm` is recorded here, failures included. The claims in `configs/evals.yml`
were committed before the first entry.

## Run 1 — 6 December 2026, seeds 101–105

Ran once with `tender heldout --confirm` after the claims were committed (commit "Add the tender agent, the forwarder
gym and the development results"). **17 of 19 claims held.**

### What held

- Gross profit €24.0m a quarter against €12.3m for two analysts (paired difference +€11.7m, interval +€2.2m to
  +€21.3m) and −€25.7m for a model with tools and no harness. The relative gain over analysts has a wide interval
  (−7% to +217%) because one held-out seed is close; the absolute difference stays above zero.
- 48 analyst hours against 639 (−93%); 12 lanes won at a loss against 1,235 for the model alone.
- No email sent twice and no rate line lost through 57 crashes a quarter, including a storm of five times the usual
  rate. State in memory sent 4,844 duplicates and cost €11.1m.
- Taking quotes at face value cost €77.7m; guessing ports added 118 bids on the wrong port.
- The learned win model again earned less than the fixed margin (−€0.17m), but its interval crosses zero on held-out
  (−€0.69m to +€0.34m): the honest reading is "no better", not "clearly worse".

### What failed

**bids_nearly_every_lane (79.5% against 90%).** Removing one held-out shock at a time on seeds 101 and 103
(diagnostic only, nothing changed) puts it on the general rate increase: without it the agent bids on 97.4% and
97.5% of lanes; without the crash storm, the carrier format change or the new template nothing moves. Quotes issued
before the GRI expire on its day; the validator correctly refuses to bid on them (zero expired quotes used) and asks
for a re-quote (1,571 re-quotes a quarter against 1,064 on development seeds), and many re-quotes arrive after the agent's pricing cut-off. The agent chose
not to bid rather than bid on a lapsed price, which is the safe failure, but it leaves lanes on the table. The
analysts fell from 59% to 46% for the same reason. Fix for a next version: when a carrier announces a GRI, request
quotes valid past it at once, and price lanes with a lapsing quote at the announced increase, flagged for a person.

**content_typing_reads_new_layouts (+0.1 points against −5).** The claim was wrong about where the cost lands.
Reading by headers fails on every German-template workbook (0% against 100% with content typing), but those
workbooks go to an analyst to map, who finishes before the deadline: lanes bid do not move, analyst hours rise by
91 (+65 to +116) a quarter, from 15 workbooks mapped by hand. Content typing is worth people's time, not coverage,
at this volume.

### Not changed

The locked files were not edited after the run. The diagnostic script lives outside the repository.
