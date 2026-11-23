"""Exercise the real transcription adapter without sending recordings to HUIT."""
import asyncio

import httpx
import pytest

from app.provider import Provider


@pytest.fixture
def adapter(tmp_path, monkeypatch):
    monkeypatch.setenv('APP_MODE', 'live')
    monkeypatch.setenv('HUIT_API_KEY', 'test-only')
    monkeypatch.setenv('HUIT_TRANSCRIPTION_MODEL', 'whisper-1')
    monkeypatch.setenv('HUIT_TRANSCRIPTION_URL', 'https://transcription.test/audio')
    path = tmp_path / 'audio.wav'
    path.write_bytes(b'RIFF-test-audio')
    client_class = httpx.AsyncClient

    def run(response, inspect=lambda request: None):
        def handle(request):
            inspect(request)
            return response
        monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: client_class(
            **kwargs, transport=httpx.MockTransport(handle)))
        return asyncio.run(Provider().transcribe(path))
    return run


def test_transcription_requests_english_and_preserves_audio(adapter):
    def inspect(request):
        body = request.read()
        assert b'name="language"\r\n\r\nen\r\n' in body
        assert b'name="model"\r\n\r\nwhisper-1\r\n' in body
        assert b'An English conversation' in body
        assert b'RIFF-test-audio' in body
    assert adapter(httpx.Response(200, json={'text': '  No, only if delivery is Friday.  '}), inspect) == 'No, only if delivery is Friday.'


def test_empty_transcription_remains_no_speech(adapter):
    assert adapter(httpx.Response(200, json={'text': '   '})) == ''


@pytest.mark.parametrize('body', [{}, {'text': None}, {'text': 42}, []])
def test_missing_or_malformed_text_is_not_silently_discarded(adapter, body):
    with pytest.raises(ValueError, match='missing text'):
        adapter(httpx.Response(200, json=body))


def test_invalid_json_can_be_retried(adapter):
    with pytest.raises(ValueError, match='invalid JSON'):
        adapter(httpx.Response(200, text='<html>Gateway unavailable</html>'))


def test_gateway_error_does_not_expose_raw_body(adapter):
    with pytest.raises(ValueError, match=r'HTTP 429') as error:
        adapter(httpx.Response(429, text='private gateway details'))
    assert 'private gateway details' not in str(error.value)


def test_high_no_speech_probability_alone_cannot_drop_confident_spoken_words(adapter):
    # Actual long-audio regression: the service returned the final spoken marker,
    # but its no_speech score was .726 despite a confident -.433 log probability.
    result = adapter(httpx.Response(200, json={'text': 'The final phrase is silver lantern.',
        'segments': [{'text': 'The final phrase is silver lantern.',
                      'no_speech_prob': .726, 'avg_logprob': -.433}]}))
    assert result == 'The final phrase is silver lantern.'


def test_low_confidence_silence_is_still_filtered(adapter):
    assert adapter(httpx.Response(200, json={'text': 'Invented speech.',
        'segments': [{'text': 'Invented speech.', 'no_speech_prob': .95, 'avg_logprob': -1.5}]})) == ''


def test_digital_silence_never_calls_asr_or_invents_words(tmp_path, monkeypatch):
    import io
    import wave
    from app.provider import is_digital_silence
    path = tmp_path / 'silence.wav'
    out = io.BytesIO()
    with wave.open(out, 'wb') as writer:
        writer.setparams((1, 2, 16000, 0, 'NONE', 'not compressed'))
        writer.writeframes(b'\0\0' * 1296)  # The actual 81 ms deployed regression.
    path.write_bytes(out.getvalue())
    for name, value in [('APP_MODE', 'live'), ('HUIT_API_KEY', 'test-only'), ('HUIT_TRANSCRIPTION_MODEL', 'test-model')]:
        monkeypatch.setenv(name, value)
    def no_network(**unused):
        raise AssertionError('Literal digital silence must not be sent to speech recognition')
    monkeypatch.setattr(httpx, 'AsyncClient', no_network)
    assert is_digital_silence(path)
    assert asyncio.run(Provider().transcribe(path)) == ''
    assert asyncio.run(Provider().transcribe_timed(path)) == []
    assert path.read_bytes() == out.getvalue()
    # Very quiet samples are still audio, not a silence threshold.
    nonzero = bytearray(out.getvalue()); nonzero[-2] = 1; path.write_bytes(nonzero)
    assert not is_digital_silence(path)
