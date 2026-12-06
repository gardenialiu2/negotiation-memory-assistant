"""Build source-linked audit, numeric tables, and LaTeX fragments."""
from pathlib import Path
import csv,html,json
R=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_text())
S=read(R/'summary.json');ROWS=[r for r in S['rows'] if r['scope']=='shared_submitted']
NAMES=['point_precision','point_recall','response_status_accuracy','false_closure_rate','response_link_accuracy','agreement_precision','agreement_recall']
def frac(m):return f"{m['numerator']}/{m['denominator']}" if m['denominator'] else 'N/A'
def show(m):return f"{100*m['value']:.1f}% ({frac(m)})" if m['value'] is not None else 'N/A'
def texshow(m):return show(m).replace('%',r'\%')
def model(m):return '4o-mini' if m=='gpt-4o-mini' else '5.4-mini'
header=['Model','Reference','System','Point precision','Point recall','Status accuracy']
values=[[model(r['model']),r['reference'],r['arm']]+[show(r['metrics'][k]) for k in NAMES[:3]] for r in ROWS]
def mdtable(head,rows):return '| '+' | '.join(head)+' |\n| '+' | '.join(['---']*len(head))+' |\n'+''.join('| '+' | '.join(map(str,r))+' |\n' for r in rows)
report='''# E1 provisional scores: both models

All five held-out transcripts have 15 ledger and 15 baseline checkpoints per model. The primary table uses the same 14 submitted checkpoints for each original reference, excluding the unsubmitted Georgia final-599 checkpoint from both reference comparisons. Full submitted-data and draft sensitivities are retained separately.

These are explicit AI-assisted, unblinded semantic candidate matches against two unreconciled human annotation sets. They are not human-adjudicated gold accuracy. Original labels are unchanged. Do not average the two references into one headline score.

'''+mdtable(header,values)+'''
The 5.4-mini ledger has higher point recall than its baseline against both references (83.6% versus 69.1% for Georgia; 51.2% versus 48.8% for Gloria). Status accuracy favors the ledger against Georgia and the baseline against Gloria. Precision, statuses, agreement granularity and citation judgments depend on unresolved annotation and matching choices. Neither this pattern nor the earlier 4o scores establishes a controlled benefit of persistent state.

## Other primary metrics

Fractions retain numerators and denominators. Lower false closure is better; higher values are better for the other metrics. False closure is conditional on matched reference-unresolved points, not all displayed or gold points. Agreement nonmatches include wrong, ambiguous, incomplete or differently grouped terms; they are not all established fabricated agreements.

'''+mdtable(['Model','Reference','System','False closure','Response links','Agreement precision','Agreement recall'],[[model(r['model']),r['reference'],r['arm']]+[frac(r['metrics'][k]) for k in NAMES[3:]] for r in ROWS])+'''
## Run and reference provenance

- Held-outs: 350, 878, 580, 599, 814. Practice 428 is excluded.
- Georgia: 14 submitted checkpoints, 55 repeated point entries, three agreement entries, one saved final-599 draft. Gloria: 15 submissions, 48 point entries, nine agreement entries. On the shared 14 checkpoints, Gloria contributes 43 point and eight agreement entries.
- Both original label folders were listed again and all ten files fetched again from Drive for this scoring pass. Their bytes match the retained originals. See current-drive-source-hashes.json.
- GPT-4o-mini uses the original complete 350/878 batch plus the completed resumed 580/599/814 batch. Its previous explicit AI matches and numeric scores are retained unchanged; score.py checks exact reproduction of the earlier summary when that adjacent package is available.
- GPT-5.4-mini has 74 sequential ledger updates, 97 ledger calls including 23 bounded repairs, and 15 single-call baseline analyses. One unrecoverable ledger update at turn 8 of 350 is recorded; the last valid state is retained and the next update at turn 9 succeeds. All 15 saved ledger checkpoints have fresh successful updates. The same original failed outputs are replayed without purchasing another request.
- The continuation adapter changes evaluation failure handling, not the ledger-v8 application prompt or validator. It is a separate runner revision and must be reported. Original failed attempts remain preserved: two additional successful response events that repeated the same failed update, plus one connection-error event, beyond the 112 response events used by the selected trajectory. A connection-error event does not establish a billed gateway request.
- Both systems use the same model within each comparison and identical prefixes. The ledger gets previous state and many more calls; the baseline gets an empty ledger and one call per checkpoint, without model repair. This is not an equal-budget persistence ablation. Neither arm runs the end-of-session final-review stage.

## Matching policy and interpretation

Use the same participant and substantive position, compatible material numbers, direction and conditions, with the visible originating turn to identify an abbreviated title. Explicitly conflicting wording is not repaired from citations. For a merged evolving reference choose its latest visible proposal; a model item matches at most one reference, and vice versa. A wrong status never disqualifies an identity match. Split/composite records and omitted conditions remain flagged instead of receiving multiple credits.

For response-link accuracy, inspect whether the cited other-participant turns substantively answer the matched point. Missing, earlier or unrelated citations fail. A valid rejection or counterproposal can count as a response without forming an agreement. Agreement matching requires the same material allocation and parties; public three-of-each totals can establish complementary retained shares when party direction and a complete allocation are already explicit. Unbound me/you or a recipient-free quantity list is not silently filled in from the transcript in the primary scores.

Local agreement sensitivities separately allow evidence-based party binding or limited component credit for a compound prediction. They do not certify extra unsupported terms, resolve all grouping uncertainty, or provide confidence intervals. Point matches have uncertainty too. Explicit mapping choices and reasons are in the two match-decisions files, the HTML audit and all scoring inputs. The scorer's reviewed flag denotes AI inspection only, never human approval. Status and system identity were visible during matching.

## Reproduce and finish

Run `python3 score.py` and `python3 build_report.py` in this folder; standard Python only, no model calls or credentials. The unchanged existing scorer validates IDs, checkpoint prefixes, future citations and one-to-one matching. scores.csv contains aggregate numerators/denominators; checkpoint-scores.csv contains every checkpoint. The LaTeX appendix contains all 112 shared-scope scoring rows.

Human reviewers still need to confirm Georgia's final submission, reconcile point/status/agreement conventions and inspect the semantic matches before replacing provisional tables with adjudicated accuracy. Preserve both original exports and any later corrected reference separately. Five dialogues and their repeated prefixes are a small correlated pilot; no significance testing or model-superiority conclusion is supplied.

Sources: [Georgia labels](https://drive.google.com/drive/folders/1K3q78WBW9bzjdFdUIf-KQ4cjB8ckLWx-), [Gloria labels](https://drive.google.com/drive/folders/1C8Nqow_5wTdN7XZcIU5eobkalOirWi9v), [current calibration rules](https://docs.google.com/spreadsheets/d/1E1AtLzkJ_DuCr-Z9FuLwHR_vLHeyw9StjZoRJQ36y7k/edit).
'''
(R/'README.md').write_text(report)
tex=r'''\paragraph{Provisional scores against the two original references}
Both models now have complete paired outputs for all five dialogues: 15 ledger and 15 baseline checkpoints per model. We score the original references separately because their point boundaries, statuses and agreement units remain unreconciled. The primary comparison uses the same 14 submitted checkpoints for each reference, excluding the final 599 checkpoint from both reference comparisons. Georgia contributes 55 point entries and 3 agreement entries on this scope; Gloria contributes 43 and 8. Counts repeat carried-forward entries across checkpoints. The explicit one-to-one matches were made with AI assistance, with system identity and status visible, and have not been confirmed by human reviewers. These are provisional sensitivity analyses against raw labels, not final adjudicated accuracy or human-verified annotation reliability.
\begin{table}[htbp]
\centering\small
\begin{tabular}{@{}lllccc@{}}
\toprule
Model & Raw reference & System & Point precision & Point recall & Status accuracy \\
\midrule
'''
for r in ROWS:tex+=' & '.join([model(r['model']),r['reference'],'Ledger' if r['arm']=='ledger' else 'Baseline']+[texshow(r['metrics'][k]) for k in NAMES[:3]])+r' \\'+'\n'
tex+=r'''\bottomrule
\end{tabular}
\caption{Provisional Experiment~1 scores on 14 shared submitted checkpoints across five dialogues. Models are \texttt{gpt-4o-mini} and \texttt{gpt-5.4-mini}, both using \texttt{ledger-v8}. Parentheses give numerators/denominators. Status accuracy is conditional on matched points. Semantic matches are AI-assisted and unconfirmed by humans.}
\label{tab:e1-provisional}
\end{table}
\begin{table}[htbp]
\centering\small
\begin{tabular}{@{}lllcccc@{}}
\toprule
Model & Reference & System & False closure & Response links & Agreement precision & Agreement recall \\
\midrule
'''
for r in ROWS:tex+=' & '.join([model(r['model']),r['reference'],'Ledger' if r['arm']=='ledger' else 'Baseline']+[frac(r['metrics'][k]) for k in NAMES[3:]])+r' \\'+'\n'
tex+=r'''\bottomrule
\end{tabular}
\caption{Other provisional Experiment~1 metrics, as numerator/denominator counts on the same shared scope. Lower false closure is better; other measures increase with correct matches. Agreement nonmatches include incomplete, ambiguous and differently grouped records as well as wrong terms, so these are not all established fabricated agreements.}
\label{tab:e1-other-metrics}
\end{table}

With GPT-5.4-mini the ledger has higher point recall against both references: 46/55 versus 38/55 for Georgia, and 22/43 versus 21/43 for Gloria. Its status accuracy is higher against Georgia (20/46 versus 13/38) but lower against Gloria (15/22 versus 16/21). The earlier GPT-4o-mini status ranking reverses in the opposite direction across references. These descriptive patterns depend on unreconciled reference and matching decisions; neither establishes a controlled advantage of persistence. The ledger also makes more calls and has a model-repair step that the single-call baseline lacks.

\paragraph{Agreement terms and matching sensitivity} In GPT-5.4-mini dialogue 599, the final ledger agreement incorrectly retains the earlier 3-water/3-food exchange. The baseline instead names both parties and the correct 2-water/2-firewood-for-2-food exchange. In 814, the baseline specifies both parties' complete allocations, whereas the ledger agreement lists only 1 food, 2 water and 2 firewood without naming the recipient. In 350, the ledger specifies a combined package that matches Georgia's unit, while Gloria labels water/food and firewood separately. We do not silently count one package as two matches. Primary agreement precision on the shared scope is 1/6 against Georgia and 0/6 against Gloria for the GPT-5.4-mini ledger, and 1/7 against either reference for its baseline. These small denominators and grouping differences limit interpretation.

The archived scoring package reports separately specified alternatives for resolving first-person or recipient-free agreement terms from their evidence and for crediting a component of a broader record. Those alternatives can change agreement scores without any change in model output. They do not certify omitted conditions or unsupported extra commitments. Full submitted-data results, Georgia's unsubmitted-draft sensitivity and all candidate matches remain separate from the primary table. Human reconciliation and reviewed semantic matching are still required for final accuracy claims.
'''
(R/'paper-results-fragment.tex').write_text(tex)

