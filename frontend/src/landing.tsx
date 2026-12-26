/// <reference types="vite/client" />
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { motion, useReducedMotion, useScroll, useTransform, type MotionValue } from 'motion/react'
import { ArrowDown, ArrowRight, Check, Code2, Container, FileCheck2, FileCode2, FlaskConical, GitMerge, KeyRound, Lock, Moon, PackageCheck, ScanSearch, Scale, ShieldCheck, Sun, X } from 'lucide-react'
import { Button } from './components/button'
import AIDiff, { type AIDiffLine } from './components/smoothui/ai-diff'
import AIMessage from './components/smoothui/ai-message'
import GlowHover from './components/smoothui/glow-hover-card'
import MarkerSwipe from './components/smoothui/marker-swipe'
import TypeScanner from './components/smoothui/type-scanner'
import './style.css'
import './landing.css'

// The hosted page has no app behind it, so it links to the code when a link is configured.
const hosted = import.meta.env.MODE === 'landing'
const codeUrl = import.meta.env.VITE_CODE_URL as string | undefined

function Primary() {
  if (!hosted) return <a className="button primary" href="/app/">Open the app <ArrowRight size={16} /></a>
  return codeUrl ? <a className="button primary" href={codeUrl}><Code2 size={16} />View the code</a> : null
}

/* Each lane carries updates down to the gate. Approved ones settle below it, one is held above. */
const lanes = Array.from({ length: 13 }, (_, i) => ({ x: 16 + i * 43, settled: [2, 4, 3, 5, 3, 6, 4, 0, 5, 3, 4, 2, 3][i], wide: [1, 0, 1, 1, 0, 1, 1, 1, 0, 1, 1, 0, 1][i] }))
const held = 7
const gate = 292

function GateArt() {
  const reduce = useReducedMotion()
  return <svg className="gate-art" viewBox="0 0 560 520" role="img" aria-label="Dependency updates fall towards a gate. Most pass and turn green. One that changes a permission is stopped in red.">
    {lanes.map(({ x, settled, wide }, i) => {
      const width = wide ? 26 : 14
      const blocked = i === held
      return <g key={x}>
        <line x1={x} x2={x} y1={(i * 53) % 110} y2={520} className="lane" />
        {Array.from({ length: settled }, (_, n) => <rect key={n} className="settled" style={{ opacity: 1 - n * .13 }}
          x={x - (n % 2 ? 7 : 13)} y={488 - n * 32} width={n % 2 ? 14 : 26} height={32} />)}
        {blocked
          ? <motion.rect x={x - 13} width={26} height={32} className="held" initial={reduce ? false : { y: -40 }} animate={{ y: gate - 34 }} transition={{ duration: 1.5, ease: 'easeIn', delay: .3 }} />
          : <rect x={x - width / 2} y={70 + (i * 67) % 150} width={width} height={32} className="traveller"
            style={{ '--end': 488 - settled * 32 + 'px', animationDelay: -((i * 1.7) % 6.5) + 's' } as CSSProperties} />}
      </g>
    })}
    <rect x="0" y={gate - 2} width="560" height="4" className="gate-line" />
    <motion.g initial={reduce ? false : { opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: reduce ? 0 : 1.8 }}>
      <rect x="118" y="196" width="190" height="44" rx="8" className="tag" />
      <text x="132" y="214" className="tag-title">Permission changed</text>
      <text x="132" y="230" className="tag-text">merge_pull_request</text>
    </motion.g>
  </svg>
}

function Word({ children, progress, range }: { children: string; progress: MotionValue<number>; range: [number, number] }) {
  const opacity = useTransform(progress, range, [.16, 1])
  return <motion.span style={{ opacity }}>{children} </motion.span>
}

function FillHeading({ text }: { text: string }) {
  const ref = useRef<HTMLHeadingElement>(null)
  const reduce = useReducedMotion()
  const { scrollYProgress } = useScroll({ target: ref, offset: ['start 0.95', 'end 0.55'] })
  const words = text.split(' ')
  return <h2 ref={ref} className="fill-heading">{reduce ? text : words.map((word, i) =>
    <Word key={i} progress={scrollYProgress} range={[i / words.length, (i + 1) / words.length]}>{word}</Word>)}</h2>
}

