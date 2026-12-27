import re
import unicodedata

from num2words import num2words

from .catalog import LANGUAGES, LANGS  # noqa: F401 — прежний импорт ltts.text.LANGS

_NUM = re.compile(r"(?<![\w])(\d+(?:[.,]\d+)?)(\s*%)?")
_SENT = re.compile(r"(?<=[.!?…;])\s+|\n+")


_CYR = re.compile(r"[А-Яа-яЁё]")
_WORD = re.compile(r"[^\W\d_]+(?:'[^\W\d_]+)*")
_RULES = {code: (set(spec.words.lower().split()), set(spec.letters.lower())) for code, spec in LANGUAGES.items()}


def detect_lang(text: str) -> str:
    """Кириллица имеет приоритет в смешанной речи. Для остальных языков сравниваем слова и буквы."""
    text = unicodedata.normalize("NFC", text).lower()
    cyr = len(_CYR.findall(text))
    if cyr * 11 >= sum(ch.isalpha() for ch in text):
        return "ru"
    words = _WORD.findall(text)
    best, score = "en", 0
    for code, (markers, letters) in _RULES.items():
        points = sum(w in markers for w in words) + 2 * sum(c in letters for c in text)
        if points > score:
            best, score = code, points
    return best


def numbers_to_words(text: str, lang: str = "ru") -> str:
    """«В 2026 году 3,5%» -> «В две тысячи двадцать шесть году три целых пять десятых процентов».
    Падежи не согласуются, но лучше, чем молча проглоченные цифры."""
    if lang == "en":
        text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)  # 1,000 -> 1000
    elif lang == "de":
        text = re.sub(r"(?<=\d)\.(?=\d{3}\b)", "", text)  # 1.000 -> 1000 (в немецком точка — разделитель тысяч)
    percent = {"ru": " процентов", "en": " percent", "de": " Prozent"}

    def repl(m: re.Match) -> str:
        raw = m.group(1)
        raw = raw.replace(",", ".") if lang in ("ru", "de") else raw  # десятичная запятая
        try:
            words = num2words(float(raw) if "." in raw else int(raw), lang=lang)
        except Exception:
            return m.group(0)
        return words + (percent.get(lang, "") if m.group(2) else "")

    return _NUM.sub(repl, text)


_EMPH = re.compile(r"(\*\*?)(?=\S)([^*\n]+?)(?<=\S)\1")


def strip_emphasis(text: str) -> str:
    """«эта булочка **очень** вкусная» -> «эта булочка очень вкусная»: для движков без эмфаз.
    Одиночные звёздочки (2 * 3) не трогаем."""
    return _EMPH.sub(r"\2", text)


_LAT2 = {"sh": "ш", "ch": "ч", "zh": "ж", "th": "т", "ph": "ф", "kh": "х", "ts": "ц", "ya": "я", "yu": "ю",
         "yo": "ё", "ee": "и", "oo": "у", "ck": "к", "qu": "кв", "wh": "в"}  # fmt: skip
_LAT1 = {"a": "а", "b": "б", "c": "к", "d": "д", "e": "е", "f": "ф", "g": "г", "h": "х", "i": "и", "j": "дж",
         "k": "к", "l": "л", "m": "м", "n": "н", "o": "о", "p": "п", "q": "к", "r": "р", "s": "с", "t": "т",
         "u": "у", "v": "в", "w": "в", "x": "кс", "y": "и", "z": "з"}  # fmt: skip
_LATWORD = re.compile(r"[A-Za-z]+")


def latin_to_cyrillic(text: str) -> str:
    """Грубая транслитерация латиницы: silero её иначе просто проглатывает (world -> ворлд)."""

    def word(m: re.Match) -> str:
        w, out, i = m.group(0).lower(), [], 0
        while i < len(w):
            if w[i : i + 2] in _LAT2:
                out.append(_LAT2[w[i : i + 2]])
                i += 2
            else:
                out.append(_LAT1[w[i]])
                i += 1
        return "".join(out)

    return _LATWORD.sub(word, text)


def chunks(text: str, limit: int) -> list[str]:
    """Режет текст по предложениям в куски не длиннее limit символов."""
    out: list[str] = []
    cur = ""
    for sent in filter(None, (s.strip() for s in _SENT.split(text))):
        while len(sent) > limit:  # длинное предложение режем по запятым/пробелам
            cut = max(sent.rfind(",", 0, limit), sent.rfind(" ", 0, limit))
            cut = cut if cut > 0 else limit - 1
            if cur:
                out.append(cur)
                cur = ""
            out.append(sent[: cut + 1].strip())
            sent = sent[cut + 1 :].strip()
        if cur and len(cur) + 1 + len(sent) > limit:
            out.append(cur)
            cur = sent
        else:
            cur = f"{cur} {sent}".strip()
    if cur:
        out.append(cur)
    return out