appendix=r'''\begingroup
\scriptsize
\setlength{\tabcolsep}{2.3pt}
\begin{longtable}{@{}lllllrrrrrrr@{}}
\caption{Experiment~1 provisional per-dialogue/checkpoint counts on the shared submitted scope. G = Georgia, L = Gloria; Run = ledger (Ldg) or baseline (Base). Model 4o denotes \texttt{gpt-4o-mini}, 5.4 denotes \texttt{gpt-5.4-mini}. Columns are point precision/recall, status accuracy, false closure, response-link accuracy and agreement precision/recall, respectively. All are numerators/denominators; N/A means an empty denominator. AI-assisted matches remain unconfirmed by humans.}\label{tab:e1-checkpoint-counts}\\
\toprule
Case & CP & Ref & Model & Run & $P_P$ & $R_P$ & Status & FC & Links & $P_A$ & $R_A$ \\
\midrule\endfirsthead
\toprule
Case & CP & Ref & Model & Run & $P_P$ & $R_P$ & Status & FC & Links & $P_A$ & $R_A$ \\
\midrule\endhead
\midrule\multicolumn{12}{r}{Continued on next page}\\\endfoot
\bottomrule\endlastfoot
'''
for m in ['gpt-4o-mini','gpt-5.4-mini']:
 for person in ['Georgia','Gloria']:
  for cid in ['350','878','580','599','814']:
   for arm in ['ledger','baseline']:
    result=read(R/'scores'/f'{m}-{person}-{cid}-{arm}-shared_submitted.json')
    for c in result['checkpoints']:
     appendix+=' & '.join([cid,c['through_utterance_id'].replace('u','T'),'G' if person=='Georgia' else 'L','4o' if m=='gpt-4o-mini' else '5.4','Ldg' if arm=='ledger' else 'Base']+[frac(c['metrics'][n]) for n in NAMES])+r' \\'+'\n'
