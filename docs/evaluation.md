# Reproducible transcript evaluation

Run `python scripts/evaluate.py examples/evaluation.json --output scores.json`.
The example is synthetic and intentionally contains a false closure and duplicate
point. Its scores are illustrative, not measured model results. The scorer uses
only Python's standard library. JSON `null` means N/A, never zero percent.

## Prepare gold labels

Use a fixed transcript version and choose checkpoints before seeing predictions.
For CP2 use one-third, two-thirds, and end by completed speaker-turn count;
audio chunks within one turn are not separate speaker turns. Round fractional
boundaries up and deduplicate boundaries for very short conversations.

Two annotators independently inspect only the prefix available at each checkpoint,
without model predictions. Mark independently answerable concerns, requests,
questions, and proposals; repeated statements remain one point. Reconcile their
disagreements and preserve original annotations separately. Record initial
annotator agreement separately from model accuracy.

Statuses are `unaddressed`, `partially_addressed`, and `addressed`. A rejection can
address a request; a hedge can acknowledge without resolving it. Agreements must
specify accepted terms with evidence for proposal and acceptance. Conditional
support is not unconditional agreement. Score only current agreements (omit withdrawn ones; the scorer rejects an explicit
non-current status); preserve
withdrawn agreements in the original run history. A withdrawal reopens the
affected commitment. Apply the same definitions to both approaches.

## Scoring input contract

`examples/evaluation.json` is the complete machine-readable template. It contains:

- `conversation_id`, `run_id`: provenance labels.
- `transcript`: ordered utterances with unique `id` values (plus speaker/text).
- `gold`, `predictions`: arrays of snapshots, each with `checkpoint_id`,
  `through_utterance_id`, `points`, and `agreements`.
- Points have `id`, `status`, `evidence_ids`, `response_evidence_ids`; description
  is recommended for annotation. Agreements have `id`, specific `terms`, and
  `evidence_ids`. IDs need only be unique within their collection and snapshot.
- Optional issue links: a point's `contests` lists the other speaker's points in
  the same snapshot that it directly counters or answers; an agreement's
  `point_ids` lists the points in the same snapshot that it settles. A point's
  speaker is its `speaker` field, or else the one speaker of its evidence turns.
  Links are checked for validity only and are not scored yet.
- `matches`: one record per checkpoint with `reviewed: true` and explicit
  `points` and `agreements` lists of `{gold_id, prediction_id}` pairs. Point
  matches with a gold response also require reviewer boolean `response_link_valid`.

An independent reviewer matches by meaning, not literal wording or matching IDs.
One predicted entry can match at most one gold entry and vice versa. Duplicates
remain unmatched. Match points by the underlying issue, even when status is wrong;
otherwise status accuracy becomes biased upward. Match agreements only when the
specific terms and material conditions match. Empty reviewed lists are valid when
nothing matches. Do not set `reviewed` automatically from a string-matching script.

The scorer rejects duplicate IDs, unknown match IDs, many-to-one matches, unequal
checkpoint sets, different visible prefixes, invalid statuses, evidence beyond
the checkpoint, and issue links to unknown points, to the point itself, or to a
point by the same speaker. Referential validity does not prove semantic evidence quality.
Reviewers must inspect quotations in the transcript.

## Metrics and denominators

- Point precision: matched points / predicted points (duplicates count against it).
- Point recall: matched points / gold points.
- Response-status accuracy: correct statuses / matched points.
- False closure rate: matched points incorrectly called addressed / matched points
  whose gold status is unaddressed or partially addressed.
- Response-link accuracy: reviewed valid predicted response links / matched points
  with a gold response. The reviewer records `response_link_valid` after checking
  whether the cited response addresses that point; equivalent valid spans are
  allowed. Missing predicted references always fail even if marked valid. Points
  without gold responses are excluded; status/false-closure metrics separately
  catch incorrectly resolved points.
- Agreement precision: reviewed exact-term matches / predicted current agreements.
- Agreement recall: reviewed exact-term matches / gold current agreements.

The output includes numerators, denominators, per-checkpoint metrics, and pooled
conversation metrics. Always report point recall alongside conditional status
metrics so missed difficult points are visible. Do not treat checkpoint judgments
as independent conversations or infer population significance from this pilot.

## Comparison protocol

Run the frozen ledger and direct-analysis baseline on identical transcript prefixes,
shared context, model, and status definitions. Save version/settings information
with their original run exports. Disable human correction influence in the main
model-only replay; report live assisted runs separately. Fix the transcript version
for a comparison and label whether it is original ASR or human-corrected text.
The offline scorer validates visible evidence but cannot prove that a runner did
not access future turns: enforce prefix isolation in the runner.

Use `examples/behavior_cases.json` for 16 controlled development cases, including
partial responses, topic overlap, conditions, changed terms, and withdrawals.
Report these separately from full conversations. Synthetic expectations test prompt
behavior; unit tests verify bookkeeping and score arithmetic. Neither replaces
held-out real-transcript evaluation.

Save the original microphone run. Each audio reprocessing or text replay gets a new
run ID. Reruns are not independent data, and any transcript used to tune prompts is
development data. Keep final real-world evaluation conversations unseen until the
system is frozen. Feedback from builders and counterparts should be distinguished.