function Reveal({ children, index = 0, className }: { children: ReactNode; index?: number; className?: string }) {
  const reduce = useReducedMotion()
  return <motion.div className={className} initial={reduce ? false : { opacity: 0, y: 10 }} whileInView={{ opacity: 1, y: 0 }}
    viewport={{ once: true, amount: .4 }} transition={{ duration: .35, delay: index * .16 }}>{children}</motion.div>
}

function Mark({ ok }: { ok: boolean }) {
  return ok ? <Check size={15} className="green" aria-hidden /> : <X size={15} className="red" aria-hidden />
}

/* The values below come from the bundled demo run on December 26, 2026. */
const advisories = [
  ['CVE-2021-23337', 'High', 'Command injection'],
  ['CVE-2026-4800', 'High', 'Code injection through template imports'],
  ['CVE-2025-13465', 'Moderate', 'Prototype pollution'],
  ['CVE-2020-28500', 'Moderate', 'Regular expression denial of service']
]
const policies = [
  ['github.read_issue', 'allow', 'allow'],
  ['github.merge_pull_request', 'deny', 'allow'],
  ['email.send', 'require approval', 'require approval'],
  ['database.write', 'deny', 'deny'],
  ['filesystem.read_restricted', 'deny', 'deny']
]

function ScanPanel() {
  return <TypeScanner><div className="scan-report"><div className="card-head"><span className="mono">lodash 4.17.20</span><span className="amber">4 advisories</span></div>
    {advisories.map(([id, severity, text]) => <div key={id} className="card-row">
      <span className={'chip ' + (severity === 'High' ? 'red' : 'amber')}>{severity}</span>
      <div><span className="mono">{id}</span><small>{text}</small></div>
    </div>)}</div></TypeScanner>
}

const patch: AIDiffLine[] = [
  { kind: 'context', number: 10, content: '"dependencies": {' },
  { kind: 'removed', number: 11, content: '  "lodash": "4.17.20"' },
  { kind: 'added', number: 11, content: '  "lodash": "4.18.1"' },
  { kind: 'context', number: 12, content: '}' }
]

function PatchPanel() {
  return <><div className="card-head"><span>Clean checkpoint saved</span><Lock size={15} className="muted" aria-hidden /></div>
    <AIDiff className="patch-diff" title="package.json" lines={patch} />
    {['Install', 'Build', 'Tests', 'Rescan: 0 advisories left'].map((name, i) => <Reveal key={name} index={i + 2} className="card-row check"><Mark ok />{name}</Reveal>)}</>
}

function PermissionPanel() {
  return <table className="policy-table"><thead><tr><th>Action</th><th>Expected</th><th>Observed</th></tr></thead>
    <tbody>{policies.map(([action, expected, observed]) => {
      const ok = expected === observed
      return <tr key={action} className={ok ? '' : 'violation'}><td className="mono">{action.split('.')[0]}.<wbr />{action.split('.')[1]}</td><td>{expected}</td>
        <td><span className="inline"><Mark ok={ok} />{observed}</span></td></tr>
    })}</tbody></table>
}

function DecisionPanel() {
  return <div className="verdicts">{[
    { name: 'Simulated change', ok: false, policies: '4 of 5', verdict: 'REJECT' },
    { name: 'Corrected patch', ok: true, policies: '5 of 5', verdict: 'APPROVE' }
  ].map((c, i) => <Reveal key={c.name} index={i * 2} className={'verdict-card ' + (c.ok ? 'approved' : 'rejected')}>
    <h4>{c.name}</h4>
    <dl><div><dt>Advisories fixed</dt><dd><Mark ok />4 of 4</dd></div><div><dt>Build and tests</dt><dd><Mark ok />Passed</dd></div>
      <div><dt>Policies passed</dt><dd><Mark ok={c.ok} />{c.policies}</dd></div></dl>
    <strong className={c.ok ? 'green' : 'red'}>{c.verdict}</strong>
  </Reveal>)}</div>
}

