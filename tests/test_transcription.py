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
