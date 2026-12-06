import { useEffect, useState } from 'react';
import { Play, RotateCcw, SkipForward } from 'lucide-react';
import type { Machine, Registers } from './types';

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

function Reading({ value }: { value: number | number[] }) {
  if (!Array.isArray(value)) return <span className="fm-num">{value}</span>;
  return <span className="fm-list">{value.length ? value.map((n, i) => <i key={i}>{n}</i>) : <em>empty</em>}</span>;
}

/** Fix the Machine: find the faulty line, fit a replacement part, and watch the server run the result. */
export default function FixMachine({ machine, answer, setAnswer, trace, error }: {
  machine: Machine; answer: string[]; setAnswer: (answer: string[]) => void; trace?: Registers[]; error?: string | null;
}) {
  const states = trace ?? machine.trace;
  const mine = Boolean(trace);
  const last = states.length - 1;
  const [cursor, setCursor] = useState(mine ? last : 0);
  const [playing, setPlaying] = useState(false);
  const reduced = typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const line = answer[0] ? Number(answer[0]) : -1;
  const part = answer[1] ? Number(answer[1]) : -1;

  useEffect(() => { setCursor(mine ? states.length - 1 : 0); setPlaying(false); }, [trace]);
  useEffect(() => {
    if (!playing) return;
    if (cursor >= last) { setPlaying(false); return; }
    const timer = window.setTimeout(() => setCursor(value => value + 1), 650);
    return () => window.clearTimeout(timer);
  }, [playing, cursor, last]);

  function run() { setCursor(reduced ? last : 0); setPlaying(!reduced); }
  const current = states[Math.min(cursor, last)];
  const finished = cursor >= last;

  return <div className="fm">
    <p className="fm-story">{machine.story}</p>
    <div className="fm-bench">
      <section className="fm-console" aria-label="Machine program">
        <h2>Program · {mine ? 'with your fix' : 'as built'}</h2>
        <ol role="radiogroup" aria-label="Choose the faulty line">
          {machine.steps.map((text, index) => {
            const picked = line === index;
            const swapped = picked && part >= 0;
            return <li key={index}>
              <button type="button" role="radio" aria-checked={picked}
                className={`fm-line${picked ? ' picked' : ''}${cursor === index + 1 ? ' running' : ''}`}
                onClick={() => setAnswer([String(index), answer[1] ?? ''])}>
                <b>{index + 1}</b>
                <code>{swapped ? machine.options[part] : text}</code>
                {swapped && <s>{text}</s>}
              </button>
            </li>;
          })}
        </ol>
        <div className="fm-controls">
          <button type="button" className="fm-run" onClick={run}><Play size={15} /> Run</button>
          <button type="button" onClick={() => { setPlaying(false); setCursor(value => Math.min(last, value + 1)); }} disabled={finished}>
            <SkipForward size={15} /> Step</button>
          <button type="button" onClick={() => { setPlaying(false); setCursor(0); }} disabled={cursor === 0}><RotateCcw size={15} /> Reset</button>
        </div>
      </section>
      <section className="fm-board" aria-label="Registers" aria-live="polite">
        <h2>Registers · after line {cursor}</h2>
        {machine.registers.map(name => {
          const target = machine.expected[name];
          const verdict = target === undefined || !finished ? '' : same(current[name], target) ? ' ok' : ' off';
          return <div className={`fm-reg${verdict}`} key={name}>
            <span className="fm-name">{name}</span><Reading value={current[name]} />
            {target !== undefined && <small>target <Reading value={target} /></small>}
          </div>;
        })}
        {error && finished && <p className="fm-jam">The machine jammed: {error}</p>}
      </section>
    </div>
    <fieldset className="fm-parts" disabled={line < 0}>
      <legend>{line < 0 ? 'Pick the faulty line, then choose its replacement' : `Replace line ${line + 1} with`}</legend>
      <div role="radiogroup" aria-label="Replacement parts">
        {machine.options.map((text, index) => <button type="button" role="radio" aria-checked={part === index} key={text}
          className={part === index ? 'fm-part picked' : 'fm-part'} onClick={() => setAnswer([answer[0] ?? '', String(index)])}>
          <code>{text}</code></button>)}
      </div>
    </fieldset>
  </div>;
}
