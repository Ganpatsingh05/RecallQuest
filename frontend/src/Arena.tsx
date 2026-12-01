import { useEffect, useRef, useState } from 'react';
import { ArrowLeft, ArrowRight, CheckCircle2, Clock3, Lightbulb, Pause, RotateCcw } from 'lucide-react';
import { api, errorMessage, formatDue } from './api';
import FixMachine from './FixMachine';
import type { Feedback, Session } from './types';
import { games } from './types';

interface Submission { stage: 'first' | 'retry'; answer: string[]; idempotency_key: string }

export default function Arena({ session, showTimer, close, baseline }: {
  session: Session; showTimer: boolean; close: () => void; baseline?: () => void;
}) {
  const { prompt } = session;
  const [answer, setAnswer] = useState<string[]>([]);
  const [feedback, setFeedback] = useState<Feedback>();
  const [hint, setHint] = useState('');
  const [busy, setBusy] = useState(false);
  const [paused, setPaused] = useState(false);
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState('');
  const previous = useRef<Submission | undefined>(undefined);
  const feedbackPanel = useRef<HTMLDivElement>(null);
  const ready = prompt.kind === 'match' ? prompt.labels.every((_, i) => answer[i]) :
    prompt.kind === 'sequence' ? answer.length === prompt.options.length :
    prompt.kind === 'machine' ? Boolean(answer[0]) && Boolean(answer[1]) : Boolean(answer[0]?.trim());
  const canRetry = feedback?.can_retry;
  const done = !!feedback && !canRetry;

  useEffect(() => {
    if (!showTimer || paused || done) return;
    const timer = window.setInterval(() => setSeconds(value => value + 1), 1000);
    return () => window.clearInterval(timer);
  }, [showTimer, paused, done]);
  useEffect(() => { if (feedback) feedbackPanel.current?.focus(); }, [feedback]);

  async function submit() {
    const stage = feedback ? 'retry' : 'first';
    if (!ready || busy) return;
    setError('');
    setBusy(true);
    const submitted = answer.map(value => value.trim());
    if (previous.current?.stage !== stage || JSON.stringify(previous.current.answer) !== JSON.stringify(submitted)) {
      previous.current = { stage, answer: submitted, idempotency_key: crypto.randomUUID() };
    }
    try {
      const result = await api<Feedback>(`/sessions/${session.id}/attempts`, 'POST', previous.current);
      setFeedback(result);
      if (result.can_retry) setAnswer([]);
    } catch (reason) { setError(errorMessage(reason)); }
    finally { setBusy(false); }
  }

  async function reveal() {
    setBusy(true);
    setError('');
    try { setHint((await api<{ hint: string }>(`/sessions/${session.id}/hint`, 'POST')).hint); }
    catch (reason) { setError(errorMessage(reason)); }
    finally { setBusy(false); }
  }

  async function finish() {
    setBusy(true);
    setError('');
    try { setFeedback(await api<Feedback>(`/sessions/${session.id}/finish`, 'POST')); }
    catch (reason) { setError(errorMessage(reason)); }
    finally { setBusy(false); }
  }

  return <section className="arena">
    <div className="arena-toolbar"><button className="quiet" onClick={close}><ArrowLeft size={18} /> Back to study</button>
      <div className="flex items-center gap-3">
        {showTimer && <span className="tag"><Clock3 size={15} /> {Math.floor(seconds / 60)}:{String(seconds % 60).padStart(2, '0')}</span>}
        {!done && <button className="quiet" onClick={() => setPaused(!paused)}><Pause size={16} /> {paused ? 'Resume' : 'Pause'}</button>}
      </div>
    </div>
    <div className="card arena-card">
      <span className="eyebrow">{games[session.game]} · Level {session.level}</span>
      <h1>{paused ? 'Quest paused' : prompt.text}</h1>
      {paused ? <p>Resume when you’re ready.</p> : <>
        {prompt.instruction && <aside className="intro"><strong>{prompt.concept}</strong><p>{prompt.instruction}</p></aside>}
        {feedback && <div ref={feedbackPanel} tabIndex={-1} className={feedback.correct ? 'feedback success' : 'feedback'} role="status">
          <strong>{feedback.correct ? 'Correct!' : 'That answer needs another look.'}</strong>
          {feedback.explanation && <p>{feedback.explanation}</p>}
          {feedback.answer && !feedback.correct && <p>Answer: {feedback.answer.join(' → ')}</p>}
          {feedback.xp > 0 && <span> +{feedback.xp} XP</span>}
          {done && <p>Next review: {formatDue(feedback.due)}</p>}
        </div>}
        {error && <p className="error" role="alert">{error}</p>}
        {hint && !done && <p className="intro"><Lightbulb size={18} /> {hint}</p>}
        {!done && <form onSubmit={event => { event.preventDefault(); void submit(); }}>
          <fieldset disabled={busy}>
            {prompt.kind === 'text' && <label className="field">Your answer<input value={answer[0] || ''} maxLength={200} autoComplete="off"
              onChange={event => setAnswer([event.target.value])} /></label>}
            {prompt.kind === 'choice' && <div className="choices">{prompt.options.map(option =>
              <label className={answer[0] === option ? 'choice selected' : 'choice'} key={option}>
                <input type="radio" name="answer" checked={answer[0] === option} onChange={() => setAnswer([option])} /> {option}
              </label>)}</div>}
            {prompt.kind === 'match' && <div className="match-list">{prompt.labels.map((label, index) =>
              <div className="field match-row" key={label}><label htmlFor={`match-${index}`}>{label}</label>
                <select id={`match-${index}`} value={answer[index] || ''}
                onChange={event => setAnswer(current => prompt.labels.map((_, i) => i === index ? event.target.value : current[i] || ''))}>
                <option value="">Choose a definition</option>
                {prompt.options.map(option => <option disabled={answer.includes(option) && option !== answer[index]} key={option}>{option}</option>)}
              </select></div>)}</div>}
            {prompt.kind === 'machine' && prompt.machine && <FixMachine machine={prompt.machine} answer={answer}
              setAnswer={setAnswer} trace={feedback?.trace} error={feedback?.error} />}
            {prompt.kind === 'sequence' && <>
              <ol className="sequence">{answer.map(step => <li key={step}>{step}</li>)}</ol>
              <div className="choices">{prompt.options.filter(option => !answer.includes(option)).map(option =>
                <button type="button" className="choice" key={option} onClick={() => setAnswer([...answer, option])}>{option}</button>)}</div>
              {answer.length > 0 && <button type="button" className="quiet" onClick={() => setAnswer(answer.slice(0, -1))}><RotateCcw size={15} /> Undo last step</button>}
            </>}
          </fieldset>
          <div className="form-actions">
            <button className="primary" disabled={!ready || busy}>{busy ? 'Checking…' : canRetry ? 'Check retry' : 'Check answer'} <ArrowRight size={17} /></button>
            {canRetry && !hint && <button type="button" className="quiet" disabled={busy} onClick={reveal}><Lightbulb size={17} /> Get a hint</button>}
            {canRetry && <button type="button" className="quiet" onClick={finish} disabled={busy}>Show answer and finish</button>}
          </div>
        </form>}
        {done && <div className="form-actions">
          <button className="primary" onClick={close}><CheckCircle2 size={18} /> Back to study plan</button>
          {baseline && prompt.instruction && <button className="secondary" onClick={baseline}>Try an unaided baseline check</button>}
        </div>}
      </>}
    </div>
  </section>;
}
