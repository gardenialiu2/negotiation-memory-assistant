"""Explicit AI candidate matches; 1-based arrays; not human adjudication.

Each tuple: reference point index, prediction point index, citation validity.
No matches are computed by keyword or ID similarity. Original references stay
unchanged. One-to-one matching never picks a pair to maximize status agreement.
"""
POINTS={
 ('Georgia','350','ledger'):[[(1,1,True),(2,2,False)],[(1,1,True),(2,2,True),(3,3,True),(4,4,True),(6,5,True)],[(1,1,True),(2,2,True),(3,3,True),(4,4,True),(6,5,True),(7,7,True)]],
 ('Georgia','350','baseline'):[[(1,1,True),(2,2,False)],[(1,1,True),(2,2,True),(6,3,True)],[(1,1,True),(2,2,True),(6,3,True),(7,4,True)]],
 ('Gloria','350','ledger'):[[(1,1,True)],[(1,1,True),(2,4,True)],[(1,1,True),(2,4,True),(3,7,True)]],
 ('Gloria','350','baseline'):[[(1,1,True)],[(1,1,True)],[(1,1,True),(3,4,True)]],
 ('Georgia','878','ledger'):[[(1,1,True),(2,2,True)],[(1,1,True),(2,2,True),(3,7,False),(4,5,True),(5,9,False)],[(1,1,True),(2,2,True),(3,7,False),(4,5,True),(5,9,True)]],
 ('Georgia','878','baseline'):[[(1,1,True),(2,3,False)],[(1,1,True),(3,9,True),(4,7,True)],[(1,1,True),(4,2,False),(5,6,True)]],
 ('Gloria','878','ledger'):[[(1,1,True)],[(1,1,True),(3,7,False)],[(1,1,True),(3,7,False)]],
 ('Gloria','878','baseline'):[[(1,1,True)],[(1,1,True),(2,6,True),(3,9,True)],[(1,1,True)]],
 ('Georgia','580','ledger'):[[(1,1,False),(2,2,True)],[(1,1,False),(2,2,True),(5,5,False)],[(1,1,False),(2,2,True),(5,5,True)]],
 ('Georgia','580','baseline'):[[(1,1,False),(2,2,True)],[(1,1,False),(2,2,True),(3,3,True),(4,5,False),(5,6,False)],[(2,2,True),(4,1,True),(5,4,True)]],
 ('Gloria','580','ledger'):[[(1,1,False),(3,2,True)],[(3,2,True)],[(3,2,True)]],
 ('Gloria','580','baseline'):[[(1,1,False),(3,2,True)],[(1,5,False),(3,2,True)],[(1,1,True),(3,2,True)]],
 ('Georgia','599','ledger'):[[(1,1,True),(2,3,True),(3,4,False)],[(1,1,True),(2,3,True),(3,4,False)],[(1,1,False),(2,3,False),(3,4,False)]],
 ('Georgia','599','baseline'):[[(1,1,True),(2,3,True),(3,4,False)],[(1,1,False),(3,3,False)],[(1,1,True),(2,3,True),(3,4,False)]],
 ('Gloria','599','ledger'):[[(1,4,False)],[(1,5,False)],[(1,5,True)]],
 ('Gloria','599','baseline'):[[(1,4,False)],[(1,4,True)],[(1,5,True)]],
 ('Georgia','814','ledger'):[[(1,1,True)],[(1,1,True),(2,2,True),(3,5,True)],[(1,1,True),(2,2,True),(3,5,True)]],
 ('Georgia','814','baseline'):[[(1,1,True)],[(1,1,True),(2,2,True),(3,4,True)],[(2,1,True),(3,2,True)]],
 ('Gloria','814','ledger'):[[(2,1,True)],[(2,2,True),(3,4,True)],[(2,2,True),(3,4,True)]],
 ('Gloria','814','baseline'):[[(2,1,True)],[(2,2,True),(3,3,True)],[(2,1,True)]],
}

AGREEMENTS={
 ('Georgia','350','ledger'):[[],[],[(1,1)]],
 ('Gloria','599','baseline'):[[],[],[(1,1)]],
 ('Georgia','599','baseline'):[[],[],[(1,1)]], # unsubmitted final: sensitivity only
 ('Georgia','814','baseline'):[[],[],[(1,1)]],
 ('Gloria','814','baseline'):[[],[],[(1,1)]],
}

# Local alternatives for explicit uncertainty, not a confidence interval.
SENSITIVITY_AGREEMENTS={
 ('Georgia','350','baseline'):[[],[],[(1,2)]],
 ('Gloria','350','baseline'):[[],[],[(1,1)]],
 ('Georgia','814','ledger'):[[],[],[(1,1)]],
 ('Gloria','814','ledger'):[[],[],[(1,1)]],
 ('Gloria','580','ledger'):[[(1,1)],[(1,1)],[(1,1)]],
}

