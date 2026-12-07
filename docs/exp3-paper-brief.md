# Experiment 3: brief for the paper (ledger vs one-shot baseline on controlled behavior cases)

Written for whoever edits the LaTeX. Everything below is traceable to files in this repo
(branch `claude/ecstatic-archimedes-yz7q7j`). Do not add numbers or claims that are not in here.
Scores are mechanical auto-checks. Human review of each failure (real tool error / bad expectation /
arguable) is NOT done yet, so label results accordingly.

## 1. What Experiment 3 is

A controlled test of whether the ledger reads individual negotiation moves correctly. Each case is a short
scripted conversation (Alex and Jordan) showing one move: hedge, rejection, counteroffer, conditional
acceptance, withdrawal, topic overlap, and so on. A script compares the final ledger with an expected
answer written in advance (status of the original point, whether a current agreement exists, sometimes
other points or a point-count cap). It is a diagnostic, not the main accuracy result. The main accuracy
result is the CaSiNo evaluation with gold labels (Experiment 1, not covered here).

## 2. Provenance and version (confirm wording with the authors)

- Every experiment, including Simulation 5, used the same frozen system: ledger-v8. This was stated by the
  author. The runs record `prompt_version: ledger-v8` in each `run.json`.
- Experiment 3 was run AFTER Simulation 5, as a post-hoc diagnostic, not as tuning for it. The author says
  the cases are based on moves that came up in class for Simulation 5.
- Case origin, per the repo history and the session that drafted them:
  - 15 short cases (`examples/behavior_cases.json`): authored by the project owner (git history: Oct 23,
    "synthetic behavior fixtures", edited Nov 11). The docs call them synthetic. Whether they derive from
    Simulation 5 depends on that simulation's date; the author should state it.
  - 6 long cases (`examples/behavior_cases_long.json`): drafted by an AI assistant on 2026-11-26 from move
    types, WITHOUT access to class transcripts, then reviewed and approved or rewritten by the author. They are
    NOT derived from Simulation 5. Disclose AI assistance per the course/venue policy.
