import { useEffect, useState } from 'react';
import { ArrowRight, BookOpen, FlaskConical } from 'lucide-react';
import { Area, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api, errorMessage, formatDue, percent } from './api';
import { Heading } from './App';
import type { Curve, Topic } from './types';
import { games } from './types';

function meters(value: number | null) {
  return <div className="meter-track" aria-hidden="true"><div style={{ width: value === null ? '0%' : percent(value) }} /></div>;
}

export default function Memory({ mode, topics, itemId, selectItem, openLab, diagnose }: {
  mode: 'map' | 'lab'; topics: Topic[]; itemId: string; selectItem: (item: string) => void;
  openLab: (item: string) => void; diagnose: (item: string) => void;
}) {
  const [filter, setFilter] = useState('');
  const [snapshot, setSnapshot] = useState<{ id: string; curve: Curve }>();
  const [fault, setFault] = useState('');
  const allItems = topics.flatMap(topic => topic.items);
  const selected = itemId || allItems.find(item => item.readiness !== null)?.id || allItems[0]?.id || '';
  const curve = snapshot?.id === selected ? snapshot.curve : undefined;
  useEffect(() => {
    if (mode !== 'lab' || !selected) return;
    const controller = new AbortController();
    setFault('');
    api<Curve>(`/items/${selected}/curve`, 'GET', undefined, controller.signal)
      .then(value => setSnapshot({ id: selected, curve: value }))
      .catch(reason => { if (!controller.signal.aborted) setFault(errorMessage(reason)); });
    return () => controller.abort();
  }, [mode, selected]);

  if (mode === 'map') {
    const query = filter.trim().toLowerCase();
    const visible = topics.map(topic => ({ ...topic,
      items: topic.items.filter(item => (topic.name + ' ' + item.name).toLowerCase().includes(query)) }))
      .filter(topic => topic.items.length);
    return <>
      <Heading title="Memory map" description="Explore the topics in your selected subject and see current recall alongside earned mastery." />
      <label className="field filter">Filter topics or concepts<input type="search" value={filter}
        onChange={event => setFilter(event.target.value)} placeholder="Try recursion" /></label>
      <div className="topic-grid">{visible.map(topic => {
        const practiced = topic.items.filter(item => item.readiness !== null);
        const average = practiced.length ? practiced.reduce((sum, item) => sum + (item.readiness || 0), 0) / practiced.length : null;
        return <article className="card topic" key={topic.id}><div className="icon leaf"><BookOpen size={20} /></div>
          <h2>{topic.name}</h2><p>{topic.summary}</p>
          {topic.prerequisites.length > 0 && <p className="muted">Prerequisites · {topic.prerequisites.map(id => topics.find(t => t.id === id)?.name).join(', ')}</p>}
          <div className="topic-meter"><span>Mean recall of practiced items</span><strong>{percent(average)}</strong></div>
          {meters(average)}
          <details open={Boolean(query)}><summary>{practiced.length} / {topic.items.length} concepts practiced</summary>
            <ul>{topic.items.map(item => <li key={item.id}><button className="topic-link" onClick={() => openLab(item.id)}>
              <span>{item.name}<small>{item.mastery ? `Mastery ${item.mastery} · ${percent(item.readiness)} recall` : 'Unseen'} · {formatDue(item.due)}</small></span>
              <ArrowRight size={16} /></button></li>)}</ul>
          </details></article>;
      })}</div>
      {!visible.length && <div className="card empty"><p>No concepts match your search.</p></div>}
    </>;
  }

  return <>
    <Heading title="Memory lab" description="See how your estimated recall changes as time passes between reviews." />
    <div className="field filter"><label htmlFor="memory-concept">Concept</label>
      <select id="memory-concept" value={selected} onChange={event => selectItem(event.target.value)}>
      {topics.map(topic => <optgroup key={topic.id} label={topic.name}>{topic.items.map(item =>
        <option key={item.id} value={item.id}>{item.name}</option>)}</optgroup>)}
    </select></div>
    {fault && <p className="error" role="alert">{fault}</p>}
    {!curve && !fault && <p role="status">Loading forgetting curve…</p>}
    {curve && <div className="card padded chart-card">
      <div className="section-header"><div><h2>{curve.name}</h2><p>{curve.model_version} · Next review {formatDue(curve.due)}</p></div>
        <span className="tag">{curve.mastery ? `Mastery ${curve.mastery}` : 'Unseen'}</span></div>
      {curve.p_recall === null ? <p className="muted">Complete an introductory quest to see this concept’s curve.</p> : <>
        <div className="curve-stats"><strong>{percent(curve.p_recall)} estimated recall</strong>
          <span>{curve.half_life?.toFixed(1)} days half-life</span><span>±{percent(curve.uncertainty)} heuristic uncertainty</span></div>
        <div className="chart" role="img" aria-label={`Estimated recall decreases from ${percent(curve.p_recall)} to ${percent(curve.points.at(-1)?.recall ?? null)} over ${curve.points.at(-1)?.day} days.`}>
          <ResponsiveContainer width="100%" height={275}>
            <ComposedChart data={curve.points}>
              <CartesianGrid vertical={false} stroke="#e3ebe6" />
              <XAxis dataKey="day" type="number" domain={['dataMin', 'dataMax']} unit="d" stroke="#60736c" />
              <YAxis domain={[0, 1]} tickFormatter={percent} width={54} stroke="#60736c" />
              <Tooltip formatter={(value: number | number[]) => Array.isArray(value) ? value.map(percent).join(' – ') : percent(value)}
                labelFormatter={day => `In ${day} days`} />
              <Area dataKey="band" name="Heuristic band" fill="#c4ebd7" stroke="none" isAnimationActive={false} />
              <Line dataKey="target" name="Target" stroke="#94611b" strokeDasharray="5 5" dot={false} isAnimationActive={false} />
              <Line dataKey="recall" name="Estimated recall" type="monotone" stroke="#127354" strokeWidth={3} dot={false} isAnimationActive={false} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
        <p>{curve.reason || 'The next review uses the 80% target and the current half-life estimate.'}</p>
        <button className="secondary" onClick={() => diagnose(selected)}><FlaskConical size={17} /> Start delayed recall check</button>
        <p className="muted">Available after 48 hours without practicing this concept, within your daily budget.</p>
      </>}
    </div>}
    {!!curve?.reviews.length && <div className="card padded chart-card"><h2>Recent reviews</h2>
      <ul className="event-list">{curve.reviews.map((review, index) => <li key={index}>
        <span>{games[review.game]} · {review.correct ? 'Correct' : 'Incorrect'} · {review.independent ? 'Unaided' : 'Practice'}</span><time>{formatDue(review.at)}</time>
      </li>)}</ul></div>}
  </>;
}
