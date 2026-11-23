"""Fake voice notes and the deterministic transcriber used by tests and CI."""

from __future__ import annotations

import io
import wave

from clinic_whatsapp_agent.adapters.media.fake_transcriber import FakeTranscriber, make_fake_voice
from clinic_whatsapp_agent.adapters.media.presets import load_media_presets


def test_fake_voice_is_a_valid_mono_pcm_wav() -> None:
    audio = make_fake_voice("voz_horarios")

    with wave.open(io.BytesIO(audio)) as wav:
        assert wav.getnchannels() == 1
        assert wav.getsampwidth() == 2
        assert wav.getframerate() == 8000
        assert wav.getnframes() == 4 * 8000
        assert b"voz_horarios" in audio


async def test_known_voice_preset_transcribes_its_scripted_text() -> None:
    transcriber = FakeTranscriber()
    presets = load_media_presets()
    preset = presets.voice["voz_horarios"]

    transcript = await transcriber.transcribe(make_fake_voice("voz_horarios"), "audio/wav")

    assert transcript.text == preset.transcript
    assert transcript.language == "es"
    assert transcript.duration_s == preset.seconds
    assert transcript.no_speech_prob < 0.6
    assert transcript.avg_logprob <= 0.0


async def test_unknown_audio_yields_an_empty_transcript() -> None:
    transcript = await FakeTranscriber().transcribe(b"RIFF-not-a-real-preset", "audio/wav")

    assert transcript.text == ""
    assert transcript.duration_s == 0.0


def test_every_voice_preset_has_a_deterministic_wav() -> None:
    presets = load_media_presets()

    assert set(presets.voice) >= {"voz_horarios", "voz_cedula", "voz_inyeccion", "voz_larga"}
    assert make_fake_voice("voz_horarios") == make_fake_voice("voz_horarios")
    assert make_fake_voice("voz_horarios") != make_fake_voice("voz_cedula")
