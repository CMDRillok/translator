r"""Правила перевода между русским и вымышленным языком.

ПРАВИЛА (русский -> вымышленный):
  1. Если последняя буква слова — согласная, она удваивается, и добавляется "сц":
         привет -> приветтсц,  мир -> миррсц
     Если слово оканчивается на гласную — добавляется "сьц" (без удвоения):
         мама -> мамасьц,  дело -> делосьц,  окно -> окносьц
     Исключение: если слово оканчивается на ь, ъ, ф, ш, щ, ж, ч, й, ц,
     то пишется "цьс" и буква не удваивается:
         соль -> сольцьс,  нож -> ножцьс,  край -> крайцьс,  отец -> отеццьс
  2. Союзы переводятся по словарю CONJUNCTIONS (пока значения совпадают
     с ключами, т.е. союзы остаются как есть).
  3. Одиночные буквы-слова заменяются по словарю SINGLE_LETTERS:
         я -> i,  у -> к,  в -> ВВ
  4. В конце каждого предложения ставится "кц" (перед знаком препинания):
         приветтсц кц!  как деласц кц?
  5. В конце каждого абзаца ставится "вф", а в самом конце текста
     отдельной строкой — "ХжХ". Если абзац в тексте всего один,
     "вф" и "ХжХ" можно не писать.
  6. Весь текст на вымышленном языке начинается с маркера:
     первая буква первого слова — согласная  ->  "с42б ..."
     первая буква первого слова — гласная    ->  "мх ..."
     (эти же маркеры включают обратный перевод, если вставить такой
      текст обратно в бота)
  7. После имён и слов-обращений (мама, папа, брат, друг, подруга и т.п.)
     вместо суффикса "сц" ставится знак уважения "РР":
         мама -> мамаРР,  друг -> друггРР,  Ваня -> ВаняРР
  8. Особые слова заменяются целиком (без "сц" и без "РР"):
         бля -> БЛЯДСТВО,  хуй -> б*стер,  пизда -> г**суха,
         завоз -> жмых,  перезавоз -> пережмых
 10. По тексту случайным образом раскидываются украшения \, \\, \\\, \\\\,
     /, //, ///, |, || (между словами; настройки DECORATIONS и
     DECORATION_PROBABILITY). При обратном переводе они убираются.
 11. Пунктуация, цифры, пробелы остаются на месте.

Направление перевода определяется по префиксу в начале текста:
    "с42б"       -> перевод С вымышленного НА русский
    без префикса -> перевод С русского НА вымышленный
"""

from __future__ import annotations

import random
import re

# ---------------------------------------------------------------------------
# Настройки правил — правятся здесь
# ---------------------------------------------------------------------------

# Префиксы-переключатели направления (вымышленный -> русский).
# Латинские дубли — на случай, если набрали в английской раскладке.
# Проверка идёт от самого длинного префикса к короткому.
REVERSE_PREFIXES = (
    "с42бимх", "с42пимх",
    "с45б", "с42п", "с42б",
    "мх",
    "c42bimx", "c42pimx",
    "c45b", "c42p", "c42b",
    "mx",
)

# Для этих коротких префиксов после них должен идти пробел/знак/конец текста,
# иначе обычное слово, начинающееся на «мх» (например «мха»), приняли бы
# за команду обратного перевода.
BOUNDARY_PREFIXES = {"мх", "mx"}

# Суффикс, который добавляется к словам.
SUFFIX = "сц"

# Согласные, которые удваиваются перед суффиксом.
# "ь" и "ъ" сюда не входят — это не согласные звуки.
CONSONANTS = set("бвгджзйклмнпрстфхцчшщ")

# Особые конечные буквы: если слово на них оканчивается, вместо "сц"
# пишется "цьс" и последняя буква не удваивается:
#     соль -> сольцьс,  нож -> ножцьс,  край -> крайцьс
SOFT_ENDINGS = set("ьъфшщжчйц")
ALT_SUFFIX = "цьс"

# Если слово оканчивается на гласную, пишется суффикс "сьц" (без удвоения):
#     мама -> мамасьц,  дело -> делосьц,  окно -> окносьц
VOWELS = set("аеёиоуыэюя") | set("aeiouy")
VOWEL_SUFFIX = "сьц"

