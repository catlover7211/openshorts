"""Chinese, Japanese and Korean in captions and hooks (cjk.py)."""
import os
import re

import pytest

import cjk
import hooks
import recut
import subtitles
from subtitles import generate_ass, generate_srt, merge_continuation_words

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# What faster-whisper returned for real recordings: no leading space anywhere
# in Chinese and Japanese, one on every word in Korean.
ZH = ['開', '放', '時間', '早', '上', '9', '點', '至', '下', '午', '5', '點']
JA = ['で、', '持', 'って', 'い', 'ない', '場', '合', 'は', '50', '円', 'の', '学', '校']
KO = [' 조금만', ' 생각을', ' 하면서', ' 살면', ' 훨씬', ' 편할', ' 거야']


def _words(tokens, each=0.25):
    return [{"word": t, "start": round(i * each, 3), "end": round((i + 1) * each, 3)}
            for i, t in enumerate(tokens)]


def _transcript(tokens, each=0.25):
    return {"language": "zh", "segments": [{"words": _words(tokens, each)}]}


def _merged(tokens):
    return [w["word"] for w in merge_continuation_words(_words(tokens))]


class TestWords:
    def test_chinese_words_are_not_fragments_of_one_word(self):
        assert _merged(ZH) == ['開', '放', '時間', '早', '上', '9點', '至', '下', '午', '5點']

    def test_japanese_small_kana_stay_with_the_letter_before(self):
        assert _merged(JA)[1:4] == ['持って', 'い', 'ない']
        assert '50円' in _merged(JA)

    def test_korean_keeps_its_spaces(self):
        assert _merged(KO) == KO

    def test_punctuation_and_latin_pieces(self):
        assert _merged(['用', 'i', 'Phone', '拍', '，', '「', '好', '」']) == \
            ['用', 'iPhone', '拍，', '「好」']

    def test_merging_twice_changes_nothing(self):
        once = merge_continuation_words(_words(ZH + JA))
        assert merge_continuation_words(once) == once

    def test_join_adds_no_space_next_to_chinese(self):
        assert cjk.join(['用', 'AI', '剪片']) == '用AI剪片'
        assert cjk.join(['it', 'is', 'on']) == 'it is on'
        assert cjk.join(['he', 'said', '“hi”', 'there']) == 'he said “hi” there'

    def test_a_glued_sentence_is_split_and_shares_its_time(self):
        parts = cjk.split_word({"word": "今天我們用AI剪片。", "start": 1.0, "end": 3.0})
        assert [p["word"] for p in parts] == ['今', '天', '我', '們', '用', 'AI', '剪', '片。']
        assert parts[0]["start"] == 1.0 and parts[-1]["end"] == pytest.approx(3.0)
        assert all(a["end"] == pytest.approx(b["start"]) for a, b in zip(parts, parts[1:]))

    def test_other_words_are_never_split(self):
        word = {"word": " Donaudampfschifffahrt", "start": 0, "end": 1}
        assert cjk.split_word(word) == [word]

    def test_words_spoken(self):
        assert cjk.word_count("one two three") == 3
        assert cjk.word_count("今天我們來聊聊。") == 4
        assert cjk.word_count("用 AI 剪片") == 3


