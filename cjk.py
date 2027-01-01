"""Chinese and Japanese are written without spaces between words.

The captions, the hook overlay and the speech counters all lean on spaces:
whisper's leading space marks a word start, ``" ".join`` puts a line back
together, ``split()`` finds where it may wrap. None of that holds here, so the
places that need to know ask this module. Text without these scripts gets the
answer it always got. Korean has spaces; it only shares the fonts.
"""
import functools
import os
import re

_HAN = "\u3005-\u3007\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U0003ffff"
_KANA = "\u3041-\u3096\u309d-\u309f\u30a1-\u30fa\u30fc-\u30ff\u31f0-\u31ff\uff66-\uff9d"
_LETTERS = _HAN + _KANA + "\u3105-\u312f"
_HANGUL = "\u1100-\u11ff\u3130-\u318f\uac00-\ud7af"
# Full-width punctuation: its own glyph already carries the space around it.
_WIDE_PUNCT = "\u3001-\u3004\u3008-\u3020\u30fb\uff01-\uff0f\uff1a-\uff20\uff3b-\uff40\uff5b-\uff65"
_OPEN = "\u3008\u300a\u300c\u300e\u3010\u3014\u3016\uff08\uff3b\uff5b"
# Small kana, the long-vowel mark and the repeat mark never start a line.
_NO_START = "ーぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶ々ゝゞヽヾ"

_LETTER_RE = re.compile(f"[{_LETTERS}]")
_KANA_RE = re.compile(f"[{_KANA}]")
_HANGUL_RE = re.compile(f"[{_HANGUL}]")
_WIDE_RE = re.compile(f"[{_LETTERS}{_HANGUL}{_WIDE_PUNCT}\uff10-\uff19\uff21-\uff3a\uff41-\uff5a]+")
_WIDE_PUNCT_RE = re.compile(f"[{_WIDE_PUNCT}]")
_CLOSING = f"(?:(?![{_OPEN}])[{_WIDE_PUNCT}]|[…—,.!?:;)\\]}}%”’])*"
# A number stays with its counter: 9點, 3.5倍, 50円.
_NUMBER = "[0-9\uff10-\uff19][0-9\uff10-\uff19.,:]*"
_NUMBER_RE = re.compile(_NUMBER)
_UNIT_RE = re.compile(
    f"[{_OPEN}(\\[{{“‘]*"
    f"(?:(?:{_NUMBER})?[{_LETTERS}][{_NO_START}]*|[^\\s{_LETTERS}{_WIDE_PUNCT}]+){_CLOSING}"
    f"|\\S")
# A caption line should not run on past these.
_SENTENCE_END_RE = re.compile("[。！？!?；;…][”’」』）)]*$")
_CLAUSE_END_RE = re.compile("[，、,：:][”’」』）)]*$")

# A word with more letters than this is a sentence nobody split: whisper's own
# pieces are one to three letters.
MAX_WORD_LETTERS = 4


def has_letters(text):
    """True when ``text`` has Chinese or Japanese in it."""
    return bool(_LETTER_RE.search(text or ""))


def _edge(text, last):
    """Is the letter at this end of ``text`` Chinese or Japanese?"""
    if not text:
        return False
    if _WIDE_PUNCT_RE.match(text[-1] if last else text[0]):
        return True
    for ch in (reversed(text) if last else text):
        if ch.isalnum():
            return bool(_LETTER_RE.match(ch))
    return False


def joiner(before, after):
    """What goes between two words of a line: nothing next to Chinese or
    Japanese, a space otherwise."""
    return "" if _edge(before, True) or _edge(after, False) else " "


def join(words):
    """``" ".join(words)``, without the spaces Chinese and Japanese lack."""
    words = list(words)
    return "".join(w if i == 0 else joiner(words[i - 1], w) + w
                   for i, w in enumerate(words))


def starts_word(previous, fragment):
    """Does a transcript token WITHOUT a leading space start a word of its own?

    Whisper gives Chinese and Japanese one to three letters at a time, none
    with the leading space it puts on other languages' words."""
    if not any(ch.isalnum() for ch in fragment):
        return fragment[:1] in _OPEN
    if previous and all(ch in _OPEN for ch in previous.strip()):
        return False        # an opening bracket stays with what it opens
    if fragment[0] in _NO_START:
        return False
    if (_NUMBER_RE.fullmatch((previous or "").strip())
            and len(_LETTER_RE.findall(fragment)) == 1 and _LETTER_RE.match(fragment)):
        return False
    first = fragment.lstrip(_OPEN + "“‘([{\"'")[:1]
    return bool(_LETTER_RE.match(first)) or (first.isalnum() and _edge(previous, True))


def units(text):
    """The pieces a line of ``text`` may be broken into: each Chinese or
    Japanese letter with the punctuation and the number that belong to it, every
    other word whole."""
    if not has_letters(text):
        return (text or "").split()
    return _UNIT_RE.findall(text)