appendix+='\\end{longtable}\n\\endgroup\n'
(R/'paper-checkpoint-tables.tex').write_text(appendix)

def ht(head,rows):return '<div class="scroll"><table><thead><tr>'+''.join('<th>'+html.escape(h)+'</th>' for h in head)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+html.escape(str(c))+'</td>' for c in r)+'</tr>' for r in rows)+'</tbody></table></div>'
body='<h1>E1: provisional scores for both models</h1><p class="notice">AI-assisted, unblinded candidate matches against unreconciled original references. Human approval is pending. This is not final adjudicated accuracy.</p>'+ht(header,values)
body+='<p>All five dialogues are complete for both models. The main table uses the same 14 submitted checkpoints for each reference. Georgia’s final-599 draft is excluded. See README.md and the CSVs for the full scope, call budgets and numerical definitions.</p>'
body+='<h2>Agreement sensitivities</h2>'+ht(['Model','Reference','System','Changed checkpoints','Agreement precision','Agreement recall'],[[model(r['model']),r['reference'],r['arm'],', '.join(r['changed_checkpoints']) or 'None',show(r['metrics']['agreement_precision']),show(r['metrics']['agreement_recall'])] for r in read(R/'agreement-sensitivities.json')])
for m in ['gpt-4o-mini','gpt-5.4-mini']:
 body+='<h2>'+html.escape(m)+'</h2><details><summary>Matching issues requiring human confirmation</summary><ul>'+''.join('<li><b>'+html.escape(x['case'])+':</b> '+html.escape(x['issue'])+'</li>' for x in S['flags'][m])+'</ul></details>'
 for path in sorted((R/'scoring-inputs').glob(m+'-*-all_submitted.json')):
  x=read(path);detail=''
  for g,p,mt in zip(x['gold'],x['predictions'],x['matches']):
   gp={a['id']:a for a in g['points']};pp={a['id']:a for a in p['points']};matched_g={a['gold_id'] for a in mt['points']};matched_p={a['prediction_id'] for a in mt['points']}
   detail+='<h4>'+html.escape(g['checkpoint_id'])+'</h4>'+ht(['Reference','Prediction','Reference status','Prediction status','Predicted responses','Citations valid'],[[gp[a['gold_id']]['description'],pp[a['prediction_id']]['description'],gp[a['gold_id']]['status'],pp[a['prediction_id']]['status'],', '.join(pp[a['prediction_id']]['response_evidence_ids']),str(a['response_link_valid'])] for a in mt['points']])
   detail+='<p><b>Unmatched reference:</b> '+html.escape('; '.join(a['description'] for a in g['points'] if a['id'] not in matched_g) or 'None')+'</p><p><b>Unmatched prediction:</b> '+html.escape('; '.join(a['description'] for a in p['points'] if a['id'] not in matched_p) or 'None')+'</p>'
   detail+=ht(['Reference agreements','Prediction agreements','Matched ID pairs'],[['; '.join(a['terms'] for a in g['agreements']) or 'None','; '.join(a['terms'] for a in p['agreements']) or 'None',json.dumps(mt['agreements'])]])
   end=next(i+1 for i,u in enumerate(x['transcript']) if u['id']==g['through_utterance_id'])
   detail+='<details><summary>Visible prefix</summary>'+''.join('<p><b>'+html.escape(u['id']+' '+u['speaker'])+'</b> '+html.escape(u['text'])+'</p>' for u in x['transcript'][:end])+'</details>'
  body+='<details><summary>'+html.escape(x['reference_annotator']+' / '+x['conversation_id']+' / '+x['arm'])+'</summary>'+detail+'</details>'
css='body{font:15px/1.5 system-ui,sans-serif;margin:30px auto;padding:0 22px;max-width:1250px;color:#183e34;background:#f5f8f5}.notice{padding:16px;background:#fff3d3;border-left:4px solid #b38a35}table{border-collapse:collapse;background:white;width:100%;font-size:13px}td,th{padding:9px;text-align:left;vertical-align:top;border-bottom:1px solid #d8e3db}th{background:#e8f0e9}.scroll{overflow-x:auto}details{background:white;border:1px solid #d8e3db;border-radius:7px;padding:12px;margin:14px 0}summary{cursor:pointer;font-weight:650}h2{margin-top:30px}'
(R/'e1-dual-model-scores.html').write_text('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>E1 provisional dual-model scores</title><style>'+css+'</style></head><body>'+body+'</body></html>')
print('Built comparison report, matching audit and full LaTeX count tables.')
