import React, { useEffect, useState } from 'react';
import { Loader2, Scissors } from 'lucide-react';
import { apiJson } from '../lib/api';
import { track } from '../lib/analytics';
import { useAuth } from '../contexts/AuthContext';
import { tr } from '../lib/i18n';

// What the source will cost, shown before Generate: the one complaint about
// price in the cancel flow was a user who could not tell why one video took 20
// minutes and the next 57 for the same six clips (billing is per minute of
// source, not per clip). Mirrors the server: whole minutes rounded down, at
// least 1, and a picked stretch is billed alone.

// Shortest stretch the server accepts (app.MIN_RANGE_SECONDS).
const MIN_RANGE_SECONDS = 60;
const STEP_SECONDS = 5;
const LONG_VIDEO_SECONDS = 20 * 60; // 20 min threshold to auto-open timeframe picker

const billable = (seconds) => Math.max(1, Math.floor(seconds / 60 + 1e-9));

const clock = (seconds) => {
    const s = Math.max(0, Math.round(seconds));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const ss = String(s % 60).padStart(2, '0');
    return h ? `${h}:${String(m).padStart(2, '0')}:${ss}` : `${m}:${ss}`;
};

const looksLikeUrl = (u) => /^https?:\/\/\S+\.\S+/.test((u || '').trim());

export default function SourceCost({ mode, url, fileSeconds, range, onRangeChange }) {
    const { isManaged } = useAuth();
    const [estimate, setEstimate] = useState(null);
    const [loading, setLoading] = useState(false);
    const [picking, setPicking] = useState(false);

    // A new source starts from the whole video again.
    useEffect(() => {
        setEstimate(null);
        setPicking(false);
        onRangeChange(null);
        if (!isManaged) return undefined;
        let body = null;
        if (mode === 'url' && looksLikeUrl(url)) body = { url: url.trim() };
        else if (mode === 'file' && fileSeconds > 0) body = { seconds: fileSeconds };
        if (!body) return undefined;
        let cancelled = false;
        // Debounced: typing a link must not probe every keystroke.
        const t = setTimeout(() => {
            setLoading(true);
            apiJson('/api/process/estimate', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(body),
            })
                .then((d) => {
                    if (cancelled) return;
                    if (d?.outcome) {
                        setEstimate(d);
                        track('CostLineSeen', { props: { outcome: d.outcome, minutes: String(d.cost_minutes) } });
                        const totalSec = (d.source_minutes || 0) * 60;
                        if (totalSec > LONG_VIDEO_SECONDS) {
                            setPicking(true);
                            onRangeChange({ start: 0, end: totalSec });
                            track('RangePickerAutoOpened', { props: { minutes: String(d.cost_minutes) } });
                        }
                    }
                })
                .catch(() => { /* no line: the submit still says what it costs */ })
                .finally(() => { if (!cancelled) setLoading(false); });
        }, mode === 'url' ? 700 : 0);
        return () => { cancelled = true; clearTimeout(t); };
        // onRangeChange is a setState from the parent: stable.
        // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [isManaged, mode, url, fileSeconds]);

    if (!isManaged) return null;
    if (loading && !estimate) {
        return (
            <p className="mt-3 flex items-center gap-2 text-xs text-muted">
                <Loader2 size={12} className="animate-spin" /> {tr('checking the video length…')}
            </p>
        );
    }
    if (!estimate) return null;

    const total = estimate.source_minutes * 60;
    const remaining = estimate.remaining;
    const start = range ? range.start : 0;
    const end = range ? range.end : total;
    const rangeCost = billable(end - start);
    const short = rangeCost > remaining;

    const setStart = (v) => onRangeChange({ start: Math.min(v, end - MIN_RANGE_SECONDS), end });
    const setEnd = (v) => onRangeChange({ start, end: Math.max(v, start + MIN_RANGE_SECONDS) });

    let summary;
    if (range) {
        summary = (
            <span className={short ? 'text-warn' : 'text-ink2'}>
                {tr('{range} of {length} · uses {cost} of your {remaining} min', { range: `${clock(start)}–${clock(end)}`, length: clock(total), cost: rangeCost, remaining })}
                {short && ` ${tr('(not enough left)')}`}
            </span>
        );
    } else if (estimate.outcome === 'whole') {
        summary = <span className="text-ink2">{tr('{length} video · uses {cost} of your {remaining} min', { length: clock(total), cost: estimate.cost_minutes, remaining })}</span>;
    } else if (estimate.outcome === 'first_video_free') {
        summary = <span className="text-ink2">{tr('{length} video · your first video is clipped whole, on us', { length: clock(total) })}</span>;
    } else if (estimate.outcome === 'first_part') {
        summary = (
            <span className="text-ink2">
                {tr('{length} video · longer than your {remaining} min left, so we clip the first {part} min', { length: clock(total), remaining, part: estimate.processed_minutes })}
            </span>
        );
    } else {
        summary = (
            <span className="text-warn">
                {tr('{length} video · needs {cost} min, you have {remaining}', { length: clock(total), cost: estimate.cost_minutes, remaining })}
            </span>
        );
    }

    const canPick = total >= MIN_RANGE_SECONDS * 2;

    return (
        <div className="mt-3 text-xs leading-relaxed">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                {summary}
                {canPick && (
                    <button
                        type="button"
                        onClick={() => {
                            if (picking || range) { setPicking(false); onRangeChange(null); return; }
                            track('RangePickerOpened', { props: { minutes: String(estimate.cost_minutes) } });
                            setPicking(true);
                            onRangeChange({ start: 0, end: total });
                        }}
                        className="flex items-center gap-1 text-brass hover:underline lowercase"
                    >
                        <Scissors size={12} />
                        {picking || range ? tr('clip the whole video') : tr('clip only part of it')}
                    </button>
                )}
            </div>
            <p className="text-muted mt-0.5">{tr('Billed per minute of video you import. Trims, reframes, hooks and captions on the clips are free.')}</p>
            {(picking || range) && range && (
                <div className="mt-3 space-y-2 animate-fade rounded-input border border-brass/35 bg-brass/5 p-3">
                    {total > LONG_VIDEO_SECONDS && (
                        <p className="text-xs text-ink flex items-center gap-1.5">
                            <Scissors size={12} className="text-brass shrink-0" />
                            <span>{tr('Long video detected — clip a specific timeframe to save minutes.')}</span>
                        </p>
                    )}
                    <label className="block">
                        <span className="flex justify-between"><span className="eyebrow">{tr('from')}</span><span className="readout">{clock(start)}</span></span>
                        <input
                            type="range" min="0" max={Math.max(0, total - MIN_RANGE_SECONDS)} step={STEP_SECONDS}
                            value={start}
                            onChange={(e) => setStart(Number(e.target.value))}
                            className="w-full accent-[var(--color-accent)]"
                        />
                    </label>
                    <label className="block">
                        <span className="flex justify-between"><span className="eyebrow">{tr('to')}</span><span className="readout">{clock(end)}</span></span>
                        <input
                            type="range" min={MIN_RANGE_SECONDS} max={total} step={STEP_SECONDS}
                            value={end}
                            onChange={(e) => setEnd(Number(e.target.value))}
                            className="w-full accent-[var(--color-accent)]"
                        />
                    </label>
                </div>
            )}
        </div>
    );
}
