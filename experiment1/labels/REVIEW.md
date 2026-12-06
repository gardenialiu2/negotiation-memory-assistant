# Experiment 1 annotation audit

Retrieved the ten JSON exports from the Experiment 1 Drive folders on November 27, 2026 (America/Chicago). Raw exports are preserved in originals/; Drive metadata is retained in drive-manifest.json and byte hashes in audit.json. No original labels, completed flags or timestamps were changed. This is an AI-assisted technical and qualitative audit, not human adjudication or reviewed semantic matching.

## Completion and recovery

Gloria has five complete files: 15/15 submitted checkpoints. Georgia has three complete files and two partial files: 13/15 submitted checkpoints. Georgia’s final checkpoints for 599 and 814 exist in workspace.draft, including 5 points + 1 agreement and 3 points + 1 agreement respectively. Their absence from gold means unsubmitted, not an empty reference set.

All 28 submitted snapshots pass the corrected annotation validator. Both drafts also pass. Each annotator used identical transcript text and source revision for each dialogue. Top-level gold matches the submitted workspace snapshots; all checkpoint boundaries and cited turns pass the structural checks. This does not establish semantic correctness. The old validator rejected additional proposer confirmations even when another selected turn was a valid counterpart acceptance. No entries were removed to make the audit pass. Georgia should restore each JSON in the fixed app and confirm the last checkpoint herself; the auditor has not certified the drafts as submitted.

## Descriptive counts

Submitted point entries, including repeats across checkpoints: Georgia 52, Gloria 48. Submitted agreement entries: Georgia 2, Gloria 9. These totals cover 13 versus 15 checkpoints and are neither unique negotiations nor accuracy scores. Across the 13 shared submitted checkpoints, the counts are 52 versus 39 points and 2 versus 7 agreements. Georgia’s submitted statuses: 14 unaddressed, 37 partially addressed, 1 addressed. Gloria’s: 3 unaddressed, 3 partially addressed, 42 addressed. Counts cannot be used as inter-annotator agreement without one-to-one semantic matching.

## Differences requiring reconciliation

- 350: at T5 both identify Participant 2’s extra-water request originating at T4, but Georgia marks it unaddressed while Gloria marks it partially addressed. By T10 Georgia marks it partially addressed and Gloria addressed. The final deal is one package in Georgia’s export and two agreements (water/food and firewood) in Gloria’s. A one-to-one scorer cannot silently count that one package as two matches.
- 878: Participant 2 explicitly rejects all three waters at T2. At the first checkpoint Georgia marks the T1 request partially addressed and Gloria addressed. At the final checkpoint Georgia records no agreement and Gloria records the final allocation; interpret T12, T14 and T16 from the prefix, without using the hidden deal-button record.
- 580: Gloria records an early agreement in principle on water at T6, without an amount; Georgia records none. At the end both record an accepted allocation, while Gloria retains the earlier broad water agreement separately. Decide exactness, supersession and duplication before scoring agreement precision/recall.
- 599: Georgia separates Participant 1’s T1, T3 and T5 offers; Gloria combines them into one evolving point. Their final agreement terms describe the same allocation, but Georgia’s remains a draft and cites the final proposer confirmation alongside the counterpart’s acceptance. The UI error is separate from the point-granularity disagreement.
- 814: Georgia separates Participant 2’s T4 and T6 offers; Gloria combines them. Georgia’s final draft retains the T7 point as unaddressed whereas Gloria marks the need for some food as addressed. The saved draft contains the final exchange and acceptance evidence; it has not been submitted.

## Rubric chronology

The current calibration sheet’s Rules tab is marked “Full group 11/27 meeting.” It excludes clarification questions, merges counteroffers into the point they answer, and says to preserve points across checkpoints. It also includes a model-informed preference rule and an OPEN conflict between merging counteroffers and following the baseline’s separate offers. Gloria’s exports are dated November 25–26 UTC; Georgia’s November 27 UTC. Thus the artifacts do not establish that both annotators followed one fixed, prediction-independent rubric. The older annotation app says materially different counteroffers become new points and counts substantive questions, so its help text also conflicts with the revised sheet. Preserve the original labels, settle the rubric from the task definition and transcript, document any relabeling, and do not use model fit to choose held-out gold.

## Model run status

The retained November 25 GPT-4o-mini batch completed paired outputs for held-out dialogues 350 and 878, then stopped during 580 with an extra-field validation error. No finished 599/814 artifacts appear in that batch. Its baseline used one model call per checkpoint without model repair; the running ledger used bounded repair. It must not be described as the completed, repair-aligned comparison specified in the paper. No outputs were semantically inspected or scored during this label audit. A later GPT-5.4-mini baseline run on practice 428 is calibration only.

## To obtain final accuracy numbers

1. Georgia confirms and exports the two final checkpoints in the fixed app.
2. Settle and document a single rubric, including counteroffers, questions, answered versus agreed, agreement granularity and supersession. Preserve any later relabels separately from the originals.
3. Reconcile both sets; Gardenia adjudicates unresolved items before prediction matching. A model-informed calibration limitation remains reportable.
4. Complete a frozen, provenance-recorded comparison on all five transcripts. Keep failed/earlier runs separate and disclose differences in repair and call budgets.
5. Have reviewers match entries one-to-one by meaning, check response links, then compute original-label agreement and model metrics with the existing scorer. No current result substitutes for these steps.
