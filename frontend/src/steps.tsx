import { useEffect, useState } from 'react'
import { X } from 'lucide-react'
import AnimatedStepper from './components/smoothui/animated-stepper'
import type { Run } from './types'

const patchSteps = [
  ['Discovery', 'Find vulnerabilities'],
  ['Baseline', 'Test the original'],
  ['Remediation', 'Apply the patch'],
  ['Verification', 'Rebuild and rescan'],
  ['Evaluation', 'Check permissions']
]

/* Scans record one stage, so their progress comes from the results saved so far. */
function scanSteps(run: Run) {
  const steps: [string, boolean][] = [['Read the repository', !!run.baseline.commit], ['Check dependencies', !!run.baseline.scan]]
  if (run.request.checks) steps.push(['Secrets, settings and code', !!run.baseline.checks])
  const next = steps.findIndex(([, done]) => !done)
  return { names: steps.map(([name]) => name), current: next < 0 ? steps.length : next }
}

export function useNarrow() {
  const query = '(max-width: 720px)'
  const [narrow, setNarrow] = useState(() => matchMedia(query).matches)
  useEffect(() => {
    const media = matchMedia(query)
    const update = () => setNarrow(media.matches)
    media.addEventListener('change', update)
    return () => media.removeEventListener('change', update)
  }, [])
  return narrow
}

export function RunSteps({ run }: { run: Run }) {
  const narrow = useNarrow()
  const finished = run.status === 'complete' || run.status === 'scanned'
  const reached = patchSteps.findIndex(([stage]) => stage === run.events.filter(e => e.stage !== 'Finished').at(-1)?.stage)
  const { names, current } = run.request.scan_only ? scanSteps(run) : { names: patchSteps.map(([, name]) => name), current: Math.max(0, reached) }
  const step = finished ? names.length : Math.min(current, names.length - 1)
  const stopped = !finished && run.status !== 'running'
  const patch = reached > 1 && run.candidates.length > 0 ? `Patch ${run.candidates.length} · ` : ''
  return <div className="run-steps">
    <AnimatedStepper key={String(narrow)} variant={narrow ? 'vertical' : 'horizontal'} currentStep={step}
      steps={names.map((label, i) => ({ label, icon: stopped && i === step ? <X size={15} aria-label="Stopped" /> : undefined }))} />
    {!finished && <p className={stopped ? 'red' : ''}>{stopped ? run.error || 'Stopped here' : patch + (run.events.at(-1)?.message || 'Starting')}</p>}
  </div>
}