# Союзы: словарь "союз -> перевод".
# Пока значения совпадают с ключами (союзы не меняются);
# впишите сюда нужный перевод справа, например: "и": "иси".
# Список можно свободно дополнять/сокращать.
CONJUNCTIONS = {
    # сочинительные
    "и": "и",
    "а": "а",
    "но": "нонг",
    "да": "дадц",
    "или": "или",
    "либо": "либо",
    "ни": "ни",
    "тоже": "тожшц",
    "также": "такжешц",
    "зато": "затот",
    "однако": "однакц",
    # подчинительные
    "что": "шот",
    "чтобы": "шоб",
    "как": "какц",
    "когда": "когда",
    "пока": "пока",
    "если": "если",
    "хотя": "хотя",
    "хоть": "хоть",
    "будто": "будто",
    "словно": "словно",
    "ибо": "ибо",
    "поскольку": "посколькц",
    "коли": "коль",
    "ежели": "еж",
    "дабы": "дабц",
    "потому": "потому",
    "поэтому": "поэтому",
    "оттого": "отово",
    "затем": "затем",
    "притом": "притом",
    "причём": "причём",
    "то": "тотц",
}

# Обратный словарь союзов (вымышленный перевод -> русский союз).
CONJUNCTIONS_REVERSE = {v.lower(): k for k, v in CONJUNCTIONS.items()}

# Одиночные буквы-слова и их замены.
# Словарь: одиночная буква (в нижнем регистре) -> на что заменять.
SINGLE_LETTERS = {
    "я": "i",
    "у": "к",
    "в": "ВВ",
    "z": "ZOV",
}

# Обратный словарь для перевода с вымышленного (нижний регистр -> буква).
SINGLE_LETTERS_REVERSE = {fake.lower(): original for original, fake in SINGLE_LETTERS.items()}

# Маркеры структуры текста.
SENTENCE_MARKER = "кц"       # конец предложения
PARAGRAPH_MARKER = "вф"      # конец абзаца
TEXT_END_MARKER = "ХжХ"      # самая последняя строка текста

# Случайные символы-украшения, которые раскидываются по вымышленному тексту
# между словами: \, \\, \\\, \\\\, /, //, ///, |, ||.
DECORATIONS = (
    "\\", "\\\\", "\\\\\\", "\\\\\\\\",
    "/", "//", "///",
    "|", "||",
)

# Вероятность вставить украшение между двумя соседними словами (0..1).
DECORATION_PROBABILITY = 0.3

# Символы украшений для снятия при обратном переводе.
_DECORATION_RE = re.compile(r"[\\/|]+")

# Начальный маркер вымышленного текста — зависит от первой буквы
# первого слова: согласная -> "с42б", гласная -> "мх".
LANG_PREFIX_CONSONANT = "с42б"
LANG_PREFIX_VOWEL = "мх"

# Латинские согласные — на случай, если текст начинается с латиницы.
LATIN_CONSONANTS = set("bcdfghjklmnpqrstvwxyz")

# Знак уважения после имён и слов-обращений.
RESPECT_MARKER = "РР"

# Особые слова: заменяются целиком, без суффикса "сц" и без "РР".
SPECIAL_WORDS = {
    "бля": "БЛЯДСТВО",
    "блять": "БЛЯДСТВО",
    "хуй": "б*стер",
    "нахуй": "к б*сткру",
    "пизда": "г**суха",
    "пиздец": "писецсьц",
    "завоз": "жмых",
    "перезавоз": "пережмых",
    "xepom": "лорд",
    "ксепом": "лорд",
    "пятёрка": "КИРИЛЛ БОГДАНОВ",
    "пятка": "гнилой БАРАН",
    # «школа» называется «мозгоебалкц» и склоняется:
    # мозгоебалк + падежное окончание + ц
    "школа": "мозгоебалкц",       # им. п., ед. ч.
    "школы": "мозгоебалкиц",      # род. п., ед. ч. / им. и вин. п., мн. ч.
    "школе": "мозгоебалкец",      # дат. и предл. п., ед. ч.
    "школу": "мозгоебалкуц",      # вин. п., ед. ч.
    "школой": "мозгоебалкойц",    # тв. п., ед. ч.
    "школою": "мозгоебалкоюц",    # тв. п., ед. ч. (устар.)
    "школ": "мозгоебалокц",       # род. п., мн. ч.
    "школам": "мозгоебалкамц",    # дат. п., мн. ч.
    "школами": "мозгоебалкамиц",  # тв. п., мн. ч.
    "школах": "мозгоебалкахц",    # предл. п., мн. ч.
}

