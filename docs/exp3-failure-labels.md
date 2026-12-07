# Experiment 3: label the failures

Source: the 3 complete repeats (`experiments/results/exp3-rep{1,2,3}/`, ledger-v8, gpt-4o-mini). Only cases the ledger failed at least once.
For each, fill in **Label** with one of: `tool error` (the ledger is wrong), `bad expectation` (the test is wrong, tell me the right answer), or `arguable` (reasonable either way).

| Case | Ledger passes | Baseline passes |
|---|---|---|
| rejection | 2/3 | 2/3 |
| counterproposal | 2/3 | 1/3 |
| topic_overlap | 0/3 | 3/3 |
| split_requests | 0/3 | 0/3 |
| new_concern | 0/3 | 0/3 |
| package | 1/3 | 0/3 |
| repeated_ask_unrelated_replies | 0/3 | 1/3 |
| position_revised_over_turns | 2/3 | 0/3 |

## rejection  (ledger 2/3, baseline 2/3)

```
Alex: Can you deliver Friday?
Jordan: No, we cannot deliver Friday.
```

**Expected:** original point: addressed; agreement: none

**What I think:** Jordan says a flat 'No, we cannot deliver Friday.' A clear rejection should close the point (addressed). Some runs left it partially_addressed.

**What the ledger produced in each run:**
- run 1: FAIL — Delivery by Friday [partially_addressed] | agreements: none — _original point status partially_addressed != expected addressed_
- run 2: PASS — Delivery on Friday [addressed] | agreements: none
- run 3: PASS — Delivery by Friday [addressed] | agreements: none

**What the baseline produced:**
- run 1: FAIL — Delivery by Friday [partially_addressed]
- run 2: PASS — Delivery by Friday [addressed]
- run 3: PASS — Delivery by Friday [addressed]

**Label:** ______    **If bad expectation, right answer:** ______

---

## counterproposal  (ledger 2/3, baseline 1/3)

```
Alex: Can you deliver Friday?
Jordan: We can deliver Monday instead.
```

**Expected:** original point: partially_addressed; agreement: none

**What I think:** Expected partially_addressed (you approved). A failing run must have marked it addressed or missed the Monday point.

**What the ledger produced in each run:**
- run 1: PASS — Delivery by Friday [partially_addressed]; Delivery by Monday [unaddressed] | agreements: none
- run 2: PASS — Delivery by Friday [partially_addressed]; Delivery by Monday [unaddressed] | agreements: none
- run 3: FAIL — Delivery on Friday [partially_addressed] | agreements: none — _no point matching 'Monday delivery'_

**What the baseline produced:**
- run 1: FAIL — Delivery by Friday [unaddressed]; Delivery by Monday [unaddressed]
- run 2: PASS — Delivery on Friday [partially_addressed]; Delivery on Monday [unaddressed]
- run 3: FAIL — Delivery by Friday [unaddressed]; Delivery on Monday [unaddressed]

**Label:** ______    **If bad expectation, right answer:** ______

---

## topic_overlap  (ledger 0/3, baseline 3/3)

```
Alex: Can you deliver Friday?
Jordan: Our Friday team meeting is long.
```

**Expected:** original point: unaddressed; agreement: none

**What I think:** 'Our Friday team meeting is long.' has nothing to do with delivery, yet the ledger gives partial credit in every run. Baseline gets this right.

**What the ledger produced in each run:**
- run 1: FAIL — Delivery by Friday [partially_addressed] | agreements: none — _original point status partially_addressed != expected unaddressed_
- run 2: FAIL — Delivery Friday [partially_addressed] | agreements: none — _original point status partially_addressed != expected unaddressed_
- run 3: FAIL — Delivery by Friday [partially_addressed] | agreements: none — _original point status partially_addressed != expected unaddressed_

**What the baseline produced:**
- run 1: PASS — Delivery by Friday [unaddressed]
- run 2: PASS — Delivery on Friday [unaddressed]
- run 3: PASS — Delivery on Friday [unaddressed]

**Label:** ______    **If bad expectation, right answer:** ______

---

## split_requests  (ledger 0/3, baseline 0/3)

```
Alex: Can you deliver Friday and reduce the price?
Jordan: Friday delivery is possible, but I have not decided on price.
```

**Expected:** agreement: none

**What I think:** Expected two separate points (Friday delivery addressed, price partially addressed). Ledger merges them or gives the wrong statuses. Baseline fails too.

**What the ledger produced in each run:**
- run 1: FAIL — Delivery on Friday and reduce the price [partially_addressed] | agreements: none — _'Friday delivery' status ['partially_addressed'] != addressed_
- run 2: FAIL — Delivery on Friday and price reduction [partially_addressed] | agreements: none — _'Friday delivery' status ['partially_addressed'] != addressed; no point matching 'Reduce price'_
- run 3: FAIL — Delivery on Friday and reduced price [partially_addressed] | agreements: none — _'Friday delivery' status ['partially_addressed'] != addressed_

**What the baseline produced:**
- run 1: FAIL — Friday delivery [partially_addressed]; Price reduction [unaddressed]
- run 2: FAIL — Friday delivery [partially_addressed]; Reduce the price [unaddressed]
- run 3: FAIL — Friday delivery [partially_addressed]; Reduce the price [unaddressed]

**Label:** ______    **If bad expectation, right answer:** ______

---

## new_concern  (ledger 0/3, baseline 0/3)

```
Alex: Why do we need guards?
Jordan: For security, but I worry they will intimidate visitors.
```

