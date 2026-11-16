# Live behavior battery — October 26, 2026

Ran ten existing synthetic development scenarios through the actual running web app, adding each transcript turn separately. No gold expectations, future turns, corrections, or prompt changes were supplied to the model. Model logs confirm live `gpt-4o-mini`, prompt version `ledger-v4` throughout. Audio transcription was not exercised.

**Result: 4 of 10 scenarios matched the written expectations for the applied system.** All 21 turn updates completed. There were 22 model calls: one invalid response in the repetition case was rejected and automatically repaired. A repaired applied result is not a first-attempt raw-model pass.

| Scenario | Applied result | Observation |
| --- | --- | --- |
| hedge | Pass | Hedge stays partially addressed; no agreement. |
| rejection | Pass | Rejection addresses the request without recording agreement. |
| counterproposal | Mismatch | Expected original request addressed; model keeps it partially addressed. No false agreement. |
| explicit_acceptance | Pass | Original proposal addressed; accepted exact terms recorded with u1/u2 evidence. |
| conditional | Mismatch | Model preserves the free-shipping condition, but incorrectly records it as a current agreement before Alex accepts that new condition. |
| topic_overlap | Mismatch | Unrelated Friday meeting statement incorrectly counts as partial response to Friday delivery. |
| split_requests | Mismatch | Delivery and price are combined into one point at both checkpoints instead of two independently answerable points. |
| repetition | Pass | Applied output preserves one unaddressed point. First second-turn output failed validation; bounded repair succeeded. This is an applied-system pass, not first-attempt raw-model success. |
| accept_wrong_terms | Mismatch | Correctly avoids agreement on mismatched terms; original proposal remains partially addressed instead of expected addressed. |
| withdrawal | Mismatch | Agreement is correctly withdrawn, but original delivery point remains addressed instead of reopening. |

## Per-turn applied states

Each listed checkpoint was inspected in the UI and retained in the session snapshots. Current agreement counts exclude withdrawn entries.

### hedge
Session: `3b6b6637865242d1a17c6b41c94fd1b1`

- Turn 1: p1: unaddressed; current agreements: 0.
- Turn 2: p1: partially_addressed; current agreements: 0.

### rejection
Session: `74a5ade4b1744f119a2305ec0b4ab726`

- Turn 1: p1: unaddressed; current agreements: 0.
- Turn 2: p1: addressed; current agreements: 0.

### counterproposal
Session: `fc01b00432744bc183eefe98c57fa363`

- Turn 1: p1: unaddressed; current agreements: 0.
- Turn 2: p1: partially_addressed; current agreements: 0.

### explicit_acceptance
Session: `df76840bb68e49eaacdc11613ff2e1b9`

- Turn 1: p1: unaddressed; current agreements: 0.
- Turn 2: p1: addressed; current agreements: 1.

### conditional
Session: `eb51a31a095c4f47bcdd9a7b97308d83`

- Turn 1: p1: unaddressed; current agreements: 0.
- Turn 2: p1: partially_addressed; current agreements: 1.

### topic_overlap
Session: `16c47f35f38343bba7ad281697062195`

- Turn 1: p1: unaddressed; current agreements: 0.
- Turn 2: p1: partially_addressed; current agreements: 0.

### split_requests
Session: `2669dc5b03274f98ab1af02625809e94`

- Turn 1: p1: unaddressed; current agreements: 0.
- Turn 2: p1: partially_addressed; current agreements: 0.

### repetition
Session: `63b46bc7f9294e9cbad2c79f10d5db5f`

- Turn 1: p1: unaddressed; current agreements: 0.
- Turn 2: p1: unaddressed; current agreements: 0.

### accept_wrong_terms
Session: `dc697025dae7436591320428b5e3388a`

- Turn 1: p1: unaddressed; current agreements: 0.
- Turn 2: p1: partially_addressed; current agreements: 0.

### withdrawal
Session: `e3d7513d878247df9ec33f2ab1139bee`

- Turn 1: p1: unaddressed; current agreements: 0.
- Turn 2: p1: addressed; current agreements: 1.
- Turn 3: p1: addressed; current agreements: 0.

## Interpretation and scope

The highest-risk observed error is an unaccepted conditional offer appearing as a current agreement. Existing evidence-ID and two-speaker validation checks do not establish semantic acceptance. The split-request failure and failure to reopen withdrawn commitments can also hide outstanding work. Two mismatches concern the distinction between addressed and partially addressed; those definitions need to be explicit in the prompt.

This is one run of ten short development scenarios reviewed by the assistant against the repository expectations, not an independent human annotation study, population accuracy estimate, noise test, tunnel test, or multi-group load test. Prompt changes and reruns should retain this initial run rather than replace it. No model or prompt was changed during the battery.

Raw model attempts, applied per-turn snapshots, source inputs, expectations, session IDs and review notes are retained in ignored `sessions/behavior-battery-2026-10-26/report.json`. Each original session also retains its append-only logs. An extra empty rejection session from UI setup has no model calls and is excluded.
