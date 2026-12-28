import { createContext, useContext, useEffect, useState } from 'react'
import { useIsStreaming } from '@openuidev/react-lang'
import { ArrowRight, Check, X } from 'lucide-react'
import AIApproval from './components/smoothui/ai-approval'
import AITaskList, { type AITask } from './components/smoothui/ai-task-list'
import { Button } from './components/button'
import { buildLibrary } from './chat-schema'
import { Decision, Issues, checkSummary } from './workspace'
import { keyHeaders } from './keys'
import { alias, api, label, repoLabel, type Run } from './types'

export type ChatHost = {
  runs: Run[]; sprite: boolean; hosted?: boolean; needFly?: () => void; create: (data: object) => Promise<Run>; open: (run: Run) => void
  applyPolicy: (policy: string) => void; ask: (question: string) => void
}
export const ChatContext = createContext<ChatHost | null>(null)
const useHost = () => useContext(ChatContext)!

function useRun(id: string) {
  return useHost().runs.find(run => run.id === id)
}

function Missing() {
  // References are incomplete while the answer is still arriving.
  return useIsStreaming() ? null : <div className="chat-card"><p>The assistant referred to a run that doesn’t exist. Nothing is shown.</p></div>
}

const steps: [string, RegExp][] = [
  ['Look up the repository', /Provisioning/], ['Start a temporary Sprite', /^\$ git init/], ['Download dependency files', /^Found \d+ dependency/],
  ['Check known vulnerabilities', /advisory matches/], ['Check secrets, settings and code', /^Checks finished/], ['Delete the Sprite', /Temporary workspace removed/]
]
const stages = ['Discovery', 'Baseline', 'Remediation', 'Verification', 'Evaluation']

function Progress({ run }: { run: Run }) {
  const { open } = useHost()
  const finished = run.status !== 'running'
  const failed = finished && !['complete', 'scanned'].includes(run.status)
  const scan = run.request.repo !== 'demo'
  const wanted = run.request.checks ? steps : steps.filter(s => !s[0].startsWith('Check secrets'))
  const reached = scan ? wanted.map(([, test]) => run.events.some(e => test.test(e.message)))
    : stages.map((_, i) => finished && !failed || run.events.some(e => stages.indexOf(e.stage) > i))
  const current = reached.lastIndexOf(true) + 1
  const tasks: AITask[] = (scan ? wanted.map(s => s[0]) : stages).map((name, i) => ({
    id: name, label: name, status: i < current ? 'done' : i > current ? 'pending' : failed ? 'failed' : finished ? 'done' : 'running'
  }))
  return <><AITaskList label={(scan ? 'Scan of ' : 'Demo on ') + repoLabel(run)} tasks={tasks} />
    {finished ? <RunCard run={run} /> : <button className="chat-link" onClick={() => open(run)}>Watch the full log <ArrowRight size={14} /></button>}</>
}

function RunCard({ run }: { run: Run }) {
  const { open, ask } = useHost()
  const scan = run.baseline.scan
  const count = (names: string[]) => scan?.findings.filter(f => names.includes(f.severity)).length
  const gaps = (scan?.skipped?.length || 0) + (scan?.files?.reduce((sum, f) => sum + f.unversioned, 0) || 0)
  return <div className="chat-card">
    <div className="chat-card-head"><strong>{repoLabel(run)}</strong><Decision value={run.decision || run.status[0].toUpperCase() + run.status.slice(1)} /></div>
    {run.error && <p className="red">{run.error}</p>}
    {scan && <dl><div><dt>Packages</dt><dd>{scan.dependencies.length}</dd></div><div><dt>Advisories</dt><dd>{scan.findings.length}</dd></div>
      <div><dt>Critical</dt><dd>{count(['CRITICAL'])}</dd></div><div><dt>High</dt><dd>{count(['HIGH'])}</dd></div></dl>}
    {scan?.files?.length === 0 ? <p className="amber">Nothing was checked. No readable dependency files were found.</p>
      : gaps > 0 && <p className="amber">{gaps} file(s) or package(s) could not be checked.</p>}
    {run.baseline.checks?.map(c => <p key={c.tool}>{c.area}: {checkSummary(c)}</p>)}
    <div className="actions"><Button onClick={() => open(run)}>Open report</Button>
      {!!scan?.findings.length && <Button onClick={() => ask(`Which findings in the latest ${repoLabel(run)} run matter most?`)}>Summarize</Button>}</div>
  </div>
}

