"""Describe what an export actually contains, including unfinished transcription."""
import hashlib
import json
import wave


def binary_chunks(stream):
    # BytesIO iteration splits on newline bytes. Binary audio can contain millions
    # of those, turning a long download into millions of tiny response writes.
    while chunk := stream.read(64 * 1024):
        yield chunk


def export_status(state, jobs, folder, *, checksums=False):
    segments = {j['id']: dict(j, transcribed=j.get('stage') == 'done') for j in jobs}
    for segment in state['audio_segments']:
        segments[segment['id']] = {**segments.get(segment['id'], {}), **segment}
    segments = sorted(segments.values(), key=lambda s: (s['start_ms'], s['end_ms']))
    expected = {s['filename'] for s in segments}
    derived_sources = {}
    marker = folder / 'derived-audio.jsonl'
    if marker.exists():
        for line in marker.read_text(errors='replace').splitlines():
            try:
                item = json.loads(line)
            except ValueError:
                continue  # An interrupted marker cannot certify an extra recording.
            if (isinstance(item, dict) and isinstance(item.get('source'), str) and item['source'] in expected
                    and isinstance(item.get('filename'), str) and '/' not in item['filename']
                    and '\\' not in item['filename'] and item['filename'] not in expected):
                derived_sources[item['filename']] = item['source']
    audio = []
    derived = set()
    for path in sorted((folder / 'audio').glob('*.wav')):
        item = {'filename': path.name, 'bytes': path.stat().st_size}
        if path.name in derived_sources:
            derived.add(path.name)
            item['derived_from'] = derived_sources[path.name]
        try:
            with wave.open(str(path), 'rb') as reader:
                item.update(frames=reader.getnframes(), sample_rate=reader.getframerate(),
                            channels=reader.getnchannels(), sample_width=reader.getsampwidth(),
                            duration_seconds=reader.getnframes() / reader.getframerate())
                if not reader.getnframes():
                    item['invalid_wav'] = True
                else:
                    reader.setpos(reader.getnframes()-1)
                    if len(reader.readframes(1)) != reader.getnchannels()*reader.getsampwidth():
                        item['invalid_wav'] = True
        except (wave.Error, EOFError):
            item['invalid_wav'] = True
        if checksums:
            with path.open('rb') as stream:
                item['sha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
        audio.append(item)
    present = {a['filename'] for a in audio}
    missing = sorted(expected - present)
    untracked = sorted(present - expected - derived)
    unfinished = [s['id'] for s in segments if not s.get('transcribed')]
    pending_jobs = [j['id'] for j in jobs if j['stage'] != 'done']
    invalid = [a['filename'] for a in audio if a.get('invalid_wav')]
    replay_pending = bool(state.get('replay_queue'))
    transcription_complete = not (unfinished or missing or untracked or replay_pending)
    last = state['utterances'][-1]['id'] if state['utterances'] else None
    analysis_complete = (state['status'] == 'idle' and not state.get('last_error')
                         and state.get('processed_through') == last and not pending_jobs and not replay_pending)
    ready = transcription_complete and analysis_complete and not invalid
    message = ('All server-saved audio has finished transcription and analysis.' if ready else
               f'Export is incomplete: {len(unfinished)} audio segments await transcription; '
               f'{len(missing)} audio files are missing; analysis '
               f'{"is complete" if analysis_complete else "is unfinished"}.')
    if untracked:
        message += f' {len(untracked)} saved audio files have no processing record.'
    if invalid:
        message += f' {len(invalid)} saved audio files are invalid or truncated.'
    return {'schema_version': 1, 'session_id': state['id'], 'ready': ready, 'message': message,
            'scope': 'Files saved on the server. Audio still in the recording browser is not included. '
                     'Completed processing does not certify speech recognition or speaker accuracy.',
            'transcription_complete': transcription_complete, 'analysis_complete': analysis_complete,
            'transcript_turns': len(state['utterances']), 'processed_through': state.get('processed_through'),
            'audio_segments': len(segments), 'audio_files': len(audio),
            'recorded_audio_files': len(audio) - len(derived), 'derived_audio_files': sorted(derived),
            'audio_duration_seconds': sum(a.get('duration_seconds', 0) for a in audio if a['filename'] not in derived),
            'recording_end_ms': max((s['end_ms'] for s in segments), default=0),
            'pending_transcription_ids': unfinished, 'pending_job_ids': pending_jobs,
            'missing_audio_files': missing, 'untracked_audio_files': untracked,
            'invalid_audio_files': invalid,
            'last_error': state.get('last_error'), 'audio': audio}
