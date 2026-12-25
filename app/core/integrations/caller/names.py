"""Names the voice pack does not have, spoken by Piper on the Oche host.

Voice packs hold a fixed list of first names; anyone else would be called "player 2". With
names enabled, Oche downloads Piper (offline speech synthesis, MIT) and a voice in the pack's
language once, says each missing name with it the first time it is needed, and keeps the clip
in its data directory, so later games, restarts and updates reuse it.
"""

import asyncio
import hashlib
import platform
import shutil
import tarfile
import tempfile
from pathlib import Path

import httpx

from app.core.errors import ConnectionProblem

PIPER = "https://github.com/rhasspy/piper/releases/download/2023.11.14-2/piper_linux_{arch}.tar.gz"
# The archive for each machine, checked before it is unpacked.
ARCHIVES = {
    "aarch64": "fea0fd2d87c54dbc7078d0f878289f404bd4d6eea6e7444a77835d1537ab88eb",
    "x86_64": "a50cb45f355b7af1f6d758c1b360717877ba0a398cc8cbe6d2a7a3a26e225992",
}
MACHINES = {"aarch64": "aarch64", "arm64": "aarch64", "x86_64": "x86_64", "amd64": "x86_64"}
VOICES_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/{path}"
# A male voice with a free licence per pack language, like the packs' callers: the model's path,
# its speaker, and the MD5 digests Piper's voice list gives for the model and its settings.
VOICES = {
    "fr": ("fr/fr_FR/upmc/medium/fr_FR-upmc-medium", 1,
           "6837ede9408c7e1b39fa4a126af9e865", "574571ae93aba72dbd159582981037da"),
    "de": ("de/de_DE/thorsten/medium/de_DE-thorsten-medium", None,
           "a129b00fb3078df43c96bab6c94535c0", "843a7bd7272724f750534dd5a26d1aad"),
    "en-us": ("en/en_US/joe/medium/en_US-joe-medium", None,
              "74fd6a4dc39e0aa9dce145d7f5acd4f6", "811036b9c1451545f9495fdc1baa0754"),
    "en-gb": ("en/en_GB/northern_english_male/medium/en_GB-northern_english_male-medium", None,
              "4c9a9735bfb76ad67c8b31b23d6840a0", "0ce3f61a9604616ed475c921fdeedb1a"),
    "es": ("es/es_ES/davefx/medium/es_ES-davefx-medium", None,
           "dc515cd4ecc5f6f72fe14a941188fc9c", "dd157b5eaf6930bf949cf416d9a9307a"),
    "it": ("it/it_IT/riccardo/x_low/it_IT-riccardo-x_low", None,
           "2c564b67f6bfaf3ad02d28ab528929b8", "ed24cd550b79acbdc337e519849e9636"),
    "nl": ("nl/nl_NL/pim/medium/nl_NL-pim-medium", None,
           "190b3e6463a931d3c583d2fa7cd0e4a0", "c4d22097fefa2afe275b9bb6ff4db865"),
    "ru": ("ru/ru_RU/dmitri/medium/ru_RU-dmitri-medium", None,
           "589ccc91745a1e2353508ff62c5941b7", "4eaf0d090190ecb8d958d40c76fd85e8"),
}
MAX_DOWNLOAD = 128 * 1024 * 1024
MAX_NAME = 40
SPEAK_SECONDS = 20


def voice_for(language: str) -> str | None:
    """The Piper voice for a pack's language, such as "fr-FR" or "en-GB"."""
    language = language.lower()
    if language in VOICES:
        return language
    if language.startswith("en"):
        return "en-gb" if language == "en-gb" else "en-us"
    return language.split("-")[0] if language.split("-")[0] in VOICES else None


def clip_name(language: str, name: str) -> str:
    """The cached clip's file name: the same name in the same language is spoken once."""
    return hashlib.sha256(f"{language}\n{name}".encode()).hexdigest()[:24] + ".wav"