class TestCaptions:
    def _blocks(self, tokens, each=0.25, **kw):
        return [cjk.join(w["word"] for w in b)
                for b in subtitles._collect_word_blocks(_transcript(tokens, each), 0, 99, **kw)]

    def test_srt_is_grouped_and_has_no_spaces(self, tmp_path):
        out = tmp_path / "a.srt"
        assert generate_srt(_transcript(ZH), 0, 9, str(out))
        lines = out.read_text(encoding="utf-8-sig").split("\n")[2::4]
        assert "".join(lines) == "".join(ZH) and len(lines) > 1

    def test_a_line_ends_where_the_sentence_does(self):
        assert self._blocks(list("你好嗎？") + list("我很好"), each=0.1) in (
            ['你好嗎？', '我很好'],)

    def test_no_line_is_left_with_one_letter(self):
        blocks = self._blocks(list("今天我們來聊天"), each=0.1, max_chars=18, font_name="Anton")
        assert blocks == ['今天我們來', '聊天']

    def test_every_line_fits_the_frame(self):
        text = list("今天我們來聊聊如何用最快的方法剪輯短影音並且發佈到各個平台")
        for style in subtitles.CAPTION_PRESETS.values():
            size = int(style["font_size"] * 0.85)
            fits = subtitles.line_fitter(style["font_name"], size)
            for block in self._blocks(text, each=0.1, max_chars=style["max_chars"],
                                      font_name=style["font_name"], fits=fits):
                assert subtitles.line_width(style["font_name"], size, block) <= fits.budget

    def test_ass_highlights_one_word_and_names_the_font(self, tmp_path):
        out = tmp_path / "a.ass"
        assert generate_ass(_transcript(ZH), 0, 9, str(out), font_name="Anton", max_chars=18,
                            highlight_color="#FFE500")
        events = [ln for ln in out.read_text(encoding="utf-8-sig").splitlines()
                  if ln.startswith("Dialogue")]
        assert len(events) == len(_merged(ZH))
        assert all("\\fnNoto Sans CJK TC" in e and "\\fnAnton" in e for e in events)

    def test_latin_captions_name_no_other_font(self, tmp_path):
        out = tmp_path / "a.ass"
        assert generate_ass(_transcript([" so", " this", " works"]), 0, 9, str(out),
                            font_name="Anton")
        assert "\\fn" not in out.read_text(encoding="utf-8-sig")

    def test_srt_burn_uses_a_font_with_the_glyphs(self, tmp_path):
        out = tmp_path / "a.srt"
        out.write_text("1\n00:00:00,000 --> 00:00:01,000\n这个视频\n\n", encoding="utf-8")
        assert "Fontname=Noto Sans CJK SC," in subtitles.subtitles_filter(str(out))
        out.write_text("1\n00:00:00,000 --> 00:00:01,000\nhello\n\n", encoding="utf-8")
        assert "Fontname=Verdana," in subtitles.subtitles_filter(str(out))

    def test_a_recut_clip_reads_the_same(self):
        merged = {"segments": [{"words": merge_continuation_words(_words(ZH + [' AI', '工具']))}]}
        again = recut.virtual_transcript(merged, [{"start": 0.0, "end": 9.0}])
        assert [w["word"].strip() for w in subtitles.spoken_words(again)] == \
            [w["word"].strip() for w in subtitles.spoken_words(merged)]
        assert again["segments"][0]["text"] == "".join(ZH) + "AI工具"


class TestFonts:
    @pytest.mark.parametrize("text, region", [
        ("這個說話時間", "TC"), ("这个说话时间", "SC"), ("動画を編集する", "JP"), ("안녕 세계", "KR")])
    def test_region(self, text, region):
        assert cjk.region(text) == region

    def test_the_images_install_the_font(self):
        for name in ("Dockerfile", os.path.join("render-service", "Dockerfile")):
            with open(os.path.join(ROOT, name), encoding="utf-8") as fh:
                code = re.sub(r"^\s*#.*$", "", fh.read(), flags=re.M)
            assert "fonts-noto-cjk" in code, name

    def test_hook_wraps_between_letters_and_keeps_typed_spaces(self):
        pieces = hooks._wrap_pieces("這 3 個工具，讚")
        assert pieces == [(" ", "這"), (" ", "3"), (" ", "個"), ("", "工"), ("", "具，"), ("", "讚")]
        assert hooks._wrap_pieces("two words") == [(" ", "two"), (" ", "words")]

    @pytest.mark.skipif(cjk.font_file("中") is None, reason="no CJK font on this machine")
    def test_hook_draws_the_characters(self, tmp_path):
        # Empty boxes are all the same picture; two characters are not.
        pictures = []
        for name, text in (("a", "一一一"), ("b", "龍龍龍")):
            path, _, _ = hooks.create_hook_image(text, 600, str(tmp_path / f"{name}.png"))
            with open(path, "rb") as fh:
                pictures.append(fh.read())
        assert pictures[0] != pictures[1]


def test_the_preview_groups_by_the_same_rules():
    """captions.ts repeats cjk.py for the browser, in both Remotion projects."""
    copies = []
    for project in (os.path.join("dashboard", "src", "remotion"), os.path.join("remotion", "src")):
        with open(os.path.join(ROOT, project, "lib", "captions.ts"), encoding="utf-8") as fh:
            copies.append(fh.read())
    assert copies[0] == copies[1]
    assert f'NO_START = "{cjk._NO_START}"' in copies[0]
    assert f"LINE_CHARS_CJK = {subtitles._LINE_CHARS_CJK};" in copies[0]
    for font, chars in subtitles._LINE_CHARS.items():
        assert re.search(rf'"?{font}"?: {chars},', copies[0]), font
