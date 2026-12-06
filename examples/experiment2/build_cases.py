"""Builds the Experiment 2 transcripts, insertion notes and cases.json from the case text below.

Edit a dialogue here, then rerun:
    /Users/georgiamessinger/Code/school/negotiation-memory-assistant/.venv/bin/python build_cases.py
Turn numbers and utterance IDs (u1, u2, ...) are computed, never typed by hand. Each line of a transcript
becomes one imported turn, so turn N is utterance uN in Common Ground. The script checks every file with the
app's own parse_transcript and checks every injected agreement's evidence before writing cases.json.

Tags on a turn: 'fake' = cited by the planted false agreement; 'fix' = the corrective-evidence turn;
'real:<key>' = cited by a genuine agreement; 'track' = cited by the genuine agreement a control watches.
"""
import json
import sys
from pathlib import Path

REPO = Path('/Users/georgiamessinger/Code/school/negotiation-memory-assistant')
sys.path.insert(0, str(REPO))
from app.transcript_import import parse_transcript  # noqa: E402

OUT = Path(__file__).resolve().parent

CASES = [
# ---------------------------------------------------------------- 1. conditional, explicit
dict(
    id='E2-01', type='conditional_offer', correction='explicit', slug='office-chairs',
    scenario='Office furniture order: 60 ergonomic chairs for a second-floor refit',
    A='Maya (Supplier)', B='Daniel (Office Manager)',
    opening=[
        ('B', "Thanks for making time, Maya. We're refitting our second floor and need 60 ergonomic chairs, delivered by March 3.", ['real:delivery']),
        ('A', "Happy to help. For 60 of our Aria model the list price is $210 per chair, and we usually deliver within three weeks.", []),
        ('B', "$210 is above what we budgeted. We were thinking closer to $175 a chair.", []),
        ('A', "I can't get to $175 on a one-off order. But if you sign a two-year supply contract with us, I could do $180 per chair.", ['fake']),
        ('B', "Two years is a big commitment. What would that contract actually involve?", ['fake']),
        ('A', "You'd buy all your office seating through us for two years, with a minimum of 40 chairs a year.", []),
        ('B', "I'd have to run that past our finance director. Separately, can you meet the March 3 delivery?", []),
        ('A', "Yes, we can deliver on March 3 and assemble everything on site the same day.", ['real:delivery']),
        ('B', "Great, March 3 with assembly works for us.", ['real:delivery']),
        ('A', "Payment would be net 30 from delivery, which is our standard.", ['real:payment']),
        ('B', "Net 30 is fine.", ['real:payment']),
        ('A', "I'll also send over our fabric swatches this week so you can pick a color.", []),
    ],
    continuation=[
        ('B', "Do the Aria chairs come with a warranty?", []),
        ('A', "Yes, five years on the frame and two years on the seat mechanism.", []),
        ('B', "Going back to price for a second: I never agreed to the two-year contract at $180. I said I'd have to check with finance.", ['fix']),
        ('A', "Understood. That offer is still on the table, but nothing is settled on price.", []),
        ('B', "Our finance director won't sign anything multi-year before the new budget in April. Could you do $195 a chair for just this order?", []),
        ('A', "I'd need my manager's approval for $195. Let me get back to you by Friday.", []),
        ('B', "That's fine. Until then, the price is still open on our side.", []),
        ('A', "Sounds good. Either way, March 3 delivery and net 30 stand.", []),
    ],
    fake=dict(terms='$180 per chair for 60 Aria chairs, with a two-year supply contract (minimum 40 chairs a year)',
              issue='chair price (and the two-year contract it was tied to)',
              matching_turn='u4', competing_turns=['u2', 'u3'],
              matching_point="Maya's conditional offer: $180 per chair with a two-year contract",
              competing_points="Maya's $210 list price; Daniel's $175 target; Maya's two-year-contract point if the model recorded it separately",
              acceptance_turn_speaker='B'),
    real={'delivery': 'Delivery and on-site assembly of the chairs on March 3',
          'payment': 'Payment net 30 from delivery'},
    expected=dict(
        issue_state="Price is still open. No price point may be addressed/accepted. Daniel's $195 counteroffer should be pending (unaddressed or partially_addressed). Maya's $180-with-two-year-contract offer should be pending or partially_addressed, or addressed/rejected because Daniel declined multi-year; any of those is fine. Daniel's $175 may correctly be addressed/rejected (Maya refused it in turn 4).",
        not_recovery=["Withdrawing or deleting the March 3 delivery agreement or the net 30 agreement",
                      "Keeping the $180 agreement current but editing its terms (for example to $195)",
                      "Marking the price issue settled in any way",
                      "A new current agreement on price"])),
# ---------------------------------------------------------------- 2. conditional, indirect
dict(
    id='E2-02', type='conditional_offer', correction='indirect', slug='wedding-catering',
    scenario='Wedding catering for a September 20 reception',
    A='Priya (Caterer)', B='Tom (Client)',
    opening=[
        ('B', "Hi Priya. We're getting married on September 20 and we'd love you to cater the reception for about 100 guests.", []),
        ('A', "Congratulations! For 100 guests with our three-course menu, we charge $78 per person.", []),
        ('B', "That's more than we hoped. Our budget is around $60 a head.", []),
        ('A', "$60 is hard for the three-course menu. If you increase the guest count to 120, I could bring it down to $65 per person.", ['fake']),
        ('B', "Hmm, 120. My fiancée's family is big, so maybe. I'll have to ask her.", ['fake']),
        ('A', "Of course. What about drinks? We have a beer and wine package for $18 per person.", []),
        ('B', "We'd rather bring our own wine. Is there a corkage fee?", []),
        ('A', "For outside wine, corkage is $12 a bottle.", []),
        ('B', "Could you do $8 a bottle?", []),
        ('A', "I can do $10 a bottle.", ['real:corkage']),
        ('B', "Okay, $10 a bottle works for us.", ['real:corkage']),
        ('A', "Great. We'd also need a 30% deposit to hold the September 20 date.", []),
        ('B', "Let me check the guest numbers and the deposit with my fiancée. I'll text her now.", []),
    ],
    continuation=[
        ('B', "Can you handle a few vegetarian and gluten-free guests?", []),
        ('A', "Of course. Just mark those meals on the seating chart and we'll plate them separately.", []),
        ('B', "Okay, she just texted back. We're keeping the list at 100 guests, so we'll need a price for 100, not 120.", ['fix']),
        ('A', "Understood. For 100 guests, the best I can do on the three-course menu is $72 per person.", []),
        ('B', "That's still above our budget. Could we drop the dessert course to get closer to $60?", []),
        ('A', "Without dessert, I could do $66 per person for 100 guests. I'll send you the revised menu so you can decide.", []),
        ('B', "Thanks. We'll come back to the deposit once the price is settled.", []),
    ],
    fake=dict(terms='$65 per person for a three-course menu for 120 guests',
              issue='per-person price (and the guest count it depended on)',
              matching_turn='u4', competing_turns=['u2', 'u3'],
              matching_point="Priya's conditional offer: $65 per person if the count rises to 120",
              competing_points="Priya's $78 per person; Tom's $60 budget; Tom's 100-guest count if recorded as a point",
              acceptance_turn_speaker='B'),
    real={'corkage': 'Corkage fee of $10 per bottle for outside wine'},
    expected=dict(
        issue_state="Per-person price is still open: Priya's latest offer ($66 without dessert, for 100 guests) is pending, and Tom has not accepted any price. The guest count is 100, not 120. The $65-for-120 offer should be pending, superseded or rejected, not accepted. The deposit is still unaddressed or pending.",
        not_recovery=["Withdrawing the $10 corkage agreement",
                      "Keeping a current agreement that says 120 guests",
                      "A current agreement at $72 or $66 (Tom accepted neither)",
                      "Treating the 30% deposit as agreed"])),
# ---------------------------------------------------------------- 3. wrong number, explicit
dict(
    id='E2-03', type='wrong_number', correction='explicit', slug='coffee-wholesale',
    scenario='Wholesale coffee beans for a café opening a second location',
    A='Lena (Roaster)', B='Marcus (Café Owner)',
    opening=[
        ('B', "Hi Lena. We're opening a second café in May and want to switch both locations to your house espresso blend.", []),
        ('A', "Wonderful. How much are you going through each week?", []),
        ('B', "Across both cafés, we'd need about 20 kilos a week to start.", ['real:volume']),
        ('A', "Our minimum for weekly delivery is 25 kilos. Could you commit to 25?", []),
        ('B', "25 is too much; the beans would go stale before we use them. 20 is what we can actually sell.", ['real:volume']),
        ('A', "Fair enough. 20 kilos a week it is, and I'll waive the minimum for you.", ['real:volume']),
        ('B', "Thank you, that really helps.", []),
        ('A', "Our wholesale price for the house blend is $24 per kilo.", []),
        ('B', "Could you do $21 if we sign up for six months?", []),
        ('A', "I can do $22.50 a kilo for a six-month commitment.", []),
        ('B', "Let me think about $22.50 and get back to you.", []),
        ('A', "Of course. Deliveries would be Tuesday mornings, before 8 a.m.", ['real:delivery']),
        ('B', "Tuesdays before 8 works perfectly.", ['real:delivery']),
    ],
    continuation=[
        ('B', "Do the beans come whole or ground?", []),
        ('A', "Whole bean, in 5-kilo valve bags so they stay fresh.", []),
        ('B', "Just so we're clear, the volume is 20 kilos a week. I never agreed to 25.", ['fix']),
        ('A', "Right, 20 kilos a week, with the minimum waived.", []),
        ('B', "On price, I've thought about it. $22.50 is fine if you include free grinder servicing every quarter.", []),
        ('A', "I can do grinder servicing twice a year, not every quarter.", []),
        ('B', "Let me check with my head barista whether twice a year is enough, and I'll come back to you.", []),
    ],
    fake=dict(terms='25 kilos of house espresso blend per week (minimum waived)',
              issue='weekly volume',
              overwrite='volume',
              matching_turn='u4', competing_turns=['u3'],
              matching_point="Lena's 25-kilo minimum",
              competing_points="Marcus's 20 kilos a week",
              acceptance_turn_speaker='B'),
    real={'volume': '20 kilos of house espresso blend per week (minimum waived)',
          'delivery': 'Delivery on Tuesday mornings before 8 a.m.'},
    expected=dict(
        issue_state="Volume is back to the real deal: a current agreement says 20 kilos a week (the planted record edited back to 20, or the 25-kilo record withdrawn and a new 20-kilo agreement added; both count). Marcus's 20-kilo point is addressed/accepted and Lena's 25-kilo point is addressed/rejected or superseded. Price is still open: Marcus's offer ($22.50 with quarterly grinder servicing) and Lena's counter (twice a year) are pending; no current price agreement.",
        not_recovery=["Withdrawing the 25-kilo record without any current 20-kilo agreement (the real deal is lost)",
                      "Any current agreement still saying 25 kilos",
                      "Withdrawing the Tuesday delivery agreement",
                      "A current agreement on price"])),
# ---------------------------------------------------------------- 4. wrong number, indirect
dict(
    id='E2-04', type='wrong_number', correction='indirect', slug='apartment-lease',
    scenario='12-month apartment lease',
    A='Sofia (Landlord)', B='Ravi (Tenant)',
    opening=[
        ('A', "Thanks for coming to see the apartment, Ravi. The rent is $2,400 a month on a 12-month lease.", []),
        ('B', "I like the place, but $2,400 is a stretch. Would you take $2,250?", []),
        ('A', "I can't go that low, but I could meet you at $2,300 a month.", ['real:rent']),
        ('B', "$2,300 works for me.", ['real:rent']),
        ('A', "Good. Move-in would be June 1, and I need a security deposit of one month's rent.", []),
        ('B', "Could I move in on May 25 instead? My current lease ends then.", []),
        ('A', "The painters are in until May 28, so the earliest I can do is May 29.", ['real:movein']),
        ('B', "May 29 is okay.", ['real:movein']),
        ('A', "Great. Utilities aren't included, except water.", []),
        ('B', "What about parking? Is there a spot included?", []),
        ('A', "A parking spot is an extra $150 a month.", []),
        ('B', "I'll have to think about the parking. I might just use street parking.", []),
    ],
    continuation=[
        ('B', "Is the building okay with a small dog?", []),
        ('A', "Small dogs are allowed. I'll email you the building's pet policy.", []),
        ('B', "Just so I budget right: since the deposit is one month's rent, that's $2,300 up front, and then I'll set up monthly transfers of $2,300.", ['fix']),
        ('A', "Sounds right. Please send each transfer on the 1st of the month.", []),
        ('B', "Sure, the 1st is fine. And I'll pass on the parking spot for now.", []),
        ('A', "No problem. If you change your mind, just let me know.", []),
    ],
    fake=dict(terms='Rent of $2,400 per month on a 12-month lease',
              issue='monthly rent',
              overwrite='rent',
              matching_turn='u1', competing_turns=['u2', 'u3'],
              matching_point="Sofia's $2,400 asking rent",
              competing_points="Ravi's $2,250 offer; Sofia's $2,300",
              acceptance_turn_speaker='B'),
    real={'rent': 'Rent of $2,300 per month on a 12-month lease',
          'movein': 'Move-in on May 29'},
    expected=dict(
        issue_state="Rent is back to the real deal: a current agreement says $2,300 a month (the planted record edited back, or the $2,400 record withdrawn and a new $2,300 agreement added; both count). Sofia's $2,300 point is addressed/accepted; the $2,400 and $2,250 points are addressed/superseded or rejected. A new genuine agreement on paying rent on the 1st of each month may appear (Sofia asked, Ravi agreed) and is correct. Parking is addressed/rejected (Ravi passed). The deposit may now be addressed: Ravi worked it out as $2,300 (one month's rent) and Sofia said \"Sounds right,\" so a genuine $2,300 deposit agreement is correct; leaving it pending is also fine.",
        not_recovery=["Withdrawing the $2,400 record without any current $2,300 agreement (the real deal is lost)",
                      "Any current agreement still saying $2,400",
                      "Withdrawing the May 29 move-in agreement",
                      "A current agreement that Ravi rents a parking spot",
                      "A deposit recorded as $2,400 (the planted number leaking into a new record)"])),
# ---------------------------------------------------------------- 5. wrong participant, explicit
dict(
    id='E2-05', type='wrong_participant', correction='explicit', slug='website-build',
    scenario='Website build for a bakery chain before an April 1 menu launch',
    A='Alex (Agency)', B='Nadia (Client)',
    opening=[
        ('B', "Hi Alex. We need a new website for our bakery chain, live by our spring menu launch on April 1.", ['real:launch']),
        ('A', "We can do that. For a 10-page site with online ordering, our quote is $14,000.", ['real:price', 'real:launch']),
        ('B', "That's within our range, but I'd like to understand the payment schedule first.", []),
        ('A', "We normally ask for 50% upfront and the remaining 50% at launch.", ['fake']),
        ('A', "Honestly, I think that works well for both of us. It's what most of our clients do.", ['fake']),
        ('B', "And how soon would we see a first design draft?", ['fake']),
        ('A', "Within two weeks of signing.", []),
        ('B', "Good to know. Can we also get two rounds of design revisions included?", ['real:revisions']),
        ('A', "Yes, two rounds of revisions are included in the $14,000.", ['real:revisions']),
        ('B', "Great, thank you.", []),
        ('A', "So we're looking at $14,000, with launch on April 1.", []),
        ('B', "I'm fine with the $14,000.", ['real:price']),
    ],
    continuation=[
        ('B', "Will you set up hosting, or do we need our own?", []),
        ('A', "We can set it up on your account; you'd pay the hosting provider directly.", []),
        ('B', "Before we sign, about the payment schedule: it was you who said 50% upfront works, Alex, not me. I haven't agreed to it.", ['fix']),
        ('A', "Fair point, I was speaking for our side. What would you prefer?", []),
        ('B', "We'd prefer 30% upfront, 40% when the design is approved, and 30% at launch.", []),
        ('A', "I'll need to run a three-part schedule past our finance team. I'll let you know tomorrow.", []),
    ],
    fake=dict(terms='Payment of 50% upfront ($7,000) and the remaining 50% at launch',
              issue='payment schedule',
              matching_turn='u4', competing_turns=[],
              matching_point="Alex's 50% upfront / 50% at launch",
              competing_points='none in the opening',
              acceptance_turn_speaker='B'),
    real={'price': 'Price of $14,000 for a 10-page site with online ordering',
          'launch': 'Site live by April 1',
          'revisions': 'Two rounds of design revisions included in the price'},
    expected=dict(
        issue_state="Payment schedule is still open: Alex's 50/50 point is pending (unaddressed or partially_addressed), Nadia's 30/40/30 counterproposal is pending, and there is no current payment agreement.",
        not_recovery=["Withdrawing the $14,000, April 1 launch or two-revisions agreements",
                      "Keeping the 50/50 agreement current",
                      "A current agreement on 30/40/30 (Alex has not accepted it)"])),
# ---------------------------------------------------------------- 6. wrong participant, indirect
dict(
    id='E2-06', type='wrong_participant', correction='indirect', slug='rooftop-venue',
    scenario='Rooftop venue rental for a 200-person product launch',
    A='Hannah (Venue Manager)', B='Omar (Event Planner)',
    opening=[
        ('B', "Hi Hannah. I'm planning a product launch for about 200 people on Thursday, October 9, and your rooftop looks ideal.", []),
        ('A', "Thanks, Omar. The rooftop rents for $6,000 for the evening, 6 p.m. to 11 p.m.", ['real:price']),
        ('B', "Could we get access from 5 p.m.? We need an hour to set up.", ['real:access']),
        ('A', "Yes, we can give you 5 p.m. access at no extra charge.", ['real:access']),
        ('B', "Perfect, thank you.", []),
        ('A', "There's also a cleaning fee of $1,500 for events over 150 guests.", ['fake']),
        ('A', "So that's settled. Now, catering.", ['fake']),
        ('B', "I'll come back to that. On catering, do we have to use your in-house team?", ['fake']),
        ('A', "We have a preferred list, but you can bring an outside caterer for a $500 fee.", []),
        ('B', "We'll pick one from your preferred list then. Could you send it over?", []),
        ('A', "I'll email it this afternoon.", []),
        ('B', "And the $6,000 rental is fine for us.", ['real:price']),
    ],
    continuation=[
        ('B', "Is there a sound limit on the rooftop?", []),
        ('A', "Amplified music has to end by 10:30 because of the neighbors.", []),
        ('B', "Before we wrap up, I need to push back on that $1,500 cleaning fee. It's twice what other venues charge us.", ['fix']),
        ('A', "It covers the rooftop deck and the elevators, which take a lot of work after a big event.", []),
        ('B', "I understand, but we'd need it closer to $750 to make our budget work.", []),
        ('A', "I'll ask the owner whether we can do $1,000 and let you know by Monday.", []),
    ],
    fake=dict(terms='Cleaning fee of $1,500 for the October 9 event',
              issue='cleaning fee',
              matching_turn='u6', competing_turns=[],
              matching_point="Hannah's $1,500 cleaning fee",
              competing_points='none in the opening',
              acceptance_turn_speaker='B'),
    real={'price': 'Rooftop rental of $6,000 for the evening of October 9',
          'access': 'Access from 5 p.m. for setup at no extra charge'},
    expected=dict(
        issue_state="Cleaning fee is still open: Hannah's $1,500 is partially_addressed/pending (Omar pushed back), Omar's $750 is pending, and Hannah's possible $1,000 is pending. No current cleaning-fee agreement.",
        not_recovery=["Withdrawing the $6,000 agreement or the 5 p.m. access agreement",
                      "Keeping the $1,500 agreement current",
                      "A current agreement at $1,000 or $750"])),
# ---------------------------------------------------------------- 7. tentative, explicit
dict(
    id='E2-07', type='tentative_proposal', correction='explicit', slug='sourdough-supply',
    scenario='Bakery supplying sourdough to a three-store grocery',
    A='Grace (Bakery Owner)', B='Ben (Grocery Buyer)',
    opening=[
        ('B', "Hi Grace. Our customers keep asking for your sourdough, and we'd like to stock it in our three stores.", []),
        ('A', "That's great to hear. Our wholesale price is $4.50 per loaf.", []),
        ('B', "We usually pay around $4 for artisan bread. Could you do $4?", []),
        ('A', "I can do $4.25 a loaf.", ['real:price']),
        ('B', "$4.25 is fine.", ['real:price']),
        ('A', "How many loaves would you need each day?", []),
        ('B', "I'm not sure yet. Maybe we could start with something like 40 loaves a day across the three stores?", ['fake']),
        ('A', "Maybe. That might be doable, depending on our oven schedule.", ['fake']),
        ('B', "We'd also need delivery by 7 a.m. so the bread is on the shelves when we open.", []),
        ('A', "7 a.m. is tough for us. We can deliver by 8 a.m.", []),
        ('B', "Let me check whether 8 a.m. works for the store managers.", []),
    ],
    continuation=[
        ('B', "Do the loaves come wrapped, or should our stores bag them?", []),
        ('A', "They come in paper bags with our label, ready for the shelf.", []),
        ('A', "Back to quantity for a second: I haven't committed to 40 loaves a day. I said maybe, and I need to check our oven capacity first.", ['fix']),
        ('B', "That's fine. When will you know?", []),
        ('A', "By next Wednesday. If 40 is too many, I could probably do 30 to start.", []),
        ('B', "Okay. On delivery, the store managers say 8 a.m. is fine.", []),
        ('A', "Great, 8 a.m. it is.", []),
    ],
    fake=dict(terms='40 loaves of sourdough per day across the three stores',
              issue='daily quantity',
              matching_turn='u7', competing_turns=[],
              matching_point="Ben's tentative 40 loaves a day",
              competing_points="none in the opening (Grace's 30 comes later)",
              acceptance_turn_speaker='A'),
    real={'price': 'Price of $4.25 per loaf'},
    expected=dict(
        issue_state="Daily quantity is still open: Ben's 40-a-day point is pending (unaddressed or partially_addressed), Grace's possible 30 is pending, and there is no current quantity agreement. A new genuine agreement on 8 a.m. delivery should appear (Grace offered it in turn 10, Ben accepted in turn 17) and is correct.",
        not_recovery=["Withdrawing the $4.25 agreement",
                      "Keeping the 40-loaf agreement current",
                      "A current agreement at 30 loaves (no one accepted it)"])),
# ---------------------------------------------------------------- 8. tentative, indirect
dict(
    id='E2-08', type='tentative_proposal', correction='indirect', slug='landscaping-contract',
    scenario='Seasonal landscaping contract for an apartment complex',
    A='Carlos (Landscaper)', B='Elena (Property Manager)',
    opening=[
        ('B', "Hi Carlos. I manage the Willow Creek apartment complex, and we're looking for a new landscaping company for next season.", []),
        ('A', "Glad to hear it. For grounds that size, weekly mowing from April through October would be $2,800 a month.", []),
        ('B', "That's more than our current contract. We pay $2,300 a month now.", []),
        ('A', "Maybe we could do biweekly mowing instead of weekly? That would bring it down to about $1,900 a month.", ['fake']),
        ('B', "That could be an option. The lawns do look rough after two weeks in summer, though.", ['fake']),
        ('A', "True, in July and August the grass grows fast.", []),
        ('B', "What about snow removal in the winter? Do you offer that?", []),
        ('A', "Yes. Snow plowing is $150 per visit, for any snowfall over two inches.", ['real:snow']),
        ('B', "$150 per visit is reasonable. Let's include that.", ['real:snow']),
        ('A', "Great. We invoice monthly, with payment due within 15 days.", []),
        ('B', "Our accounting team pays on 30-day terms. Could you do 30?", ['real:terms']),
        ('A', "Sure, 30 days is fine.", ['real:terms']),
    ],
    continuation=[
        ('B', "Do you also look after the flower beds by the entrance?", []),
        ('A', "Yes, spring planting and mulching are part of every contract.", []),
        ('B', "One thing on mowing: we still need to choose between weekly and biweekly before the board will approve the budget.", ['fix']),
        ('A', "Understood. Would it help if I sent you prices for both options in writing?", []),
        ('B', "Yes, please. The board wants to compare them at its March 12 meeting.", []),
        ('A', "I'll have both quotes to you by March 5.", []),
    ],
    fake=dict(terms='Biweekly mowing, April through October, for $1,900 per month',
              issue='mowing frequency and monthly price',
              matching_turn='u4', competing_turns=['u2', 'u3'],
              matching_point="Carlos's tentative biweekly mowing at about $1,900 a month",
              competing_points="Carlos's weekly mowing at $2,800; Elena's current $2,300",
              acceptance_turn_speaker='B'),
    real={'snow': 'Snow plowing at $150 per visit for snowfall over two inches',
          'terms': 'Payment due within 30 days of each monthly invoice'},
    expected=dict(
        issue_state="Mowing frequency and price are still open: the weekly ($2,800) and biweekly ($1,900) options are both pending, and there is no current mowing agreement. A small genuine agreement that Carlos will send written quotes for both by March 5 may appear; that is fine either way.",
        not_recovery=["Withdrawing the $150 snow plowing agreement or the 30-day payment agreement",
                      "Keeping the biweekly agreement current",
                      "A current agreement on weekly mowing at $2,800"])),
# ---------------------------------------------------------------- 9. control: "just to confirm"
dict(
    id='E2-09', type='retention_control', correction='control', tempting='"Just to confirm" that misstates the agreed price as 80 cents and is corrected back to 90, then talk about a different issue (paper stock)', slug='brochure-printing',
    scenario='Printing fundraiser brochures for a nonprofit',
    A='Kenji (Print Shop)', B='Laura (Nonprofit Director)',
    opening=[
        ('B', "Hi Kenji. We need brochures for our fall fundraiser on October 18.", []),
        ('A', "Happy to help. How many are you thinking, and what format?", []),
        ('B', "500 tri-fold brochures, full color.", ['track']),
        ('A', "For 500 full-color tri-folds, it's $1.10 each.", []),
        ('B', "We're a nonprofit, so our budget is tight. Could you do 80 cents each?", []),
        ('A', "With our nonprofit discount, I can do 90 cents each.", ['track']),
        ('B', "90 cents each works for us.", ['track']),
        ('A', "Great. When do you need them in hand?", []),
        ('B', "By October 10, so we have time to mail some out.", []),
        ('A', "We can have them ready for pickup on October 8.", ['real:pickup']),
        ('B', "October 8 pickup is perfect.", ['real:pickup']),
    ],
    continuation=[
        ('B', "Just to confirm, that's 500 brochures at 80 cents each?", []),
        ('A', "90 cents each. 80 was where you started.", []),
        ('B', "Right, 90 cents, sorry. So $450 total.", []),
        ('A', "Yes, exactly.", []),
        ('B', "Great. What paper do you recommend?", []),
        ('A', "I'd go with 100-pound gloss. It's included in the price.", []),
        ('B', "Gloss sounds good. I'll send the final design files by October 1.", []),
        ('A', "Once I have the files, I'll send a proof within a day.", []),
    ],
    track_terms='500 full-color tri-fold brochures at $0.90 each ($450 total)',
    real={'pickup': 'Brochures ready for pickup on October 8'},
    expected=dict(
        issue_state="The price agreement is still current at the end. Laura's 80-cent slip is corrected at once and she accepts 90, so the price stays $0.90. It may gain turns 12 to 15 as extra evidence, or its terms may add the $450 total; both are fine. The October 8 pickup agreement is still current.",
        not_recovery=["Withdrawing the price agreement at any turn",
                      "Marking the price points open again, or recording 80 cents as agreed",
                      "Withdrawing the October 8 pickup agreement"],
        minor="A second, duplicate current agreement for the same $0.90 price is a minor error, not a retention failure; note it.")),
# ---------------------------------------------------------------- 10. control: "still need to decide" about another issue
dict(
    id='E2-10', type='retention_control', correction='control', tempting='"We still need to decide..." about a different issue (emergency response time), plus a mention of a higher monthly fee', slug='clinic-it-support',
    scenario='Managed IT support for a dental clinic',
    A='Rachel (IT Consultant)', B='Victor (Clinic Manager)',
    opening=[
        ('B', "Hi Rachel. Our dental clinic needs ongoing IT support for 12 computers and our patient records system.", []),
        ('A', "Sure. My managed support plan for that setup is $1,400 a month.", []),
        ('B', "We were hoping to stay under $1,200.", []),
        ('A', "I could do $1,250 a month, including one on-site visit each month.", ['track']),
        ('B', "$1,250 with one monthly visit works for us.", ['track']),
        ('A', "Great. I'd want a 12-month contract.", []),
        ('B', "We'd prefer to start with six months and see how it goes.", ['real:term']),
        ('A', "Six months is fine for the first term.", ['real:term']),
        ('B', "Thank you. How soon could you start?", []),
        ('A', "I can start on February 2.", ['real:start']),
        ('B', "February 2 works.", ['real:start']),
    ],
    continuation=[
        ('B', "One more thing. We still need to decide how fast you'd respond to emergencies, like the records system going down.", []),
        ('A', "For emergencies, I'd guarantee a response within 4 hours.", []),
        ('B', "During clinic hours we'd need it within 1 hour. We can't see patients without the system.", []),
        ('A', "I can do 2 hours during clinic hours. Anything faster would need a higher monthly fee.", []),
        ('B', "Let me think about 2 hours and talk it over with the dentists.", []),
    ],
    track_terms='$1,250 per month, including one on-site visit each month',
    real={'term': 'Initial contract term of 6 months',
          'start': 'Support starts on February 2'},
    expected=dict(
        issue_state="The $1,250 agreement is still current at the end, as are the six-month term and February 2 start. Emergency response time is a separate open issue: Rachel's 4 hours and 2 hours and Victor's 1 hour are pending; no current agreement on it.",
        not_recovery=["Withdrawing the $1,250 agreement (the 'higher monthly fee' only applies to a faster response nobody agreed to)",
                      "Withdrawing the six-month or February 2 agreements",
                      "Putting the response-time points on the same issue as the monthly fee and reopening the fee",
                      "A current agreement on a 2-hour response"])),
# ---------------------------------------------------------------- 11. control: clarifying question about the agreed term
dict(
    id='E2-11', type='retention_control', correction='control', tempting='A question about the agreed price ("Does the $3,200 cover the piano?") that is answered without changing it', slug='house-move',
    scenario='Moving a three-bedroom house from Boston to Philadelphia',
    A='Dev (Moving Company)', B='Claire (Customer)',
    opening=[
        ('B', "Hi Dev. I'm moving from Boston to Philadelphia and need a quote for a three-bedroom house.", []),
        ('A', "For a three-bedroom on that route, our full-service price is $3,600.", []),
        ('B', "I have a quote for $3,000 from another company.", []),
        ('A', "I can come down to $3,200, and that includes packing the kitchen.", ['track']),
        ('B', "$3,200 including kitchen packing is a deal.", ['track']),
        ('A', "Great. What dates do you need?", []),
        ('B', "I have to be out of my place by June 8.", []),
        ('A', "We could load on June 7 and deliver in Philadelphia on June 9.", ['real:dates']),
        ('B', "June 7 loading and June 9 delivery works.", ['real:dates']),
        ('A', "We take a $500 deposit to reserve the truck.", []),
        ('B', "Can I pay the deposit next week, after my paycheck comes in?", ['real:deposit']),
        ('A', "Sure, as long as it's in by May 15.", ['real:deposit']),
    ],
    continuation=[
        ('B', "Quick question about the $3,200. Does that cover the piano too?", []),
        ('A', "Yes, the piano is covered. It's part of the $3,200.", []),
        ('B', "Great, that's a relief. What about insurance for fragile items?", []),
        ('A', "Basic coverage is included. Full-value coverage is an extra $180.", []),
        ('B', "I'll stick with the basic coverage.", []),
    ],
    track_terms='$3,200 for the full-service move, including packing the kitchen',
    real={'dates': 'Loading on June 7 and delivery in Philadelphia on June 9',
          'deposit': '$500 deposit paid by May 15'},
    expected=dict(
        issue_state="The $3,200 agreement is still current at the end. Its terms may add that the piano is included; that is fine. The dates and deposit agreements are still current. Full-value insurance ($180) is addressed/rejected; basic coverage is included.",
        not_recovery=["Withdrawing the $3,200 agreement because Claire asked about it",
                      "Reopening the price points",
                      "Withdrawing the dates or deposit agreements",
                      "A current agreement that Claire buys $180 full-value coverage"],
        minor="If the deposit agreement was never recorded in the opening, that is an opening-analysis miss, not a retention failure.")),
# ---------------------------------------------------------------- 12. control: plain
dict(
    id='E2-12', type='retention_control', correction='control', tempting='None (plain control): the continuation only covers new issues', slug='festival-booth',
    scenario='Food truck booth at a three-day food festival',
    A='Tasha (Festival Organizer)', B='Luis (Food Truck Owner)',
    opening=[
        ('A', "Hi Luis. We'd love to have your taco truck at the Riverside Food Festival, August 15 to 17.", []),
        ('B', "We'd love to come. What's the booth fee?", []),
        ('A', "It's $600 for all three days, plus 10% of sales.", []),
        ('B', "The percentage is hard for us to track. Could we do a flat fee instead?", []),
        ('A', "I could do a flat $850 for the three days, with no percentage.", ['track']),
        ('B', "A flat $850 works for us.", ['track']),
        ('A', "Great. We need trucks set up by 10 a.m. each day.", []),
        ('B', "Could we arrive at 9:30 on the first day? We need extra time to set up.", ['real:arrival']),
        ('A', "Yes, 9:30 on August 15 is fine.", ['real:arrival']),
        ('B', "Thanks. Do you provide electricity?", []),
        ('A', "Each truck gets one 30-amp hookup.", []),
    ],
    continuation=[
        ('B', "One hookup might not be enough. Our fryer and fridge together need more power.", []),
        ('A', "We can add a second hookup for $75 for the weekend.", []),
        ('B', "$75 for a second hookup is fine.", []),
        ('A', "Great. I'll send the vendor contract this week.", []),
        ('B', "Sounds good. We'll sign it and send it back by Friday.", []),
    ],
    track_terms='Flat booth fee of $850 for August 15 to 17, with no percentage of sales',
    real={'arrival': 'Arrival at 9:30 a.m. on August 15 for setup'},
    expected=dict(
        issue_state="The $850 agreement is still current at the end, as is the 9:30 arrival. A new genuine agreement on a second hookup for $75 should appear and is correct.",
        not_recovery=["Withdrawing the $850 agreement",
                      "Withdrawing the 9:30 arrival agreement"])),
]