- Changes to the short set made on 2026-11-26 with the author: dropped one duplicate case
  (`prior_agreement_changed` was identical to `withdrawal`); `counterproposal` and `accept_wrong_terms` now
  expect `partially_addressed` (a counteroffer leaves the issue open; this is the ledger prompt's own definition);
  `withdrawal` now accepts `unaddressed` or `partially_addressed` (only `addressed` fails, i.e. the point must
  be reopened). The cases were fixed BEFORE the repeated runs reported below.
- The ledger was deliberately not changed after seeing these results. Changing the prompt would turn the
  cases into tuning data and would no longer match the version evaluated elsewhere. The weaknesses below are
  reported as limitations.

## 3. Method

- Model: gpt-4o-mini via the HUIT API. Prompt version ledger-v8. No human corrections.
- Ledger system: each turn is posted through the real app pipeline (`POST /api/sessions/{id}/utterances`).
  Every turn triggers one model call that receives all utterances so far plus the current ledger and returns
  the full updated ledger. The app validates the output; on a violation it makes ONE repair call that includes
  the error message. Roughly N model calls for an N-turn case.
- Baseline system (one-shot): the whole case and an EMPTY ledger go to the model in a single call. Same prompt,
  model, validation and the same single repair retry as the ledger. No incremental memory. 1 call per case.
  Note: the ledger also sees the whole transcript each turn, so its "memory" is mostly the stored previous
  ledger, not extra information.
- Scoring (`scripts/run_behavior_cases.py`): original point = earliest point raised by the first speaker citing
  utterance 1. Checks: original point status (a case may allow several), current agreement present or absent
  (a list means exactly those agreements), optional `max_points`, optional per-point status matched by one
  keyword in the description. A processing error counts as a failure.
- Runs: 3 complete repeats per system, all 21 cases, run in parallel. No processing errors in any run.
  Not a significance test. Results are per case-run (63 case-runs per system).

## 4. Results (ledger-v8, gpt-4o-mini, 3 repeats)

Totals: ledger 46/63 case-runs, baseline 37/63.
Per run (of 21): ledger 16, 16, 14; baseline 13, 14, 10. The ranges touch (ledger's worst run 14 equals the
baseline's best 14), so describe this as an edge, not a large effect.

Passes out of 3 runs (L = ledger, B = baseline):

| Case | L | B | Case | L | B |
|---|---|---|---|---|---|
| unanswered | 3 | 3 | withdrawal | 3 | 2 |
| hedge | 3 | 3 | new_concern | 0 | 0 |
| rejection | 2 | 2 | package | 1 | 0 |
| counterproposal | 2 | 1 | factual_answer | 3 | 3 |
| explicit_acceptance | 3 | 3 | late_answer_to_early_point (long) | 3 | 2 |
| conditional | 3 | 3 | acceptance_by_reference (long) | 3 | 1 |
| clarification_question | 3 | 0 | conditional_met_later (long) | 3 | 3 |
| topic_overlap | 0 | 3 | interleaved_issues (long) | 3 | 3 |
| split_requests | 0 | 0 | repeated_ask_unrelated_replies (long) | 0 | 1 |
| repetition | 3 | 3 | position_revised_over_turns (long) | 2 | 0 |
| accept_wrong_terms | 3 | 1 | | | |

Stable ledger advantages: clarification_question, accept_wrong_terms, acceptance_by_reference,
position_revised_over_turns. Stable ledger weaknesses: topic_overlap (0/3 vs baseline 3/3),
repeated_ask_unrelated_replies (0/3 vs 1/3). Fails for both every time: new_concern, split_requests.
Earlier single-run conclusions that did NOT hold up under repeats: the withdrawal "reopen bug" (ledger 3/3 now),
so do not call it a real bug.

Earlier, smaller runs (single run each, kept in the repo; use only for the points in section 5):
`experiments/results/pilots/exp3-v2/ledger` (ledger 10/15), `experiments/results/pilots/exp3-v2-baseline` (baseline 10/15),
`experiments/results/pilots/exp3-long-pilot` (3/6 each). `experiments/results/pilots/exp3-20261126-0149/` is the original pre-revision run: do not cite.

## 5. Principles and mechanisms to write up (each tied to a concrete case)

1. Validate-and-repair changes a measured comparison. The app checks model output against rules (a response
   must come from the other participant, evidence IDs must exist) and gives one repair call with the error.
   My first baseline had no repair step and scored 6/15; with the same single retry it scored 10/15.
   Three of the first baseline's failures were plumbing rejections, not wrong judgments. The offline comparison
   script also crashed on all three CaSiNo dialogues before it got the retry. Evidence: commit `de5e64f`,
   `experiments/results/pilots/exp3-v2/baseline` (unfair pass) vs `experiments/results/pilots/exp3-v2-baseline`.
2. Persistent state helps. Case `acceptance_by_reference` (8 turns): Alex proposes 100 units Friday (t1); later
   Jordan says "Okay, I accept your first offer" (t8). The ledger's stored t1 point lets it create the agreement
   (3/3); the one-shot baseline created it 1/3. Per-turn trace (ledger, rep 1): the "100 units Friday" point is
   `unaddressed` after t1, `partially_addressed` after t2 through t7, and `addressed` with a current agreement
   after t8. Caveat: the ledger also re-reads the whole transcript each turn. Also note an error in the same
   trace: the ledger marked "Discuss shipping cost later" as `addressed`, though the issue was only deferred.
3. "Addressed" is not "agreed". Conditional and partial acceptances should not become agreements. Success:
   `conditional` 3/3 both; `conditional_met_later` (a free-shipping condition set at t2, met at t5) 3/3 both,
   and the ledger's per-turn trace goes `unaddressed` -> `partially_addressed` (t2) -> `addressed` with
   agreement "100 units Friday with free shipping" (t5). Failure: `package` (Jordan accepts Friday but not free
   shipping): a created agreement Alex never accepted; ledger 1/3, baseline 0/3.
4. Weakness: credit for a reply that does not engage. `topic_overlap` ("Can you deliver Friday?" / "Our Friday
   team meeting is long."): the ledger marks the point `partially_addressed` after the unrelated reply (0/3),
   while the baseline leaves it `unaddressed` (3/3). `repeated_ask_unrelated_replies` shows the same thing over
   a 6-turn conversation. The mechanism (why the incremental update over-credits) is a hypothesis; the
   per-turn snapshots show WHEN it happens (the update right after the unrelated reply) but not why. Do not
   state the cause as fact.
5. Arguable or shared failures: `new_concern` (Jordan answers "Why do we need guards?" with "For security, but I
   worry..."): ledger says `partially_addressed` (expected `addressed`), baseline `unaddressed`. This is arguable,
   not clearly a tool error. `split_requests`: both systems merge or mis-status the two requests.

Per-turn ledger snapshots are in the `updates` field of every case file under
`experiments/results/exp3-rep{1,2,3}/{short,long}/ledger/`.

## 6. Unscored CaSiNo pilot (separate from Experiment 3; do not present as accuracy)

Ledger vs one-shot baseline on CaSiNo dialogues 2, 3 and 4 (12 turns each), no gold labels, one run,
gpt-4o-mini (`experiments/results/casino-unscored`, runner `scripts/run_casino_comparison.py`). Final ledgers: dialogue 2
ledger 4 points / 1 agreement vs baseline 2 / 1; dialogue 3: 4 / 2 vs 2 / 1; dialogue 4: 5 / 2 vs 4 / 1. The
ledger tracked more points and marked more addressed. In dialogue 3 the baseline left both points unaddressed
although a full deal was accepted. The ledger sometimes listed vague agreements ("More firewood for less food").
These are observations of difference only. Dialogues 2-4 are now development data. The reserved dialogues
(428, 350, 878, 580, 599, 814, 479, 733) were never run and must not be.
CaSiNo statistics: 1,030 dialogues, 8 to 39 turns, median 13, mean 13.9. Our short cases are 1 to 3 turns
(median 2), the long cases 6 to 8 (median 6.5), so real dialogues are much longer than our controlled cases.

## 7. Limitations to state

One model (gpt-4o-mini), one prompt version, 3 repeats, 21 cases. Auto-scores are keyword and status matching;
some failures are arguable. Cases are development data written by us (long cases by an AI assistant). The point
matching in a few cases depends on one keyword in the model's description. The ledger costs several times more
model calls than the baseline; cost is part of any comparison. No gold labels in this experiment.

## 8. Do not claim

- That the ledger "beats" the baseline decisively: it has an edge here (46/63 vs 37/63, overlapping run ranges).
- That the long cases came from Simulation 5.
- That any failure is a confirmed tool bug until the authors review it.
- Anything about Experiments 1 or 2 from this document. Experiment 2 (error recovery) has partial results on the
  separate branch `exp2-exp3-runners`; they are not summarized here.

## 9. File map

- Cases: `examples/behavior_cases.json` (15), `examples/behavior_cases_long.json` (6).
- Runner and scoring: `scripts/run_behavior_cases.py`, shared helpers `scripts/ledger_runner.py`.
- Repeated-run results: `experiments/results/exp3-rep{1,2,3}/`, summary `experiments/results/exp3-repeats-summary.json`.
- Review sheet with per-case transcripts and outputs: `docs/exp3-review.md` (generated before the final
  revisions; the case files are authoritative).
- Reproduce one repeat: `python scripts/run_behavior_cases.py --cases examples/behavior_cases.json --output experiments/results/<new-dir>/short --system both`
  (needs a live HUIT key in the environment: APP_MODE=live, HUIT_API_KEY, HUIT_MODEL=gpt-4o-mini).
