import { lazy, Suspense, useEffect, useRef, useState, type FormEvent } from 'react'
import { createRoot } from 'react-dom/client'
import { Activity, ArrowRight, Bug, CheckCircle2, ChevronRight, CircleDashed, CircleX, Clock3, Code2, Database, Download, GitBranch, GitCompareArrows, Info, KeyRound, LayoutGrid, LoaderCircle, MessageSquare, Moon, Play, Plus, ShieldCheck, ShieldAlert, Sun, Terminal, X } from 'lucide-react'
import { TabsRoot, TabsList, TabsTab, TabsIndicator } from './components/tabs'
import { Button } from './components/button'
import { api, apiUrl, alias, date, repoLabel, saved, type Run, type Page, type Finding, type Hosted, type Settings } from './types'
import { Workspace, Comparison, Governance } from './workspace'
import { Chat } from './chat'
import { RunSteps } from './steps'
import { KeyDialog, keyHeaders, useKeys, type KeyKind } from './keys'
import './style.css'

const nav = { Overview: LayoutGrid, Chat: MessageSquare, Investigations: Activity, Comparison: GitCompareArrows, Governance: ShieldCheck }
const pages = Object.keys(nav) as Page[]
const OverviewCharts = lazy(() => import('./charts').then(m => ({ default: m.OverviewCharts })))
type Selection = { run: Run; finding: Finding }

function Status({ run, selected }: { run: Run; selected?: string }) {
  const decision = selected || run.decision || (run.status === 'scanned' ? 'Scanned' : 'Running')
  const Icon = decision === 'APPROVE' ? CheckCircle2 : decision === 'REJECT' ? CircleX : decision === 'Running' ? LoaderCircle : CircleDashed
  return <span className={'status ' + decision.toLowerCase().split(' ')[0]}><Icon size={14} />{decision}</span>
}

function History({ runs, open, all }: { runs: Run[]; open: (run: Run) => void; all: boolean }) {
  const [filter, setFilter] = useState('All')
  const shown = runs.filter(r => filter === 'All' || filter === r.decision || filter === r.status)
  return <section>
    <div className="section-title"><h2>{all ? 'Investigation history' : 'Recent investigations'}</h2>
      <select aria-label="Filter investigations" value={filter} onChange={e => setFilter(e.target.value)}>
        <option value="All">All statuses</option><option value="running">Running</option><option value="APPROVE">Approved</option>
        <option value="REJECT">Rejected</option><option value="REVIEW REQUIRED">Review required</option><option value="scanned">Scanned</option>
      </select>
    </div>
    <div className="panel scroll">
      <table><thead><tr><th>Repository</th><th>Target</th><th>Environment</th><th>Started</th><th>Decision</th><th /></tr></thead>
        <tbody>{shown.slice(0, all ? undefined : 6).map(run => <tr key={run.id} className="clickable" onClick={() => open(run)}>
          <td><button className="repo"><GitBranch size={16} />{repoLabel(run)}</button></td>
          <td className="mono">{run.request.pr ? 'PR #' + run.request.pr : run.selected ? alias(run.selected) : 'Discovery'}</td>
          <td><span className="inline"><Terminal size={15} />{run.request.mode === 'local' ? 'Local' : 'Fly Sprite'}</span></td>
          <td>{date(run.started)}</td><td><Status run={run} /></td><td><ChevronRight size={16} /></td>
        </tr>)}</tbody>
      </table>
      {!shown.length && <div className="empty"><Clock3 size={22} />{runs.length ? 'No matching investigations' : 'Run the demo or start an investigation to see results here.'}</div>}
    </div>
  </section>
}

function TestHero({ hosted, runs, open, test }: { hosted: Hosted; runs: Run[]; open: (r: Run) => void; test: (pr: number) => Promise<void> }) {
  const [starting, setStarting] = useState(false)
  const running = runs.find(r => r.status === 'running')
  const latest = (pr: number) => runs.find(r => r.request.pr === pr && r.status === 'complete')
  return <section className="hero"><div className="hero-copy">
    <div className="eyebrow"><Code2 size={16} /> {saved ? 'Saved results' : 'Live on Fly.io'}</div>
    <h2>Two pull requests, one safe</h2>
    <p>Both fix the same vulnerable package. <strong>Pull request 1</strong> also lets the AI assistant merge code. {saved || hosted.paused ? 'Open the results to see which one passes.' : 'Test one in a temporary Fly.io Sprite. It takes less than a minute.'}</p>
    <div className="actions">
      {running ? <Button className="primary" onClick={() => open(running)}><Activity size={15} />Watch the running test</Button>
        : !saved && !hosted.paused && hosted.prs.map(pr => <Button key={pr} className={pr === 1 ? 'primary' : ''} disabled={starting}
          onClick={() => { setStarting(true); test(pr).finally(() => setStarting(false)) }}><Play size={15} fill="currentColor" />Test pull request {pr}</Button>)}
      {(saved || hosted.paused) && !running && hosted.prs.map(pr => latest(pr) && <Button key={pr} className={pr === 1 ? 'primary' : ''} onClick={() => open(latest(pr)!)}>See pull request {pr} <ArrowRight size={15} /></Button>)}
    </div>
    {hosted.paused && !running && <p role="status">{hosted.paused}</p>}
  </div></section>
}