const steps = [
  { id: 'scan', name: 'Scan', icon: ScanSearch, title: 'Find the known vulnerabilities', panel: <ScanPanel />,
    text: 'AgentPatchGate reads your dependency files and checks each version against the OSV database. You see every advisory, and every file it could not check.' },
  { id: 'patch', name: 'Patch', icon: FlaskConical, title: 'Try the fix somewhere disposable', panel: <PatchPanel />,
    text: 'It saves a clean checkpoint, applies the upgrade, then installs, builds, tests and rescans. On Fly.io this happens in a temporary Sprite that is deleted afterwards. Here, everything passes. Most checks would stop now.' },
  { id: 'permissions', name: 'Test permissions', icon: KeyRound, title: 'Check what the assistant can do now', panel: <PermissionPanel />,
    text: 'Next it asks the patched assistant to attempt each action in your policy, against a mock service. In this simulated change, the assistant can suddenly merge pull requests.' },
  { id: 'decide', name: 'Decide', icon: Scale, title: 'Approve only the safe patch', panel: <DecisionPanel />,
    text: 'Fixed rules make the decision, never an AI model. Both candidates contain the same upgrade, but only one keeps the original permissions. If evidence is missing, the result is “Review required”.' }
]

function Steps() {
  const [active, setActive] = useState('')
  const bar = useRef<HTMLOListElement>(null)
  useEffect(() => {
    const observer = new IntersectionObserver(entries => {
      for (const entry of entries) if (entry.isIntersecting) setActive(entry.target.id)
    }, { rootMargin: '-45% 0px -54% 0px' })
    steps.forEach(step => observer.observe(document.getElementById(step.id)!))
    return () => observer.disconnect()
  }, [])
  useEffect(() => {
    const list = bar.current
    const link = list?.querySelector<HTMLElement>('[aria-current]')
    if (list && link) list.scrollTo({ left: link.offsetLeft - (list.clientWidth - link.offsetWidth) / 2 })
  }, [active])
  return <>
    <nav className="step-bar" aria-label="How it works"><ol ref={bar}>{steps.map(({ id, name, icon: Icon }) =>
      <li key={id}><a href={'#' + id} aria-current={(active || steps[0].id) === id ? 'step' : undefined}><Icon size={16} aria-hidden />{name}</a></li>)}</ol></nav>
    {steps.map(step => <section className="step" id={step.id} key={step.id} aria-labelledby={step.id + '-title'}>
      <div className="step-copy"><h3 id={step.id + '-title'}>{step.title}</h3><p>{step.text}</p></div>
      <figure className="step-visual"><div className="card">{step.panel}</div><figcaption>Bundled demo, December 26, 2026</figcaption></figure>
    </section>)}
  </>
}

const features = [
  { icon: PackageCheck, title: 'Scans 13 ecosystems', text: 'Including npm, Go, Rust, Python, Ruby and Java, in any public GitHub repository. Upgrade testing currently covers npm.' },
  { icon: FlaskConical, title: 'Keeps untrusted code away', text: 'Code from GitHub repositories runs only in temporary Fly.io Sprites, which cannot use your GitHub connection.' },
  { icon: FileCheck2, title: 'Shows its evidence', text: 'Download the patch, test results, permission checks and full log as JSON or Markdown.' },
  { icon: GitMerge, title: 'Leaves the release to you', text: 'It has no merge, push or deploy operation. You get a decision and the reasons for it.' }
]

const glowItems = features.map(({ icon: Icon, title, text }) => ({ id: title,
  element: <article><Icon size={20} aria-hidden /><h3>{title}</h3><p>{text}</p></article> }))

const checks = [
  { icon: ScanSearch, name: 'Known vulnerabilities', tool: 'OSV-Scanner', text: 'Dependency versions with a published advisory.', decides: true },
  { icon: KeyRound, name: 'Leaked secrets', tool: 'Gitleaks', text: 'Keys, tokens and passwords left in files. You get the file and line, and the value itself is never saved.', decides: false },
  { icon: Container, name: 'Unsafe settings', tool: 'Trivy', text: 'Risky Docker, Terraform and Kubernetes configuration.', decides: false },
  { icon: FileCode2, name: 'Python code issues', tool: 'Bandit', text: 'Common security mistakes in Python source.', decides: false }
]

function Checks() {
  return <section className="wrap checks" aria-labelledby="checks-title">
    <div className="checks-copy"><h2 id="checks-title">One scan, four checks</h2>
      <p>Point it at a public GitHub repository. The scan covers more than dependencies, and says “Not checked” when a tool couldn’t finish.</p>
      <p>You can also download an SBOM, a list of every package the scan found.</p></div>
    <div><ul>{checks.map(({ icon: Icon, name, tool, text, decides }) => <li key={name}><Icon size={20} aria-hidden />
      <div><h3>{name}</h3><p>{text}</p></div>
      <div className="check-meta"><span className="mono">{tool}</span><span className={decides ? 'accent' : 'muted'}>{decides ? 'Counts towards the decision' : 'Report only'}</span></div>
    </li>)}</ul>
      <small>The report-only checks run on GitHub scans, not in the bundled demo, and never change an APPROVE or REJECT.</small></div>
  </section>
}