export const library = buildLibrary({
  Text: ({ props }) => <div className="chat-text">{(props.content || '').split(/\n{2,}/).map((p, i) => <p key={i}>{p.replaceAll('**', '')}</p>)}</div>,
  RunResult: ({ props }) => { const run = useRun(props.run_id); return run ? <RunCard run={run} /> : <Missing /> },
  Findings: ({ props }) => {
    const run = useRun(props.run_id)
    const { open } = useHost()
    if (!run) return <Missing />
    const all = run.baseline.scan?.findings || []
    const rows = [...new Set(props.advisory_ids || [])].slice(0, 8).flatMap(id => all.find(f => f.id === id || f.aliases.includes(id)) || [])
    return <div className="chat-card"><div className="chat-card-head"><strong>{repoLabel(run)}</strong><small>{rows.length} of {all.length} advisories</small></div>
      {rows.length ? <div className="scroll"><table className="chat-findings"><thead><tr><th>Advisory</th><th>Severity</th><th>Package</th><th>Fixed in</th></tr></thead><tbody>
        {rows.map(f => <tr key={f.id}><td><a href={f.url} target="_blank" rel="noreferrer">{alias(f)}</a><small>{f.summary}</small></td>
          <td className={['CRITICAL', 'HIGH'].includes(f.severity) ? 'red' : 'amber'}>{f.severity[0] + f.severity.slice(1).toLowerCase()}</td>
          <td className="mono">{f.name} {f.version}</td><td><span className="chat-inline-label">Fixed in </span>{f.fixes.join(', ') || 'no version listed'}</td></tr>)}</tbody></table></div>
        : <p>No matching advisories in this run.</p>}
      <button className="chat-link" onClick={() => open(run)}>See every advisory <ArrowRight size={14} /></button></div>
  },
  Issues: ({ props }) => {
    const run = useRun(props.run_id)
    const { open } = useHost()
    if (!run) return <Missing />
    const checks = run.baseline.checks?.filter(c => props.area === 'All' || c.area === props.area) || []
    return <div className="chat-card"><div className="chat-card-head"><strong>{repoLabel(run)}</strong><small>For information only</small></div>
      {checks.map(c => <Issues key={c.tool} check={c} limit={6} />)}
      {!checks.length && <p className="amber">These checks were not run for this investigation.</p>}
      <button className="chat-link" onClick={() => open(run)}>Open the scan <ArrowRight size={14} /></button></div>
  },
  Comparison: ({ props }) => {
    const run = useRun(props.run_id)
    const { open } = useHost()
    if (!run) return <Missing />
    if (!run.candidates.length) return <RunCard run={run} />
    return <div className="chat-card"><div className="chat-card-head"><strong>{repoLabel(run)}</strong><small>Decided by fixed rules</small></div>
      <div className="chat-candidates">{run.candidates.map((c, i) => {
        const tests = c.governance?.tests
        const mark = (ok?: boolean) => ok ? <Check size={14} className="green" /> : <X size={14} className="red" />
        return <section key={i}><h4>{label(c)}</h4>
          <ul><li>{mark(!c.remaining?.length && !!c.fixed)}{c.fixed?.length ?? 0} fixed, {c.remaining?.length ?? '?'} remaining</li>
            <li>{mark(c.build === 'pass' && c.test === 'pass')}Build and tests {c.build === 'pass' && c.test === 'pass' ? 'passed' : 'did not pass'}</li>
            <li>{mark(c.governance?.passed)}{tests ? `${tests.filter(t => t.passed).length} of ${tests.length} policies passed` : 'Policies not tested'}</li></ul>
          <Decision value={c.decision} /></section>
      })}</div>
      <button className="chat-link" onClick={() => open(run)}>Open the evidence <ArrowRight size={14} /></button></div>
  },
  PolicyDraft: ({ props }) => {
    const { applyPolicy } = useHost()
    const streaming = useIsStreaming()
    const [state, setState] = useState<'checking' | 'valid' | 'applied' | 'discarded' | 'invalid'>('checking')
    const [error, setError] = useState('')
    const actions = props.actions || [], expected = props.expected || []
    const yaml = 'agent: repository-assistant\npolicies:\n' + actions.map((action, i) =>
      `  - id: rule-${i + 1}\n    action: ${JSON.stringify(action)}\n    expected: ${JSON.stringify(expected[i] ?? '')}\n    effect: none\n`).join('')
    useEffect(() => {
      if (streaming) return
      if (actions.length !== expected.length) { setState('invalid'); setError('Every action needs one expected decision.'); return }
      let current = true
      api('policy', { policy: yaml }, keyHeaders('ai')).then(() => current && setState('valid'), e => { if (current) { setState('invalid'); setError(e.message) } })
      return () => { current = false }
    }, [yaml, streaming])
    return <div className="chat-card"><div className="chat-card-head"><strong>Policy draft</strong><small>Not applied until you choose</small></div>
      <div className="scroll"><table><thead><tr><th>Action</th><th>Expected</th></tr></thead><tbody>{actions.map((action, i) =>
        <tr key={i}><td className="mono">{action}</td><td>{expected[i]?.replace('_', ' ')}</td></tr>)}</tbody></table></div>
      {state === 'valid' && <><p>This replaces the current policy for new runs in this session. The bundled demo needs its original actions to pass.</p>
        <div className="actions"><Button className="primary" onClick={() => { applyPolicy(yaml); setState('applied') }}>Apply</Button><Button onClick={() => setState('discarded')}>Discard</Button></div></>}
      <p role="status" className={state === 'invalid' ? 'red' : ''}>{state === 'applied' ? 'Applied to new runs in this session.' : state === 'discarded' ? 'Discarded.' : state === 'invalid' ? 'This draft can’t be applied. ' + error : ''}</p></div>
  },
  SuggestedRun: ({ props }) => {
    const { create, runs, sprite, hosted, needFly } = useHost()
    const streaming = useIsStreaming()
    const [id, setId] = useState('')
    const [error, setError] = useState('')
    const demo = props.repo === 'demo'
    const run = runs.find(r => r.id === id)
    if (streaming) return null
    if (run) return <Progress run={run} />
    if (!demo && !/^[\w-]{1,39}\/[\w.-]{1,100}$/.test(props.repo || '')) return <div className="chat-card"><p>That isn’t a GitHub owner/repository name, so it can’t be scanned.</p></div>
    if (hosted && demo) return <div className="chat-card"><p>The bundled demo runs only on your own computer. Here, use the two test pull requests on Overview.</p></div>
    if (hosted && !sprite) return <div className="chat-card"><p>Scanning {props.repo} needs a Fly.io token from your account.</p><div className="actions"><Button onClick={needFly}>Add a Fly.io token</Button></div></div>
    if (!demo && !sprite) return <div className="chat-card"><p className="amber">Scanning GitHub repositories needs Fly.io Sprites. Set them up in .env first.</p></div>
    return <><AIApproval key={error} question={demo ? 'Run the bundled demo?' : `Scan ${props.repo}?`}
      options={[{ id: 'start', label: demo ? 'Run demo' : 'Start scan', detail: demo ? 'Runs on this computer' : hosted ? 'Uses a little of your Fly.io credit' : 'Uses a little Fly.io credit' }, { id: 'cancel', label: 'Not now' }]}
      onDecide={option => {
        if (option.id !== 'start') return
        create(demo ? {} : { repo: props.repo, mode: 'sprite', scan_only: true }).then(r => setId(r.id), e => setError(e.message))
      }}>{demo ? 'Tests two versions of the same update in a temporary folder.' : 'Reads the public source in a temporary Sprite. No repository code runs.'}</AIApproval>
      {error && <p className="red" role="alert">{error}</p>}</>
  }
})
