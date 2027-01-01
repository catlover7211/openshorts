import { Languages } from 'lucide-react';
import { LANGUAGES, setLang, tr, useLang } from '../lib/i18n';

export default function LanguageSelect({ className = '' }) {
  const lang = useLang();
  return (
    <label className={`flex items-center gap-1.5 text-xs text-muted hover:text-ink2 transition-colors ${className}`}>
      <Languages size={14} className="shrink-0" aria-hidden="true" />
      <select
        value={lang}
        onChange={(e) => setLang(e.target.value)}
        aria-label={tr('Language')}
        className="bg-transparent cursor-pointer focus:outline-none focus-visible:ring-1 focus-visible:ring-brass rounded"
      >
        {LANGUAGES.map((l) => (
          <option key={l.code} value={l.code} lang={l.code} className="bg-paper2 text-ink">{l.label}</option>
        ))}
      </select>
    </label>
  );
}
