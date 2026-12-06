"""Durable live-audio inbox with bounded lookahead and ordered application.

Uploads must arrive in recording order. Recognition can finish out of order;
only the oldest unfinished job may change the transcript or ledger. One worker
process owns this file store, just like the session store.
"""
import asyncio
import errno
import time
from .store import atomic, now


class LiveAudioQueue:
    def __init__(self, store, resolve, apply, lookahead=8):
        self.store, self.resolve, self.apply = store, resolve, apply
        self.lookahead = lookahead
        self.workers = {}
        self.resolving = {}
        self.inbox_locks = {}
        self.closed = False

    def directory(self, sid):
        folder = self.store.directory(sid) / 'live-audio'
        folder.mkdir(exist_ok=True)
        return folder

    def jobs(self, sid):
        import json
        return sorted((json.loads(p.read_text()) for p in self.directory(sid).glob('*.json')),
                      key=lambda j: j['sequence'])

    def save(self, sid, job):
        atomic(self.directory(sid) / (job['id'] + '.json'), job)

    def pending(self, sid):
        return [j for j in self.jobs(sid) if j['stage'] != 'done']

    def view(self, state):
        jobs = self.jobs(state['id'])
        if not jobs:
            return state
        pending = [j for j in jobs if j['stage'] != 'done']
        state['live_audio'] = {'pending': len(pending),
                               'end_ms': max((j['end_ms'] for j in jobs), default=0)}
        error = next((j.get('error') for j in pending if j.get('error')), None)
        worker = self.workers.get(state['id'])
        stopped = worker and worker.done() and not worker.cancelled() and worker.exception() is not None
        if error:
            state.update(status='error', last_error=error)
        elif pending and stopped:
            state.update(status='error', last_error='Audio processing stopped. Saved audio is safe. Check free storage on the hosting computer, then retry.')
        elif pending and state['status'] != 'error':
            state['status'] = 'processing'
        return state

    async def enqueue(self, sid, segment, body):
        async with self.inbox_locks.setdefault(sid, asyncio.Lock()):
            jobs = self.jobs(sid)
            previous = next((j for j in jobs if j['id'] == segment['id']), None)
            path = self.store.directory(sid) / 'audio' / segment['filename']
            if path.exists() and path.read_bytes() != body:
                raise ValueError('Segment ID already belongs to different audio')
            if previous:
                if any(previous.get(k) != segment.get(k) for k in ('start_ms', 'end_ms', 'pipeline', 'intro_index')):
                    raise ValueError('Segment ID already belongs to different recording times or purpose')
                self.start(sid)
                return
            state = self.store.read(sid)
            end = max([0] + [j['end_ms'] for j in jobs] + [s['end_ms'] for s in state['audio_segments']]
                      + [u['end_ms'] for u in state['utterances']])
            if segment['start_ms'] != end:
                raise ValueError('Audio must be uploaded in recording order, without gaps or overlaps')
            if any(s['id'] == segment['id'] for s in state['audio_segments']):
                raise ValueError('Segment ID already belongs to a previous recording')
            if segment.get('intro_index') is not None and (segment['intro_index'] != len(jobs) or len(jobs) > 1 or (not jobs and state['audio_segments'])):
                raise ValueError('Only the first two automatic audio chunks can be voice introductions')
            if len([j for j in jobs if j['stage'] != 'done']) >= 32:
                raise ValueError('Server audio queue is full. Audio remains in your browser; retry uploads after processing catches up.')
            # Persist original bytes before acknowledging. A dropped response can be retried by ID.
            temp = path.with_suffix('.upload')
            try:
                temp.write_bytes(body)
                temp.replace(path)
            except OSError as exc:
                temp.unlink(missing_ok=True)
                if exc.errno == errno.ENOSPC:
                    raise ValueError('Server storage is full. Audio remains in your browser. Free space on the hosting computer, then retry uploads.') from None
                raise
            self.save(sid, dict(segment, sequence=len(jobs), stage='pending', received_at=now()))
            self.start(sid)

    def start(self, sid, retry=False):
        if self.closed:
            return
        worker = self.workers.get(sid)
        if worker and not worker.done():
            if retry and any(job.get('error') for job in self.pending(sid)):
                # A failed worker may still be cancelling lookahead. Honor Retry
                # after cleanup, rather than resetting records under live tasks.
                worker.add_done_callback(lambda _: self.start(sid, retry=True))
            else:
                self.fill(sid)
            return
        pending = self.pending(sid)
        if not pending:
            return
        if retry:
            for job in pending:
                job.pop('error', None)
                job['stage'] = 'ready' if 'resolved_turns' in job else 'pending'
                self.save(sid, job)
        elif any(j.get('error') for j in pending):
            return
        for job in self.pending(sid):
            if job['stage'] in ('analyzing', 'recognizing'):
                job['stage'] = 'ready' if 'resolved_turns' in job else 'pending'
                self.save(sid, job)
        self.resolving[sid] = {}
        self.workers[sid] = asyncio.create_task(self.run(sid))
        self.fill(sid)

    def fill(self, sid):
        running = self.resolving[sid]
        pending = self.pending(sid)
        if any(j.get('error') for j in pending):
            return
        for job in pending:
            if len(running) >= self.lookahead:
                break
            if job['stage'] != 'analyzing' and job['id'] not in running:
                running[job['id']] = asyncio.create_task(self.prepare(sid, job))

    async def prepare(self, sid, job):
        if 'resolved_turns' in job:
            return job
        started = time.perf_counter()
        job.update(stage='recognizing', started_at=now())
        self.save(sid, job)
        try:
            job['resolved_turns'] = await self.resolve(sid, job)
            job.update(stage='ready', recognition_and_transcription_s=round(time.perf_counter()-started, 3))
        except Exception as exc:
            job.update(stage='error', error=str(exc) if isinstance(exc, ValueError)
                       else 'Speaker recognition or transcription failed. Audio is saved; retry.')
        self.save(sid, job)
        return job

    async def run(self, sid):
        running = self.resolving[sid]
        try:
            while True:
                pending = self.pending(sid)
                if not pending:
                    return
                self.fill(sid)
                # Later results may be cached, but cannot be applied past this job.
                first = pending[0]
                if first['id'] not in running:
                    return # an earlier error is waiting for explicit retry
                job = await running[first['id']]
                running.pop(first['id'])
                if job.get('error'):
                    return
                job['stage'] = 'analyzing'
                self.save(sid, job)
                started = time.perf_counter()
                if not await self.apply(sid, job):
                    job.update(stage='error', error='Ledger analysis failed. Audio and transcript are saved; retry.')
                    self.save(sid, job)
                    return
                job.update(stage='done', finished_at=now(), analysis_s=round(time.perf_counter()-started, 3))
                self.save(sid, job)
                self.store.log(sid, 'audio_timings', {k: v for k, v in job.items() if k != 'resolved_turns'})
        except asyncio.CancelledError:
            raise
        except Exception:
            # Durable inbox remains retryable after unexpected worker failures.
            pending = self.pending(sid)
            if pending:
                pending[0].update(stage='error', error='Audio processing was interrupted. Saved audio is safe; retry.')
                self.save(sid, pending[0])
        finally:
            for task in running.values():
                task.cancel()
            await asyncio.gather(*running.values(), return_exceptions=True)

    async def close(self):
        self.closed = True
        tasks = list(self.workers.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