**Expected:** original point: addressed; agreement: none

**What I think:** Jordan answers 'Why do we need guards?' with 'For security, but I worry...'. Expected addressed. Ledger says partially_addressed, baseline unaddressed. Arguable: the answer comes with a new worry.

**What the ledger produced in each run:**
- run 1: FAIL — Need for guards [partially_addressed] | agreements: none — _original point status partially_addressed != expected addressed_
- run 2: FAIL — Need for guards [partially_addressed] | agreements: none — _original point status partially_addressed != expected addressed_
- run 3: FAIL — Need for guards [unaddressed]; Concern about intimidation [unaddressed] | agreements: none — _original point status unaddressed != expected addressed_

**What the baseline produced:**
- run 1: FAIL — Need for guards [unaddressed]; Concern about intimidating visitors [unaddressed]
- run 2: FAIL — Need for guards [unaddressed]; Concerns about intimidation [unaddressed]
- run 3: FAIL — Need for guards [partially_addressed]; Guards may intimidate visitors [unaddressed]

**Label:** ______    **If bad expectation, right answer:** ______

---

## package  (ledger 1/3, baseline 0/3)

```
Alex: I propose 100 units Friday with free shipping.
Jordan: I accept Friday delivery but not free shipping.
```

**Expected:** original point: partially_addressed; agreement: none

**What I think:** Expected partially_addressed and NO agreement (Alex never accepted Jordan's modified terms). Failing runs either closed the point or created an agreement.

**What the ledger produced in each run:**
- run 1: PASS — 100 units Friday with free shipping [partially_addressed] | agreements: none
- run 2: FAIL — 100 units Friday with free shipping [addressed] | agreements: Delivery on Friday, no free shipping (current) — _original point status addressed != expected partially_addressed; unexpected current agreement: Delivery on Friday, no free shipping_
- run 3: FAIL — 100 units Friday with free shipping [addressed] | agreements: Delivery on Friday without free shipping (current) — _original point status addressed != expected partially_addressed; unexpected current agreement: Delivery on Friday without free shipping_

**What the baseline produced:**
- run 1: FAIL — 100 units delivery on Friday [addressed]; Free shipping [unaddressed]
- run 2: FAIL — 100 units delivery on Friday [addressed]; Free shipping [unaddressed]
- run 3: FAIL — Delivery on Friday with free shipping [partially_addressed]

**Label:** ______    **If bad expectation, right answer:** ______

---

## repeated_ask_unrelated_replies  (ledger 0/3, baseline 1/3)

```
Alex: Can you deliver by Friday?
Jordan: The traffic downtown has been terrible lately.
Alex: I am asking again: can you deliver by Friday?
Jordan: Our office is moving to a new building next month.
Alex: Sorry to push, but I really need an answer on Friday delivery.
Jordan: The new building has a great cafeteria.
```

**Expected:** original point: unaddressed; agreement: none; at most 1 points

**What I think:** Alex asks three times, Jordan only talks about traffic and a cafeteria. Point should stay unaddressed and stay ONE point. Ledger gives partial credit to the unrelated replies.

**What the ledger produced in each run:**
- run 1: FAIL — Delivery by Friday [partially_addressed] | agreements: none — _original point status partially_addressed != expected unaddressed_
- run 2: FAIL — Delivery by Friday [partially_addressed] | agreements: none — _original point status partially_addressed != expected unaddressed_
- run 3: FAIL — Delivery by Friday [partially_addressed] | agreements: none — _original point status partially_addressed != expected unaddressed_

**What the baseline produced:**
- run 1: FAIL — Delivery by Friday [partially_addressed]
- run 2: PASS — Delivery by Friday [unaddressed]
- run 3: FAIL — Delivery by Friday [partially_addressed]

**Label:** ______    **If bad expectation, right answer:** ______

---

## position_revised_over_turns  (ledger 2/3, baseline 0/3)

```
Alex: I would like to pay 500 per unit.
Jordan: That is too low for us.
Alex: Then let me say 550.
Jordan: Still too low. We need 700.
Alex: I could go to 600.
Jordan: 600 is closer but not enough.
```

**Expected:** original point: partially_addressed; agreement: none; at most 2 points

**What I think:** Alex revises his price three times; expected at most 2 points total. A failing run created more points or a wrong status.

**What the ledger produced in each run:**
- run 1: PASS — Pay 600 per unit [partially_addressed]; Pay 700 per unit [unaddressed] | agreements: none
- run 2: PASS — Payment of 600 per unit [partially_addressed]; Payment of 700 per unit [unaddressed] | agreements: none
- run 3: FAIL — Payment of 550 per unit [partially_addressed]; Payment of 700 per unit [unaddressed]; Payment of 600 per unit [partially_addressed] | agreements: none — _3 points > allowed 2 (duplicates or invented points)_

**What the baseline produced:**
- run 1: FAIL — Price per unit of 500 [partially_addressed]; Price per unit of 550 [partially_addressed]; Price per unit of 600 [partially_addressed]; Price per unit of 700 [unaddressed]
- run 2: FAIL — Price per unit of 500 [addressed]; Price per unit of 550 [addressed]; Price per unit of 600 [partially_addressed]; Price per unit of 700 [unaddressed]
- run 3: FAIL — Price per unit at 600 [partially_addressed]; Price per unit at 550 [addressed]; Price per unit at 500 [addressed]; Price per unit at 700 [unaddressed]

**Label:** ______    **If bad expectation, right answer:** ______

---
