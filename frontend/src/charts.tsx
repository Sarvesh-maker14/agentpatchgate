import { Bar, BarChart, BarXAxis, BarYAxis } from './components/smoothui/bar-chart'
import { ChartGrid, ChartLegend, ChartTooltip, type ChartColor } from './components/smoothui/chart'
import { PieCenter, PieChart, PieSlice } from './components/smoothui/pie-chart'
import { label, type Candidate, type CheckResult, type Evidence, type Run } from './types'

/* Four severity colours can't be told apart by everyone, so the charts use three groups. */
const groups = [
  { key: 'high', name: 'Critical or high', color: 'chart-1' as ChartColor },
  { key: 'moderate', name: 'Moderate', color: 'chart-2' as ChartColor },
  { key: 'low', name: 'Low or unrated', color: 'chart-3' as ChartColor }
]
type Row = { id: string; name: string; high: number; moderate: number; low: number; total: number }

function row(id: string, name: string, severities: Record<string, number>): Row {
  const high = (severities.CRITICAL || 0) + (severities.HIGH || 0)
  const moderate = (severities.MODERATE || 0) + (severities.MEDIUM || 0)
  const total = Object.values(severities).reduce((sum, n) => sum + n, 0)
  return { id, name, high, moderate, low: total - high - moderate, total }
}

function count(evidence: Evidence) {
  const severities: Record<string, number> = {}
  for (const f of evidence.scan?.findings || []) severities[f.severity] = (severities[f.severity] || 0) + 1
  return severities
}

const short = (text: string) => text.length > 15 ? text.slice(0, 14) + '…' : text

function SeverityBars({ rows, share, what }: { rows: Row[]; share?: boolean; what: string }) {
  const names = new Map(rows.map(r => [r.id, `${short(r.name)}  ${r.total.toLocaleString()}`]))
  return <>
    <ChartLegend className="chart-legend" items={groups.map(g => ({ label: g.name, color: g.color }))} />
    <BarChart data={rows} xDataKey="id" orientation="horizontal" stacked stackOffset={share ? 'expand' : 'none'} stackGap={2} barWidth={16}
      height={rows.length * 34 + 34} formatX={id => names.get(String(id)) || String(id)} margin={{ right: 16, top: 4 }}
      summary={`${what}. ${rows.map(r => `${r.name}: ${r.high} critical or high, ${r.moderate} moderate, ${r.low} low or unrated`).join('. ')}.`}>
      <ChartGrid horizontal={false} vertical />
      {groups.map(g => <Bar key={g.key} dataKey={g.key} name={g.name} color={g.color} lineCap={4} />)}
      <BarYAxis /><BarXAxis numTicks={4} formatValue={share ? value => Math.round(value * 100) + '%' : undefined} />
      <ChartTooltip showDatePill={false} />
    </BarChart>
    <details className="chart-table"><summary>View as a table</summary><div className="scroll"><table>
      <thead><tr><th>{what}</th>{groups.map(g => <th key={g.key}>{g.name}</th>)}<th>Total</th></tr></thead>
      <tbody>{rows.map(r => <tr key={r.id}><td>{r.name}</td><td>{r.high}</td><td>{r.moderate}</td><td>{r.low}</td><td>{r.total}</td></tr>)}</tbody>
    </table></div></details>
  </>
}