function Overview({ runs, open, demo, policy, hosted, test }: { runs: Run[]; open: (r: Run) => void; demo: () => void; policy: () => void; hosted?: Hosted; test: (pr: number) => Promise<void> }) {
  const repos = new Map<string, Run>()
  runs.forEach(r => { if (r.baseline.scan && !repos.has(r.request.repo)) repos.set(r.request.repo, r) })
  const findings = [...repos.values()].reduce((sum, r) => sum + (r.baseline.scan?.findings.length || 0), 0)
  const failures = runs.flatMap(r => r.candidates).filter(c => c.governance?.passed === false || c.permission_diff?.length).length
  const metrics = [
    { name: 'Repositories', value: repos.size, icon: Database, color: 'purple' },
    { name: 'Baseline findings', value: findings, icon: Bug, color: 'amber' },
    { name: 'Active investigations', value: runs.filter(r => r.status === 'running').length, icon: Activity, color: 'blue' },
    { name: 'Governance regressions', value: failures, icon: ShieldAlert, color: 'red' }
  ]
  return <>
    <div className="heading"><div><h1>Security overview</h1><p>Dependency risk and AI governance across your repositories.</p></div></div>
    {hosted ? <TestHero hosted={hosted} runs={runs} open={open} test={test} /> : <section className="hero">
      <div className="hero-copy">
        <div className="eyebrow"><Code2 size={16} /> Interactive demo</div>
        <h2>Repository assistant</h2>
        <p>Patch a vulnerable dependency and test whether a simulated permission change lets the assistant merge a pull request.</p>
        <div className="actions"><Button className="primary" onClick={demo}><Play size={15} fill="currentColor" />Run demo</Button>
          <Button onClick={policy}>View policy <ArrowRight size={15} /></Button></div>
      </div>
    </section>}
    {runs[0] && <section className="panel steps-panel latest" aria-label="Latest investigation">
      <div className="steps-head"><h2>{runs[0].status === 'running' ? 'Running now' : 'Latest investigation'}</h2><span className="muted">{repoLabel(runs[0])} · {date(runs[0].started)}</span>
        <Status run={runs[0]} /><Button onClick={() => open(runs[0])}>Open <ArrowRight size={15} /></Button></div>
      <RunSteps run={runs[0]} /></section>}
    <div className="metrics panel">{metrics.map(({ name, value, icon: Icon, color }) => <div key={name}>
      <div className="metric-label"><Icon className={color} size={17} />{name}</div><strong>{value}</strong>
    </div>)}</div>
    <Suspense fallback={null}><OverviewCharts repos={[...repos.values()]} runs={runs} /></Suspense>
    <History runs={runs} open={open} all={false} />
    {repos.size > 0 && <section><div className="section-title"><h2>Repositories</h2></div>
      <div className="panel">{[...repos.values()].map(r => <button key={r.id} className="repo-row" onClick={() => open(r)}>
        <GitBranch size={17} />{repoLabel(r)}<span>{r.baseline.scan?.findings.length} findings</span><ChevronRight size={16} />
      </button>)}</div></section>}
  </>
}

