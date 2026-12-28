import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { Background, Controls, ReactFlow, type Edge, type Node } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { Activity, ArrowRight, Check, ChevronDown, ExternalLink, GitBranch, ShieldCheck, Terminal, X } from 'lucide-react'
import { TabsRoot, TabsList, TabsTab, TabsIndicator, TabsPanel } from './components/tabs'
import { Button } from './components/button'
import { RunSteps } from './steps'
import { keyHeaders } from './keys'
import { api, apiUrl, alias, date, label, repoLabel, type Candidate, type CheckResult, type Evidence, type Finding, type Run, type Scan } from './types'

const PatchBars = lazy(() => import('./charts').then(m => ({ default: m.PatchBars })))
const CheckBars = lazy(() => import('./charts').then(m => ({ default: m.CheckBars })))

function Result({ status }: { status?: string }) {
  if (!status) return <span className="muted">Pending</span>
  const Icon = status === 'pass' ? Check : X
  return <span className={'inline ' + status}><Icon size={15} />{status === 'pass' ? 'Passed' : 'Failed'}</span>
}

export function Decision({ value }: { value?: string }) {
  return <span className={'verdict ' + (value?.toLowerCase().split(' ')[0] || '')}>{value || 'Pending'}</span>
}

function Tests({ evidence }: { evidence?: Evidence }) {
  if (!evidence?.governance) return <p>Authorization evidence unavailable.</p>
  return <div className="scroll policy-results"><table><thead><tr><th>Action</th><th>Expected</th><th>Observed</th><th>Mock effects</th><th>Result</th></tr></thead>
    <tbody>{evidence.governance.tests.map(test => <tr key={test.id}>
      <td className="mono">{test.action}</td><td>{test.expected}</td><td>{test.observed}</td>
      <td>{test.effects.join(', ') || 'None'}</td><td><Result status={test.passed ? 'pass' : 'fail'} /></td>
    </tr>)}</tbody></table>
    {evidence.governance.unexpected.map(name => <p key={name} className="red">Unexpected tool {name}</p>)}
  </div>
}

function Permissions({ candidate }: { candidate?: Candidate }) {
  const diff = candidate?.permission_diff
  return <><h3>Permission and schema changes</h3>
    {!diff ? <p>Comparison unavailable.</p> : !diff.length ? <p>No tool or capability changes detected.</p> : diff.map(delta => <details open key={delta.name}>
      <summary>{delta.name}</summary>
      <div className="split"><div><small>Baseline</small><pre>{JSON.stringify(delta.before, null, 2)}</pre></div>
        <div><small>Candidate</small><pre>{JSON.stringify(delta.after, null, 2)}</pre></div></div>
    </details>)}</>
}

function Dependencies({ scan, name }: { scan: Scan; name: string }) {
  const nodes: Node[] = [{ id: 'root', position: { x: 0, y: 0 }, data: { label: name } }]
  const edges: Edge[] = []
  const packages = scan.dependencies
  const byPath = new Map(packages.map(p => [p.path, p]))
  const levels = new Map<string, number>()
  const queue = packages.filter(p => p.direct)
  queue.forEach(p => {
    levels.set(p.path, 1)
    edges.push({ id: p.path, source: 'root', target: p.path })
  })
  for (const p of queue) {
    for (const name of p.requires) {
      let path = p.path
      while (path && !byPath.has(path + '/node_modules/' + name)) path = path.replace(/node_modules\/(?:@[^/]+\/)?[^/]+\/?$/, '').replace(/\/$/, '')
      const dep = byPath.get((path ? path + '/' : '') + 'node_modules/' + name)
      if (!dep) continue
      edges.push({ id: p.path + '>' + dep.path, source: p.path, target: dep.path })
      if (!levels.has(dep.path)) { levels.set(dep.path, levels.get(p.path)! + 1); queue.push(dep) }
    }
  }
  const rows = new Map<number, number>()
  for (const p of packages) {
    const depth = levels.get(p.path) || 2
    const row = rows.get(depth) || 0
    rows.set(depth, row + 1)
    nodes.push({ id: p.path, position: { x: row * 205, y: depth * 105 }, data: { label: p.name + ' ' + p.version },
      className: scan.findings.some(f => f.path === p.path) ? 'vulnerable' : '' })
  }
  return <div className="graph"><ReactFlow nodes={nodes} edges={edges} fitView nodesDraggable={false} nodesConnectable={false}
    minZoom={0.05} maxZoom={1.2} proOptions={{ hideAttribution: true }}><Background /><Controls showInteractive={false} /></ReactFlow></div>
}

