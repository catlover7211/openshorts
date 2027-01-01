import type { CaptionWord } from "./types";

// Chinese and Japanese have no spaces between words. Same rules as cjk.py,
// which groups the burned captions: keep the two in step.
const LETTER =
  "\u3005-\u3007\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\u{20000}-\u{3ffff}" +
  "\u3041-\u3096\u309d-\u309f\u30a1-\u30fa\u30fc-\u30ff\u31f0-\u31ff\uff66-\uff9d\u3105-\u312f";
const HANGUL = "\u1100-\u11ff\u3130-\u318f\uac00-\ud7af";
const WIDE_PUNCT =
  "\u3001-\u3004\u3008-\u3020\u30fb\uff01-\uff0f\uff1a-\uff20\uff3b-\uff40\uff5b-\uff65";
const OPEN = "\u3008\u300a\u300c\u300e\u3010\u3014\u3016\uff08\uff3b\uff5b";
const NO_START = "ーぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶ々ゝゞヽヾ";

const LETTER_RE = new RegExp(`[${LETTER}]`, "u");
const EDGE_RE = new RegExp(`[${LETTER}${WIDE_PUNCT}]`, "u");
const WIDE_PUNCT_RE = new RegExp(`[${WIDE_PUNCT}]`, "u");
const WIDE_RE = new RegExp(
  `[${LETTER}${HANGUL}${WIDE_PUNCT}\uff10-\uff19\uff21-\uff3a\uff41-\uff5a]`,
  "u"
);
// A number stays with its counter: 9點, 3.5倍, 50円.
const UNIT_RE = new RegExp(
  `[${OPEN}(\\[\\{“‘]*` +
    `(?:(?:[0-9\uff10-\uff19][0-9\uff10-\uff19.,:]*)?[${LETTER}][${NO_START}]*|[^\\s${LETTER}${WIDE_PUNCT}]+)` +
    `(?:(?![${OPEN}])[${WIDE_PUNCT}]|[…—,.!?:;)\\]\\}%”’])*|\\S`,
  "gu"
);
const SENTENCE_END_RE = /[。！？!?；;…][”’」』）)]*$/u;
const CLAUSE_END_RE = /[，、,：:][”’」』）)]*$/u;
const ALNUM_RE = /[\p{L}\p{N}]/u;

/** Is the letter at this end of the text Chinese or Japanese? */
function isCjkEdge(text: string, last: boolean): boolean {
  const chars = Array.from(text);
  if (last) chars.reverse();
  if (chars.length > 0 && WIDE_PUNCT_RE.test(chars[0])) return true;
  const letter = chars.find((ch) => ALNUM_RE.test(ch));
  return letter !== undefined && EDGE_RE.test(letter);
}

/** What goes between two words: nothing next to Chinese or Japanese. */
export function wordGap(before: string, after: string): "" | " " {
  return isCjkEdge(before, true) || isCjkEdge(after, false) ? "" : " ";
}

export function joinWords(words: string[]): string {
  return words.reduce(
    (line, word, i) => (i === 0 ? word : line + wordGap(words[i - 1], word) + word),
    ""
  );
}

/** Typed text as caption words: Chinese and Japanese go letter by letter. */
export function splitWords(text: string): string[] {
  if (!LETTER_RE.test(text)) return text.split(/\s+/).filter((w) => w.length > 0);
  return text.match(UNIT_RE) ?? [];
}

// Characters per line at size 44, per font: Anton is condensed, Montserrat
// wide. Mirrors _LINE_CHARS in subtitles.py, _LINE_CHARS_CJK being the
// full-width characters that fit the same line.
const LINE_CHARS: Record<string, number> = {
  Anton: 16,
  "Montserrat ExtraBold": 9,
  Impact: 16,
};
const LINE_CHARS_CJK = 5.5;

export function lineChars(fontName?: string): number {
  return LINE_CHARS[fontName ?? ""] ?? 14;
}