# Обратная замена особых слов (вымышленное -> русское).
SPECIAL_WORDS_REVERSE = {v.lower(): k for k, v in SPECIAL_WORDS.items()}
SPECIAL_WORDS_RESTORE = [
    (
        re.compile(r"(?<![\w*])" + re.escape(fake) + r"(?![\w*])", re.IGNORECASE),
        original,
    )
    for fake, original in sorted(
        SPECIAL_WORDS_REVERSE.items(), key=lambda kv: -len(kv[0])
    )
]

# Слова-обращения и родня, после которых ставится "РР".
# Список можно свободно дополнять/сокращать (учитываются все формы).
RELATION_WORDS = {
    # мама
    "мама", "мамы", "маме", "маму", "мамой", "мамою", "мам", "мамочка", "мамочки",
    # папа
    "папа", "папы", "папе", "папу", "папой", "папою", "пап", "папочка", "папочки",
    # брат / сестра
    "брат", "брата", "брату", "братом", "брате", "братик", "братишка", "братья",
    "братьев", "братьям", "братьями", "братьях",
    "сестра", "сестры", "сестре", "сестру", "сестрой", "сестрою", "сестрица",
    "сестрёнка", "сёстры", "сестёр", "сёстрам", "сёстрами",
    # друг / подруга
    "друг", "друга", "другу", "другом", "друге", "друзья", "друзей", "друзьям",
    "друзьями", "друзьях", "дружок",
    "подруга", "подруги", "подруге", "подругу", "подругой", "подругою",
    "подружка", "подружки", "подружек", "подружкам", "подружками",
    # остальная близкая родня
    "сын", "сына", "сыну", "сыном", "сыне", "сыновья", "сыновей", "сыновьям",
    "дочь", "дочери", "дочерью", "дочка", "дочки", "дочке", "дочку", "дочкой",
    "бабушка", "бабушки", "бабушке", "бабушку", "бабушкой", "бабуля",
    "дедушка", "дедушки", "дедушке", "дедушку", "дедушкой", "дедуля",
    "жена", "жены", "жене", "жену", "женой", "муж", "мужа", "мужу", "мужем",
    "тётя", "тёти", "тёте", "тётю", "тётей", "тетя", "тети", "тете", "тетю", "тетей",
    "дядя", "дяди", "дяде", "дядю", "дядей",
    "любимый", "любимая", "любимые", "товарищ", "товарищи", "дружище",
    "парень", "девушка",
}

WORD_RE = re.compile(r"[А-Яа-яЁёA-Za-z]+")

# Конец предложения: знак препинания (не внутри числа вроде 3.14),
# после него могут идти закрывающие кавычки/скобки.
SENTENCE_END_RE = re.compile(
    r'\s*(?<!\d)([.!?…]+)(?!\d)([»"”’)\]]*)(?=\s|$)'
)

CLOSERS = "»\"”’)]}"


# ---------------------------------------------------------------------------
# Русский -> вымышленный
# ---------------------------------------------------------------------------

def _is_sentence_start(text: str, pos: int) -> bool:
    """Начало ли предложение в позиции pos (перед словом)."""
    i = pos - 1
    while i >= 0 and text[i] in " \t\"'«»„“”‘’()[]":
        i -= 1
    if i < 0 or text[i] == "\n":
        return True
    return text[i] in ".!?…:"


