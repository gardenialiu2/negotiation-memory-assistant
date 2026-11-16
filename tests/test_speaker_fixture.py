import wave

import pytest

from scripts.prepare_speaker_fixture import read_generated_speech


def make_wav(path, seconds, silent=False):
    with wave.open(str(path), 'wb') as writer:
        writer.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
        writer.writeframes((b'\0\0' if silent else b'\x01\0') * int(seconds * 16000))


@pytest.mark.parametrize('seconds,silent', [(0,False),(4,True),(1,False)])
def test_generator_rejects_unusable_voice_reference(tmp_path, seconds, silent):
    path=tmp_path/'voice.wav'; make_wav(path,seconds,silent)
    with pytest.raises(ValueError,match='empty, silent or too-short'):
        read_generated_speech(path,introduction=True)


def test_generator_accepts_complete_reference_and_rejects_overlong_one(tmp_path):
    path=tmp_path/'voice.wav'; make_wav(path,6)
    assert len(read_generated_speech(path,introduction=True)) == 6*32000
    make_wav(path,11)
    with pytest.raises(ValueError,match='exceeds 10 seconds'):
        read_generated_speech(path,introduction=True)