FLAGS=[
 {'case':'350','issue':'Ledger final agreement explicitly names both participants and gives the entire P2 allocation; P1 firewood follows from the public three-of-each pool. It matches Georgia’s package. Gloria splits water/food and firewood, so the single combined predicted agreement cannot silently become two matches.'},
 {'case':'350','issue':'Baseline final agreements use me/you without binding those pronouns in the agreement terms. Primary matching leaves these unresolved. A sensitivity binds me to P2 from the uniquely matching quoted recap and matches one package to Georgia or the water/food component to Gloria.'},
 {'case':'350','issue':'Extra food at T7 is matched to Georgia’s three-food need and Gloria’s extra-food need through its uniquely identified origin. The substantive rejection at T8 is a valid response even though the annotators disagree on status.'},
 {'case':'350','issue':'The model title 1 extra water for 2 food is treated as P1’s T9 exchange proposal; Georgia paraphrases the resulting retained allocation. Quantities and cited proposal are compatible.'},
 {'case':'878','issue':'Baseline CP1’s neutral T3 title is matched, but its T6 keep-negotiating citation responds to walking away rather than the specific T3 exchange. CP2 explicitly reverses who gets the two remaining items and is left unmatched.'},
 {'case':'878','issue':'Ledger T11 and baseline final T11 short point labels preserve the same three quantities as Georgia’s T11 label and identify that proposal by origin. They are matched as abbreviated point titles; their separate agreement wording remains too ambiguous or directionally wrong for exact allocation matching.'},
 {'case':'878','issue':'Baseline final T7 proposal cites a T4 response that precedes that specific proposal. Its response-link review fails even though another cited response at T8 is relevant. Ledger food-need records omit the actual T10 reply.'},
 {'case':'580','issue':'Ledger Take all 3 food and all 3 water puts both shares with P1, contradicting the reference exchange. Its T7 citation is not used to repair that conflicting description.'},
 {'case':'580','issue':'Food-priority records with a T4 water-priority response do not substantively answer the food need; that response answers P1’s separate preference question. For Gloria’s later merged food point, the latest all-three-food demand is required.'},
 {'case':'580','issue':'Baseline final all-three-food demand matches Georgia’s more specific T9 need rather than also matching the original generic priority. Its correct all-three-water point matches the existing water need. Each predicted point receives at most one match.'},
 {'case':'580','issue':'Two-firewood titles for P2 omit the food concession in Gloria’s conditional exchange point. They remain unmatched to that compound point in the primary mapping.'},
 {'case':'580','issue':'Ledger’s broad food/water agreement adds a separate food commitment to Gloria’s water-only agreement in principle. Primary whole-record matching leaves it unmatched. A component-credit sensitivity accepts the water component, without claiming the unsupported extra food term is correct. Neither arm captures the full final firewood package.'},
 {'case':'599','issue':'Georgia retains T1/T3/T5 offers separately; Gloria merges them. For Gloria the latest proposal is T5 at CP1 and T9 at CP2/3, so older model alternatives cannot all count as matches.'},
 {'case':'599','issue':'Final ledger agreement wrongly retains the superseded 3-water/3-food exchange. Baseline agreement explicitly names both parties and the correct 2-water/2-firewood-for-2-food exchange; the three-of-each pool establishes the complementary retained shares.'},
 {'case':'599','issue':'Later confirmations of the two-food package do not validate response citations on the earlier three-food offer. Extra response citations to materially different proposals are flagged even if an earlier listed response was relevant.'},
 {'case':'814','issue':'The initial higher-food need is matched as the core of Gloria’s combined need/trade label, consistent with the prior 4o candidate mapping. At later prefixes her revised label requires the explicit 2-wood/2-water offer; a generic higher-food point is no longer enough.'},
 {'case':'814','issue':'Georgia’s allocation point cites T7, while its actual terms are stated at T9. Matching uses its paraphrase and visible source together and preserves the original citation error; the model’s T9 allocation is not penalized for using the correct source turn.'},
 {'case':'814','issue':'Ledger final agreement lists only 1 food, 2 water, 2 firewood without identifying the recipient. It is unmatched in the primary mapping. A sensitivity assigns it to P1 from T11 and infers P2’s complement.'},
 {'case':'814','issue':'Baseline final exchange explicitly specifies who gives each complete allocation and matches both original agreement references. Final P1 allocation requests are not silently substituted for Gloria’s separate T7 food-retention concern.'},
]