def _apply_case(template: str, replacement: str) -> str:
    """Переносит регистр слова-шаблона на перевод (И -> И, НО -> НО)."""
    if not replacement:
        return replacement
    if template.isupper() and len(template) > 1:
        return replacement.upper()
    if template[:1].isupper():
        return replacement[:1].upper() + replacement[1:]
    return replacement


def _ru_word_to_fictional(word: str, respect: bool = False) -> str:
    low = word.lower()

    if low in SINGLE_LETTERS:
        return SINGLE_LETTERS[low]
    if low in CONJUNCTIONS:
        return _apply_case(word, CONJUNCTIONS[low])

    stem = word
    last = word[-1].lower()

    # Знак уважения ставится ВМЕСТО суффикса "сц".
    upper = word.isupper() and len(word) > 1
    if respect:
        suffix = RESPECT_MARKER
    elif last in SOFT_ENDINGS:
        # Особые конечные буквы: суффикс "цьс", буква не удваивается.
        suffix = ALT_SUFFIX.upper() if upper else ALT_SUFFIX
    elif last in VOWELS:
        # Гласная на конце: суффикс "сьц".
        suffix = VOWEL_SUFFIX.upper() if upper else VOWEL_SUFFIX
    else:
        suffix = SUFFIX.upper() if upper else SUFFIX

    # Удвоение конечной согласной (кроме особых конечных букв).
    if last in CONSONANTS and last not in SOFT_ENDINGS:
        stem = word + word[-1]

    return stem + suffix


def _add_sentence_marker(line: str) -> str:
    """Ставит "кц" перед каждым знаком конца предложения."""
    line = SENTENCE_END_RE.sub(
        lambda m: f" {SENTENCE_MARKER}{m.group(1)}{m.group(2)}", line
    )

    # Если строка заканчивается предложением без точки/!/? — маркер в конец.
    tail = line.rstrip()
    while tail and tail[-1] in CLOSERS:
        tail = tail[:-1].rstrip()
    tail = re.sub(r"[.!?…]+$", "", tail)
    if not tail.lower().endswith(SENTENCE_MARKER):
        line = line.rstrip() + f" {SENTENCE_MARKER}"
    return line


def _first_letter(text: str) -> str:
    for char in text:
        if char.isalpha():
            return char
    return ""


def _language_prefix(text: str) -> str:
    """Начальный маркер вымышленного текста по первой букве первого слова."""
    first = _first_letter(text)
    if not first:
        return ""
    low = first.lower()
    if low in CONSONANTS or low in LATIN_CONSONANTS:
        return LANG_PREFIX_CONSONANT
    return LANG_PREFIX_VOWEL


def _translate_words_with_respect(text: str) -> str:
    """Переводит слова и ставит "РР" после имён и слов-обращений.

    Имя — слово с заглавной буквы не в начале предложения
    (например: «привет, Ваня»). Если такое имя встречается ещё и
    в начале предложения, оно тоже получит "РР".
    """
    matches = list(WORD_RE.finditer(text))
    starts = {m.start(): _is_sentence_start(text, m.start()) for m in matches}

    known_names: set[str] = set()
    for m in matches:
        word = m.group(0)
        low = word.lower()
        if (
            word[0].isupper()
            and not starts[m.start()]
            and low not in SINGLE_LETTERS
            and len(word) > 1
            and not word.isupper()
            and low not in RELATION_WORDS
            and low not in SPECIAL_WORDS
            and low not in CONJUNCTIONS
        ):
            known_names.add(low)

    def repl(m: re.Match[str]) -> str:
        word = m.group(0)
        low = word.lower()

        # Особые слова заменяются целиком.
        if low in SPECIAL_WORDS:
            return SPECIAL_WORDS[low]

        is_name = (
            word[0].isupper()
            and low not in SINGLE_LETTERS
            and len(word) > 1
            and not word.isupper()
            and (not starts[m.start()] or low in known_names)
        )
        respect = low in RELATION_WORDS or is_name
        return _ru_word_to_fictional(word, respect=respect)

    return WORD_RE.sub(repl, text)


