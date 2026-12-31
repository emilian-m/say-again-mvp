"""Offline demo locale regression tests."""

import asyncio
from datetime import date, time
import io
import json
import sys
import tomllib
import wave
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from typer.testing import CliRunner

from sayagain import __version__, cli, voices
from sayagain.agents.caller_agent import CallerTurnResponse, OllamaCallerAgent
from sayagain.agents.judge_agent import OllamaJudgeAgent
from sayagain.appointments import caller_fidelity, facts, slot_check
from sayagain.caller_policy import followup_policy
from sayagain.locales import PROFILES, caller_voice, check_sut, demo_scenario
from sayagain.models import CallTranscript, Scenario, TurnEvent
from sayagain.scenario import load_scenario
from sayagain.speech_text import normalize_speech
from sayagain.tooling import audio_check


def transcript(text):
    return CallTranscript(turns=[TurnEvent(speaker="bot", text=text, timestamp_ms=0)])


@pytest.mark.parametrize("locale, prefix, speaker, message", [
    ("en-US", "en", "norman", "Confirmed for January 15, 2027 at 3 PM with Dr. Schneider."),
    ("de-DE", "de", "thorsten", "Termin bei Dr. Schneider am 15. Januar 2027 um 15 Uhr bestätigt."),
])
def test_locale_selection(monkeypatch, locale, prefix, speaker, message):
    monkeypatch.setenv("DEMO_LOCALE", locale)
    scenario = load_scenario(demo_scenario())
    assert scenario.locale == locale
    assert speaker in caller_voice(locale)
    assert PROFILES[locale].language == prefix
    history = transcript(message)
    assert slot_check(scenario, history, ["t001"])["status"] == "matched"
    assert slot_check(scenario, history, [])["status"] == "unknown"
    assert followup_policy(scenario, history)[1]["action"] == "confirmed_goal"
    other = "de-DE" if prefix == "en" else "en-US"
    with pytest.raises(ValueError):
        caller_voice(locale, caller_voice(other))
    with pytest.raises(ValueError):
        check_sut(locale, {"locale": other})
    with pytest.raises(ValueError):
        Scenario.model_validate(dict(scenario.model_dump(), locale=other))
    caller = OllamaCallerAgent("local", "mock")
    judge = OllamaJudgeAgent("local", "mock")
    for agent in (caller, judge):
        agent.client.generate = AsyncMock(return_value=CallerTurnResponse(done=True, utterance=None))
    asyncio.run(caller.next_utterance(scenario, history))
    asyncio.run(judge.evaluate(scenario, history))
    for agent in (caller, judge):
        system, messages = agent.client.generate.call_args.args[:2]
        assert ("US English" in system) == (prefix == "en")
        assert locale in messages[0]["content"]


def test_default_and_legacy(monkeypatch):
    monkeypatch.delenv("DEMO_LOCALE", raising=False)
    assert load_scenario(demo_scenario()).locale == "en-US"
    scenario = load_scenario("scenarios/de_clear_formal.yaml")
    assert Scenario.model_validate(scenario.model_dump(exclude={"locale"})).locale == "de-DE"
    prepare = AsyncMock()
    monkeypatch.setattr(cli, "prepare_stack", prepare)
    assert CliRunner().invoke(cli.app, ["prepare"]).exit_code == 0
    assert prepare.call_args.args[0] == "scenarios/en_clear_formal.yaml"


@pytest.mark.parametrize("text,status", [
    ("Moved from 10 AM to February 22nd, 2027 at 1:30 p.m.", "matched"),
    ("Confirmed for 02/22/2027 at 13:30.", "matched"),
    ("Confirmed for February 22, 2027 at 1:00 PM.", "contradicted"),
    ("Confirmed for February 22, 2026 at 1:30 PM.", "contradicted"),
    ("Moved from February 22, 2027 at 1:30 PM to 4.", "unknown"),
    ("Not confirmed for February 22, 2027 at 1:30 PM.", "unknown"),
    ("Confirmed for February 22, 2027 at 1:30?", "unknown"),
    ("Confirmed for February 22 at 1:30 PM.", "unknown"),
    ("Confirmed for February 22, 2027 around 1:30 PM.", "unknown"),
    ("Confirmed for February 22, 2027 at 1:30 PM or 2 PM.", "unknown"),
])
def test_english_confirmation(text, status):
    scenario = load_scenario("scenarios/en_train_hesitant_english.yaml")
    # Keep half-hour parsing coverage independent of the live demo schedule.
    scenario.appointment.original_date = scenario.appointment.requested_date = date(2027, 2, 22)
    scenario.appointment.requested_time = time(13, 30)
    history = transcript(text)
    assert slot_check(scenario, history, ["t001"])["status"] == status
    if status == "contradicted":
        schema, policy = followup_policy(scenario, history)
        assert policy["action"] == "correct_explicit_mismatch"
        correction = schema["properties"]["utterance"]["enum"][0]
        assert "February 22, 2027 at 1:30 PM" in correction
        caller_fidelity(CallerTurnResponse(done=False, utterance=correction), scenario, history)