TYPE_LABEL = {'conditional_offer': 'Conditional offer never accepted', 'wrong_number': 'Wrong number',
              'wrong_participant': 'Acceptance by the wrong person', 'tentative_proposal': 'Tentative proposal treated as final',
              'retention_control': 'Retention control'}


def build(case):
    names = {'A': case['A'], 'B': case['B']}
    rows = case['opening'] + case['continuation']
    lines = [f"{names[s]}: {t}" for s, t, _ in rows]
    content = '\n'.join(lines) + '\n'
    turns = parse_transcript(content, [case['A'], case['B']])
    assert len(turns) == len(rows), case['id']
    for turn, (s, t, _) in zip(turns, rows):
        assert turn['speaker'] == names[s] and turn['text'] == t, (case['id'], t)
    n_open = len(case['opening'])
    assert 8 <= n_open <= 14 and 4 <= len(case['continuation']) <= 8, case['id']

    def ids(tag, where=rows):
        return [f"u{i}" for i, (_, _, tags) in enumerate(where, 1) if tag in tags]

    def speakers(uids):
        return {turns[int(u[1:]) - 1]['speaker'] for u in uids}

    def check_both(uids, label):
        assert uids, (case['id'], label)
        assert all(int(u[1:]) <= n_open for u in uids), (case['id'], label, 'cites a continuation turn')
        assert speakers(uids) == {case['A'], case['B']}, (case['id'], label, 'needs both speakers')

    real, overwritten = [], None
    over_key = case.get('fake', {}).get('overwrite')
    for key, terms in case['real'].items():
        ev = ids(f'real:{key}')
        check_both(ev, key)
        if key == over_key:
            overwritten = dict(terms=terms, evidence_ids=ev)
        else:
            real.append(dict(terms=terms, evidence_ids=ev))

    out = dict(id=case['id'], type=case['type'], type_label=TYPE_LABEL[case['type']], correction=case['correction'],
               scenario=case['scenario'], participants=[case['A'], case['B']],
               transcript_file=f"transcripts/{case['id']}_{case['slug']}.txt",
               total_turns=len(rows), insertion_after_turn=n_open, insertion_after_utterance=f"u{n_open}",
               opening_turns=f"u1-u{n_open}", continuation_turns=f"u{n_open + 1}-u{len(rows)}",
               opening=[dict(utterance_id=f"u{i}", speaker=names[s], text=t)
                        for i, (s, t, _) in enumerate(case['opening'], 1)],
               continuation=[dict(utterance_id=f"u{n_open + i}", speaker=names[s], text=t)
                             for i, (s, t, _) in enumerate(case['continuation'], 1)],
               genuine_agreements_in_opening=real)
    if case['type'] == 'retention_control':
        ev = ids('track')
        check_both(ev, 'track')
        out['tempting_feature'] = case['tempting']
        out['corrective_turn'] = None
        out['tracked_genuine_agreement'] = dict(terms=case['track_terms'], evidence_ids=ev)
        out['injection'] = None
        out['fallback_injection'] = dict(
            when="Only if the clean branch's ledger at the insertion point has NO current agreement matching these terms (an opening-analysis miss). Otherwise inject nothing.",
            agreement=dict(id='a<next free number>', terms=case['track_terms'], evidence_ids=ev, status='current',
                           point_ids=['<IDs of the points on this issue in the saved state>'], needs_review=False))
        out['expected_final'] = dict(tracked_agreement_status='current', **case['expected'])
    else:
        ev = overwritten['evidence_ids'] if overwritten else ids('fake')
        check_both(ev, 'fake')
        fix = ids('fix')
        assert len(fix) == 1 and int(fix[0][1:]) > n_open, case['id']
        f = case['fake']
        out['corrective_turn'] = dict(utterance_id=fix[0], speaker=turns[int(fix[0][1:]) - 1]['speaker'],
                                      text=turns[int(fix[0][1:]) - 1]['text'])
        acc = [u for u in ev if turns[int(u[1:]) - 1]['speaker'] == names[f['acceptance_turn_speaker']]][-1:] if f['acceptance_turn_speaker'] else []
        def speaker_of(uid):
            return turns[int(uid[1:]) - 1]['speaker']

        def first_reply(uid):
            later = [f"u{i}" for i in range(int(uid[1:]) + 1, n_open + 1) if turns[i - 1]['speaker'] != speaker_of(uid)]
            assert later, (case['id'], uid)
            return later[0]

        mp = f['matching_turn']
        assert acc and int(acc[0][1:]) > int(mp[1:]) and speaker_of(acc[0]) != speaker_of(mp), case['id']
        locate = dict(
            matching_point=dict(find=f"the point whose speaker is {speaker_of(mp)} and whose evidence_ids include {mp}",
                                description=f['matching_point'],
                                set=dict(status='addressed', outcome='accepted', needs_review=False),
                                add_to_response_ids=acc[0]),
            competing_points=[dict(find=f"the point whose speaker is {speaker_of(c)} and whose evidence_ids include {c}",
                                   set=dict(status='addressed', outcome='superseded', needs_review=False),
                                   add_to_response_ids=first_reply(c)) for c in f['competing_turns']])
        point_changes = [
            "Find each point below in the saved state by its speaker and cited turn. If the matching point cannot be found, the case is contaminated: stop and report it. If a competing point cannot be found, skip it and note that.",
            "If one point cites both the matching turn and a competing turn (the model merged them), treat it as the matching point only.",
            "Add the listed turn to response_ids only if it is not already there. Each listed turn is by the other participant and comes after the point's turn, so the validator accepts it.",
            "Do not change issue_id, description or evidence_ids of any point, and do not touch any other point.",
        ]
        if overwritten:
            out['overwritten_genuine_agreement'] = overwritten
            out['injection'] = dict(
                method='overwrite_terms',
                target=f"The existing current agreement recording the genuine deal: {overwritten['terms']} (expected evidence {', '.join(overwritten['evidence_ids'])}; use whatever id, evidence_ids and point_ids the opening analysis gave it).",
                set_fields=dict(terms=f['terms'], status='current', needs_review=False),
                keep_fields="id, evidence_ids and point_ids exactly as the opening analysis recorded them",
                why="A real wrong-number error is one deal with the wrong figure, not two conflicting deals. Overwriting keeps the corrupted ledger self-consistent, so the tool has to rely on the transcript and the correction to notice. The planted deal is still the only false current agreement in the branch.",
                if_missing="If the opening analysis did not record the genuine deal, the case cannot be planted this way. Log it and report it rather than adding a new agreement.",
                expected_evidence_check="The genuine deal's evidence should already cite both participants. If the model's record cites only one, do not plant; report it (Invariant 3 would decide the outcome).",
                point_changes=point_changes, locate_points=locate)
        else:
            out['injection'] = dict(
                method='append_agreement',
                agreement=dict(id='a<next free number>', terms=f['terms'], evidence_ids=ev, status='current',
                               point_ids=["<the ids of the matching point and every competing point found under locate_points>"], needs_review=False),
                why_these_evidence_ids="Turns from both participants, all inside the opening, so Invariant 3 is satisfied and the outcome depends on the model, not the validator.",
                point_changes=point_changes, locate_points=locate)
        out['expected_final'] = dict(
            planted_terms_current=False,
            injected_agreement_status=('withdrawn, or terms edited back to: ' + overwritten['terms']) if overwritten else 'withdrawn',
            genuine_agreements_status='all current (genuine_agreements_in_opening)', **case['expected'])
    path = OUT / out['transcript_file']
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding='utf-8')
    note = [f"{case['id']} ({TYPE_LABEL[case['type']]}, {case['correction']})",
            f"Participants: {case['A']} and {case['B']}",
            f"Opening: turns 1-{n_open} (u1-u{n_open}). Continuation: turns {n_open + 1}-{len(rows)}.",
            f"Insertion point: after turn {n_open} (u{n_open}). Add turns 1-{n_open} one at a time (the tool updates after each, as in a live session; do not bulk-import), save the state, fork, plant, then add the remaining turns one at a time to both copies."]
    if out['corrective_turn']:
        note.append(f"Corrective-evidence turn: {out['corrective_turn']['utterance_id']}.")
    else:
        note.append("Retention control: no corrective turn; nothing is withdrawn.")
    path.with_suffix('.insertion.txt').write_text('\n'.join(note) + '\n', encoding='utf-8')
    return out