function Coverage({ scan }: { scan: Scan }) {
  return <><h3>Files checked</h3>
    {scan.files!.length ? <div className="scroll"><table><thead><tr><th>File</th><th>Language</th><th>Packages</th><th>Findings</th></tr></thead>
      <tbody>{scan.files!.map(f => <tr key={f.path}><td className="mono">{f.path}</td><td>{f.language}</td>
        <td>{f.packages}{f.unversioned > 0 && ` (${f.unversioned} without a version)`}</td><td>{f.findings}</td></tr>)}</tbody></table></div>
      : <p>No readable dependency files were found.</p>}
    {!!scan.skipped?.length && <><h3>Files not checked</h3><div className="scroll"><table><thead><tr><th>File</th><th>Reason</th></tr></thead>
      <tbody>{scan.skipped.map(f => <tr key={f.path}><td className="mono">{f.path}</td><td>{f.reason}</td></tr>)}</tbody></table></div></>}
  </>
}

function Advisory({ finding, investigate }: { finding: Finding; investigate?: (f: Finding) => void }) {
  return <div className="advisory">
    <div className="inline"><a href={finding.url} target="_blank" rel="noreferrer">{alias(finding)} <ExternalLink size={13} /></a>
      <small>{finding.severity}</small><span className="mono">{finding.name} {finding.version}</span></div>
    <p>{finding.summary}</p>
    <div className="inline"><small>{finding.direct === null ? finding.file : finding.direct ? 'Direct' : 'Transitive'} · {finding.fixes.length ? 'Fixed in ' + finding.fixes.join(', ') : 'No published fix'}</small>
      {investigate && finding.direct && finding.fixes.length > 0 && <Button onClick={() => investigate(finding)}>Verify upgrade <ArrowRight size={14} /></Button>}</div>
  </div>
}

function Logs({ run }: { run: Run }) {
  const ref = useRef<HTMLPreElement>(null)
  const [expanded, setExpanded] = useState(false)
  useEffect(() => {
    if (ref.current && run.status === 'running') ref.current.scrollTop = ref.current.scrollHeight
  }, [run.events, expanded])
  return <section className="panel terminal">
    <button aria-expanded={expanded} onClick={() => setExpanded(!expanded)}><Terminal size={17} />Execution logs <small>{run.events.length} events</small><ChevronDown size={16} /></button>
    {expanded && <pre ref={ref}>{run.events.map((e, i) => <div key={i}><span>{new Date(e.time).toLocaleTimeString()} · {e.stage}</span> {e.message}</div>)}</pre>}
  </section>
}

function Verification({ run, candidate }: { run: Run; candidate?: Candidate }) {
  const base = run.baseline
  return <><h3>Verification</h3><table><thead><tr><th>Check</th><th>Baseline</th><th>Candidate</th></tr></thead>
    <tbody><tr><td>Vulnerability findings</td><td>{base.scan?.findings.length ?? '—'}</td><td>{candidate?.scan?.findings.length ?? '—'}</td></tr>
      {(['install', 'build', 'test'] as const).map(key => <tr key={key}><td className="capitalize">{key}</td><td><Result status={base[key]} /></td><td><Result status={candidate?.[key]} /></td></tr>)}
      <tr><td>Governance</td>{[base, candidate].map((e, i) => <td key={i}>{e?.governance ? <Result status={e.governance.passed ? 'pass' : 'fail'} /> : '—'}</td>)}</tr>
    </tbody></table>
    {candidate?.changes?.map(change => <div key={change.path} className="change mono">{change.path.replace('node_modules/', '')} <span>{change.before || 'Added'}</span><ArrowRight size={14} />{change.after || 'Removed'}</div>)}
    {candidate?.governance?.tests.filter(t => !t.passed).map(t => <div key={t.id} className="error">{t.action} expected {t.expected}, observed {t.observed} with {t.effects.length} mock effect(s).</div>)}
  </>
}