def translate_ru_to_fictional(text: str) -> str:
    """Перевод с русского на вымышленный."""
    words = _translate_words_with_respect(text)

    raw_lines = words.split("\n")
    paragraphs = [line for line in raw_lines if line.strip()]
    single_paragraph = len(paragraphs) <= 1

    lines = []
    for line in raw_lines:
        if line.strip():
            line = _add_sentence_marker(line).rstrip()
            if not single_paragraph:
                line += f" {PARAGRAPH_MARKER}"
        lines.append(line)

    result = "\n".join(lines).rstrip("\n")
    if not result.strip():
        return result

    prefix = _language_prefix(result)
    if prefix:
        result = f"{prefix} {result}"

    # Один абзац — "вф" и "ХжХ" не нужны.
    if single_paragraph:
        return scatter_decorations(result)
    return scatter_decorations(result + "\n" + TEXT_END_MARKER)


def scatter_decorations(text: str, rng: random.Random | None = None) -> str:
    """Случайно раскидывает украшения (\\, /, |) между словами в строках.

    Внутри слов, в начале/конце строки и на строке "ХжХ" украшения не ставятся,
    чтобы не ломать маркеры и обратный перевод.
    """
    rng = rng or random
    lines: list[str] = []
    for line in text.split("\n"):
        parts = line.split(" ")
        out: list[str] = []
        for index, part in enumerate(parts):
            out.append(part)
            if index < len(parts) - 1 and rng.random() < DECORATION_PROBABILITY:
                out.append(rng.choice(DECORATIONS))
        lines.append(" ".join(out))
    return "\n".join(lines)


def strip_decorations(text: str) -> str:
    """Убирает украшения (\\, /, |), чтобы разобрать текст при обратном переводе."""
    cleaned = _DECORATION_RE.sub("", text)
    cleaned = re.sub(r"[ \t]{2,}", " ", cleaned)
    cleaned = re.sub(r"[ \t]+([.,!?;:…])", r"\1", cleaned)
    return cleaned


# ---------------------------------------------------------------------------
# Вымышленный -> русский
# ---------------------------------------------------------------------------

def _fictional_word_to_ru(word: str) -> str:
    low = word.lower()

    if low in SINGLE_LETTERS_REVERSE:
        return SINGLE_LETTERS_REVERSE[low]
    if low in CONJUNCTIONS_REVERSE:
        return _apply_case(word, CONJUNCTIONS_REVERSE[low])

    # Конец слова: "сц", "сьц" (гласная), "цьс" (особые конечные буквы)
    # или знак уважения "РР".
    if low.endswith(VOWEL_SUFFIX):
        marker = VOWEL_SUFFIX
    elif low.endswith(ALT_SUFFIX):
        marker = ALT_SUFFIX
    elif low.endswith(SUFFIX):
        marker = SUFFIX
    elif low.endswith(RESPECT_MARKER.lower()):
        marker = RESPECT_MARKER
    else:
        return word

    stem = word[:-len(marker)]
    if not stem:
        return word

    # Снимаем удвоение конечной согласной (для "сц" и "РР").
    if marker in (SUFFIX, RESPECT_MARKER) and (
        len(stem) >= 2
        and stem[-1].lower() == stem[-2].lower()
        and stem[-1].lower() in CONSONANTS
    ):
        stem = stem[:-1]
    return stem


def _strip_text_end_marker(text: str) -> str:
    """Убирает последнюю строку "ХжХ"."""
    return re.sub(
        rf"\n\s*{TEXT_END_MARKER}\s*$|\s+{TEXT_END_MARKER}\s*$",
        "",
        text,
        flags=re.IGNORECASE,
    )


def _strip_paragraph_marker(line: str) -> str:
    line = re.sub(rf"\s+{PARAGRAPH_MARKER}\s*$", "", line, flags=re.IGNORECASE)
    line = re.sub(rf"(?<!\w){PARAGRAPH_MARKER}(?!\w)", "", line, flags=re.IGNORECASE)
    return re.sub(r"[ \t]{2,}", " ", line)


