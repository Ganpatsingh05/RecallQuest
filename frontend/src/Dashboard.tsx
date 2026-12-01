import { Activity, ArrowRight, BookOpen, Brain, Clock3, Flame, Layers, Sparkles, Wrench, Zap } from 'lucide-react';
import { useState } from 'react';
import type { Analytics, Game, Plan, Quest, User } from './types';
import { games } from './types';
import { percent } from './api';

const icons = { match: Layers, rush: Zap, gap: BookOpen, sequence: Activity, fix: Wrench, probe: Brain, baseline: Brain };

export default function Dashboard({ user, analytics, plan, start, setBudget, pending }: {
  user: User; analytics: Analytics; plan: Plan; start: (item: string, game: Game) => void;
  setBudget: (value: number) => void; pending: boolean;
}) {
  const date = new Intl.DateTimeFormat(undefined, { weekday: 'long', month: 'long', day: 'numeric' }).format(new Date());
  const planned = plan.quests.reduce((sum, quest) => sum + quest.minutes, 0);
  return <>
    <header className="page-heading"><p className="eyebrow">{date}</p><h1>Welcome back, {user.name.split(' ')[0]}.</h1>
      <p>Pick up where you left off with a study plan built around what you remember.</p></header>
    <section className="hero">
      <div className="hero-content"><div className="hero-label"><Sparkles size={16} /> Your daily practice</div>
        <h2>A little practice<br />goes a long way.</h2>
        <p>{plan.quests.length ? `${plan.quests.length} quests · ${planned} min planned · ${analytics.at_risk} concepts at risk` :
          'You’re caught up for the current budget.'}</p>
        <button className="hero-button" disabled={pending || !plan.quests.length}
          onClick={() => start(plan.quests[0].item_id, plan.quests[0].game)}>
          {pending ? 'Opening quest…' : 'Start next quest'} <ArrowRight size={17} />
        </button>
      </div>
      <div className="hero-art" aria-hidden="true"><div className="orbit orbit-a" /><div className="orbit orbit-b" />
        <div className="hero-tile"><Brain size={74} strokeWidth={1.45} /></div>
        <div className="mini mint"><Sparkles size={24} /></div><div className="mini pale"><Zap size={24} /></div>
        <div className="mini gold"><Layers size={23} /></div><span className="star one">✦</span><span className="star two">✧</span>
      </div>
    </section>
    <section className="metrics" aria-label="Your study activity">
      <Metric icon={Flame} label="Study streak" value={`${analytics.streak} ${analytics.streak === 1 ? 'day' : 'days'}`} color="peach" />
      <Metric icon={BookOpen} label="Concepts practiced" value={`${analytics.reviewed} / ${analytics.total}`} color="lavender" />
      <Metric icon={Zap} label="XP earned" value={`${analytics.xp} XP`} color="leaf" />
    </section>
    <section aria-labelledby="quest-title">
      <div className="section-header">
        <div><h2 id="quest-title">Today’s quests</h2><p>{plan.spent} min completed within your {plan.budget}-minute budget</p></div>
        <label className="budget"><Clock3 size={17} /><span>Daily budget</span>
          <select aria-label="Daily budget" value={plan.budget} onChange={event => setBudget(Number(event.target.value))}>
            {[...new Set([5, 8, 12, 15, 20, 30, 45, 60, plan.budget])].sort((a, b) => a - b)
              .map(min => <option key={min} value={min}>{min} min</option>)}
          </select>
        </label>
      </div>
      <div className="quest-list">
        {plan.quests.length ? plan.quests.map(quest => <QuestRow key={quest.item_id} quest={quest} start={start} pending={pending} />) :
          <div className="card empty"><h3>No quests scheduled</h3><p>Check the Memory map for upcoming reviews or adjust your daily budget.</p></div>}
      </div>
    </section>
  </>;
}

function Metric({ icon: Icon, label, value, color }: {
  icon: typeof Flame; label: string; value: string; color: string;
}) {
  return <div className="card metric"><div className={`icon ${color}`}><Icon size={20} /></div>
    <div><p>{label}</p><strong>{value}</strong></div></div>;
}

function QuestRow({ quest, start, pending }: { quest: Quest; start: (id: string, game: Game) => void; pending: boolean }) {
  const [game, setGame] = useState(quest.game);
  const Icon = icons[quest.game];
  return <article className="card quest">
    <div className={`icon ${quest.game === 'match' ? 'lavender' : quest.game === 'probe' ? 'peach' : 'leaf'}`}><Icon size={20} /></div>
    <div className="quest-copy"><h3>{quest.concept}</h3><p>{quest.topic} · {games[quest.game]}</p><small>{quest.reason}</small></div>
    <label className="quest-game">Play as<select aria-label={`Game for ${quest.concept}`} value={game}
      onChange={event => setGame(event.target.value as Game)}>
      {quest.available_games.map(option => <option key={option} value={option}>{games[option]}</option>)}
    </select></label>
    <span className="quest-time"><Clock3 size={15} /> {quest.minutes} min</span>
    <span className="tag">{percent(quest.p_recall)}</span>
    <button type="button" className="icon-button" aria-label={`Start ${quest.concept} with ${games[game]}`} onClick={() => start(quest.item_id, game)} disabled={pending}><ArrowRight size={20} /></button>
  </article>;
}
