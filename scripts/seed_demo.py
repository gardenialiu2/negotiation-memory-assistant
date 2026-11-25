"""Seed finished CaSiNo example sessions into a running Common Ground server.

Usage (the password is read from the APP_PASSWORD environment variable or prompted for,
never passed on the command line):

    python scripts/seed_demo.py https://common-ground-demo.fly.dev path/to/casino.json 0 1

Source: Chawla et al., CaSiNo, https://github.com/kushalchawla/CaSiNo (CC BY 4.0).
Each dialogue is imported as a text transcript, analyzed, and given a final review so the
recap and Analysis are ready. Emoji are removed. CaSiNo's nonspoken Submit-Deal and
Accept-Deal events are written out as plain turns stating the submitted split, labeled as
such in the session context. Participants' private priorities are not sent to the model.

The team's held-out and calibration dialogues are refused: they must never be run through
the system before their gold labels are frozen.
"""
import getpass
import json
import os
import re
import sys

import httpx

RESERVED = {428, 350, 878, 580, 599, 814, 479, 733}
NAMES = {'mturk_agent_1': 'Camper A', 'mturk_agent_2': 'Camper B'}
EMOJI = re.compile('[\U0001F000-\U0001FAFF☀-➿️]')
CONTEXT = ('Example from the CaSiNo dataset (Chawla et al., CC BY 4.0), dialogue {id}. Two campers split '
           '3 food, 3 water and 3 firewood packages before a trip. Imported as text, not recorded. The '
           'dataset\'s deal submission and acceptance buttons are written out as the final turns.')


def split(task, items=('Food', 'Water', 'Firewood')):
    return ', '.join(f"{task[i]} {i.lower()}" for i in items)


def transcript(dialogue):
    lines = []
    for turn in dialogue['chat_logs']:
        speaker, other = NAMES[turn['id']], next(n for k, n in NAMES.items() if k != turn['id'])
        if turn['text'] == 'Submit-Deal':
            task = turn['task_data']
            text = f"I'm submitting this deal: I get {split(task['issue2youget'])}; you get {split(task['issue2theyget'])}."
        elif turn['text'] == 'Accept-Deal':
            text = 'I accept the deal.'
        elif turn['text'] in ('Reject-Deal', 'Walk-Away'):
            text = 'I reject the deal.' if turn['text'] == 'Reject-Deal' else 'I am walking away without a deal.'
        else:
            text = ' '.join(EMOJI.sub('', turn['text']).split())
        if text:
            lines.append(f'{speaker}: {text}')
    return '\n'.join(lines)


def main(base, dataset, ids):
    ids = [int(i) for i in ids]
    if blocked := RESERVED.intersection(ids):
        sys.exit(f'Refusing reserved evaluation dialogues: {sorted(blocked)}')
    with open(dataset, encoding='utf-8') as source:
        dialogues = {d['dialogue_id']: d for d in json.load(source)}
    password = os.getenv('APP_PASSWORD') or getpass.getpass('Demo password: ')
    with httpx.Client(base_url=base.rstrip('/'), auth=('seed', password), timeout=300,
                      headers={'Origin': base.rstrip('/')}) as client:
        client.get('/api/config').raise_for_status()
        for did in ids:
            dialogue = dialogues[did]
            if dialogue['dialogue_id'] in RESERVED:
                sys.exit('Reserved dialogue reached the importer; stopping.')
            session = client.post('/api/sessions', json={'participants': list(NAMES.values()),
                                                         'context': CONTEXT.format(id=did),
                                                         'audio_pipeline': 'manual'}).raise_for_status().json()
            state = client.post(f"/api/sessions/{session['id']}/transcript",
                                json={'content': transcript(dialogue)}).raise_for_status().json()
            if state.get('last_error'):
                print(f"dialogue {did}: analysis error, retry it in the app ({session['id']})")
                continue
            state = client.post(f"/api/sessions/{session['id']}/review").raise_for_status().json()
            print(f"dialogue {did}: session {session['id']}, {len(state['utterances'])} turns, "
                  f"{len(state['points'])} points, {len([a for a in state['agreements'] if a['status'] == 'current'])} agreements, "
                  f"status {state['status']}{', error: ' + state['last_error'] if state.get('last_error') else ''}")


if __name__ == '__main__':
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
