# 2. An event log and an outbox, not state in memory

Status: accepted

## Context
A tender stays open for one to two weeks and waits on eight carriers. Workers crash (0.4 a day in development, a
storm of five times that in the held-out quarter). With state in memory a restart forgets which carriers were
asked and which quotes arrived.

## Decision
Every step is an event in SQLite, replayed through a reducer on start. Carrier emails go through an outbox keyed by
(tender, carrier, attempt); a crash between writing the outbox row and sending is reconciled on recovery.

## Consequences
Through every crash the agent sends no email twice and loses no quote. The in-memory ablation sends about 3,000
duplicate emails a quarter and bids on far fewer lanes.
