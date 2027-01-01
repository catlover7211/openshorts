"""The dashboard's translations keep up with its text (dashboard/src/lib/i18n.js).

The English string is the key, so rewording a button silently sends it back to
English in every other language: these tests say which entry to update."""
import json
import re
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parent.parent / "dashboard" / "src"
CATALOGUES = sorted((SRC / "locales").glob("*.json"))
SOURCES = [p.read_text(encoding="utf-8") for p in SRC.rglob("*") if p.suffix in (".js", ".jsx")]

# A quoted string with its escapes, and the strings of tr('a') or tr(n > 1 ? 'a' : 'b').
QUOTED = r"""'(?:[^'\\\n]|\\.)*'|"(?:[^"\\\n]|\\.)*\""""
STRING = QUOTED + r"|`(?:[^`\\]|\\.)*`"
CALL = re.compile(rf"\btr\((?:[^'\"`()?]*\?\s*({STRING})\s*:\s*)?({STRING})")


def _unquote(literal):
    return re.sub(r"\\(.)", r"\1", literal[1:-1])


def _used():
    return {_unquote(s) for src in SOURCES for call in CALL.findall(src) for s in call if s}


def _placeholders(text):
    return sorted(re.findall(r"\{\w+\}", text))


def _load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_the_scan_sees_both_forms_of_the_call():
    used = _used()
    assert {"Generate Clips", "{n} day", "{n} days"} <= used
    assert len(used) > 400


@pytest.mark.parametrize("path", CATALOGUES, ids=lambda p: p.stem)
def test_catalogue_has_every_string(path):
    missing = sorted(_used() - set(_load(path)))
    assert not missing, f"add to {path.name}: {missing}"


@pytest.mark.parametrize("path", CATALOGUES, ids=lambda p: p.stem)
def test_catalogue_has_no_leftovers(path):
    # Labels kept in constants reach tr() through a variable: any quoted string counts.
    quoted = _used() | {_unquote(s) for src in SOURCES for s in re.findall(QUOTED, src)}
    stale = sorted(k for k in _load(path) if k not in quoted and k.lower() not in quoted)
    assert not stale, f"no longer in the source, remove from {path.name}: {stale}"


@pytest.mark.parametrize("path", CATALOGUES, ids=lambda p: p.stem)
def test_placeholders_survive_the_translation(path):
    wrong = [k for k, v in _load(path).items() if not v or _placeholders(k) != _placeholders(v)]
    assert not wrong


def test_every_language_offered_has_its_catalogue():
    src = (SRC / "lib" / "i18n.js").read_text(encoding="utf-8")
    offered = set(re.findall(r"\{ code: '([\w-]+)'", src)) - {"en"}
    assert offered == {p.stem for p in CATALOGUES}
    for code in offered:
        assert f"'{code}': () => import('../locales/{code}.json')" in src
