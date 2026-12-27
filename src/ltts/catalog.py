"""Общий каталог для движков, CLI, MCP и веб-интерфейса. Читается при старте."""

import json
from importlib.resources import files
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from .paths import HOME

Name = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")]
Code = Annotated[str, Field(pattern=r"^[a-z]{2,3}(-[A-Z]{2})?$")]
Gender = Literal["male", "female", ""]
Token = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]+$")]


class SileroModel(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model: Annotated[str, Field(pattern=r"^[a-z0-9_-]+/[a-z0-9_-]+$")]
    voices: dict[Name, Gender]


class Language(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str
    language: Annotated[str, Field(pattern=r"^[A-Za-z][A-Za-z -]*$")]
    aliases: list[Code] = []
    sample: str = ""
    words: str = ""
    letters: str = ""
    preferred: list[str] = []
    downloads: list[str] = []
    silero: SileroModel | None = None
    piper: dict[Name, tuple[Token, Token, Gender]] = {}
    rhvoice: dict[Name, tuple[Token, Gender]] = {}
    kokoro: dict[Name, tuple[Token, Gender, str]] = {}

    def voice_ids(self) -> list[str]:
        engines = {
            "silero": self.silero.voices if self.silero else {},
            "piper": self.piper,
            "rhvoice": self.rhvoice,
            "kokoro": self.kokoro,
        }
        return [f"{engine}:{voice}" for engine, voices in engines.items() for voice in voices]


def _merge(base: dict, extra: dict) -> None:
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _merge(base[key], value)
        else:
            base[key] = value


def load_catalog(path: Path) -> dict[str, Language]:
    data = json.loads(files("ltts").joinpath("languages.json").read_text(encoding="utf-8"))
    if path.exists():
        extra = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(extra, dict):
            raise ValueError(f"{path}: ожидается объект с кодами языков")
        _merge(data, extra)
    languages = TypeAdapter(dict[Code, Language]).validate_python(data)
    known, codes = set(), {"auto", "any"}
    for code, spec in languages.items():
        for alias in [code, *spec.aliases]:
            if alias in codes:
                raise ValueError(f"Повторный или зарезервированный код языка {alias}")
            codes.add(alias)
        ids = set(spec.voice_ids())
        if not ids:
            raise ValueError(f"{code}: у языка нет голосов")
        if ids & known:
            raise ValueError(f"{code}: голоса уже зарегистрированы для другого языка {sorted(ids & known)}")
        missing = set(spec.preferred + spec.downloads) - ids
        if missing:
            raise ValueError(f"{code}: неизвестные голоса {sorted(missing)}")
        known.update(ids)
    return languages


try:
    LANGUAGES = load_catalog(HOME / "languages.json")
except (OSError, ValueError) as exc:
    raise RuntimeError(f"Ошибка в каталоге languages.json ({HOME} или пакет ltts): {exc}") from exc

LANGS = tuple(LANGUAGES)
_CODES = {key.lower(): code for code, spec in LANGUAGES.items() for key in [code, *spec.aliases]}
PREFERRED = {code: spec.preferred or spec.voice_ids() for code, spec in LANGUAGES.items()}
DEFAULT_DOWNLOADS = [vid for spec in LANGUAGES.values() for vid in spec.downloads]


def normalize_lang(value: str) -> str:
    return _CODES.get(value.strip().lower().replace("_", "-"), value)