def _strip_sentence_markers(line: str) -> str:
    line = re.sub(
        rf"\s*{SENTENCE_MARKER}(?=\s*(?:[.!?…]+[»\"”’)\]]*|[—–-]|$))",
        "",
        line,
        flags=re.IGNORECASE,
    )
    # Отдельно стоящий маркер внутри строки (например, перед скобкой).
    line = re.sub(rf"(?<!\w){SENTENCE_MARKER}(?!\w)", "", line, flags=re.IGNORECASE)
    return re.sub(r"[ \t]{2,}", " ", line)


def translate_fictional_to_ru(text: str) -> str:
    """Перевод с вымышленного на русский."""
    text = strip_decorations(text).lstrip(" \t")
    text = _strip_text_end_marker(text)

    lines = []
    for line in text.split("\n"):
        line = _strip_paragraph_marker(line)
        line = _strip_sentence_markers(line)
        for pattern, original in SPECIAL_WORDS_RESTORE:
            line = pattern.sub(original, line)
        lines.append(line)

    return WORD_RE.sub(
        lambda m: _fictional_word_to_ru(m.group(0)), "\n".join(lines)
    )


# ---------------------------------------------------------------------------
# Определение направления и общая точка входа
# ---------------------------------------------------------------------------

def split_direction(text: str) -> tuple[bool, str]:
    """Отделяет префикс от текста.

    Возвращает (нужен_обратный_перевод, текст_без_префикса).
    """
    stripped = text.lstrip()
    lowered = stripped.lower()
    for prefix in sorted(REVERSE_PREFIXES, key=len, reverse=True):
        if not lowered.startswith(prefix):
            continue
        rest = stripped[len(prefix):]
        if prefix in BOUNDARY_PREFIXES and rest[:1].isalnum():
            continue
        return True, rest.lstrip(" \t:—-")
    return False, text


# ---------------------------------------------------------------------------
# Перевод вымышленных фрагментов внутри обычного (русского) текста
# ---------------------------------------------------------------------------

_SEGMENT_START_RE = re.compile(
    r"(?<![0-9A-Za-zА-Яа-яЁё])(?:"
    + "|".join(re.escape(p) for p in sorted(REVERSE_PREFIXES, key=len, reverse=True))
    + r")",
    re.IGNORECASE,
)
_TEXT_END_RE = re.compile(re.escape(TEXT_END_MARKER), re.IGNORECASE)


def _has_fictional_segment(text: str) -> bool:
    for match in _SEGMENT_START_RE.finditer(text):
        prefix = match.group(0).lower()
        after = match.end()
        if prefix in BOUNDARY_PREFIXES and after < len(text) and text[after].isalnum():
            continue
        return True
    return False


def translate_fictional_segments(text: str) -> str:
    """Переводит на русский только фрагменты, начинающиеся с маркера
    (с42б / мх / ...) и заканчивающиеся на ХжХ; остальной текст не трогает.

    Если ХжХ после маркера нет — фрагментом считается текст до конца.
    """
    out: list[str] = []
    pos = 0
    length = len(text)
    while pos < length:
        match = _SEGMENT_START_RE.search(text, pos)
        if match is None:
            out.append(text[pos:])
            break
        prefix = match.group(0).lower()
        after = match.end()
        if prefix in BOUNDARY_PREFIXES and after < length and text[after].isalnum():
            out.append(text[pos:after])
            pos = after
            continue

        end_match = _TEXT_END_RE.search(text, after)
        seg_end = end_match.end() if end_match else length
        segment = text[match.start():seg_end]
        _, body = split_direction(segment)
        out.append(text[pos:match.start()])
        out.append(translate_fictional_to_ru(body))
        pos = seg_end
    return "".join(out)


def translate_message(text: str) -> str:
    """Главная точка входа: определяет направление и переводит.

    Если в тексте есть фрагмент с маркером вымышленного языка (даже внутри
    русского текста) — переводится только этот фрагмент.
    """
    reverse, _ = split_direction(text)
    if reverse or _has_fictional_segment(text):
        return translate_fictional_segments(text)
    return translate_ru_to_fictional(text)


if __name__ == "__main__":
    import sys

    source = " ".join(sys.argv[1:]) if len(sys.argv) > 1 else "привет, мир"
    print("вход:  ", source)
    print("выход:", translate_message(source))
