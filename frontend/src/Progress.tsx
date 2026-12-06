import { useEffect, useState } from 'react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { api, errorMessage, percent } from './api';
import { Heading } from './App';
import type { Analytics, Research } from './types';

const accuracyPercent = new Intl.NumberFormat(undefined, { style: 'percent', maximumFractionDigits: 2 });

export default function Progress({ analytics }: { analytics: Analytics }) {
  const [research, setResearch] = useState<Research>();
  const [fault, setFault] = useState('');
  const [model, setModel] = useState('Personalized HLR');
  const [budget, setBudget] = useState(8);
  const [scale, setScale] = useState(1);
  useEffect(() => {
    const controller = new AbortController();
    api<Research>('/research', 'GET', undefined, controller.signal).then(setResearch)
      .catch(reason => { if (!controller.signal.aborted) setFault(errorMessage(reason)); });
    return () => controller.abort();
  }, []);
  const benchmark = research?.benchmark;
  const selectedModel = benchmark?.models[model];
  const matrix = selectedModel?.confusion_matrix;
  const simulation = research?.simulation;
  return <>
    <Heading title="Progress" description="Track practice, delayed recall and the evidence behind RecallQuest." />
    <section className="metrics">
      {[['Independent mastery', analytics.mastered], ['Practice time', `${analytics.practice_minutes} min`],
        ['XP earned', analytics.xp]].map(([label, value]) => <div className="card padded progress-stat" key={label}><p>{label}</p><strong>{value}</strong></div>)}
    </section>
    <div className="card padded chart-card"><h2>Delayed recall</h2><p>First, unaided recall checks after at least 48 hours without study on that concept.</p>
      {analytics.trend.length ? <>
        <div role="img" aria-label="Delayed recall accuracy by date. The values are listed below.">
          <ResponsiveContainer width="100%" height={220}><LineChart data={analytics.trend}>
            <CartesianGrid vertical={false} stroke="#e3ebe6" /><XAxis dataKey="date" />
            <YAxis domain={[0, 1]} tickFormatter={percent} width={50} /><Tooltip formatter={(value: number) => percent(value)} />
            <Line dataKey="accuracy" name="Accuracy" stroke="#127354" strokeWidth={3} isAnimationActive={false} />
          </LineChart></ResponsiveContainer>
        </div>
        <ul className="event-list">{analytics.trend.map(point => <li key={point.date}><span>{point.date}</span>
          <span>{percent(point.accuracy)} · {point.count} checks</span></li>)}</ul>
      </> : <p className="muted">Your trend will appear after you complete a delayed recall check.</p>}</div>
    <div className="card padded chart-card"><h2>Achievements</h2>
      {analytics.achievements.length ? <ul className="achievement-list">{analytics.achievements.map(name => <li className="tag" key={name}>{name}</li>)}</ul> :
        <p className="muted">Complete your first quest to earn an achievement.</p>}</div>
    <div className="card padded chart-card"><h2>Prediction benchmark</h2>
      <p>The benchmark tests recall predictions on later Duolingo vocabulary reviews. Your selected subject uses {analytics.model_version} for recall estimates.</p>
      {fault && <p className="error" role="alert">{fault}</p>}
      {!research && !fault && <p role="status">Loading benchmark…</p>}
      {research && !benchmark && <p className="muted">Benchmark results have not been imported.</p>}
      {benchmark && <>
        <div className="table-wrap"><table><caption>{benchmark.split.test.toLocaleString()} held-out vocabulary events</caption>
          <thead><tr><th scope="col">Model</th><th scope="col">NLL / exercise</th><th scope="col">Event MAE</th>
            <th scope="col">Accuracy / exercise</th></tr></thead>
          <tbody>{Object.entries(benchmark.models).map(([name, result]) => <tr key={name}>
            <th scope="row">{name}</th><td>{result.nll.toFixed(4)}</td><td>{result.mae.toFixed(4)}</td>
            <td>{result.accuracy === undefined ? 'Unavailable' : accuracyPercent.format(result.accuracy)}</td>
          </tr>)}</tbody></table></div>
        {benchmark.classification_threshold !== undefined && <p>Accuracy is the share of exercises classified correctly.
          The model predicts recall at {percent(benchmark.classification_threshold)} probability or higher.
          {benchmark.always_recall_accuracy !== undefined && <> Always predicting recall scores{' '}
            {accuracyPercent.format(benchmark.always_recall_accuracy)} on this test set.</>}
        </p>}
        <p>Personalized HLR improvement over HLR, 95% bootstrap interval: {benchmark.personalized_gain_nll_ci95.map(item => item.toFixed(4)).join(' to ')} NLL per exercise.</p>
        <label className="field filter">Model to inspect<select aria-label="Model to inspect" value={model} onChange={event => setModel(event.target.value)}>
          {Object.keys(benchmark.models).map(name => <option key={name}>{name}</option>)}</select></label>
        {matrix && <div className="table-wrap"><table>
          <caption>{model} confusion matrix · Exercise counts</caption>
          <thead><tr><th scope="col">Actual outcome</th><th scope="col">Predicted recall</th>
            <th scope="col">Predicted forgetting</th></tr></thead>
          <tbody>
            <tr><th scope="row">Recalled</th><td>{matrix.true_positive.toLocaleString()}</td><td>{matrix.false_negative.toLocaleString()}</td></tr>
            <tr><th scope="row">Forgotten</th><td>{matrix.false_positive.toLocaleString()}</td><td>{matrix.true_negative.toLocaleString()}</td></tr>
          </tbody>
        </table></div>}
        <div role="img" aria-label={`Observed accuracy against predicted recall for ${model}.`}>
          <ResponsiveContainer width="100%" height={225}><LineChart data={selectedModel?.calibration}>
            <CartesianGrid stroke="#e3ebe6" /><XAxis type="number" dataKey="predicted" domain={[0, 1]} tickFormatter={percent} />
            <YAxis type="number" domain={[0, 1]} tickFormatter={percent} width={50} /><Tooltip formatter={(value: number) => percent(value)} />
            <Line dataKey="observed" name="Observed recall" stroke="#127354" strokeWidth={2} isAnimationActive={false} />
            <Line dataKey="predicted" name="Perfect calibration" stroke="#8c651b" dot={false} strokeDasharray="5 5" isAnimationActive={false} />
          </LineChart></ResponsiveContainer></div>
      </>}
    </div>
    <div className="card padded chart-card"><h2>Scheduler simulation</h2><p>Simulated retention two days after practice ended, with equal time for each policy.</p>
      {simulation && <>
        <div className="form-actions"><label className="field">Minutes per day<select value={budget} onChange={event => setBudget(Number(event.target.value))}>
          {[4, 8, 12].map(value => <option key={value}>{value}</option>)}</select></label>
          <label className="field">Forgetting scenario<select value={scale} onChange={event => setScale(Number(event.target.value))}>
            <option value={.65}>Faster</option><option value={1}>Reference</option><option value={1.4}>Slower</option></select></label></div>
        <div className="table-wrap"><table><thead><tr><th scope="col">Policy</th><th scope="col">Expected retained / 40</th><th scope="col">95% interval</th><th scope="col">Total min</th></tr></thead>
          <tbody>{simulation.rows.filter(row => row.budget === budget && row.forgetting_scale === scale).map(row => <tr key={row.policy}>
            <th scope="row">{row.policy}</th><td>{row.retained.toFixed(2)}</td><td>{row.ci95.map(value => value.toFixed(2)).join('–')}</td><td>{row.minutes}</td>
          </tr>)}</tbody></table></div>
      </>}{research && !simulation && <p className="muted">Simulation results have not been imported.</p>}
    </div>
  </>;
}