/** How many characters of this font one full-width character is worth. */
function cjkWeight(fontName?: string): number {
  return lineChars(fontName) / LINE_CHARS_CJK;
}

function displayLength(text: string, weight: number): number {
  let length = 0;
  for (const ch of text) length += WIDE_RE.test(ch) ? weight : ch.length;
  return length;
}

/** Chinese and Japanese lines break where the sentence does, or after a comma
 * once half full. */
function phraseEnds(words: string[], maxChars: number, weight: number): boolean {
  const last = words[words.length - 1];
  if (!isCjkEdge(last, true)) return false;
  if (SENTENCE_END_RE.test(last)) return true;
  return CLAUSE_END_RE.test(last) && displayLength(joinWords(words), weight) * 2 >= maxChars;
}

export interface CaptionBlock {
  words: CaptionWord[];
  startMs: number;
  endMs: number;
  text: string;
}

/**
 * Groups word-level captions into display blocks.
 * Same logic as OpenShorts' generate_srt: max chars per block, max duration per block.
 */
export function groupCaptionsIntoBlocks(
  captions: CaptionWord[],
  maxChars = 20,
  maxDurationMs = 2000,
  fontName?: string
): CaptionBlock[] {
  const weight = cjkWeight(fontName);
  const blocks: CaptionBlock[] = [];
  let currentWords: CaptionWord[] = [];
  let blockStartMs = 0;

  for (const word of captions) {
    if (currentWords.length === 0) {
      currentWords.push(word);
      blockStartMs = word.startMs;
      continue;
    }

    const line = currentWords.map((w) => w.text);
    const length = displayLength(joinWords([...line, word.text]), weight);
    const duration = word.endMs - blockStartMs;

    if (
      length > maxChars ||
      duration > maxDurationMs ||
      phraseEnds(line, maxChars, weight)
    ) {
      // Finalize current block
      const lastWord = currentWords[currentWords.length - 1];
      blocks.push({
        words: [...currentWords],
        startMs: blockStartMs,
        endMs: lastWord.endMs,
        text: joinWords(currentWords.map((w) => w.text)),
      });

      currentWords = [word];
      blockStartMs = word.startMs;
    } else {
      currentWords.push(word);
    }
  }

  // Final block
  if (currentWords.length > 0) {
    const lastWord = currentWords[currentWords.length - 1];
    blocks.push({
      words: [...currentWords],
      startMs: blockStartMs,
      endMs: lastWord.endMs,
      text: joinWords(currentWords.map((w) => w.text)),
    });
  }

  return rescueLoneLetters(blocks);
}

/** A Chinese or Japanese block left with a single letter takes the last word
 * of the block before, when both are the same breath. */
function rescueLoneLetters(blocks: CaptionBlock[]): CaptionBlock[] {
  for (let i = 1; i < blocks.length; i++) {
    const [previous, block] = [blocks[i - 1], blocks[i]];
    const last = previous.words[previous.words.length - 1];
    const letters = Array.from(block.words[0].text).filter((ch) => ALNUM_RE.test(ch));
    if (
      block.words.length === 1 &&
      previous.words.length >= 3 &&
      letters.length === 1 &&
      LETTER_RE.test(letters[0]) &&
      LETTER_RE.test(last.text) &&
      !SENTENCE_END_RE.test(last.text) &&
      !CLAUSE_END_RE.test(last.text) &&
      block.startMs - last.endMs < 300
    ) {
      block.words.unshift(previous.words.pop()!);
      for (const changed of [previous, block]) {
        changed.startMs = changed.words[0].startMs;
        changed.endMs = changed.words[changed.words.length - 1].endMs;
        changed.text = joinWords(changed.words.map((w) => w.text));
      }
    }
  }
  return blocks;
}

/**
 * Find the active word at a given time in milliseconds.
 */
export function getActiveWordIndex(
  words: CaptionWord[],
  timeMs: number
): number {
  for (let i = 0; i < words.length; i++) {
    if (timeMs >= words[i].startMs && timeMs < words[i].endMs) {
      return i;
    }
  }
  return -1;
}