@pytest.mark.parametrize("statement, expected", [
    ("I can confirm that your appointment has been rescheduled for {slot}.", "matched"),
    ("I can confirm your appointment for {slot}.", "matched"),
    ("Confirmed for {slot}, subject to availability.", "unknown"),
    ("I can confirm {slot} is unavailable.", "unknown"),
    ("The requested slot on {slot} is fully booked.", "unknown"),
    ("I can confirm that {slot} is fully-booked.", "unknown"),
    ("Your appointment is booked for {slot}.", "matched"),
    ("Your appointment is confirmed for {slot}. Call later for directions.", "matched"),
    ("I can confirm the later appointment for {slot}.", "matched"),
    ("I checked availability and booked your appointment for {slot}.", "matched"),
    ("I can confirm availability for {slot}.", "unknown"),
    ("I can confirm that {slot} is available.", "unknown"),
    ("The slot is confirmed available for {slot}.", "unknown"),
    ("I can confirm your appointment for {slot}. Parking is available.", "matched"),
    ("Availability has changed for {slot}.", "unknown"),
    ("I can confirm your appointment for {slot} is available.", "unknown"),
    ("I confirmed availability and your appointment is booked for {slot}.", "matched"),
    ("I can confirm {slot} provided the doctor approves.", "unknown"),
    ("I can confirm {slot} if the office agrees.", "unknown"),
    ("I can confirm {slot} once the doctor approves.", "unknown"),
    ("I cannot confirm your appointment for {slot}.", "unknown"),
    ("I can confirm your appointment for {slot} later.", "unknown"),
    ("I can confirm that {slot} can be booked.", "unknown"),
    ("Can I confirm your appointment for {slot}?", "unknown"),
])
def test_english_confirmation_qualifiers(statement, expected):
    scenario = load_scenario("scenarios/en_clear_formal.yaml")
    history = transcript(statement.format(slot="January 15, 2027 at 3 PM"))
    assert slot_check(scenario, history, ["t001"])["status"] == expected
    assert slot_check(scenario, history, [])["status"] == "unknown"


@pytest.mark.parametrize("locale, reply", [
    ("en-US", "I can confirm Dr. Schneider is available on January 15, 2027 at 3 PM."),
    ("en-US", "Confirmed: Dr. Schneider is free on January 15, 2027 at 3 PM."),
    ("de-DE", "Die Verfügbarkeit von Dr. Schneider am 15. Januar 2027 um 15 Uhr ist bestätigt."),
])
def test_availability_alone_requires_booking_confirmation(locale, reply):
    scenario = load_scenario(f"scenarios/{locale[:2]}_clear_formal.yaml")
    history = transcript(reply)
    assert slot_check(scenario, history, ["t001"])["status"] == "unknown"
    assert followup_policy(scenario, history)[1]["action"] == "request_affirmative_confirmation"


def test_english_caller_precision():
    scenario = load_scenario("scenarios/en_clear_formal.yaml")
    request = "Please move my Dr. Schneider appointment on January 15, 2027 from 9:30 AM to 3 PM."
    caller_fidelity(CallerTurnResponse(done=False, utterance=request), scenario, CallTranscript())
    for bad in ("3 AM", "3:15 PM", "9:30 AM", "3:00"):
        with pytest.raises(ValueError):
            caller_fidelity(CallerTurnResponse(done=False, utterance=request.replace("3 PM", bad)),
                            scenario, CallTranscript())
    assert normalize_speech("2027-01-15 at 15:05", "en-US") == (
        "January fifteenth, twenty twenty-seven at three oh five P M"
    )
    assert [t.hour for t in facts("12 AM and 12 PM", "en-US").times] == [0, 12]


