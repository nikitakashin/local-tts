"""Каталог и выбор языка. Проверки не скачивают модели."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from ltts import core
from ltts.audio import Audio
from ltts.catalog import LANGUAGES, load_catalog, normalize_lang
from ltts.cli import build_parser
from ltts.engines import kokoro, piper
from ltts.text import detect_lang


class CatalogTests(unittest.TestCase):
    def test_pt_br_voices(self):
        voices = {v.id: v.gender for v in core.all_voices(lang="pt") if v.lang != "any"}
        self.assertEqual(voices, {
            "piper:faber": "male", "piper:cadu": "male", "piper:jeff": "male", "piper:edresson": "male",
            "kokoro:pf_dora": "female", "kokoro:pm_alex": "male", "kokoro:pm_santa": "male",
        })
        self.assertEqual(piper.Piper()._model("faber").name, "pt_BR-faber-medium.onnx")
        self.assertEqual(kokoro.VOICES["pf_dora"][1], "p")
        self.assertNotIn("piper:jeff", LANGUAGES["pt-BR"].downloads)

    def test_aliases(self):
        parser = build_parser()
        for code in ("pt", "pt-BR", "pt-br", "pt_BR"):
            self.assertEqual(normalize_lang(code), "pt-BR")
            for command in ("voices", "say"):
                self.assertEqual(parser.parse_args([command, "--lang", code]).lang, "pt-BR")

    def test_detection(self):
        examples = {
            "Привет, Hello world!": "ru", "Good morning, how are you?": "en", "Hallo Welt!": "de",
            "Das ist für dich.": "de", "Olá, tudo bem?": "pt-BR", "Bom dia, meu amigo!": "pt-BR",
            "Voce fala portugues?": "pt-BR", "Pa\u0303o de queijo": "pt-BR",
        }
        for phrase, expected in examples.items():
            with self.subTest(phrase=phrase):
                self.assertEqual(detect_lang(phrase), expected)

    def test_fallback_without_mlx(self):
        engine = core.ENGINES["piper"]
        audio = Audio(np.zeros(10), 22050)
        with (
            patch.object(core.ENGINES["kokoro"], "status", return_value=(False, "no MLX")),
            patch.object(engine, "status", return_value=(True, "")),
            patch.object(engine, "is_installed", return_value=True),
            patch.object(engine, "synth", return_value=audio),
            patch.object(core, "load_config", return_value={}),
            patch.dict(os.environ, {"LTTS_VOICE_PT_BR": ""}),
        ):
            _, meta = core.synthesize("Bom dia!", voice="silero:xenia", auto_download=False)
            self.assertEqual(meta["voice"], "piper:faber")
            self.assertEqual(meta["requested_voice"], "silero:xenia")
            self.assertEqual(meta["lang"], "pt-BR")

    def test_extra_language_and_voice_at_startup(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "languages.json"
            path.write_text(json.dumps({
                "pt-BR": {"piper": {"extra": ["pt_BR", "medium", "female"]}},
                "fr": {"label": "Français", "language": "French", "words": "bonjour merci",
                       "piper": {"testfr": ["fr_FR", "low", "male"]}},
            }), encoding="utf-8")
            subprocess.run([sys.executable, "-c", """
from ltts.cli import build_parser
from ltts.text import detect_lang
from ltts.server import voices
from ltts.core import all_voices
assert build_parser().parse_args(["say", "--lang", "fr"]).lang == "fr"
assert detect_lang("Bonjour!") == "fr"
assert {"extra", "faber"} <= {v.name for v in all_voices("piper", "pt")}
result = voices("fr")
assert result["languages"]["fr"]["label"] == "Français"
assert result["defaults"]["fr"] == "piper:testfr"
assert [v["id"] for v in result["voices"]] == ["piper:testfr"]
"""], cwd=tmp, env={**os.environ, "LTTS_HOME": tmp, "PYTHONPATH": str(Path(core.__file__).resolve().parents[1])}, check=True)

    def test_invalid_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "languages.json"
            for patch_data in [
                {"preferred": ["piper:unknown"]}, {"aliases": ["de"]},
                {"piper": {"../escape": ["pt_BR", "medium", "male"]}},
                {"piper": {"denis": ["pt_BR", "medium", "male"]}},
            ]:
                path.write_text(json.dumps({"pt-BR": patch_data}), encoding="utf-8")
                with self.assertRaises(ValueError):
                    load_catalog(path)