function Launch({ close, start, selection, configured, hosted }: {
  close: () => void; start: (data: object) => void; selection?: Selection; configured: boolean; hosted: boolean
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [repo, setRepo] = useState(selection?.run.request.repo || (hosted ? '' : 'demo'))
  const [mode, setMode] = useState(selection?.run.request.mode || (configured ? 'sprite' : 'local'))
  const [pr, setPr] = useState('')
  const demo = repo === 'demo'
  useEffect(() => { dialog.current?.showModal() }, [])
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    start({ repo, mode, pr: pr ? Number(pr) : null, entry: data.get('entry') || null,
      version: data.get('version') || null, scan_only: !pr && !selection && !demo, checks: data.has('checks'),
      ...(selection && { advisory: selection.finding.id, package: selection.finding.name,
        commit: demo ? null : selection.run.baseline.commit }) })
  }
  return <dialog ref={dialog} onCancel={close}><form onSubmit={submit}>
    <div className="section-title"><h2>{selection ? 'Verify upgrade' : 'New investigation'}</h2><button type="button" aria-label="Close" onClick={close}><X size={20} /></button></div>
    {!selection && !hosted && <label>Source<select value={demo ? 'demo' : 'github'} onChange={e => {
      const local = e.target.value === 'demo'
      setRepo(local ? 'demo' : ''); setMode(local && !configured ? 'local' : 'sprite'); setPr('')
    }}><option value="demo">Bundled demo</option><option value="github">GitHub repository</option></select></label>}
    {!demo && <label>GitHub repository<input required value={repo} disabled={!!selection} placeholder="owner/repository" onChange={e => setRepo(e.target.value)} /></label>}
    {!hosted && <label>Execution environment<select value={mode} disabled={!demo} onChange={e => setMode(e.target.value)}>
      <option value="local">Local development</option><option value="sprite">Fly.io Sprites</option>
    </select></label>}
    {hosted && <p>The test runs in your Fly.io account. Only this page can see the result, and it is deleted after an hour.</p>}
    {mode === 'sprite' && !configured && <p className="amber">Configure the Sprite token and GitHub connector in .env first.</p>}
    {!demo && !selection && <label>Pull request number (optional)<input type="number" min={1} value={pr} onChange={e => setPr(e.target.value)} placeholder="Leave blank to scan first" /></label>}
    {!demo && !selection && !pr && <label className="tick"><input type="checkbox" name="checks" defaultChecked />Also check for secrets, unsafe settings and Python code issues</label>}
    {!demo && <label>MCP stdio entry point (optional)<input name="entry" defaultValue={selection?.run.request.entry} placeholder="dist/server.js" /></label>}
    {selection && <><p>{alias(selection.finding)} · {selection.finding.name} {selection.finding.version}</p>
      <label>Target version<input name="version" placeholder="Latest registry release" /></label></>}
    {demo && <p>The demo runs two candidates with the same npm upgrade. Only the first includes a simulated merge permission.</p>}
    <Button className="primary" type="submit" disabled={mode === 'sprite' && !configured}><Play size={15} />{!demo && !selection && !pr ? 'Scan repository' : 'Start investigation'}</Button>
  </form></dialog>
}