class Names:
    def __init__(self, directory: Path, http: httpx.AsyncClient):
        self.directory, self.http = directory, http
        self.state: dict = {"state": "idle", "voice": None, "error": None}
        self.task: asyncio.Task | None = None
        self.lock = asyncio.Lock()

    @property
    def binary(self) -> Path:
        return self.directory / "piper" / "piper"

    def model(self, voice: str) -> Path:
        return self.directory / "voices" / f"{Path(VOICES[voice][0]).name}.onnx"

    def ready(self, voice: str | None) -> bool:
        return bool(voice) and self.binary.is_file() and self.model(voice).is_file() \
            and self.model(voice).with_suffix(".onnx.json").is_file()

    def clip(self, voice: str, name: str) -> Path | None:
        path = self.directory / "clips" / clip_name(voice, name)
        return path if path.is_file() and path.stat().st_size else None

    def clip_path(self, file: str) -> Path:
        if len(file) != 28 or not file.endswith(".wav") or not file[:24].isalnum():
            raise ConnectionProblem("Unknown name clip.")
        path = self.directory / "clips" / file
        if not path.is_file():
            raise ConnectionProblem("Name clip is missing.")
        return path

    def install(self, voice: str | None) -> None:
        """Download Piper and the voice in the background, once."""
        if not voice or self.ready(voice) or (self.task and not self.task.done()):
            return
        self.state = {"state": "downloading", "voice": voice, "error": None}
        self.task = asyncio.create_task(self._install(voice), name="caller-names-install")

    async def _install(self, voice: str) -> None:
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            if not self.binary.is_file():
                machine = MACHINES.get(platform.machine().lower())
                if machine is None:
                    raise ConnectionProblem("Names need an ARM 64-bit or x86-64 host.")
                await self._piper(machine)
            path, _, model_md5, settings_md5 = VOICES[voice]
            target = self.model(voice)
            target.parent.mkdir(parents=True, exist_ok=True)
            for suffix, digest in ((".onnx.json", settings_md5), (".onnx", model_md5)):
                await self._download(VOICES_URL.format(path=path + suffix), target.with_suffix(suffix),
                                     "md5", digest)
            self.state = {"state": "ready", "voice": voice, "error": None}
        except asyncio.CancelledError:
            raise
        except (OSError, ValueError, httpx.HTTPError, ConnectionProblem, tarfile.TarError) as exc:
            message = str(exc) if isinstance(exc, ConnectionProblem) else "Could not download Piper for names."
            self.state = {"state": "error", "voice": voice, "error": message}

    async def _piper(self, machine: str) -> None:
        with tempfile.TemporaryDirectory(dir=self.directory) as stage:
            archive = Path(stage) / "piper.tar.gz"
            await self._download(PIPER.format(arch=machine), archive, "sha256", ARCHIVES[machine])

            def unpack():
                with tarfile.open(archive) as tar:
                    # The data filter refuses absolute paths and links out of the folder.
                    tar.extractall(Path(stage) / "unpacked", filter="data")
                target = self.directory / "piper"
                if target.exists():
                    shutil.rmtree(target)
                (Path(stage) / "unpacked" / "piper").rename(target)

            await asyncio.to_thread(unpack)

    async def _download(self, url: str, target: Path, algorithm: str, digest: str) -> None:
        def present() -> bool:
            return target.is_file() and hashlib.new(algorithm, target.read_bytes()).hexdigest() == digest

        if await asyncio.to_thread(present):
            return
        partial = target.with_name(target.name + ".part")
        check = hashlib.new(algorithm)
        size = 0
        async with self.http.stream("GET", url, timeout=60, follow_redirects=True) as response:
            response.raise_for_status()
            with partial.open("wb") as output:
                async for chunk in response.aiter_bytes(65536):
                    size += len(chunk)
                    if size > MAX_DOWNLOAD:
                        raise ValueError("Download too large.")
                    check.update(chunk)
                    output.write(chunk)
        if check.hexdigest() != digest:
            partial.unlink(missing_ok=True)
            raise ValueError("Download does not match its checksum.")
        partial.replace(target)

    async def speak(self, voice: str, name: str) -> Path | None:
        """The name's clip, said by Piper the first time; None when it cannot be."""
        name = " ".join(name.split())[:MAX_NAME]
        if not name or not self.ready(voice):
            return None
        async with self.lock:
            if cached := self.clip(voice, name):
                return cached
            clips = self.directory / "clips"
            clips.mkdir(parents=True, exist_ok=True)
            target = clips / clip_name(voice, name)
            partial = target.with_name(target.name + ".part.wav")
            command = [str(self.binary), "--model", str(self.model(voice)), "--output_file", str(partial)]
            if VOICES[voice][1] is not None:
                command += ["--speaker", str(VOICES[voice][1])]
            try:
                process = await asyncio.create_subprocess_exec(
                    *command, stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
                async with asyncio.timeout(SPEAK_SECONDS):
                    await process.communicate(name.encode())
            except (OSError, TimeoutError):
                partial.unlink(missing_ok=True)
                return None
            if process.returncode != 0 or not partial.is_file() or not partial.stat().st_size:
                partial.unlink(missing_ok=True)
                return None
            partial.replace(target)
            return target