export function OverviewCharts({ repos, runs }: { repos: Run[]; runs: Run[] }) {
  const rows = repos.map(r => row(r.id, r.request.repo === 'demo' ? 'Bundled demo' : r.request.repo.split('/')[1], count(r.baseline)))
    .filter(r => r.total).sort((a, b) => b.total - a.total)
  const decisions = runs.flatMap(r => r.candidates).flatMap(c => c.decision || [])
  const slices = [
    { label: 'Approved', value: decisions.filter(d => d === 'APPROVE').length, color: 'positive' as const },
    { label: 'Review required', value: decisions.filter(d => d === 'REVIEW REQUIRED').length, color: 'comparison' as const },
    { label: 'Rejected', value: decisions.filter(d => d === 'REJECT').length, color: 'negative' as const, pattern: 'diagonal-up' as const }
  ].filter(s => s.value)
  if (!rows.length && !slices.length) return null
  return <div className={'charts' + (rows.length && slices.length ? '' : ' single')}>
    {!!rows.length && <section className="panel chart"><h2>Severity by repository</h2>
      <p>Known vulnerabilities in each repository’s latest scan{rows.length > 8 && ', 8 largest'}. The number is the total.</p>
      <SeverityBars rows={rows.slice(0, 8)} share what="Repository" /></section>}
    {!!slices.length && <section className="panel chart"><h2>Release decisions</h2>
      <p>Every patch tested so far, including demo runs.</p>
      <PieChart className="chart-donut" data={slices} height={210} innerRadius={66} padAngle={.03} cornerRadius={3} hoverOffset={5}
        summary={slices.map(s => `${s.label}: ${s.value}`).join(', ')}>
        {slices.map((s, i) => <PieSlice key={s.label} index={i} hoverEffect="grow" />)}<PieCenter defaultLabel="Patches" />
      </PieChart>
      <ul className="chart-values">{slices.map(s => <li key={s.label}><i className={s.color} />{s.label}<strong>{s.value}</strong></li>)}</ul></section>}
  </div>
}

export function CheckBars({ run, checks }: { run: Run; checks: CheckResult[] }) {
  const rows = [
    ...(run.baseline.scan ? [row('osv', 'Dependencies', count(run.baseline))] : []),
    ...checks.filter(c => c.status === 'done').map(c => row(c.tool, { gitleaks: 'Secrets', trivy: 'Settings', bandit: 'Python code' }[c.tool] || c.area, c.severities))
  ].filter(r => r.total)
  return rows.length ? <section className="chart-inline"><h3>Findings by check</h3><SeverityBars rows={rows} what="Check" /></section> : null
}

/* Before and after for each patch: fewer vulnerabilities is better, and every policy should still pass. */
export function PatchBars({ baseline, candidates }: { baseline: Evidence; candidates: Candidate[] }) {
  const all = [{ name: 'Before', e: baseline }, ...candidates.map(c => ({ name: { simulate: 'Simulated', corrected: 'Corrected' }[c.scenario] || label(c), e: c as Evidence }))]
  const found = all.filter(x => x.e.scan).map(x => ({ name: x.name, value: x.e.scan!.findings.length }))
  const policies = all.filter(x => x.e.governance?.tests.length).map(x => {
    const tests = x.e.governance!.tests
    const passed = tests.filter(t => t.passed).length
    return { name: x.name, value: passed, total: tests.length, color: passed < tests.length ? 'negative' : 'positive' }
  })
  if (found.length < 2) return null
  const total = Math.max(0, ...policies.map(p => p.total))
  const shared = { height: 170, barWidth: 44, margin: { left: 8, right: 8, top: 22 } }
  return <div className="split patch-charts">
    <section><h3>Known vulnerabilities</h3><BarChart {...shared} data={found} summary={found.map(f => `${f.name}: ${f.value}`).join(', ')}>
      <Bar dataKey="value" name="Vulnerabilities" color="chart-1" /><BarXAxis showAllLabels tickerHalfWidth={0} /><ChartTooltip showDatePill={false} /></BarChart>
      <Values rows={found.map(f => String(f.value))} /></section>
    {!!policies.length && <section><h3>Permission policies passed</h3><BarChart {...shared} data={policies} yDomain={[0, total]} summary={policies.map(p => `${p.name}: ${p.value} of ${p.total}`).join(', ')}>
      <Bar dataKey="value" name="Policies passed" color="positive" colorKey="color" /><BarXAxis showAllLabels tickerHalfWidth={0} /><ChartTooltip showDatePill={false} /></BarChart>
      <Values rows={policies.map(p => `${p.value} of ${p.total}`)} /></section>}
  </div>
}

/* Direct labels sit under each column, so a zero is as readable as a tall bar. */
function Values({ rows }: { rows: string[] }) {
  return <div className="column-values" aria-hidden style={{ gridTemplateColumns: `repeat(${rows.length}, 1fr)` }}>{rows.map((r, i) => <strong key={i}>{r}</strong>)}</div>
}