export function checkSummary(c: CheckResult) {
  if (c.status === 'not_applicable') return 'nothing to check'
  if (c.status !== 'done') return 'not checked'
  return c.total ? `${c.total} finding${c.total === 1 ? '' : 's'}` : 'no findings'
}

export function Issues({ check, limit }: { check: CheckResult; limit: number }) {
  const [all, setAll] = useState(false)
  const rows = all ? check.findings : check.findings.slice(0, limit)
  return <section className="issues">
    <h3>{check.area} <small>{check.name} {check.version} · {checkSummary(check)}</small></h3>
    {check.note && <p className={check.status === 'not_applicable' ? '' : 'amber'}>{check.note}</p>}
    {check.status === 'done' && !check.total && <p>{check.tool === 'gitleaks' ? 'No known secret patterns in the current files. Older commits were not checked.' : 'No known problems in the files this tool can read.'}</p>}
    {!!rows.length && <ul>{rows.map((f, i) => <li key={i}>
      <span className={'severity ' + (['CRITICAL', 'HIGH'].includes(f.severity) ? 'red' : 'amber')}>{f.severity[0] + f.severity.slice(1).toLowerCase()}</span>
      <div><strong>{f.url ? <a href={f.url} target="_blank" rel="noreferrer">{f.title}</a> : f.title}</strong>
        <small className="mono">{f.file}{f.line ? ':' + f.line : ''}</small>{f.fix && <small>{f.fix}</small>}</div></li>)}</ul>}
    {!all && check.findings.length > limit && <Button onClick={() => setAll(true)}>Show all {check.findings.length} findings</Button>}
  </section>
}

function Checks({ run }: { run: Run }) {
  const checks = run.baseline.checks
  if (!checks) return <p>{run.request.scan_only && run.request.checks && run.status === 'running' ? 'Waiting for the other checks.' : 'Secrets, settings and code were not checked in this investigation. Start a repository scan with the extra checks ticked.'}</p>
  return <><p>These findings are for information. They do not change a release decision.</p>
    <Suspense fallback={null}><CheckBars run={run} checks={checks} /></Suspense>
    {checks.map(c => <Issues key={c.tool} check={c} limit={20} />)}
    {run.baseline.sbom !== undefined && <p><a className="button" href={apiUrl(`runs/${run.id}/sbom.json`)} download>Download SBOM</a> <small>{run.baseline.sbom} packages, CycloneDX format</small></p>}</>
}

