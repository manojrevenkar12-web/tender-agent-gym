# 3. A fixed margin, not a learned win model

Status: accepted

## Context
A logistic win model trained on 2,400 past lanes was calibrated near the 8% margin but chose margins that won
fewer lanes. A gradient-boosted version and one with lane interactions did no better.

## Decision
The agent prices at the rate index plus a fixed 8% margin. The win model stays as the `platform_win_model`
ablation and its result is reported.

## Consequences
Simpler pricing that a commercial team can reason about. Revisit when real award history (not the gym's) exists.
