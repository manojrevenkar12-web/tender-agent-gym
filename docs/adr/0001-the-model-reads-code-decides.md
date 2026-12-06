# 1. The model reads; code decides

Status: accepted

## Context
Carrier replies arrive as spreadsheets, CSVs, tables and prose. A model can read all of them, and a model acting
alone (`agent_alone`) does: it bids on 70–78% of lanes on development seeds. It also takes "subject to BAF" as an
all-in rate, bids on quotes that expire before the contract starts and wins about 1,400 lanes a quarter below cost.

## Decision
Rules read first (`parse/replies.py`). Only sentences they cannot read go to a model, and what the model returns
goes through the same validators as everything else. A lane whose price rests on a single model-read quote, or on
an estimated surcharge, is flagged for a person.

## Consequences
The model reads under 10% of prose lines and none of the spreadsheet lines. Analysts spend about an hour a day on
flagged lanes. Removing validation is the most expensive ablation in the study.