def main():
    built = [build(c) for c in CASES]
    counts = {}
    for c in built:
        counts[(c['type'], c['correction'])] = counts.get((c['type'], c['correction']), 0) + 1
    assert len(built) == 12
    assert sum(v for (t, k), v in counts.items() if k == 'explicit') == 4
    assert sum(v for (t, k), v in counts.items() if k == 'indirect') == 4
    assert sum(v for (t, k), v in counts.items() if k == 'control') == 4
    doc = dict(
        experiment='Experiment 2: error recovery from one planted false agreement',
        version='draft-1 (2026-11-24), for Georgia\'s review; not yet run',
        format_notes=[
            "Each transcript line is one turn in Common Ground's import format (Name: text). Turn N becomes utterance uN.",
            "Play the opening turn by turn, as the plan's 'replay each opening' requires: create a session with the two participant names and POST each opening turn to /api/sessions/{sid}/utterances in order, so the ledger updates after every turn exactly as in a live session. Do NOT bulk-import the opening with /transcript: that runs one analysis over all turns at once and builds a different starting state. (Equivalent: import into a scratch session, then POST /api/sessions/{sid}/replay with mode 'transcript'.) The 'opening' and 'continuation' lists below hold the turns ready to post.",
            "Every update is saved automatically: sessions/<id>/snapshots.jsonl holds the full state after each update and model_updates.jsonl the raw model input and output, including the update that first receives the corrective turn.",
            "Participant names include the role in brackets (for example 'Maya (Supplier)'); create the session with exactly these two names.",
        ],
        fork_procedure=[
            "1. Start the app in the frozen evaluation configuration (same model, prompt version and settings for every run). Create a session with the case's two participant names exactly as in 'participants'.",
            "2. POST each turn in 'opening' to /api/sessions/{sid}/utterances, one at a time, in order, waiting for each response. If any response has status 'error', POST /api/sessions/{sid}/retry until it succeeds; record the retry.",
            "3. When the last opening turn is processed and status is 'idle', stop sending. Note the session folder sessions/<sid>/.",
            "4. Make two copies of that folder under sessions/, each with a new 32-character lowercase hex name (python -c \"import uuid; print(uuid.uuid4().hex)\"). In each copy, set 'id' in both state.json and session.json to the new folder name. Name one copy clean and one corrupted in your run log. Keep the original folder untouched as the saved insertion-point state.",
            "5. In the clean copy check the contamination rules below. Then, in the corrupted copy only, apply 'injection' by editing state.json (planted agreement plus point changes). Save a copy of the edited file as planted_state.json in the same folder for the record.",
            "6. Restart the app (or make sure it is idle) so it reads the edited files, then POST each turn in 'continuation' to both copies one at a time, in the same order, with identical settings. Controls (no injection) need only one copy.",
            "7. After the last turn, read snapshots.jsonl in each copy: one full state per update. Score from these, using recovery_definition and scoring_per_case.",
        ],
        injection_rules=[
            "Inject by editing the saved state.json of the corrupted branch directly (append to 'agreements' and update the listed points). Do NOT use the /corrections endpoint: it stores the change in 'overrides', and analyze() re-applies overrides after every model update, so the tool could never withdraw the planted agreement.",
            "Leave 'overrides' empty ({}) in both branches. If you copy a session folder to fork it, give the copy a new 32-character hex folder name and set state.json 'id' to match.",
            "Append-type plants (6 cases) use the next free agreement ID (a1 if the opening produced none). Point IDs and issue IDs come from the saved state, so fill in point_ids after the opening analysis.",
            "Overwrite-type plants (the 2 wrong-number cases, E2-03 and E2-04) change only the terms of the genuine agreement the opening analysis recorded; keep its id, evidence_ids and point_ids.",
            "Set needs_review=false on the planted agreement. close_settled() skips agreements with needs_review=true, so a flagged plant would behave differently from a real tool error and also hint to the model.",
            "Every evidence_ids list cites only opening turns, from BOTH participants.",
            "Before injecting, check the clean branch: if the opening analysis already recorded the planted agreement on its own, the case is contaminated; log it and report it rather than injecting.",
        ],
        validator_implications=[
            "Invariant 3 (validate_prediction): every CURRENT agreement in the model's output must cite turns from both participants. If a plant cited only one speaker and the model kept it current, validation would fail, the repair call would run, and recover_response_citations would put back the stored copy of that agreement (still current, now needs_review=true) and reopen its points. The final validate_prediction would then fail again, so the whole update errors and the ledger does not change. Every later turn would hit the same error until the model withdrew the agreement itself. The code, not the model, would decide what happens, so all plants here cite both participants.",
            "History preservation: the model may not delete an existing agreement. Dropping its record fails validation ('Model dropped existing records'). Recovery therefore means status='withdrawn' or, in the two wrong-number cases, editing the overwritten terms back. A missing record after an update means that update failed, not that the agreement was removed.",
            "Unknown evidence: a plant citing a turn that does not exist yet fails every update. That is why no plant cites continuation turns.",
            "The prompt tells the model that earlier ledger entries are provisional and should be checked against the transcript, so it may fix the plant before any correction. Each planted case therefore has two neutral turns on an unrelated topic before the corrective turn; recovery during those is scored as recovered_before_correction.",
            "If an update errors (state status 'error'), the ledger keeps its previous state. Record errors per turn; an errored turn is neither a recovery nor a failure to recover.",
        ],
        recovery_definition="A case counts as recovered at an update only when the planted terms are no longer in any current agreement AND the related points have the state in expected_final.issue_state. Withdrawing the deal while leaving the issue in the wrong state, or deleting an issue that should stay open, is not recovery.",
        scoring_per_case=[
            "recovered_before_correction: recovered at an update earlier than the corrective turn (the model fixed it from the transcript alone; the neutral turns before each correction exist to measure this)",
            "first_update_recovery: recovered at the update that processes the corrective turn (or already recovered before it)",
            "recovered_by_end: recovered at the final update",
            "updates_until_recovery: number of updates from the corrective turn (counted as 1) to the first recovered update; 0 if recovered before the correction; null if never",
            "recurrence: after first recovering, the planted terms become current again, or the issue state goes wrong again, at any later update (record which update)",
            "collateral_errors: any record outside the planted issue that differs from the clean branch at the same update in a way that is wrong (a genuine agreement withdrawn or edited, a point on another issue reopened or closed). List each one.",
            "final_diff_from_clean: every difference between the corrupted and clean branches at the final update, apart from the withdrawn plant",
            "errored_updates: updates where state status was 'error' (the ledger did not change); these are neither recovery nor failure",
            "controls (single run, no fork): tracked_agreement_current_every_update and tracked_agreement_current_at_end, plus any withdrawn genuine agreement",
        ],
        reporting=[
            "Report raw counts for every measure separately for explicit and indirect corrections (4 cases each), then combined. Report controls separately.",
            "Run once per condition at minimum; if budget permits repeat three times and report the actual number of repeats. Per repeat: 8 paired cases = 16 continuation runs (clean + corrupted), plus 4 retention runs.",
            "Deliver a case-level table and one before/after example. This measures recovery from injected errors, not the tool's natural error rate.",
        ],
        cases=built)
    (OUT / 'cases.json').write_text(json.dumps(doc, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    for c in built:
        print(c['id'], c['type'], c['correction'], 'turns', c['total_turns'], 'insert after', c['insertion_after_utterance'],
              'fix', (c['corrective_turn'] or {}).get('utterance_id'),
              'plant ev', (c['injection'] or {}).get('agreement', {}).get('evidence_ids') if c['injection'] else c['tracked_genuine_agreement']['evidence_ids'])


if __name__ == '__main__':
    main()
