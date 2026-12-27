"""Kokoro-82M через MLX."""

from ..audio import Audio
from ..catalog import LANGUAGES
from ..text import chunks
from .base import Engine, EngineError, Voice
from .mlx_common import MLX_LOCK, _repo_dir, fetch_repo, fix_espeak_path, load, mlx_status, quiet_stdout, repo_ok, reset_repo, to_numpy

REPO = "mlx-community/Kokoro-82M-bf16"
VOICES = {
    voice: (lang, code, gender, note)
    for lang, spec in LANGUAGES.items()
    for voice, (code, gender, note) in spec.kokoro.items()
}


def _voice_path(voice: str):
    return _repo_dir(REPO) / "voices" / f"{voice}.safetensors"


class Kokoro(Engine):
    name = "kokoro"
    title = "Kokoro 82M (MLX)"

    def __init__(self) -> None:
        super().__init__()
        self.lock = MLX_LOCK
        self._espeak_fixed = False

    def status(self):
        return mlx_status()

    def voices(self):
        ok = repo_ok(REPO)
        return [
            Voice(self.name, v, gender, ok and _voice_path(v).is_file(), lang, note)
            for v, (lang, _, gender, note) in VOICES.items()
        ]

    def download(self, voice):
        if voice not in VOICES:
            raise EngineError(f"у kokoro нет голоса {voice!r}, есть: {', '.join(VOICES)}")
        if not repo_ok(REPO) or not _voice_path(voice).is_file():
            fetch_repo(REPO)
        if not _voice_path(voice).is_file():
            raise EngineError(f"в {REPO} нет голоса {voice!r}")

    def reset(self, voice):
        reset_repo(REPO)

    def synth(self, text, voice, speed=1.0):
        if voice not in VOICES:
            raise EngineError(f"у kokoro нет голоса {voice!r}")
        with self.lock, quiet_stdout():
            if not self._espeak_fixed:
                fix_espeak_path()
                self._espeak_fixed = True
            model = load(REPO)
            code = VOICES[voice][1]
            if code not in ("a", "b"):
                # У неанглийских конвейеров MLX есть лимит в 510 фонем на фрагмент.
                text = "\n".join(chunks(text, 220))
            results = model.generate(text=text, voice=str(_voice_path(voice)), speed=speed, lang_code=code)
            samples, rate = to_numpy(results)
        return Audio(samples, rate or 24000)