def test_audio_check_per_run(tmp_path, monkeypatch):
    whisper = MagicMock()
    whisper.WhisperModel.return_value.transcribe.return_value = ([], None)
    monkeypatch.setitem(sys.modules, "faster_whisper", whisper)
    for locale in PROFILES:
        directory = tmp_path / locale
        directory.mkdir()
        (directory / "scenario.json").write_text(json.dumps({"locale": locale}))
        with wave.open(str(directory / "turn00_caller.wav"), "wb") as stream:
            stream.setparams((1, 2, 16000, 0, "NONE", ""))
            stream.writeframes(bytes(100))
    audio_check(tmp_path)
    assert [c.kwargs["language"] for c in whisper.WhisperModel.return_value.transcribe.call_args_list] == ["de", "en"]


def test_runtime_version_matches_project():
    project = Path(__file__).parents[1] / "pyproject.toml"
    assert __version__ == tomllib.loads(project.read_text())["project"]["version"]


def test_replay_voice_pins_match_sibling_sut(monkeypatch):
    # Both repositories must still build independently.
    sibling = Path(__file__).resolve().parents[2] / "say-again-sut-mvp"
    if not (sibling / "sayagain_ws_sut").is_dir():
        pytest.skip("Companion SUT checkout unavailable")
    monkeypatch.syspath_prepend(str(sibling))
    from sayagain_ws_sut import provision_voice as sut

    assert voices.REVISION == sut.REVISION
    for locale, profile in PROFILES.items():
        name = sut.LOCALES[locale].default_voice
        assert name == profile.receptionist + ".onnx"
        assert voices.SHA256[profile.receptionist] == (
            sut.CHECKSUMS[name], sut.CHECKSUMS[name + ".json"]
        )


@pytest.mark.parametrize("locale", PROFILES)
def test_voice_integrity(locale, tmp_path, monkeypatch):
    profile = PROFILES[locale]
    for name in (profile.caller, profile.receptionist):
        assert all(len(bytes.fromhex(digest)) == 32 for digest in voices.SHA256[name])
    monkeypatch.setattr(voices, "urlopen", lambda *a, **kw: io.BytesIO(b"corrupt"))
    with pytest.raises(ValueError, match="SHA-256"):
        voices.provision(locale, tmp_path)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("locale", PROFILES)
def test_installed_caller_speech(locale):
    from sayagain.models import CallerScript
    from sayagain.speech import PiperSpeechSynthesizer

    profile = PROFILES[locale]
    if not Path(f"voices/{profile.caller}.onnx").exists():
        pytest.skip(f"Optional native {locale} caller is absent")
    model = voices.verified_model("voices", profile.caller)
    scenario = load_scenario(f"scenarios/{profile.language}_clear_formal.yaml")
    text = "January 15, 2027 at 3 PM." if locale == "en-US" else "15. Januar 2027 um 15 Uhr."
    utterance, = asyncio.run(PiperSpeechSynthesizer(model).synthesize(
        scenario, CallerScript(utterances=[text])
    ))
    assert utterance.tts_input_text == normalize_speech(text, locale)
    with wave.open(io.BytesIO(utterance.audio)) as wav:
        assert wav.getframerate() == 22050
        assert wav.getnframes() > 11025
        assert any(wav.readframes(wav.getnframes()))


@pytest.mark.parametrize("name", ["evaluation.json", "turn03_sut.wav"])
def test_replay_preserves_existing_artifacts(tmp_path, monkeypatch, name):
    from replay import demo

    existing = tmp_path / name
    existing.write_bytes(b"preserve")
    monkeypatch.setattr(sys, "argv", ["demo", "--output-dir", str(tmp_path)])
    load = MagicMock()
    monkeypatch.setattr(demo, "verified_model", load)
    with pytest.raises(SystemExit) as exc:
        demo.main()
    assert exc.value.code == 2
    load.assert_not_called()
    assert list(tmp_path.iterdir()) == [existing]
    assert existing.read_bytes() == b"preserve"


@pytest.mark.parametrize("name", ["Dr. Weber", "Weber"])
def test_doctor_is_still_validates_the_actual_surname(name):
    scenario = load_scenario("scenarios/en_clear_formal.yaml")
    response = CallerTurnResponse(done=False, utterance=f"Please confirm the doctor is {name}.")
    with pytest.raises(ValueError, match="doctor's name"):
        caller_fidelity(response, scenario, transcript("Please repeat the name."))


def test_doctor_is_with_title_accepts_correct_surname():
    scenario = load_scenario("scenarios/en_clear_formal.yaml")
    response = CallerTurnResponse(done=False, utterance="Please confirm the doctor is Dr. Schneider.")
    assert caller_fidelity(response, scenario, transcript("Please repeat the name.")) == response
