import { lazy, Suspense, useEffect, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import { ArrowRight, BarChart3, Brain, FlaskConical, LayoutDashboard, LogOut, Map, Settings2, Sparkles } from 'lucide-react';
import { api, ApiError, errorMessage } from './api';
import Arena from './Arena';
import Dashboard from './Dashboard';
import type { Analytics, Plan, Session, Settings, Subject, User, View } from './types';
import { subjectNames } from './types';

const Memory = lazy(() => import('./Memory'));
const Progress = lazy(() => import('./Progress'));

const navigation = [
  { id: 'today', label: 'Today', icon: LayoutDashboard },
  { id: 'map', label: 'Memory map', icon: Map },
  { id: 'lab', label: 'Memory lab', icon: FlaskConical },
  { id: 'progress', label: 'Progress', icon: BarChart3 },
  { id: 'settings', label: 'Settings', icon: Settings2 },
] as const;

function readView(): View {
  return navigation.find(link => '#' + link.id === location.hash)?.id || 'today';
}

function Brand() {
  return <div className="brand"><span className="brand-mark"><Brain size={22} /></span><span>Recall<span>Quest</span></span></div>;
}

export default function App() {
  const [user, setUser] = useState<User | null>();
  const [view, setView] = useState<View>(readView);
  const [session, setSession] = useState<Session>();
  const [analytics, setAnalytics] = useState<Analytics>();
  const [plan, setPlan] = useState<Plan>();
  const [selected, setSelected] = useState('');
  const [demo, setDemo] = useState(false);
  const [fault, setFault] = useState('');
  const [pending, setPending] = useState(false);
  const [refresh, setRefresh] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    api<User>('/me', 'GET', undefined, controller.signal).then(setUser).catch(reason => {
      if (controller.signal.aborted) return;
      if (reason instanceof ApiError && reason.status === 401) setUser(null);
      else setFault(errorMessage(reason));
    });
    api<{ demo_enabled: boolean }>('/config', 'GET', undefined, controller.signal)
      .then(result => setDemo(result.demo_enabled)).catch(() => {});
    return () => controller.abort();
  }, [refresh]);

  useEffect(() => {
    const handler = () => { setView(readView()); setSession(undefined); };
    window.addEventListener('hashchange', handler);
    return () => window.removeEventListener('hashchange', handler);
  }, []);

  useEffect(() => {
    if (!user?.settings.onboarded || session) return;
    const controller = new AbortController();
    Promise.all([
      api<Analytics>('/analytics', 'GET', undefined, controller.signal),
      api<Plan>('/quests/today', 'GET', undefined, controller.signal),
    ]).then(([summary, quests]) => {
      setAnalytics(summary);
      setPlan(quests);
    }).catch(reason => {
      if (controller.signal.aborted) return;
      if (reason instanceof ApiError && reason.status === 401) acceptUser(null);
      else setFault(errorMessage(reason));
    });
    return () => controller.abort();
  }, [user, session, refresh]);

  function acceptUser(value: User | null) {
    setFault('');
    setUser(value);
    setPlan(undefined);
    setAnalytics(undefined);
    setSession(undefined);
    setSelected('');
  }

  async function handle(job: () => Promise<void>) {
    setPending(true);
    setFault('');
    try { await job(); }
    catch (reason) {
      if (reason instanceof ApiError && reason.status === 401) acceptUser(null);
      setFault(errorMessage(reason));
    } finally { setPending(false); }
  }

  function start(item_id: string, mode?: 'baseline' | 'delayed', game?: string) {
    void handle(async () => {
      setSession(await api<Session>(mode ? '/diagnostics' : '/sessions', 'POST', { item_id, mode, game }));
    });
  }

  function save(settings: Settings) {
    void handle(async () => {
      const updated = await api<User>('/me', 'PATCH', settings);
      if (updated.settings.subject !== user?.settings.subject) {
        setSelected('');
        setPlan(undefined);
        setAnalytics(undefined);
      }
      setUser(updated);
    });
  }

  function navigate(next: View) {
    setFault('');
    setSession(undefined);
    setView(next);
    location.hash = next;
  }

  if (user === undefined) return <div className="auth-page"><div className="card auth-card"><Brand />
    {fault ? <><p role="alert">{fault}</p><button className="primary" onClick={() => { setFault(''); setRefresh(value => value + 1); }}>Try again</button></>
      : <p role="status">Opening RecallQuest…</p>}</div></div>;
  if (!user) return <Auth demo={demo} onLogin={acceptUser} />;
  if (!user.settings.onboarded) return <div className="auth-page"><div className="card auth-card wide"><Brand />
    <h1>Make RecallQuest yours</h1><p>Set the amount of time you want to study and how you’d like to practice.</p>
    {fault && <p className="error" role="alert">{fault}</p>}
    <SettingsForm settings={user.settings} pending={pending} save={save} onboarding />
  </div></div>;

  return <div className={`shell${user.settings.contrast ? ' high-contrast' : ''}${user.settings.reduced_motion ? ' reduced-motion' : ''}`}>
    <a className="skip-link" href="#main-content" onClick={event => { event.preventDefault(); document.getElementById('main-content')?.focus(); }}>Skip to content</a>
    <aside className="sidebar">
      <Brand />
      <div className="workspace-label">STUDY WORKSPACE</div>
      <nav aria-label="Study navigation">{navigation.map(({ id, label, icon: Icon }) =>
        <a key={id} href={`#${id}`} aria-current={view === id ? 'page' : undefined}
          onClick={event => { event.preventDefault(); navigate(id); }}><Icon size={19} /><span>{label}</span></a>)}</nav>
      <div className="sidebar-footer"><span className="avatar">{user.name[0].toUpperCase()}</span><div><strong>{user.name}</strong>
        <span>{user.synthetic ? 'Synthetic demo' : 'Learner'}</span></div>
        <button className="icon-button logout" aria-label="Sign out" onClick={() => void handle(async () => {
          await api('/auth/logout', 'POST'); acceptUser(null);
        })}><LogOut size={17} /></button></div>
    </aside>
    <div className="workspace">
      <div className="topbar"><span><span className="status-dot" /> {subjectNames[user.settings.subject]}</span>
        <span className="top-tag"><Sparkles size={15} /> {user.synthetic ? 'Demo profile' : 'Adaptive study'}</span></div>
      <main id="main-content" tabIndex={-1} className="main">
        {fault && <div className="error" role="alert">{fault} <button className="quiet" onClick={() => {
          setFault(''); setRefresh(value => value + 1);
        }}>Refresh</button></div>}
        <Suspense fallback={<div className="card padded" role="status">Opening this view…</div>}>
        {session ? <Arena key={session.id} session={session} showTimer={user.settings.show_timer} close={() => setSession(undefined)}
          baseline={analytics?.baseline_available && plan && plan.budget - plan.spent >= 3 ? () => start(session.item_id, 'baseline') : undefined} /> :
          view === 'settings' ? <><Heading title="Settings" description="Adjust your study plan and accessibility preferences." />
            <div className="card padded"><SettingsForm settings={user.settings} pending={pending} save={save} /></div>
            <div className="card padded privacy"><h2>Privacy</h2><p>Deleting your account removes your profile, sessions, learning history and rewards.</p>
              {user.synthetic ? <p>This shared synthetic profile is restored by the demo seed.</p> :
                <button className="danger" type="button" disabled={pending} onClick={() => {
                  if (window.confirm('Permanently delete your RecallQuest account and learning history?')) void handle(async () => {
                    await api('/me', 'DELETE'); acceptUser(null);
                  });
                }}>Delete account</button>}</div></> :
          !analytics || !plan ? <div className="card padded" role="status">{fault ? 'Study data is unavailable.' : 'Loading your study plan…'}</div> :
          view === 'today' ? <Dashboard user={user} analytics={analytics} plan={plan} start={(item, game) => start(item, undefined, game)} pending={pending}
            setBudget={budget => save({ ...user.settings, budget })} /> :
          view === 'progress' ? <Progress analytics={analytics} /> :
          <Memory mode={view} topics={analytics.topics} itemId={selected} selectItem={setSelected}
            openLab={item => { setSelected(item); navigate('lab'); }} diagnose={item => start(item, 'delayed')} />}
        </Suspense>
      </main>
    </div>
  </div>;
}

