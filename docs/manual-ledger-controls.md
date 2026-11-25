# Human corrections during a negotiation

Each card's menu can move it to either participant or Agreed, mark it completed
or incomplete, or delete it with Undo. The board and recap update immediately.

The next automatic LLM ledger update receives the latest human edits, the affected
records, and their effective ownership/classification. To apply the edits to a
completed transcript without adding speech, use **Tools → Recheck complete
conversation**. Editing a card invalidates the cached review; changing a card does
not itself make an additional LLM call.

Moving an agreement to one participant makes it that participant's proposal.
Deleted or moved agreements are withdrawn from the model's working ledger before
its next call and cannot automatically close their former linked points. The same
constraint applies after the model responds, including during repair. Another
valid agreement can still settle those points. Completion is an explicit human
flag, not evidence of an accepting utterance. Human-confirmed agreements and
ownership changes are provided as structured corrections; transcript citations
must remain accurate even when they disagree with a human edit.

The app retains stable original record IDs, raw model responses, applied outputs,
and an append-only correction log. Deleted entries remain in audit history but
are removed from the active board. Placement stays pinned through deletion and
Undo, even if a later prediction withdraws the historical agreement record.

Sessions using human edits are marked `human_corrections_used` in model logs and
include the manual instruction version and actual prompt hash. Their later
responses are human-assisted outputs, not independent model-only predictions.

The independent evaluation remains separate: the comparison runner reconstructs
both systems from transcript prefixes and does not import interactive edits or
human labels. With no human edits, the LLM prompt and payload remain unchanged.
