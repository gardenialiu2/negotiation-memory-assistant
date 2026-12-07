"""AI-reviewed candidate matches, not human-approved adjudication.

Indices are 1-based within saved arrays. Each point tuple is
(reference index, prediction index, semantically valid response citations).
Statuses were visible during review; the review is not blinded. These decisions
are deliberately explicit and editable, never generated from string similarity.
"""
POINTS = {
 ('Georgia','350','ledger'): [[(1,1,True)],[(1,1,True),(2,2,True),(3,4,True),(6,5,False)],[(1,1,True),(2,2,True),(3,4,True),(6,5,True)]],
 ('Georgia','350','baseline'): [[(1,1,True),(2,2,False)],[(1,1,True),(4,2,True),(6,3,False)],[(1,1,False),(2,2,True),(4,4,True),(6,5,True),(7,6,False)]],
 ('Gloria','350','ledger'): [[(1,1,True)],[(1,1,True)],[(1,1,True)]],
 ('Gloria','350','baseline'): [[(1,1,True)],[(1,1,True),(2,2,True)],[(1,1,False),(2,4,True),(3,6,False)]],
 ('Georgia','878','ledger'): [[(1,1,True)],[(1,1,True),(3,6,False),(4,4,False),(5,8,False)],[(1,1,True),(3,6,False),(4,4,True),(5,8,False)]],
 ('Georgia','878','baseline'): [[(1,1,True),(2,2,True)],[(1,1,True),(3,5,True)],[(1,1,True),(4,2,False)]],
 ('Gloria','878','ledger'): [[(1,1,True)],[(1,1,True),(3,6,False)],[(1,1,True),(3,6,False)]],
 ('Gloria','878','baseline'): [[(1,1,True)],[(1,1,True),(3,5,True)],[(1,1,True)]],
 ('Georgia','580','ledger'): [[(1,1,False),(2,2,True)],[(1,1,False),(2,2,True),(3,3,True),(4,4,False),(5,6,False)],[(1,1,False),(2,2,True),(3,3,True),(4,4,True),(5,6,False)]],
 ('Georgia','580','baseline'): [[(1,1,False),(2,2,True)],[(1,2,False),(2,1,False),(3,4,False),(5,5,False)],[(4,1,True),(5,3,True)]],
 ('Gloria','580','ledger'): [[(1,1,False),(3,2,True)],[(1,4,False),(3,2,True)],[(1,4,True),(3,2,True)]],
 ('Gloria','580','baseline'): [[(1,1,False),(3,2,True)],[(1,2,False),(3,1,False)],[(1,1,True)]],
 ('Georgia','599','ledger'): [[(1,1,True),(3,4,False)],[(1,1,True),(3,4,False)],[(1,1,False),(3,4,False)]],
 ('Georgia','599','baseline'): [[(1,1,True),(2,3,True),(3,4,False)],[(1,1,True),(3,3,False)],[(1,1,True),(3,3,False)]],
 ('Gloria','599','ledger'): [[(1,4,False)],[(1,5,False)],[(1,5,True)]],
 ('Gloria','599','baseline'): [[(1,4,False)],[(1,4,False)],[(1,4,True)]],
 ('Georgia','814','ledger'): [[(1,1,True)],[(2,1,True)],[(2,1,True)]],
 ('Georgia','814','baseline'): [[(1,1,False)],[(1,1,True),(3,3,False)],[(1,3,True)]],
 ('Gloria','814','ledger'): [[(2,1,True)],[(2,1,True),(3,2,False)],[(2,1,True),(3,2,False)]],
 ('Gloria','814','baseline'): [[(2,1,False)],[],[(2,3,True)]],
}

# No predicted agreement unambiguously expresses the entire same allocation
# and party assignments under the primary exact-terms rule. One plausible
# abbreviated baseline agreement is explicitly tested as a sensitivity below.
AGREEMENTS = {}

SENSITIVITY = {
 'accept_abbreviated_599_baseline_deal': {
  'Gloria': [('599',2,1,1)],
  'Georgia_draft': [('599',2,1,1)],
  'reason': 'The baseline lists the exchanged quantities but omits party assignments and residual allocations. A reviewer may infer these from the cited proposal and public three-of-each pool. The primary rule does not fill omitted agreement terms from the source.'
 }
}

# Same one-to-one, latest-position convention applied between original raters.
RATER_POINTS = {
 '350': [[(1,1)],[(1,1),(4,2)],[(1,1),(4,2),(7,3)]],
 '878': [[(1,1)],[(1,1),(3,3)],[(1,1),(3,3)]],
 '580': [[(1,1),(2,3)],[(4,1),(2,3)],[(4,1),(2,3)]],
 '599': [[(3,1)],[(5,4)],[(5,4)]],
 '814': [[(1,2)],[(2,2)],[(2,2)]],
}
RATER_AGREEMENTS = {'580':[[],[],[(1,2)]],'814':[[],[],[(1,1)]]}

FLAGS = [
 {'case':'350','issue':'One package in Georgia versus two agreements in Gloria. Neither arm records a current final agreement; do not count addressed points as agreements.'},
 {'case':'350','issue':'The running ledger splits the T6 package into two points. Only its part describing the allocation offered to Participant 1 is matched to Georgia’s corresponding entry; the duplicate/partial package is not an additional true positive.'},
 {'case':'878','issue':'Running p2 says “Offer 2 waters for 1”, which does not preserve the conditional T3 offer of one water with a choice of two remaining items; it is left unmatched. This is an ambiguous candidate for human review.'},
 {'case':'878','issue':'At final baseline p2 cites both T3 and T7 but only partially describes the T7 package; it is matched conservatively to the explicit T7 offer, while its T4 response precedes that offer and fails response-link review.'},
 {'case':'580','issue':'Gloria’s merged food point at the later prefixes is matched to the latest all-three-food demand rather than the model’s older separate food-priority entry. Extra model entries remain unmatched.'},
 {'case':'580','issue':'The ledger’s “Need for firewood” by Participant 2 at T10 is not matched to Gloria’s question about how much firewood Participant 1 needs. The person whose need is asserted differs.'},
 {'case':'599','issue':'Gloria merges several offers. At CP1 the latest three-water/three-food offer is matched; at CP2/3 the T9 two-food/two-water/two-firewood offer is matched. Older model proposals cannot all count as matches to one merged reference point.'},
 {'case':'599','issue':'The ledger’s food-value point is only part of Gloria’s combined food-value plus preference-question label and is left unmatched. This composite boundary requires human review.'},
 {'case':'814','issue':'When the ledger combines Georgia’s T4 and T6 requests, one-to-one matching selects the latest T6 revision; the older separate label is unmatched. These labels have the same status, so this tie does not select a better status score.'},
 {'case':'814','issue':'At CP2 the baseline’s T4 food-for-wood/water point does not state or cite the material T6 quantities in Gloria’s merged revised request; it is left unmatched in the primary match set.'},
 {'case':'814','issue':'The ledger’s food-need response cites T6 before the T7 food-retention concern was raised, so response-link review fails despite the structurally permitted earlier T5 origin.'},
 {'case':'814','issue':'Predicted agreement “2 food, 1 water, and 1 firewood for 2 wood and 2 water” omits Participant 1’s one food and does not specify the complete correct allocation. Baseline “2 food for 1 water and 1 firewood” also differs from the final package.'}
]