export function Heading({ title, description, children }: { title: string; description: string; children?: ReactNode }) {
  return <header className="page-heading"><h1>{title}</h1><p>{description}</p>{children}</header>;
}

function SettingsForm({ settings, pending, save, onboarding }: {
  settings: Settings; pending: boolean; save: (settings: Settings) => void; onboarding?: boolean;
}) {
  const [draft, setDraft] = useState(settings);
  const [saved, setSaved] = useState(false);
  useEffect(() => { setDraft(settings); setSaved(false); }, [settings]);
  return <form className="settings-form" onSubmit={event => {
    event.preventDefault(); setSaved(true); save({ ...draft, onboarded: true });
  }}>
    <div className="settings-grid">
      <label className="field">Subject
        <select aria-label="Subject" value={draft.subject}
          onChange={event => setDraft({ ...draft, subject: event.target.value as Subject })}>
          {Object.entries(subjectNames).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
        </select>
      </label>
      <label className="field">Learning goal<select value={draft.goal} onChange={event => setDraft({ ...draft, goal: event.target.value })}>
        <option>Strengthen fundamentals</option><option>Build a daily habit</option><option>Prepare for an exam</option></select></label>
      <label className="field">Game theme<select value={draft.theme ?? ''} onChange={event => setDraft({ ...draft, theme: event.target.value })}>
        {[['', 'No theme'], ['football', 'Football'], ['cricket', 'Cricket'], ['space', 'Space missions'], ['cooking', 'Cooking'],
          ['music', 'Music'], ['gaming', 'Gaming']].map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label className="field">Daily budget (minutes)<input type="number" min={2} max={60} required value={draft.budget || ''}
        onChange={event => setDraft({ ...draft, budget: Number(event.target.value) })} /></label>
    </div>
    <fieldset className="toggles"><legend>Accessibility</legend>
      {(['reduced_motion', 'show_timer', 'contrast'] as const).map((key, index) => <label key={key}>
        <input type="checkbox" checked={draft[key]} onChange={event => setDraft({ ...draft, [key]: event.target.checked })} />
        {['Reduce motion', 'Show optional practice timer', 'Increase contrast'][index]}</label>)}
    </fieldset>
    <button className="primary" disabled={pending}>{pending ? 'Saving…' : onboarding ? 'Open study plan' : 'Save settings'} <ArrowRight size={17} /></button>
    <span className="sr-only" aria-live="polite">{saved && pending ? 'Saving settings' : ''}</span>
  </form>;
}

function Auth({ demo, onLogin }: { demo: boolean; onLogin: (user: User) => void }) {
  const [register, setRegister] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function authenticate(endpoint: string, payload: object) {
    setBusy(true);
    setError('');
    try { onLogin(await api<User>(endpoint, 'POST', payload)); location.hash = 'today'; }
    catch (reason) { setError(errorMessage(reason)); }
    finally { setBusy(false); }
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void authenticate(register ? '/auth/register' : '/auth/login', Object.fromEntries(new FormData(event.currentTarget)));
  }
  return <div className="auth-page">
    <div className="card auth-card"><Brand />
      <h1>{register ? 'Create an account' : 'Welcome to RecallQuest'}</h1>
      <p>Practice Python fundamentals and data structures and algorithms with short, adaptive quests.</p>
      {error && <p className="error" role="alert">{error}</p>}
      <form onSubmit={submit} className="auth-form">
        {register && <label className="field">Name<input name="name" required maxLength={60} autoComplete="name" /></label>}
        <label className="field">Email<input name="email" type="email" required maxLength={254} autoComplete="username" /></label>
        <label className="field">Password<input name="password" type="password" minLength={8} maxLength={128} required
          autoComplete={register ? 'new-password' : 'current-password'} /></label>
        <button className="primary" disabled={busy}>{busy ? 'Please wait…' : register ? 'Create account' : 'Sign in'} <ArrowRight size={17} /></button>
      </form>
      <button className="quiet" onClick={() => { setRegister(!register); setError(''); }}>
        {register ? 'Already have an account? Sign in' : 'New here? Create an account'}</button>
      {demo && <div className="demo-login"><p>Explore two synthetic learning histories.</p>
        <div className="form-actions">{['Maya', 'Dev'].map(name => <button key={name} className="secondary" disabled={busy}
          onClick={() => void authenticate('/auth/login', { email: name.toLowerCase() + '@recallquest.test', password: 'recallquest-demo' })}>
          {name} · Demo</button>)}</div></div>}
    </div>
  </div>;
}
