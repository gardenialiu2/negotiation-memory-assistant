"""Local negotiation session API; original input and model events remain append-only."""
import asyncio
import copy
import errno
import io
import json
import os
import re
import uuid
import zipfile
import wave
from contextlib import asynccontextmanager
from urllib.parse import urlparse
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Request
from fastapi.responses import FileResponse, StreamingResponse, JSONResponse, HTMLResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ConfigDict, StrictBool
from dotenv import load_dotenv
load_dotenv()
from .provider import Provider, PROMPT, PROMPT_VERSION
from .store import Store, now
from .manual_controls import human_corrections, ledger_instructions, MANUAL_PROMPT_VERSION, respect_manual_controls
from .live_queue import LiveAudioQueue
from .audio_pipeline import AudioPipelines, PIPELINES, readiness, read_wav, recognition_problem
from .transcript_import import parse_transcript
from .speaker_fallback import apply_fallback
from .exports import export_status, binary_chunks
from . import access

class Point(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: str
    description: str
    speaker: str
    status: Literal['unaddressed', 'partially_addressed', 'addressed']
    evidence_ids: list[str] = Field(min_length=1)
    response_ids: list[str] = []
    # IDs of the other participant's points that this point directly counters or answers.
    # Empty defaults let sessions saved before ledger-v5 load.
    contests: list[str] = []
    # Independent subject, shared across competing proposals (not a bundle of conditions).
    issue_id: str | None = None
    # Legacy sessions keep None until reanalyzed. Addressed alone never meant agreement.
    outcome: Literal['pending', 'accepted', 'rejected', 'superseded'] | None = None
    needs_review: bool = False

class Agreement(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: str
    terms: str
    evidence_ids: list[str] = Field(min_length=1)
    status: Literal['current', 'withdrawn']
    # IDs of the points this agreement settles.
    point_ids: list[str] = []
    needs_review: bool = False

class Prediction(BaseModel):
    model_config = ConfigDict(extra='forbid')
    points: list[Point]
    agreements: list[Agreement]

class SessionInput(BaseModel):
    participants: list[str] = Field(min_length=2, max_length=2)
    context: str = ''
    audio_pipeline: Literal['manual', 'local_huit'] | None = None

class UtteranceInput(BaseModel):
    speaker: str
    text: str = Field(min_length=1)
    start_ms: int = Field(default=0, ge=0)
    end_ms: int = Field(default=0, ge=0)

class Correction(BaseModel):
    target_type: Literal['point', 'agreement', 'utterance']
    target_id: str
    changes: dict

class EntryControlChanges(BaseModel):
    model_config = ConfigDict(extra='forbid')
    placement: Literal['left', 'right', 'agreed'] | None = None
    completed: StrictBool = False
    deleted: StrictBool = False

class EntryControl(BaseModel):
    model_config = ConfigDict(extra='forbid')
    target_type: Literal['point', 'agreement']
    target_id: str
    changes: EntryControlChanges

class ReplayInput(BaseModel):
    mode: Literal['transcript', 'audio'] = 'transcript'

class TranscriptInput(BaseModel):
    content: str = Field(min_length=1, max_length=1024*1024)


def validate_prediction(data, state):
    output = Prediction.model_validate(data).model_dump()
    turns = {u['id']: u for u in state['utterances']}
    utterances = set(turns)
    order = {u['id']: i for i, u in enumerate(state['utterances'])}
    for collection in ('points', 'agreements'):
        ids = [r['id'] for r in output[collection]]
        if len(ids) != len(set(ids)):
            raise ValueError('Duplicate record IDs in model output')
        if not {r['id'] for r in state[collection]}.issubset(ids):
            raise ValueError('Model dropped existing records; history must be preserved')
        for record in output[collection]:
            refs = record['evidence_ids'] + record.get('response_ids', [])
            if not set(refs).issubset(utterances):
                raise ValueError('Model cited unknown transcript evidence')
            if collection == 'agreements' and record['status'] == 'current':
                speakers = {u['speaker'] for u in state['utterances'] if u['id'] in record['evidence_ids']}
                if not set(state['participants']).issubset(speakers):
                    raise ValueError('Current agreements require proposal and acceptance evidence from both participants')
            if collection == 'points' and record['speaker'] not in state['participants']:
                raise ValueError('Model used an unknown speaker')
            if collection == 'points':
                origins = [uid for uid in record['evidence_ids'] if turns[uid]['speaker'] == record['speaker']]
                if not origins:
                    raise ValueError('Point evidence must include its own participant stating the position')
                first = min(order[uid] for uid in origins)
                if any(turns[uid]['speaker'] not in state['participants'] or
                       turns[uid]['speaker'] == record['speaker'] or order[uid] <= first
                       for uid in record['response_ids']):
                    raise ValueError(f"Response evidence must come from the other participant after the point was raised: point {record['id']} belongs to {record['speaker']}; response_ids={record['response_ids']}. Do not cite this participant's own acceptance as their response.")
                if record['status'] != 'unaddressed' and not record['response_ids']:
                    raise ValueError('Addressed statuses require response evidence')
                if record['outcome'] in ('accepted', 'rejected', 'superseded') and record['status'] != 'addressed':
                    raise ValueError('A closed proposal outcome requires addressed status and response evidence')
    # Issue links must name points in this same output; a point only contests the other participant's points.
    speakers = {p['id']: p['speaker'] for p in output['points']}
    for point in output['points']:
        for ref in point['contests']:
            if ref == point['id']:
                raise ValueError(f"Point {point['id']} cannot contest itself")
            if ref not in speakers:
                raise ValueError(f"Point {point['id']} contests unknown point {ref}")
            if speakers[ref] == point['speaker']:
                raise ValueError(f"Point {point['id']} contests {ref}, a point by the same speaker; contests must name the other participant's points")
    for agreement in output['agreements']:
        for ref in agreement['point_ids']:
            if ref not in speakers:
                raise ValueError(f"Agreement {agreement['id']} settles unknown point {ref}")
    return output


def recover_response_citations(raw, state):
    """After one model repair, remove invalid reply citations without inventing replies.

    Unsupported new agreements are withheld; existing agreement history is retained
    for review. Schema, origin evidence and history still go through strict validation.
    A proposal losing all replies becomes pending; agreement settlement may subsequently
    use its independently validated, explicitly linked evidence as usual.
    """
    ledger = copy.deepcopy(raw)
    # Some models echo these read-only request fields even after a schema repair.
    # They never affect the ledger; discard only these known metadata fields.
    if isinstance(ledger, dict):
        ledger.pop('context_utterances', None)
        ledger.pop('final_review', None)
    if not isinstance(ledger, dict) or not isinstance(ledger.get('points'), list):
        return ledger
    turns = {u['id']: u for u in state['utterances']}
    order = {u['id']: i for i, u in enumerate(state['utterances'])}
    for point in ledger['points']:
        if not isinstance(point, dict):
            continue
        evidence, responses = point.get('evidence_ids'), point.get('response_ids', [])
        if not isinstance(evidence, list) or not isinstance(responses, list):
            continue  # Malformed fields remain errors, not guesses.
        if not all(isinstance(uid, str) for uid in evidence + responses):
            continue
        origins = [uid for uid in evidence if uid in turns and turns[uid]['speaker'] == point.get('speaker')]
        if not origins:
            continue
        first = min(order[uid] for uid in origins)
        valid = [uid for uid in responses if uid in turns
                 and turns[uid]['speaker'] in state['participants']
                 and turns[uid]['speaker'] != point.get('speaker') and order[uid] > first]
        if valid != responses:
            point['response_ids'] = valid
            point['needs_review'] = True
        if not valid and (point.get('status') in ('addressed', 'partially_addressed')
                          or point.get('outcome') in ('accepted', 'rejected', 'superseded')):
            point.update(status='unaddressed', outcome='pending', needs_review=True)
    if isinstance(ledger.get('agreements'), list):
        previous = {a['id']: a for a in state['agreements']}
        retained, unsettled = [], set()
        for agreement in ledger['agreements']:
            try:
                candidate = Agreement.model_validate(agreement).model_dump()
            except ValueError:
                retained.append(agreement)  # Malformed output still fails strict validation.
                continue
            refs = candidate['evidence_ids']
            speakers = {turns[uid]['speaker'] for uid in refs if uid in turns}
            if (candidate['status'] == 'current' and all(uid in turns for uid in refs)
                    and not set(state['participants']).issubset(speakers)):
                unsettled.update(candidate['point_ids'])
                if candidate['id'] in previous:
                    retained.append(dict(copy.deepcopy(previous[candidate['id']]), needs_review=True))
                # Keep the rejected proposal in the raw model log, not as an agreement.
            else:
                retained.append(agreement)
        ledger['agreements'] = retained
        for point in ledger['points']:
            if isinstance(point, dict) and point.get('id') in unsettled:
                point.update(status='unaddressed', outcome='pending', needs_review=True)
    return ledger


def drop_invalid_links(ledger):
    """Remove the issue links validate_prediction would reject, in place.

    Links only group points on screen; they are never evidence. After the one repair,
    a bad link costs only that link instead of failing the whole update.
    """
    if not isinstance(ledger, dict):
        return
    points = [p for p in ledger.get('points') or [] if isinstance(p, dict)]
    speakers = {p['id']: p.get('speaker') for p in points if isinstance(p.get('id'), str)}
    for point in points:
        if isinstance(point.get('contests'), list):
            point['contests'] = [ref for ref in point['contests'] if isinstance(ref, str) and ref in speakers
                                 and ref != point.get('id') and speakers[ref] != point.get('speaker')]
    for agreement in ledger.get('agreements') or []:
        if isinstance(agreement, dict) and isinstance(agreement.get('point_ids'), list):
            agreement['point_ids'] = [ref for ref in agreement['point_ids'] if isinstance(ref, str) and ref in speakers]


def close_settled(ledger, utterances):
    """Settle explicit issue links using an accepted agreement, with real response evidence.

    A shared issue_id connects same-speaker alternatives too. Never close a proposal raised
    after the agreement; a later challenge must remain open for the model to reconcile.
    """
    points = {p['id']: p for p in ledger['points']}
    turns = {u['id']: u for u in utterances}
    order = {u['id']: i for i, u in enumerate(utterances)}
    linked = {pid: set() for pid in points}
    for p in ledger['points']:
        for ref in p.get('contests', []):
            # A bundled counteroffer can answer another issue without settling it.
            if p.get('issue_id') and points[ref].get('issue_id') and p['issue_id'] != points[ref]['issue_id']:
                continue
            linked[p['id']].add(ref); linked[ref].add(p['id'])
        if p.get('issue_id'):
            linked[p['id']].update(q['id'] for q in ledger['points']
                                   if q.get('issue_id') == p['issue_id'] and q['id'] != p['id'])
    for agreement in ledger['agreements']:
        if agreement['status'] != 'current' or agreement.get('needs_review'):
            continue
        accepted_at = max(order[uid] for uid in agreement['evidence_ids'])
        seen, queue = set(), list(agreement['point_ids'])
        settled = set()
        while queue:
            pid = queue.pop()
            if pid in seen:
                continue
            seen.add(pid)
            point = points[pid]
            first = min(order[uid] for uid in point['evidence_ids'])
            if max(order[uid] for uid in point['evidence_ids']) > accepted_at:
                continue
            queue.extend(linked[pid] - seen)
            # The acceptor's own acceptance is not a response to their earlier proposal.
            # Cite a later turn from the opposite participant that supports the settlement.
            responses = [uid for uid in agreement['evidence_ids']
                         if turns[uid]['speaker'] != point['speaker'] and order[uid] > first]
            if not responses and not point['response_ids']:
                point['needs_review'] = True
                continue
            settled.add(pid)
            if responses:
                response = max(responses, key=order.get)
                if response not in point['response_ids']:
                    point['response_ids'].append(response)
            point['status'] = 'addressed'
            if point.get('outcome') not in ('accepted', 'rejected'):
                point['outcome'] = 'superseded'
        agreement['point_ids'] = sorted(settled)


def create_app(data_dir=None, provider=None, audio_pipelines=None):
    @asynccontextmanager
    async def lifespan(app):
        live_queue.closed = False
        preload = None
        if model.mode == 'live' and readiness('local_huit') is None and recognition_problem() is None and hasattr(audio_engine, 'warmup'):
            preload = asyncio.create_task(audio_engine.warmup())
            # A preload failure is reported normally if recording is attempted.
            preload.add_done_callback(lambda task: task.exception() if not task.cancelled() else None)
        for saved in store.list():
            live_queue.start(saved['id'])
        try:
            yield
        finally:
            await live_queue.close()
            if preload is not None:
                preload.cancel()
                await asyncio.gather(preload, return_exceptions=True)

    app = FastAPI(title='Negotiation Memory Assistant', lifespan=lifespan)
    @app.exception_handler(OSError)
    async def storage_error(request, exc):
        if exc.errno == errno.ENOSPC:
            return JSONResponse({'detail': 'Server storage is full. Audio remains in your browser. Free space on the hosting computer, then retry uploads.'}, status_code=507)
        raise exc
    local_hosts = ['localhost','127.0.0.1','[::1]','testserver']
    public_hosts = [h.strip().lower() for h in os.getenv('ALLOWED_HOSTS', '').split(',') if h.strip()]
    if any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?', h) or '..' in h for h in public_hosts):
        raise ValueError('ALLOWED_HOSTS must contain exact hostnames without schemes, ports or wildcards')
    # Keep host and origin checks outside the optional login middleware.
    if os.getenv('APP_PASSWORD'):
        access.install(app, os.getenv('APP_PASSWORD'))
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=local_hosts + public_hosts)
    public_origins = {'https://' + h for h in public_hosts}
    @app.middleware('http')
    async def local_origin(request, call_next):
        origin=request.headers.get('origin')
        if request.method not in ('GET','HEAD','OPTIONS') and origin and urlparse(origin).hostname not in ('localhost','127.0.0.1','::1') and origin not in public_origins:
            return JSONResponse({'detail':'Browser origin is not allowed'},status_code=403)
        return await call_next(request)
    store = Store(data_dir or os.getenv('DATA_DIR', 'sessions'))
    model = provider or Provider()
    audio_engine = audio_pipelines or AudioPipelines(model)
    locks = {}
    app.state.store, app.state.provider = store, model
    for interrupted in store.list():
        if interrupted['status']=='processing':
            interrupted.update(status='error',last_error='Processing was interrupted. Saved input is safe; retry.')
            store.save(interrupted)
    def lock(sid):
        return locks.setdefault(sid, asyncio.Lock())
    def read(sid):
        try:
            return store.read(sid)
        except FileNotFoundError:
            raise HTTPException(404, 'Unknown session') from None

    async def analyze(state, final_review=False):
        analysis_state = copy.deepcopy(state)
        analysis_state['utterances'] = [u for u in analysis_state['utterances'] if not u.get('is_introduction', False) and u['speaker'] in state['participants']]
        # Uncertain identities remain chronological context, never proof of attribution/acceptance.
        analysis_state['context_utterances'] = [u for u in state['utterances'] if not u.get('is_introduction', False)]
        analysis_state['final_review'] = final_review
        respect_manual_controls(analysis_state, state)
        # Keep setup speech in the recording/transcript, but never send it to the ledger.
        if state['utterances'] and not analysis_state['utterances']:
            state.update(status='idle', last_error=None, processed_through=state['utterances'][-1]['id'] if state['utterances'] else None)
            store.save(state)
            return state
        state.update(status='processing', last_error=None)
        store.save(state)
        raw = None
        model_output_valid = True
        request_snapshot={k:copy.deepcopy(analysis_state[k]) for k in ('context','participants','utterances','points','agreements','overrides','context_utterances','final_review')}
        edits = human_corrections(analysis_state)
        if edits:
            request_snapshot['human_corrections'] = copy.deepcopy(edits)
        metadata={'model':model.model,'prompt_version':PROMPT_VERSION,'mode':model.mode}
        if edits:
            import hashlib
            metadata.update(human_corrections_used=True, manual_prompt_version=MANUAL_PROMPT_VERSION,
                prompt_sha256=hashlib.sha256(ledger_instructions(analysis_state, PROMPT).encode()).hexdigest())
        try:
            raw = await model.analyze(copy.deepcopy(analysis_state))
            try:
                output = validate_prediction(raw, analysis_state)
            except ValueError as invalid:
                # Preserve rejected output, then allow one model repair. Never invent evidence.
                store.log(state['id'], 'model_updates', {'input_ids':[u['id'] for u in analysis_state['utterances']], 'output':raw, 'valid':False, 'error':str(invalid), 'input':request_snapshot, 'repair_pending':True, **metadata})
                repair_state = copy.deepcopy(analysis_state)
                repair_state['validation_feedback'] = {'error':str(invalid), 'rejected_output':raw, 'instruction':'Return a complete corrected ledger. Use only actual supporting utterances; keep unsupported points unaddressed.'}
                raw = await model.analyze(repair_state)
                # Unsupported closure must never hide an outstanding point. Keep it
                # open and explicitly flagged, while retaining the raw model output.
                # A link to a missing, same-speaker or self point is simply dropped.
                conservative = recover_response_citations(raw, analysis_state)
                drop_invalid_links(conservative)
                output = validate_prediction(conservative, analysis_state)
                model_output_valid = conservative == raw
            respect_manual_controls(output, state)
            close_settled(output, analysis_state['utterances'])
            output = validate_prediction(output, analysis_state)
            for collection in ('points', 'agreements'):
                for record in output[collection]:
                    overrides = state['overrides'].get(record['id'], {})
                    if any(record.get(k) != v for k,v in overrides.items()):
                        record['needs_review'] = True
                    record.update(overrides)
            # Manual overrides remain explicit and are not model-validated evidence.
            Prediction.model_validate(output)
            state.update(output)
            state.update(status='idle', last_error=None, processed_through=state['utterances'][-1]['id'] if state['utterances'] else None)
            if final_review:
                state['reviewed_through'] = state['processed_through']
                state['review_prompt_version'] = PROMPT_VERSION
            store.log(state['id'], 'model_updates', {'input_ids':[u['id'] for u in analysis_state['utterances']], 'output':raw, 'applied_output':output, 'valid':model_output_valid, 'applied_valid':True, 'input':request_snapshot, **metadata})
            store.log(state['id'], 'snapshots', {'state':copy.deepcopy(state), 'display_ready_at':now(), **metadata})
        except Exception as exc:
            message = str(exc) if isinstance(exc, ValueError) else 'Processing failed. Saved input is safe; retry.'
            state.update(status='error', last_error=message)
            store.log(state['id'], 'model_updates', {'input_ids':[u['id'] for u in analysis_state['utterances']], 'output':raw, 'valid':False, 'error':message, 'input':request_snapshot, **metadata})
        store.save(state)
        return state

    def append_utterance(state, data, audio_file=None, is_introduction=False, allow_unknown=False):
        if (data.speaker not in state['participants'] and not (allow_unknown and data.speaker == 'Unknown speaker')) or data.end_ms < data.start_ms:
            raise HTTPException(422, 'Unknown speaker or invalid time range')
        item = dict(id=f"u{len(state['utterances'])+1}", **data.model_dump(), audio_file=audio_file)
        if is_introduction:
            item['is_introduction'] = True
        state['utterances'].append(item)
        store.log(state['id'], 'transcript', item)
        store.save(state)
        return item

    @app.get('/api/config')
    def config():
        import shutil
        warning = ('The hosting computer is low on storage. Free at least 1 GB before a long recording.'
                   if shutil.disk_usage(store.root).free < 1024**3 else None)
        return {'mode':model.mode, 'model':model.model, 'prompt_version':PROMPT_VERSION, 'storage_warning':warning, 'transcription_configured':model.mode=='live' and bool(os.getenv('HUIT_TRANSCRIPTION_MODEL')),
                'default_audio_pipeline': os.getenv('AUDIO_PIPELINE', 'local_huit'),
                'audio_pipelines': {kind: {'ready': readiness(kind) is None, 'problem': readiness(kind)} for kind in PIPELINES}}

    @app.post('/api/sessions')
    def create(data: SessionInput):
        names = [s.strip() for s in data.participants]
        if not all(names) or len(set(names)) != 2:
            raise HTTPException(422, 'Enter two distinct participant names')
        # Legacy API clients omit this field; the browser sends its configured choice.
        kind = data.audio_pipeline or 'manual'
        if kind not in PIPELINES:
            raise HTTPException(422, 'Unknown audio pipeline')
        state = store.create(names, data.context, model.mode, model.model)
        state.update(audio_pipeline=kind, voices_ready=False)
        store.save(state)
        return state

    @app.post('/api/sessions/{sid}/voices/{index}')
    async def voice_reference(sid: str, index: int, file: UploadFile=File(...)):
        read(sid)
        if index not in (0, 1):
            raise HTTPException(422, 'Unknown participant')
        body = await file.read(2*1024*1024+1)
        if len(body) > 2*1024*1024:
            raise HTTPException(422, 'Voice reference is too large')
        folder = store.directory(sid)
        async with lock(sid):
            state = read(sid)
            if state['audio_segments'] or live_queue.jobs(sid):
                raise HTTPException(409, 'Start a new session to replace voice samples after recording.')
            (folder/'voices').mkdir(exist_ok=True)
            candidate = folder/'voices'/f'{index}.pending'
            candidate.write_bytes(body)
            try:
                rate, pcm = read_wav(candidate)
                if not 3 <= len(pcm)/(2*rate) <= 10:
                    raise ValueError('Speak for 3–10 seconds in each voice sample.')
                if not any(pcm):
                    raise ValueError('Voice sample is silent. Check microphone and retry.')
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from None
            finally:
                candidate.unlink(missing_ok=True)
            (folder/'voices'/f'{index}.wav').write_bytes(body)
            state['voices_ready'] = all((folder/'voices'/f'{i}.wav').exists() for i in range(2))
            store.save(state)
            return state

    @app.get('/api/sessions')
    def listing():
        return [live_queue.view(state) for state in store.list()]

    @app.get('/api/sessions/{sid}')
    def get(sid: str):
        return live_queue.view(read(sid))

    @app.post('/api/sessions/{sid}/utterances')
    async def utterance(sid: str, data: UtteranceInput):
        read(sid)
        async with lock(sid):
            if live_queue.pending(sid):
                raise HTTPException(409, 'Wait for saved audio to finish before adding text turns.')
            state = read(sid)
            append_utterance(state, data)
            return await analyze(state)

    def imported_turns(state, data):
        try:
            return parse_transcript(data.content, state['participants'])
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None

    @app.post('/api/sessions/{sid}/transcript/preview')
    def preview_transcript(sid: str, data: TranscriptInput):
        return {'utterances': imported_turns(read(sid), data)}

    @app.post('/api/sessions/{sid}/transcript')
    async def import_transcript(sid: str, data: TranscriptInput):
        read(sid)
        async with lock(sid):
            state = read(sid)
            if state['utterances'] or state['audio_segments'] or state.get('transcript_imported') or live_queue.jobs(sid):
                raise HTTPException(409, 'Import into a new, empty conversation to avoid mixing or duplicating transcripts.')
            turns = imported_turns(state, data)
            # Validate the entire source before writing; persist all turns before analysis.
            state['utterances'] = [dict(id=f'u{i}', **turn, audio_file=None, speaker_source='imported')
                                   for i, turn in enumerate(turns, 1)]
            (store.directory(sid)/'imported-transcript.txt').write_text(data.content, encoding='utf-8')
            state['transcript_imported'] = True
            store.save(state)
            for item in state['utterances']:
                store.log(sid, 'transcript', item)
            return await analyze(state)

    async def label_uncertain(state, segment):
        if segment.get('speaker_fallback_done') or segment.get('intro_index') is not None:
            return
        # A pre-upgrade crash may already have appended some turns. Keep their recovery indexes stable.
        if any(u.get('audio_file') == segment['filename'] for u in state['utterances']):
            return
        turns, event = await apply_fallback(model, state, segment['resolved_turns'])
        segment['resolved_turns'] = turns
        segment['speaker_fallback_done'] = True
        if event:
            store.log(state['id'], 'speaker_events', {'segment_id':segment['id'], **event})

    async def transcribe_segment(state, segment):
        if segment.get('pipeline', state.get('audio_pipeline', 'manual')) != 'manual':
            try:
                if 'resolved_turns' not in segment:
                    segment['resolved_turns'] = await audio_engine.transcribe(
                        segment.get('pipeline', state['audio_pipeline']), store.directory(state['id']),
                        store.directory(state['id'])/'audio'/segment['filename'])
                    # Validate all turns before applying any; cache to make crash recovery idempotent.
                    for turn in segment['resolved_turns']:
                        if turn.get('speaker') is not None and (type(turn['speaker']) is not int or turn['speaker'] not in (0, 1)):
                            raise ValueError('Invalid automatic speaker label')
                        if not isinstance(turn.get('text'), str) or not turn['text'].strip():
                            raise ValueError('Invalid automatic transcript text')
                        duration = (segment['end_ms']-segment['start_ms'])/1000
                        if not 0 <= turn['start'] < turn['end'] <= duration + 0.1:
                            raise ValueError('Invalid automatic transcript timestamps')
                    store.save(state)
                await label_uncertain(state, segment)
                store.save(state)
                for index, turn in enumerate(segment['resolved_turns']):
                    if any(u.get('audio_file') == segment['filename'] and u.get('audio_turn_index') == index for u in state['utterances']):
                        continue
                    data = UtteranceInput(speaker=state['participants'][turn['speaker']] if turn['speaker'] is not None else 'Unknown speaker', text=turn['text'],
                        start_ms=segment['start_ms']+round(turn['start']*1000),
                        end_ms=min(segment['end_ms'], segment['start_ms']+round(turn['end']*1000)))
                    item = dict(id=f"u{len(state['utterances'])+1}", **data.model_dump(),
                                audio_file=segment['filename'], audio_turn_index=index, speaker_source=turn.get('speaker_source', 'automatic'))
                    if turn.get('timing_source'):
                        item['timing_source'] = turn['timing_source']
                    if segment.get('intro_index') is not None:
                        item['is_introduction'] = True
                    state['utterances'].append(item)
                    store.save(state)
                    store.log(state['id'], 'transcript', item)
                segment.update(transcribed=True, no_speech=not segment['resolved_turns'])
                store.save(state)
                return True
            except Exception as exc:
                # Do not cache invalid results or silently fall back to a guessed speaker.
                if not any(u.get('audio_file') == segment['filename'] for u in state['utterances']):
                    segment.pop('resolved_turns', None)
                    segment.pop('speaker_fallback_done', None)
                state.update(status='error', last_error=str(exc) if isinstance(exc,ValueError) else 'Automatic transcription failed. Audio is saved; retry.')
                store.log(state['id'], 'errors', {'error':state['last_error'], 'segment':segment['id']})
                store.save(state)
                return False
        # Recover a crash between durable transcript append and segment completion.
        if any(u.get('audio_file') == segment['filename'] for u in state['utterances']):
            segment['transcribed'] = True
            store.save(state)
            return True
        try:
            hint = ' '.join(u['text'] for u in state['utterances'][-4:])
            try:
                text = await model.transcribe(store.directory(state['id'])/'audio'/segment['filename'], hint)
            except TypeError:
                # Providers written before the context hint take the path only.
                text = await model.transcribe(store.directory(state['id'])/'audio'/segment['filename'])
            if text.strip():
                # One microphone hears both people, so a segment can hold several turns. The model may only
                # divide the transcribed words between the two participants; the selected speaker is the fallback.
                split = getattr(model, 'split_turns', None)
                turns = (await split(state, text.strip(), segment['speaker'])) if split else None
                if not turns:
                    turns = [{'speaker': segment['speaker'], 'text': text.strip()}]
                total = sum(len(t['text']) for t in turns) or 1
                span, at, done = segment['end_ms']-segment['start_ms'], segment['start_ms'], 0
                for i, turn in enumerate(turns):
                    done += len(turn['text'])
                    end = segment['end_ms'] if i == len(turns)-1 else segment['start_ms']+round(span*done/total)
                    item = append_utterance(state, UtteranceInput(speaker=turn['speaker'], text=turn['text'], start_ms=at, end_ms=end), segment['filename'])
                    if len(turns) > 1 or turn['speaker'] != segment['speaker']:
                        # Shown as "speaker detected from content" so people know to check it.
                        item['speaker_source'] = 'content'
                    at = end
                if len(turns) > 1 or turns[0]['speaker'] != segment['speaker']:
                    store.log(state['id'], 'speaker_events', {'segment_id': segment['id'], 'button_speaker': segment['speaker'], 'turns': turns})
            else:
                segment['no_speech'] = True
                store.log(state['id'], 'speaker_events', {'segment_id':segment['id'], 'no_speech':True})
            segment['transcribed'] = True
            store.save(state)
            return True
        except Exception as exc:
            state.update(status='error', last_error=str(exc) if isinstance(exc,ValueError) else 'Transcription failed. Audio is saved; retry.')
            store.log(state['id'], 'errors', {'error':state['last_error'], 'segment':segment['id']})
            store.save(state)
            return False

    async def resolve_live_audio(sid, job):
        folder = store.directory(sid)
        turns = await audio_engine.transcribe(job['pipeline'], folder, folder/'audio'/job['filename'])
        duration = (job['end_ms']-job['start_ms'])/1000
        previous_end = 0
        for turn in turns:
            if turn.get('speaker') is not None and (type(turn['speaker']) is not int or turn['speaker'] not in (0, 1)):
                raise ValueError('Invalid automatic speaker label')
            if not isinstance(turn.get('text'), str) or not turn['text'].strip():
                raise ValueError('Invalid automatic transcript text')
            if not (0 <= previous_end <= turn['start'] < turn['end'] <= duration + 0.1 and turn['start'] < duration):
                raise ValueError('Automatic transcript turns must be in time order without overlap')
            previous_end = turn['end']
        return turns

    async def apply_live_audio(sid, job):
        # Network/model work for later jobs proceeds independently of this ledger lock.
        async with lock(sid):
            state = read(sid)
            segment = next((s for s in state['audio_segments'] if s['id'] == job['id']), None)
            if segment is None:
                segment = {k: job[k] for k in ('id', 'filename', 'speaker', 'pipeline', 'start_ms', 'end_ms')}
                if job.get('intro_index') is not None:
                    segment['intro_index'] = job['intro_index']
                state['audio_segments'].append(segment)
            await label_uncertain(state, job)
            live_queue.save(sid, job)
            for index, turn in enumerate(job['resolved_turns']):
                if any(u.get('audio_file') == job['filename'] and u.get('audio_turn_index') == index for u in state['utterances']):
                    continue
                item = dict(id=f"u{len(state['utterances'])+1}", speaker=state['participants'][turn['speaker']] if turn['speaker'] is not None else 'Unknown speaker',
                            text=turn['text'], start_ms=job['start_ms']+round(turn['start']*1000),
                            end_ms=min(job['end_ms'], job['start_ms']+round(turn['end']*1000)),
                            audio_file=job['filename'], audio_turn_index=index, speaker_source=turn.get('speaker_source', 'automatic'))
                if turn.get('timing_source'):
                    item['timing_source'] = turn['timing_source']
                if job.get('intro_index') is not None:
                    item['is_introduction'] = True
                state['utterances'].append(item)
                # Segment, turn and recovery key are one atomic write before any external call.
                store.save(state)
                store.log(sid, 'transcript', item)
            segment.update(transcribed=True, no_speech=not job['resolved_turns'])
            store.save(state)
            # Catch up with an already transcribed later chunk before paying for
            # another full-ledger pass. All turns remain ordered and durable; the
            # final ready prefix is analyzed together, without skipping an ASR gap.
            later_ready = any(j['sequence'] > job['sequence'] and j['stage'] == 'ready'
                              for j in live_queue.pending(sid))
            if later_ready:
                job['ledger_deferred'] = True
                state.update(status='processing', last_error=None)
                store.save(state)
                return True
            job.pop('ledger_deferred', None)
            await analyze(state)
            return state['status'] != 'error'

    live_queue = LiveAudioQueue(store, resolve_live_audio, apply_live_audio)
    app.state.live_queue = live_queue

    @app.post('/api/sessions/{sid}/audio/queue', status_code=202)
    async def queue_audio(sid: str, file: UploadFile=File(...), start_ms: int=Form(...), end_ms: int=Form(...), segment_id: str=Form(...), intro_index: int | None=Form(None)):
        state = read(sid)
        if state.get('audio_pipeline', 'manual') != 'local_huit':
            raise HTTPException(422, 'Live voice recognition requires an automatic-speaker session.')
        if not state.get('voices_ready'):
            raise HTTPException(409, 'Save both opening introductions before uploading conversation audio.')
        if state.get('replay_queue') or state.get('transcript_imported'):
            raise HTTPException(409, 'Start a new recording session for live audio.')
        if intro_index is not None and intro_index not in (0, 1):
            raise HTTPException(422, 'Introduction index must be 0 or 1')
        if start_ms < 0 or end_ms <= start_ms or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', segment_id):
            raise HTTPException(422, 'Invalid segment ID or time range')
        body = await file.read(25*1024*1024+1)
        if len(body)>25*1024*1024 or body[:4]!=b'RIFF' or body[8:12]!=b'WAVE':
            raise HTTPException(422, 'Upload an independently playable WAV under 25 MB')
        segment = dict(id=segment_id, filename=segment_id+'.wav', speaker=None, pipeline='local_huit',
                       start_ms=start_ms, end_ms=end_ms, transcribed=False, intro_index=intro_index)
        try:
            await live_queue.enqueue(sid, segment, body)
        except ValueError as exc:
            code = 507 if 'storage is full' in str(exc) else 429 if 'queue is full' in str(exc) else 409
            raise HTTPException(code, str(exc)) from None
        return live_queue.view(read(sid))

    @app.post('/api/sessions/{sid}/audio')
    async def audio(sid: str, file: UploadFile=File(...), speaker: str=Form(''), start_ms: int=Form(...), end_ms: int=Form(...), segment_id: str=Form(...), intro_index: int | None=Form(None)):
        state = read(sid)
        kind = state.get('audio_pipeline', 'manual')
        if live_queue.jobs(sid):
            raise HTTPException(409, 'Continue this recording through the live audio queue.')
        existing_intro = next((segment for segment in state['audio_segments'] if segment['id'] == segment_id), None)
        if existing_intro is not None and existing_intro.get('intro_index') != intro_index:
            raise HTTPException(409, 'An existing audio segment cannot change its introduction marker')
        if intro_index is not None and (kind == 'manual' or intro_index not in (0, 1) or (existing_intro is None and intro_index != len(state['audio_segments']))):
            raise HTTPException(422, 'Only the first two automatic audio segments can be voice introductions')
        if (kind == 'manual' and speaker not in state['participants']) or start_ms < 0 or end_ms < start_ms or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', segment_id):
            raise HTTPException(422, 'Invalid speaker, segment ID, or time range')
        body = await file.read(25*1024*1024+1)
        if len(body)>25*1024*1024 or body[:4]!=b'RIFF' or body[8:12]!=b'WAVE':
            raise HTTPException(422, 'Upload an independently playable WAV under 25 MB')
        # Persist bytes before waiting for earlier analysis; metadata updates are serialized.
        filename = segment_id+'.wav'
        destination = store.directory(sid)/'audio'/filename
        if destination.exists() and destination.read_bytes()!=body:
            raise HTTPException(409, 'Segment ID already belongs to different audio')
        temporary = destination.with_suffix('.upload')
        try:
            temporary.write_bytes(body)
            temporary.replace(destination)
        except OSError as exc:
            temporary.unlink(missing_ok=True)
            if exc.errno == errno.ENOSPC:
                raise HTTPException(507, 'Server storage is full. Audio remains in your browser. Free space on the hosting computer, then retry uploads.') from None
            raise
        async with lock(sid):
            state=read(sid)
            existing=next((s for s in state['audio_segments'] if s['id']==segment_id),None)
            if existing:
                return state
            segment=dict(id=segment_id, filename=filename, speaker=speaker if kind == 'manual' else None, pipeline=kind,start_ms=start_ms,end_ms=end_ms,transcribed=False, intro_index=intro_index)
            state['audio_segments'].append(segment)
            store.log(sid,'speaker_events',segment)
            store.save(state)
            # Resolve older failed segments first so analysis does not skip history.
            for pending in sorted(state['audio_segments'], key=lambda s: (s['start_ms'], s['end_ms'])):
                if not pending['transcribed'] and not await transcribe_segment(state, pending):
                    return state
            state['utterances'].sort(key=lambda u: (u['start_ms'], u['end_ms']))
            return await analyze(state)

    @app.get('/api/sessions/{sid}/audio/{filename}')
    def audio_file(sid: str, filename: str):
        read(sid)
        if not re.fullmatch(r'[A-Za-z0-9_-]+\.wav',filename):
            raise HTTPException(404,'Unknown audio')
        path=store.directory(sid)/'audio'/filename
        if not path.is_file():
            raise HTTPException(404,'Unknown audio')
        return FileResponse(path,media_type='audio/wav')

    @app.post('/api/sessions/{sid}/retry')
    async def retry(sid: str):
        read(sid)
        if live_queue.pending(sid):
            live_queue.start(sid, retry=True)
            return live_queue.view(read(sid))
        async with lock(sid):
            state=read(sid)
            if 'replay_queue' in state:
                return await continue_replay(state)
            for segment in sorted(state['audio_segments'], key=lambda s: (s['start_ms'], s['end_ms'])):
                if not segment['transcribed'] and not await transcribe_segment(state,segment):
                    return state
            state['utterances'].sort(key=lambda u:(u['start_ms'],u['end_ms']))
            return await analyze(state)

    @app.post('/api/sessions/{sid}/review')
    async def review(sid: str):
        read(sid)
        async with lock(sid):
            state = read(sid)
            if live_queue.pending(sid) or any(not s['transcribed'] for s in state['audio_segments']):
                raise HTTPException(409, 'Wait for saved audio to finish before reviewing the complete conversation.')
            last = state['utterances'][-1]['id'] if state['utterances'] else None
            if not last or (state.get('reviewed_through') == last and state.get('review_prompt_version') == PROMPT_VERSION):
                return state
            return await analyze(state, final_review=True)

    @app.post('/api/sessions/{sid}/corrections')
    async def correct(sid: str, data: Correction):
        read(sid)
        async with lock(sid):
            state=read(sid)
            collection={'point':'points','agreement':'agreements','utterance':'utterances'}[data.target_type]
            target=next((r for r in state[collection] if r['id']==data.target_id),None)
            if target is None:
                raise HTTPException(404,'Unknown correction target')
            allowed={'point':{'description','status','outcome','needs_review'},'agreement':{'terms','status','needs_review'},'utterance':{'text','speaker'}}[data.target_type]
            if not data.changes or not set(data.changes)<=allowed:
                raise HTTPException(422,'Unsupported correction fields')
            before=copy.deepcopy(target)
            if data.target_type=='point' and 'status' in data.changes and 'outcome' not in data.changes:
                data.changes['outcome'] = None
            target.update(data.changes)
            try:
                if data.target_type=='utterance':
                    UtteranceInput.model_validate(target)
                    if target['speaker'] not in state['participants']: raise ValueError('Unknown speaker')
                else:
                    (Point if data.target_type=='point' else Agreement).model_validate(target)
            except ValueError:
                raise HTTPException(422,'Invalid correction value') from None
            if data.target_type!='utterance':
                state['overrides'].setdefault(target['id'],{}).update(data.changes)
                state.pop('reviewed_through', None)
                state.pop('review_prompt_version', None)
            store.log(sid,'corrections',{'target_type':data.target_type,'target_id':data.target_id,'before':before,'after':target})
            store.save(state)
            if data.target_type=='utterance':
                state.pop('reviewed_through', None)
                state.pop('review_prompt_version', None)
                return await analyze(state)
            store.log(sid,'snapshots',{'state':state,'manual_correction':True})
            return state

    @app.post('/api/sessions/{sid}/entry-controls')
    async def control_entry(sid: str, data: EntryControl):
        read(sid)
        changes = data.changes.model_dump(exclude_unset=True)
        if not changes:
            raise HTTPException(422, 'Choose an entry action')
        async with lock(sid):
            state = read(sid)
            collection = 'points' if data.target_type == 'point' else 'agreements'
            if not any(r['id'] == data.target_id for r in state[collection]):
                raise HTTPException(404, 'Unknown entry')
            # Keep human organization separate from evidence-based model predictions.
            # Analysis replaces the ledger lists, but never these durable controls.
            key = f'{data.target_type}:{data.target_id}'
            controls = state.setdefault('entry_controls', {})
            before = copy.deepcopy(controls.get(key, {}))
            controls.setdefault(key, {}).update(changes)
            # Preserve a visible agreement's placement through deletion/Undo even
            # if a later model update withdraws its evidence-ledger record.
            if data.target_type == 'agreement' and not controls[key].get('placement'):
                controls[key]['placement'] = 'agreed'
            state.pop('reviewed_through', None)
            state.pop('review_prompt_version', None)
            store.log(sid, 'corrections', {'target_type': data.target_type,
                'target_id': data.target_id, 'action': 'entry_control',
                'before': before, 'after': controls[key]})
            store.save(state)
            store.log(sid, 'snapshots', {'state': state, 'manual_correction': True})
            return state

    async def continue_replay(state):
        queue=state['replay_queue']
        while state['replay_cursor'] < len(queue):
            item=queue[state['replay_cursor']]
            if state['replay_mode']=='transcript':
                if not item.get('utterance_id'):
                    # Queue marker and appended utterance are saved in one state write.
                    item['utterance_id']=f"u{len(state['utterances'])+1}"
                    append_utterance(state,UtteranceInput.model_validate(item['source']), is_introduction=item['source'].get('is_introduction',False), allow_unknown=True)
            else:
                segment=next(s for s in state['audio_segments'] if s['id']==item['segment_id'])
                if not segment['transcribed'] and not await transcribe_segment(state,segment):
                    return state
                if segment.get('no_speech'):
                    state['replay_cursor'] += 1
                    store.save(state)
                    continue
                item['utterance_id']=[u['id'] for u in state['utterances'] if u.get('audio_file')==segment['filename']][-1]
                store.save(state)
            if state['processed_through'] != item['utterance_id']:
                await analyze(state)
                if state['status']=='error':
                    return state
            state['replay_cursor']+=1
            store.save(state)
        return state

    @app.post('/api/sessions/{sid}/replay')
    async def replay(sid: str, data: ReplayInput):
        original=read(sid)
        if live_queue.pending(sid):
            raise HTTPException(409, 'Finish or retry saved audio before replaying the session.')
        state=store.create(original['participants'],original['context'],model.mode,model.model)
        state['audio_pipeline']=original.get('audio_pipeline', 'manual')
        state['voices_ready']=original.get('voices_ready', False)
        import shutil
        if (store.directory(sid)/'voices').exists():
            shutil.copytree(store.directory(sid)/'voices', store.directory(state['id'])/'voices')
        state['source_session']=sid
        state['replay_mode']=data.mode
        state['replay_cursor']=0
        if data.mode=='transcript':
            state['replay_queue']=[{'source':copy.deepcopy(u)} for u in original['utterances']]
        else:
            segments=sorted(original['audio_segments'],key=lambda s:(s['start_ms'],s['end_ms']))
            state['replay_queue']=[{'segment_id':s['id']} for s in segments]
            for s in segments:
                (store.directory(state['id'])/'audio'/s['filename']).write_bytes((store.directory(sid)/'audio'/s['filename']).read_bytes())
                state['audio_segments'].append({k:v for k,v in {**s,'transcribed':False}.items() if k not in ('resolved_turns', 'no_speech', 'speaker_fallback_done')})
        # Persist the complete source queue before any model or transcription request.
        store.save(state)
        async with lock(state['id']):
            return await continue_replay(state)

    @app.get('/api/sessions/{sid}/recording')
    def recording(sid: str):
        state=read(sid)
        segments={s['id']:s for s in state['audio_segments']}
        # Every acknowledged upload is downloadable, including failed/pending recognition.
        for job in live_queue.jobs(sid):
            segments.setdefault(job['id'], job)
        segments=sorted(segments.values(),key=lambda s:(s['start_ms'],s['end_ms']))
        if not segments:
            raise HTTPException(404,'No recorded audio')
        output=io.BytesIO()
        expected=None
        try:
            with wave.open(output,'wb') as writer:
                for segment in segments:
                    with wave.open(str(store.directory(sid)/'audio'/segment['filename']),'rb') as reader:
                        params=(reader.getnchannels(),reader.getsampwidth(),reader.getframerate())
                        if expected is None:
                            expected=params
                            writer.setnchannels(params[0]); writer.setsampwidth(params[1]); writer.setframerate(params[2])
                        elif params!=expected:
                            raise ValueError('Audio formats differ; use individual segments in export.')
                        writer.writeframes(reader.readframes(reader.getnframes()))
        except (wave.Error,ValueError):
            raise HTTPException(422,'Cannot combine audio formats. Individual segments remain available in export.') from None
        output.seek(0)
        return StreamingResponse(binary_chunks(output),media_type='audio/wav',headers={'Content-Disposition':f'attachment; filename="{sid}.wav"'})

    @app.get('/api/sessions/{sid}/export-status')
    def inspect_export(sid: str):
        return export_status(read(sid), live_queue.jobs(sid), store.directory(sid))

    @app.get('/api/sessions/{sid}/export')
    async def export(sid: str):
        read(sid)
        async with lock(sid):
            state=read(sid)
            folder=store.directory(sid)
            report=export_status(state, live_queue.jobs(sid), folder, checksums=True)
            stream=io.BytesIO()
            # No awaits while packaging: state, queue records and transcript describe
            # one snapshot, rather than different moments during a background update.
            with zipfile.ZipFile(stream,'w',zipfile.ZIP_DEFLATED) as archive:
                for path in folder.rglob('*'):
                    relative = path.relative_to(folder).as_posix()
                    if path.is_file() and path.suffix not in ('.tmp', '.upload', '.pending') and relative not in ('transcript.txt', 'export-manifest.json', 'EXPORT-STATUS.txt'):
                        archive.write(path,relative)
                archive.writestr('transcript.txt','\n\n'.join(f"[{u['id']}] {u['speaker']} ({u['start_ms']/1000:.1f}s){' [voice introduction]' if u.get('is_introduction') else ''}: {u['text']}" for u in state['utterances']))
                archive.writestr('export-manifest.json', json.dumps(report, indent=2))
                archive.writestr('EXPORT-STATUS.txt', ('COMPLETE SAVED SESSION\n' if report['ready'] else 'INCOMPLETE SAVED SESSION\n') + report['message'] + '\n\n' + report['scope'] + '\n\nOriginal recording segments are in audio/. Transcript text is in transcript.txt and state.json.\nCheck export-manifest.json for audio durations, checksums and unfinished segments.\n')
        stream.seek(0)
        return StreamingResponse(binary_chunks(stream),media_type='application/zip',headers={'Content-Disposition':f'attachment; filename="{sid}.zip"'})

    static=Path(__file__).parent/'static'
    if not static.exists(): static=Path(__file__).parent.parent/'static'
    if static.exists():
        # Link previews need absolute URLs, and a shared tunnel address changes each run, so the page
        # is served with this request's own origin filled in. TrustedHostMiddleware has already checked the host.
        @app.get('/',include_in_schema=False)
        def index(request: Request):
            scheme=request.headers.get('x-forwarded-proto',request.url.scheme).split(',')[0].strip()
            origin=f"{scheme}://{request.headers.get('host',request.url.netloc)}"
            return HTMLResponse((static/'index.html').read_text().replace('{{ORIGIN}}',origin),headers={'Cache-Control':'no-cache'})
        app.mount('/static',StaticFiles(directory=static),name='static')
        app.mount('/',StaticFiles(directory=static,html=True),name='frontend')
    return app

app=create_app()