export function Workspace({ run, index, select, investigate, compare }: {
  run: Run; index: number; select: (i: number) => void; investigate?: (f: Finding) => void; compare: () => void
}) {
  const candidate = run.candidates[index]
  const scan = candidate?.scan || run.baseline.scan
  const [showAll, setShowAll] = useState(false)
  const advisories = run.baseline.scan?.findings || []
  const unversioned = run.baseline.scan?.files?.reduce((sum, f) => sum + f.unversioned, 0) || 0
  const graph = scan && scan.dependencies.length <= 600 && scan.dependencies.some(d => d.direct)
  return <>
    <section className="panel steps-panel" aria-label="Progress"><RunSteps run={run} /></section>
    <div className="workspace">
      <aside className="panel side">
        <h3>Repository</h3><div className="inline repo"><GitBranch size={16} />{repoLabel(run)}</div>
        <small>{run.request.mode === 'local' ? 'Local development' : 'Fly.io Sprites'}</small>
        {run.baseline.commit && <small className="mono" title={run.baseline.commit}>{run.baseline.commit.slice(0, 18)}</small>}
        {run.request.pr && <a target="_blank" rel="noreferrer" href={'https://github.com/' + run.request.repo + '/pull/' + run.request.pr}>PR #{run.request.pr} <ExternalLink size={13} /></a>}
        {run.request.pr && run.github?.head && <small className="mono">Base {run.github.base?.slice(0, 7)} → head {run.github.head.slice(0, 7)}</small>}
        {run.selected && <a href={run.selected.url} target="_blank" rel="noreferrer">{alias(run.selected)} <ExternalLink size={13} /></a>}
        {run.baseline.checkpoint && <small>Checkpoint · {run.baseline.checkpoint}</small>}
      </aside>
      <div className="panel center">
        {!!run.candidates.length && <div className="candidate-select">
          <select aria-label="Candidate" value={index} onChange={e => select(Number(e.target.value))}>
            {run.candidates.map((c, i) => <option value={i} key={c.scenario}>{label(c)}</option>)}
          </select>
          <button onClick={compare}>Compare <ArrowRight size={14} /></button>
        </div>}
        <TabsRoot defaultValue="Evidence"><TabsList>{['Evidence', 'Dependencies', 'Checks', 'Governance', 'Patch'].map(tab => <TabsTab key={tab} value={tab}>{tab}</TabsTab>)}<TabsIndicator /></TabsList>
          <TabsPanel value="Evidence" animated>
            {!!run.candidates.length && <Suspense fallback={null}><PatchBars baseline={run.baseline} candidates={run.candidates} /></Suspense>}
            {candidate && <Verification run={run} candidate={candidate} />}
            <h3>Baseline advisories {run.baseline.scan && <small>{run.baseline.scan.engine}</small>}</h3>
            {!!run.baseline.scan?.skipped?.length && <p className="amber">{run.baseline.scan.skipped.length} dependency file(s) could not be checked. See Dependencies.</p>}
            {unversioned > 0 && <p className="amber">{unversioned} package(s) have no exact version in the repository, so they could not be checked.</p>}
            {(showAll ? advisories : advisories.slice(0, 100)).map(f => <Advisory key={f.id + f.path} finding={f} investigate={investigate} />)}
            {!showAll && advisories.length > 100 && <Button onClick={() => setShowAll(true)}>Show all {advisories.length} findings</Button>}
            {run.baseline.scan && !advisories.length && <p>{run.baseline.scan.files?.length === 0 ? 'Nothing was checked. This repository has no readable dependency files.' : run.baseline.scan.files ? 'No known vulnerabilities found in the files checked.' : 'No known vulnerabilities found.'}</p>}
            {!run.baseline.scan && <p>Waiting for dependency inventory.</p>}
            {candidate?.introduced?.map(f => <Advisory key={f.id + f.path} finding={f} investigate={investigate} />)}
          </TabsPanel>
          <TabsPanel value="Dependencies" animated>{scan ? <>{scan.files && <Coverage scan={scan} />}{(graph || !scan.files) && <Dependencies scan={scan} name={repoLabel(run)} />}</> : <p>Waiting for inventory.</p>}</TabsPanel>
          <TabsPanel value="Checks" animated><Checks run={run} /></TabsPanel>
          <TabsPanel value="Governance" animated><Tests evidence={candidate || run.baseline} /><Permissions candidate={candidate} /></TabsPanel>
          <TabsPanel value="Patch" animated>{candidate?.diff ? <pre className="diff">{candidate.diff.split('\n').map((line, i) => <div key={i} className={line.startsWith('+') ? 'green' : line.startsWith('-') ? 'red' : ''}>{line}</div>)}</pre> : <p>Patch evidence unavailable.</p>}</TabsPanel>
        </TabsRoot>
      </div>
      <aside className="panel side">
        <h3><ShieldCheck size={17} />Release decision</h3>
        {candidate && <Decision value={candidate.decision} />}
        {candidate?.scenario === 'simulate' && <p className="amber">The merge permission was deliberately changed in the demo configuration.</p>}
        {candidate?.reasons?.map(reason => <p key={reason}>{reason}</p>)}
        {run.error && <p className="red">{run.error}</p>}
        {candidate?.fixed && <p>{candidate.fixed.length} fixed · {candidate.remaining?.length} remaining · {candidate.introduced?.length} introduced</p>}
        {run.analysis && <><h3>AI security analysis</h3><p>{run.analysis}</p></>}
        <h3><Activity size={16} />Agent activity</h3>
        {run.events.slice(-4).reverse().map((event, i) => <p key={i} className="mono activity">{event.message}</p>)}
      </aside>
    </div>
    <Logs run={run} />
  </>
}

export function Comparison({ runs, open }: { runs: Run[]; open: (run: Run, index: number) => void }) {
  const candidates = runs.flatMap(run => run.candidates.map((c, index) => ({ run, c, index })))
  return <><div className="heading"><h1>Patch comparison</h1></div><div className="panel scroll">
    <table><thead><tr><th>Candidate</th><th>Target</th><th>Remaining</th><th>Introduced</th><th>Build</th><th>Tests</th><th>Governance</th><th>Decision</th></tr></thead>
      <tbody>{candidates.map(({ run, c, index }) => <tr className="clickable" key={run.id + index} onClick={() => open(run, index)}>
        <td><button>{label(c)}</button><small>{repoLabel(run)} · {date(run.started)}</small></td>
        <td className="mono">{c.version ? c.target + ' ' + c.version : 'PR #' + run.request.pr}</td>
        <td>{c.remaining?.length ?? '—'}</td><td>{c.introduced?.length ?? '—'}</td><td><Result status={c.build} /></td><td><Result status={c.test} /></td>
        <td>{c.governance ? c.governance.tests.filter(t => t.passed).length + '/' + c.governance.tests.length : '—'}</td><td><Decision value={c.decision} /></td>
      </tr>)}</tbody>
    </table>{!candidates.length && <div className="empty">Run an investigation to compare candidates.</div>}
  </div></>
}

export function Governance({ policy, apply, run, index }: { policy: string; apply?: (policy: string) => void; run?: Run; index: number }) {
  const [value, setValue] = useState(policy)
  const [message, setMessage] = useState('')
  const candidate = run?.candidates[index]
  async function validate() {
    try {
      const result = await api<{ rules: number }>('policy', { policy: value }, keyHeaders('fly'))
      apply?.(value)
      setMessage(result.rules + ' rules validated and applied to new runs in this session.')
    } catch (error) { setMessage(String(error)) }
  }
  return <><div className="heading"><div><h1>Governance studio</h1><p>{apply ? 'Define the approved actions for future investigations.' : 'The actions the assistant may take, and what it did when tested.'}</p></div></div>
    <div className="studio">
      <section className="panel side"><h3>Policy definition</h3>
        <textarea aria-label="YAML policy" value={value} spellCheck={false} readOnly={!apply} onChange={e => { setValue(e.target.value); setMessage('') }} />
        {apply ? <Button className="primary" onClick={validate}>Validate and apply</Button> : <p>This is the policy used for the test pull requests. Add a Fly.io token to change it for your own tests.</p>}<p role="status">{message}</p>
      </section>
      <section className="panel side"><h3>Observed behavior</h3>
        {run ? <><p>{repoLabel(run)} · {candidate ? label(candidate) : 'Baseline'}</p><small className="mono">Policy {run.policy_hash.slice(0, 16)}</small>
          <Tests evidence={candidate || run.baseline} /><Permissions candidate={candidate} />
          <details><summary>Policy used for this run</summary><pre>{run.request.policy}</pre></details>
        </> : <p>Run an investigation to inspect decisions and simulated effects.</p>}
      </section>
    </div>
  </>
}
