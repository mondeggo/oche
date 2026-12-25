"""Names the voice pack lacks, said by Piper and kept on the host."""

import asyncio
import stat

import httpx
import pytest

from app.core.errors import ConnectionProblem
from app.core.events import EventBus
from app.core.integrations.caller import names as names_module
from app.core.integrations.caller.names import Names, clip_name, voice_for
from app.core.integrations.caller.service import Caller, CallerConfig

VOICE = "amazon-fr-fr-remi-male"

FAKE_PIPER = """#!/bin/sh
# Writes the text it was given as the "audio", and counts its runs.
out=""
while [ $# -gt 0 ]; do
  if [ "$1" = "--output_file" ]; then out="$2"; shift; fi
  shift
done
cat > "$out"
echo run >> "$(dirname "$0")/runs"
"""


def fake_piper(directory, voice="fr"):
    binary = directory / "piper" / "piper"
    binary.parent.mkdir(parents=True)
    binary.write_text(FAKE_PIPER)
    binary.chmod(binary.stat().st_mode | stat.S_IEXEC)
    names = Names(directory, httpx.AsyncClient())
    model = names.model(voice)
    model.parent.mkdir(parents=True)
    model.write_bytes(b"model")
    model.with_suffix(".onnx.json").write_text("{}")
    return names


def test_each_pack_language_has_a_voice():
    assert voice_for("fr-FR") == "fr"
    assert voice_for("de-AT") == "de"
    assert voice_for("en-GB") == "en-gb" and voice_for("en-US") == "en-us"
    assert voice_for("ja-JP") is None
    assert clip_name("fr", "João") != clip_name("de", "João")


async def test_a_name_is_spoken_once_and_kept(tmp_path):
    names = fake_piper(tmp_path)
    assert names.clip("fr", "João") is None
    first = await names.speak("fr", "  João ")
    assert first and first.read_bytes() == "João".encode()
    again = await names.speak("fr", "João")
    assert again == first
    assert (tmp_path / "piper" / "runs").read_text().count("run") == 1
    assert names.clip_path(first.name) == first
    with pytest.raises(ConnectionProblem):
        names.clip_path("../../etc/passwd")


async def test_speaking_without_piper_gives_nothing(tmp_path):
    names = Names(tmp_path, httpx.AsyncClient())
    assert not names.ready("fr")
    assert await names.speak("fr", "João") is None


async def test_the_caller_says_the_name_piper_spoke_before_the_player_number(tmp_path, monkeypatch):
    caller = Caller(tmp_path, httpx.AsyncClient(), EventBus(capacity=10), lambda: {})
    caller.names = fake_piper(tmp_path / "caller-names")
    caller.config = CallerConfig(enabled=True, voice=VOICE, names=True, output="browser")
    sounds = {"player1": ["00000.wav"], "daniel": ["00001.wav"]}
    monkeypatch.setattr(caller.library, "resolve", lambda voice, keys: next(
        ((key, sounds[key][0]) for key in keys if key in sounds), None))
    joao = [["joão", "joao", "name:João", "player1", "next_player"]]
    # Not spoken yet: the player's number.
    assert caller.enqueue("turn_started", joao)["clips"][0]["key"] == "player1"
    await caller.prepare_names(joao)
    clip = caller.enqueue("turn_started", joao)["clips"][0]
    assert clip["key"] == "João" and clip["names"] and clip["url"].startswith("/api/caller/names/")
    # A name the pack has keeps the pack's voice, and Piper is not run for it.
    daniel = [["daniel", "name:Daniel", "player1"]]
    await caller.prepare_names(daniel)
    assert caller.enqueue("turn_started", daniel)["clips"][0]["key"] == "daniel"
    assert (tmp_path / "caller-names" / "piper" / "runs").read_text().count("run") == 1
    # Names off: the number again.
    caller.config = caller.config.model_copy(update={"names": False})
    assert caller.enqueue("turn_started", joao)["clips"][0]["key"] == "player1"


async def test_install_downloads_and_checks_piper_and_the_voice(tmp_path, monkeypatch):
    import hashlib
    import io
    import tarfile

    tar = io.BytesIO()
    with tarfile.open(fileobj=tar, mode="w:gz") as archive:
        data = FAKE_PIPER.encode()
        info = tarfile.TarInfo("piper/piper")
        info.size, info.mode = len(data), 0o755
        archive.addfile(info, io.BytesIO(data))
    payloads = {"piper": tar.getvalue(), ".onnx.json": b"{}", ".onnx": b"model"}

    def answer(request):
        url = str(request.url)
        key = "piper" if "piper_linux" in url else ".onnx.json" if url.endswith(".json") else ".onnx"
        return httpx.Response(200, content=payloads[key])

    monkeypatch.setattr(names_module.platform, "machine", lambda: "aarch64")
    monkeypatch.setitem(names_module.ARCHIVES, "aarch64", hashlib.sha256(payloads["piper"]).hexdigest())
    path, speaker, _, _ = names_module.VOICES["fr"]
    monkeypatch.setitem(names_module.VOICES, "fr", (path, speaker, hashlib.md5(b"model").hexdigest(),
                                                   hashlib.md5(b"{}").hexdigest()))
    async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as http:
        names = Names(tmp_path, http)
        names.install("fr")
        await names.task
        assert names.state["state"] == "ready" and names.ready("fr")
        # A wrong checksum is refused.
        monkeypatch.setitem(names_module.VOICES, "de", ("de/x/y", None, "0" * 32, "0" * 32))
        names.install("de")
        await names.task
        assert names.state["state"] == "error" and not names.ready("de")
    await asyncio.sleep(0)
