// Interface language. The English text in the source is the key: a catalogue in
// src/locales maps it to another language, and a string it lacks stays English,
// so a screen can be translated one piece at a time.
//
//   tr('Cancel')
//   tr('Clips are kept for {time}, then deleted.', { time })   // values can be JSX
//
// To add a language: a src/locales/<code>.json and a line in LANGUAGES and LOADERS.
import { createElement, Fragment, useSyncExternalStore } from 'react';

const STORAGE_KEY = 'os_lang';

export const LANGUAGES = [
  { code: 'en', label: 'English' },
  { code: 'zh-TW', label: '繁體中文' },
];

// Loaded on demand: an English visitor downloads no catalogue.
const LOADERS = {
  'zh-TW': () => import('../locales/zh-TW.json'),
};

let lang = 'en';
let messages = {};
let wanted = lang;
const listeners = new Set();

/** The saved choice, else Traditional Chinese for a browser set to it, else English. */
export function preferredLang() {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (LANGUAGES.some((l) => l.code === saved)) return saved;
  } catch (_) { /* storage blocked */ }
  return /^zh-(tw|hk|mo|hant)\b/i.test(navigator.language || '') ? 'zh-TW' : 'en';
}

async function load(code) {
  wanted = code;
  let next = {};
  try {
    if (LOADERS[code]) next = (await LOADERS[code]()).default;
  } catch (_) {
    return; // the catalogue did not download: keep the language on screen
  }
  if (wanted !== code) return; // another language was picked meanwhile
  lang = code;
  messages = next;
  listeners.forEach((notify) => notify());
}

/** Never rejects, so the app can wait for it before its first paint. */
export const loadPreferredLang = () => load(preferredLang());

export function setLang(code) {
  try { localStorage.setItem(STORAGE_KEY, code); } catch (_) { /* this visit only */ }
  return load(code);
}

const subscribe = (notify) => {
  listeners.add(notify);
  return () => listeners.delete(notify);
};

/** The current language. Root uses it, which redraws everything below on a change. */
export const useLang = () => useSyncExternalStore(subscribe, () => lang);

/** `message` in the current language, with its {placeholders} filled in from `values`. */
export function tr(message, values) {
  const text = messages[message] || message;
  if (!values) return text;
  // Odd pieces are placeholder names.
  const pieces = text.split(/\{(\w+)\}/).map((piece, i) => (i % 2 ? values[piece] : piece));
  if (pieces.every((piece) => typeof piece !== 'object')) return pieces.join('');
  return pieces.map((piece, i) => createElement(Fragment, { key: i }, piece));
}

/** SegmentedControl options with their labels in the current language. */
export const trLabels = (options) => options.map((o) => ({ ...o, label: tr(o.label) }));
