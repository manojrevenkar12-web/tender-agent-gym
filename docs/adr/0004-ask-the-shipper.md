# 4. Ask the shipper about unclear ports

Status: accepted

## Context
Shippers write "LA/LB", "Southern China" or a typo. Picking the best candidate is right most of the time and very
expensive when wrong: the carrier quotes a different port and the bid is priced on the wrong cost.

## Decision
Below a confidence of 0.85 the agent asks the shipper and waits up to 48 hours before falling back to the best
candidate.

## Consequences
About 5% of ports are asked about. Guessing instead adds well over a hundred bids on the wrong port a quarter.