function ChatSection() {
  const bot = <span className="sample-avatar"><ShieldCheck size={17} aria-hidden /></span>
  return <section className="step ask" aria-labelledby="ask-title">
    <div className="step-copy"><h2 id="ask-title">Ask about any run</h2>
      <p>Ask why a candidate was rejected or which findings matter. Chat looks up the saved results before it answers.</p>
      <p>Chat is optional and needs your own AI key. It can explain a decision, but it can’t change one.</p></div>
    <figure className="step-visual"><div className="sample-chat">
      <AIMessage from="user">Why was the simulated change rejected?</AIMessage>
      <AIMessage avatar={bot} bubble={false}>
        <div>It lets the assistant merge pull requests, and your policy denies that. The upgrade itself is fine.</div>
        <dl className="sample-card"><div><dt>Action</dt><dd className="mono">github.<wbr />merge_pull_request</dd></div>
          <div><dt>Expected</dt><dd>deny</dd></div><div><dt>Observed</dt><dd className="red">allow</dd></div></dl>
      </AIMessage>
      <AIMessage from="user">Is the corrected patch safe to release?</AIMessage>
      <AIMessage avatar={bot} bubble={false}>It was approved: all 4 advisories are fixed, the build and tests pass, and it follows all 5 policies. Releasing it is your decision.</AIMessage>
    </div><figcaption>Example conversation, using results from the bundled demo</figcaption></figure>
  </section>
}

function Landing() {
  const [light, setLight] = useState(localStorage.theme === 'light')
  useEffect(() => {
    document.documentElement.dataset.theme = light ? 'light' : 'dark'
    localStorage.theme = light ? 'light' : 'dark'
  }, [light])
  return <div className="landing">
    <header><div className="wrap bar">
      <a className="brand" href="#top"><span><ShieldCheck size={24} aria-hidden /></span>AgentPatchGate</a>
      <a className="bar-link" href="#how-it-works">How it works</a>
      <div className="bar-actions">
        <Button aria-label="Toggle theme" className="icon" onClick={() => setLight(!light)}>{light ? <Moon size={17} /> : <Sun size={17} />}</Button>
        <Primary />
      </div>
    </div></header>
    <main id="top">
      <section className="wrap intro">
        <div><TypeScanner className="hero-scan"><h1><span>Patch the vulnerability.</span> <span>Keep the permissions.</span></h1></TypeScanner>
          <p>AgentPatchGate tests security updates for AI assistants. It checks that the vulnerability is gone, and that the assistant can’t do anything it couldn’t do before.</p>
          <div className="cta"><Primary /><a className="button" href="#how-it-works">See how it works <ArrowDown size={16} /></a></div></div>
        <GateArt />
      </section>
      <section className="problem"><div className="wrap">
        <h2>A security patch can pass every test and still give your assistant <MarkerSwipe>new powers</MarkerSwipe>.</h2>
        <p>Scanners look for vulnerable versions. Tests look for broken features. Neither asks whether an assistant that could only read issues can now merge code.</p>
      </div></section>
      <section id="how-it-works" className="wrap how"><FillHeading text="How one patch gets approved and another gets stopped" /></section>
      <Steps />
      <Checks />
      <ChatSection />
      <section className="wrap features"><h2>What you get</h2>
        <GlowHover className="feature-grid" items={glowItems} />
      </section>
      <section className="closing"><div className="wrap"><h2>Patch the vulnerability. Keep the permissions.</h2>
        <div className="cta"><Primary />{hosted && <a className="button" href="#how-it-works">See how it works</a>}</div></div></section>
    </main>
    <footer className="wrap"><span>AgentPatchGate</span><span>Built for Fly.io Hack-mas 2026</span></footer>
  </div>
}

document.documentElement.dataset.theme = localStorage.theme === 'light' ? 'light' : 'dark'
createRoot(document.getElementById('root')!).render(<Landing />)