function App() {
  const [runs, setRuns] = useState<Run[]>([])
  const [page, setPage] = useState<Page>('Overview')
  const [id, setId] = useState('')
  const [candidate, setCandidate] = useState(0)
  const [policy, setPolicy] = useState('')
  const [configured, setConfigured] = useState(false)
  const [chat, setChat] = useState<boolean>()
  const [hosted, setHosted] = useState<Hosted>()
  const [standard, setStandard] = useState('')
  const [asking, setAsking] = useState<{ kind?: KeyKind; reason?: string; then?: () => void }>()
  const keys = useKeys()
  const visitor = !!hosted && !saved
  const [draft, setDraft] = useState('')
  const [modal, setModal] = useState<Selection | true>()
  const [error, setError] = useState('')
  const [light, setLight] = useState(localStorage.theme === 'light')
  const run = runs.find(r => r.id === id) || runs[0]
  const active = runs.filter(r => r.status === 'running').map(r => r.id).join(',')
  useEffect(() => {
    api<Run[]>('runs').then(setRuns).catch(() => setError('The results could not be loaded. Reload the page. If you run the app yourself, start the backend first.'))
  }, [])
  // Read the settings again when a run ends, because the free tests may have run out.
  useEffect(() => {
    api<Settings>('settings').then(data => { setPolicy(current => current || data.policy); setStandard(data.policy); setConfigured(data.sprite); setChat(data.chat); setHosted(data.public) }).catch(() => setError('The app is unavailable. Reload the page.'))
  }, [active])
  useEffect(() => {
    document.documentElement.dataset.theme = light ? 'light' : 'dark'
    localStorage.theme = light ? 'light' : 'dark'
  }, [light])
  useEffect(() => {
    if (!active) return
    const streams = active.split(',').map(key => {
      const source = new EventSource(apiUrl('runs/' + key + '/events'))
      source.onmessage = e => {
        const update = JSON.parse(e.data) as Run
        setRuns(prev => prev.map(r => r.id === key ? update : r))
        if (update.status !== 'running') source.close()
      }
      return source
    })
    return () => streams.forEach(s => s.close())
  }, [active])
  function open(r: Run, index = 0) {
    setId(r.id); setCandidate(index); setPage('Investigations'); window.scrollTo(0, 0)
  }
  // On the hosted copy, the two test pull requests are free. Everything else uses the visitor's token.
  async function create(data: object, free = false) {
    const created = await api<Run>('runs', { ...data, policy: free ? standard : policy }, visitor && !free ? keyHeaders('fly') : undefined)
    setRuns(prev => [created, ...prev])
    return created
  }
  async function start(data: object, free = false) {
    setModal(undefined); setError('')
    try { open(await create(data, free)) } catch (e) { setError((e as Error).message) }
  }
  function withKey(kind: KeyKind, reason: string, then: () => void) {
    if (visitor && !keys[kind]) setAsking({ kind, reason, then })
    else then()
  }
  const askAI = () => setAsking({ kind: 'ai', reason: 'Chat needs an AI key from your own account.' })
  function go(name: Page) {
    setPage(name)
    if (name === 'Chat' && visitor && !keys.ai) askAI()
  }
  const launch = (selection: Selection | true) => withKey('fly', '', () => setModal(selection))
  const visible = pages.filter(name => name !== 'Chat' || !saved)
  return <>
    <header><div className="header-inner">
      <button className="brand" onClick={() => setPage('Overview')}><span><ShieldCheck size={24} /></span>AgentPatchGate</button>
      <TabsRoot value={page} onValueChange={v => go(v as Page)} className="navigation">
        <TabsList>{visible.map(name => { const Icon = nav[name]; return <TabsTab value={name} key={name}><Icon size={16} />{name}</TabsTab> })}<TabsIndicator /></TabsList>
      </TabsRoot>
      <div className="actions head-actions">
        <small className="environment"><i />{saved ? 'Saved results' : hosted ? 'Live on Fly.io' : configured ? 'Sprites ready' : 'Local mode'}</small>
        <a href="../" className="button icon" aria-label="How it works" title="How it works"><Info size={17} /></a>
        <Button aria-label="Toggle theme" className="icon" onClick={() => setLight(!light)}>{light ? <Moon size={17} /> : <Sun size={17} />}</Button>
        {visitor && <Button aria-label={keys.ai || keys.fly ? 'Your keys' : 'Add your key'} onClick={() => setAsking({})}><KeyRound size={16} /><span className="key-button-text">{keys.ai || keys.fly ? 'Your keys' : 'Add your key'}</span></Button>}
        {!saved && <Button className="primary" onClick={() => launch(true)}><Plus size={17} />New investigation</Button>}
      </div>
    </div></header>
    <main>
      {error && <div className="error" role="alert">{error}<button aria-label="Dismiss" onClick={() => setError('')}><X size={16} /></button></div>}
      {chat !== undefined && !saved && <div hidden={page !== 'Chat'}><Chat configured={hosted ? !!keys.ai : chat} draft={draft} setDraft={setDraft} addKey={hosted && askAI}
        host={{ runs, sprite: hosted ? !!keys.fly : configured, hosted: !!hosted, needFly: () => setAsking({ kind: 'fly' }), create: data => create(data), open, applyPolicy: setPolicy }} /></div>}
      {page === 'Overview' && <Overview runs={runs} open={open} demo={() => start({})} policy={() => setPage('Governance')} hosted={hosted} test={pr => start({ repo: hosted!.repo, mode: 'sprite', pr, entry: 'server.mjs' }, true)} />}
      {page === 'Investigations' && <><div className="heading">
        <div><h1>Investigations</h1>{run && <p>{repoLabel(run)}{run.request.pr ? ' · PR #' + run.request.pr : ''} · {date(run.started)}</p>}</div>
        {run && <div className="actions"><Status run={run} selected={run.candidates[candidate]?.decision} />
          {run.status === 'running' ? (!hosted || run.private) && <Button onClick={() => api('runs/' + run.id + '/cancel', {}).catch(e => setError(String(e)))}>Cancel</Button>
            : <>{!saved && !!run.baseline.scan?.findings.length && <Button onClick={() => { setDraft(`Which findings in the latest ${repoLabel(run)} run matter most?`); go('Chat') }}><MessageSquare size={15} />Summarize</Button>}
              {['json', 'md'].map(ext => <a key={ext} className="button" href={apiUrl('runs/' + run.id + '/report.' + ext)} download><Download size={15} />{ext.toUpperCase()}</a>)}</>}
        </div>}
      </div>
      {run && <Workspace key={run.id} run={run} index={candidate} select={setCandidate} investigate={saved ? undefined : finding => launch({run, finding})} compare={() => setPage('Comparison')} />}
      <History runs={runs} open={open} all /></>}
      {page === 'Comparison' && <Comparison runs={runs} open={open} />}
      {page === 'Governance' && <Governance policy={policy} apply={saved || hosted && !keys.fly ? undefined : setPolicy} run={run} index={candidate} />}
    </main>
    {modal && <Launch selection={modal === true ? undefined : modal} close={() => setModal(undefined)} start={start} configured={configured} hosted={!!hosted} />}
    {asking && hosted && <KeyDialog providers={hosted.providers} kind={asking.kind} reason={asking.reason} close={() => setAsking(undefined)}
      connected={kind => { const next = asking.then; setAsking(undefined); if (kind === asking.kind) next?.() }} />}
  </>
}

createRoot(document.getElementById('root')!).render(<App />)