def split_word(word):
    """``word`` ({"word", "start", "end"}) as a list of captionable words.

    Transcripts made before whisper's pieces were kept apart, and lines typed
    in the caption editor, hold a whole sentence as one word. It is cut into
    its units, the time shared out by length."""
    text = word.get("word") or ""
    if len(_LETTER_RE.findall(text)) <= MAX_WORD_LETTERS:
        return [word]
    parts = units(text)
    start, end = float(word.get("start") or 0), float(word.get("end") or 0)
    each = (end - start) / sum(map(len, parts))
    out, done = [], 0
    for i, part in enumerate(parts):
        out.append({**word, "word": (" " if i == 0 and text[0] == " " else "") + part,
                    "start": start + done * each,
                    "end": start + (done + len(part)) * each})
        done += len(part)
    return out


def display_length(text, weight):
    """Length of ``text`` in Latin characters, a full-width one counting as
    ``weight`` of them."""
    wide = sum(len(run) for run in _WIDE_RE.findall(text))
    return len(text) - wide + wide * weight


def ends_sentence(text):
    return _edge(text, True) and bool(_SENTENCE_END_RE.search(text))


def ends_clause(text):
    return _edge(text, True) and bool(_CLAUSE_END_RE.search(text))


def word_count(text):
    """Words spoken in ``text``: two Chinese or Japanese letters count as one."""
    text = text or ""
    letters = len(_LETTER_RE.findall(text))
    if not letters:
        return len(text.split())
    rest = [w for w in _WIDE_RE.sub(" ", text).split() if any(c.isalnum() for c in w)]
    return (letters + 1) // 2 + len(rest)


# --- fonts ------------------------------------------------------------------
#
# None of the bundled typefaces has these glyphs. The image installs Noto CJK,
# which draws the same character the way each region writes it, so the region
# is read from the text.

_FACES = ("JP", "KR", "SC", "TC")       # in the order Noto's .ttc files hold them
_FONT_FILES = {
    "sans": ("NotoSansCJK-Bold.ttc",),
    "serif": ("NotoSerifCJK-Bold.ttc", "NotoSansCJK-Bold.ttc"),
}
_FONT_DIRS = (
    "/usr/share/fonts/opentype/noto",       # Debian, Ubuntu
    "/usr/share/fonts/noto-cjk",            # Arch, Alpine
    "/usr/share/fonts/google-noto-cjk",     # Fedora
)
# Without Noto: what Windows (WSL too) and macOS ship, bold first.
_SYSTEM_FONTS = (
    "C:\\Windows\\Fonts\\msjhbd.ttc", "C:\\Windows\\Fonts\\msyhbd.ttc",
    "/mnt/c/Windows/Fonts/msjhbd.ttc", "/mnt/c/Windows/Fonts/msyhbd.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
)


def needs_font(text):
    """True when ``text`` has glyphs only a CJK font draws (Korean included)."""
    return bool(_LETTER_RE.search(text or "") or _HANGUL_RE.search(text or ""))


def _encodes(ch, charset):
    try:
        ch.encode(charset)
        return True
    except UnicodeEncodeError:
        return False


def region(text):
    """"JP", "KR", "SC" or "TC": whose glyph shapes ``text`` should get."""
    text = text or ""
    if _KANA_RE.search(text):
        return "JP"
    if _HANGUL_RE.search(text):
        return "KR"
    # Each script's old national charset lacks the other's own characters.
    only_big5 = only_gb = 0
    for ch in set(_LETTER_RE.findall(text)):
        big5, gb = _encodes(ch, "big5"), _encodes(ch, "gb2312")
        only_big5 += big5 and not gb
        only_gb += gb and not big5
    return "SC" if only_gb > only_big5 else "TC"


def family(text, serif=False):
    """The fontconfig family libass should draw ``text`` with."""
    return f"Noto {'Serif' if serif else 'Sans'} CJK {region(text)}"


def wide_runs(text):
    """``text`` as [(needs a CJK font, run)]."""
    runs, pos = [], 0
    for m in _WIDE_RE.finditer(text):
        if m.start() > pos:
            runs.append((False, text[pos:m.start()]))
        runs.append((True, m.group()))
        pos = m.end()
    if pos < len(text):
        runs.append((False, text[pos:]))
    return runs


@functools.lru_cache(maxsize=None)
def _find_font(serif):
    for name in _FONT_FILES["serif" if serif else "sans"]:
        for folder in _FONT_DIRS:
            path = os.path.join(folder, name)
            if os.path.exists(path):
                return path, True
    for path in _SYSTEM_FONTS:
        if os.path.exists(path):
            return path, False
    return None


def font_file(text, serif=False):
    """(path, face index) of a bold font that draws ``text``, or None when
    this machine has none."""
    found = _find_font(bool(serif))
    if not found:
        return None
    path, is_noto = found
    return path, _FACES.index(region(text)) if is_noto else 0
