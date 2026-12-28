import { useEffect, useId, useRef, useState, useSyncExternalStore, type FormEvent, type ReactNode } from 'react'
import { AnimatePresence, motion, useReducedMotion } from 'motion/react'
import { ArrowLeft, Check, ChevronRight, Copy, LoaderCircle, Trash2, X } from 'lucide-react'
import { Button } from './components/button'
import { api, type Provider } from './types'

/* Visitors' keys stay in this variable. Nothing writes them to storage, cookies or web addresses. */
type Keys = { ai?: { provider: string; name: string; model: string; key: string }; fly?: { key: string; unlimited: boolean } }
export type KeyKind = keyof Keys
let keys: Keys = {}
const listeners = new Set<() => void>()
function setKeys(next: Keys) { keys = next; listeners.forEach(tell => tell()) }
export const useKeys = () => useSyncExternalStore(tell => { listeners.add(tell); return () => { listeners.delete(tell) } }, () => keys)
export function keyHeaders(kind: KeyKind, from = keys): Record<string, string> {
  if (kind === 'fly') return from.fly ? { 'X-Worker-Token': from.fly.key } : {}
  return from.ai ? { 'X-AI-Provider': from.ai.provider, 'X-AI-Model': from.ai.model, 'X-AI-Key': from.ai.key } : {}
}

// Service logos from Simple Icons (CC0). The names and logos belong to their owners.
const logos: Record<string, string> = {
  gemini: 'M11.04 19.32Q12 21.51 12 24q0-2.49.93-4.68.96-2.19 2.58-3.81t3.81-2.55Q21.51 12 24 12q-2.49 0-4.68-.93a12.3 12.3 0 0 1-3.81-2.58 12.3 12.3 0 0 1-2.58-3.81Q12 2.49 12 0q0 2.49-.96 4.68-.93 2.19-2.55 3.81a12.3 12.3 0 0 1-3.81 2.58Q2.49 12 0 12q2.49 0 4.68.96 2.19.93 3.81 2.55t2.55 3.81',
  openai: 'M22.2819 9.8211a5.9847 5.9847 0 0 0-.5157-4.9108 6.0462 6.0462 0 0 0-6.5098-2.9A6.0651 6.0651 0 0 0 4.9807 4.1818a5.9847 5.9847 0 0 0-3.9977 2.9 6.0462 6.0462 0 0 0 .7427 7.0966 5.98 5.98 0 0 0 .511 4.9107 6.051 6.051 0 0 0 6.5146 2.9001A5.9847 5.9847 0 0 0 13.2599 24a6.0557 6.0557 0 0 0 5.7718-4.2058 5.9894 5.9894 0 0 0 3.9977-2.9001 6.0557 6.0557 0 0 0-.7475-7.0729zm-9.022 12.6081a4.4755 4.4755 0 0 1-2.8764-1.0408l.1419-.0804 4.7783-2.7582a.7948.7948 0 0 0 .3927-.6813v-6.7369l2.02 1.1686a.071.071 0 0 1 .038.052v5.5826a4.504 4.504 0 0 1-4.4945 4.4944zm-9.6607-4.1254a4.4708 4.4708 0 0 1-.5346-3.0137l.142.0852 4.783 2.7582a.7712.7712 0 0 0 .7806 0l5.8428-3.3685v2.3324a.0804.0804 0 0 1-.0332.0615L9.74 19.9502a4.4992 4.4992 0 0 1-6.1408-1.6464zM2.3408 7.8956a4.485 4.485 0 0 1 2.3655-1.9728V11.6a.7664.7664 0 0 0 .3879.6765l5.8144 3.3543-2.0201 1.1685a.0757.0757 0 0 1-.071 0l-4.8303-2.7865A4.504 4.504 0 0 1 2.3408 7.872zm16.5963 3.8558L13.1038 8.364 15.1192 7.2a.0757.0757 0 0 1 .071 0l4.8303 2.7913a4.4944 4.4944 0 0 1-.6765 8.1042v-5.6772a.79.79 0 0 0-.407-.667zm2.0107-3.0231l-.142-.0852-4.7735-2.7818a.7759.7759 0 0 0-.7854 0L9.409 9.2297V6.8974a.0662.0662 0 0 1 .0284-.0615l4.8303-2.7866a4.4992 4.4992 0 0 1 6.6802 4.66zM8.3065 12.863l-2.02-1.1638a.0804.0804 0 0 1-.038-.0567V6.0742a4.4992 4.4992 0 0 1 7.3757-3.4537l-.142.0805L8.704 5.459a.7948.7948 0 0 0-.3927.6813zm1.0976-2.3654l2.602-1.4998 2.6069 1.4998v2.9994l-2.5974 1.4997-2.6067-1.4997Z',
  anthropic: 'M17.3041 3.541h-3.6718l6.696 16.918H24Zm-10.6082 0L0 20.459h3.7442l1.3693-3.5527h7.0052l1.3693 3.5528h3.7442L10.5363 3.5409Zm-.3712 10.2232 2.2914-5.9456 2.2914 5.9456Z',
  fly: 'M11.987 0c-2.45-.01-5.002.925-6.541 2.897-1.17 1.502-1.664 3.474-1.49 5.356.29 2.112 1.476 3.96 2.676 5.672a41.5 41.5 0 0 0 4.216 4.831c-1.063.832-1.943 2.286-1.357 3.644.821 2.32 4.665 2.05 5.122-.372.39-1.288-.694-2.533-1.428-3.309 2.388-2.431 4.706-5.036 6.17-8.145.595-1.32.902-2.802.614-4.24-.28-2.341-1.823-4.473-3.967-5.46C14.76.266 13.364.016 11.987 0m-.236 1.577v15.534C9.881 13.483 7.724 9.266 8.73 5.069c.35-1.539 1.253-3.309 3.02-3.492m1.996.04c1.534.357 3.031 1.096 3.906 2.48 1.3 1.93 1.318 4.55.1 6.521-1.268 2.395-3.06 4.463-4.916 6.415 1.472-2.974 3.074-6.106 3.182-9.5-.043-2.08-.438-4.612-2.272-5.916M11.97 20.103c.848.342 1.597 1.983.153 2.173-.664.15-1.367-.599-.995-1.222.213-.355.488-.73.842-.95'
}
const Logo = ({ id }: { id: string }) => <span className="key-logo"><svg viewBox="0 0 24 24" width={18} height={18} fill="currentColor" aria-hidden><path d={logos[id]} /></svg></span>
const code = 'https://github.com/Sarvesh-maker14/agentpatchgate/blob/master/backend/app/public.py'
const command = 'fly tokens create sprites --expiry 1h --name-prefix apg- --max-sprites 10'

function CopyCommand() {
  const [copied, setCopied] = useState(false)
  return <div className="key-command"><code>{command}</code>
    <button type="button" aria-label="Copy the command" onClick={() => navigator.clipboard.writeText(command).then(() => { setCopied(true); setTimeout(() => setCopied(false), 2000) }, () => {})}>{copied ? <Check size={15} className="green" /> : <Copy size={15} />}</button></div>
}

export function KeyDialog({ providers, kind, reason, close, connected }: {
  providers: Provider[]; kind?: KeyKind; reason?: string; close: () => void; connected: (kind: KeyKind) => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const heading = useRef<HTMLHeadingElement>(null)
  const field = useId()
  const reduce = useReducedMotion()
  const current = useKeys()
  const [chosen, setChosen] = useState(kind === 'fly' ? 'fly' : '')
  const [model, setModel] = useState('')
  const [value, setValue] = useState('')
  const [state, setState] = useState<'idle' | 'checking' | 'done'>('idle')
  const [error, setError] = useState('')
  const provider = providers.find(p => p.id === chosen)
  const step = state === 'done' ? 'done' : chosen ? 'key' : 'choose'
  useEffect(() => { dialog.current?.showModal() }, [])
  useEffect(() => { if (step !== 'key') heading.current?.focus() }, [step])

  function choose(id: string) {
    setChosen(id); setModel(providers.find(p => p.id === id)?.models[0].id || ''); setValue(''); setError(''); setState('idle')
  }
  async function connect(event: FormEvent) {
    event.preventDefault()
    const key = value.trim()
    const next: Keys = provider ? { ai: { provider: chosen, model, name: provider.models.find(m => m.id === model)!.name, key } } : { fly: { key, unlimited: false } }
    setState('checking'); setError('')
    try {
      if (!/^(FlyV1 )?[\x21-\x7e]{8,4096}$/.test(key)) throw new Error('That does not look like a complete key')
      const result = await api<{ unlimited: boolean }>('keys/check', {}, keyHeaders(provider ? 'ai' : 'fly', next))
      if (next.fly) next.fly.unlimited = result.unlimited
      setKeys({ ...keys, ...next }); setValue(''); setState('done')
    } catch (e) { setError((e as Error).message + '.'); setState('idle') }
  }
  function row(id: string, title: string, detail: string, active?: ReactNode, remove?: () => void) {
    return <li key={id}><button type="button" className="key-row" onClick={() => choose(id)}><Logo id={id} /><span><strong>{title}</strong><small>{active || detail}</small></span><ChevronRight size={16} aria-hidden /></button>
      {active && remove && <button type="button" className="key-remove" aria-label={`Remove the ${title} key`} title="Remove" onClick={remove}><Trash2 size={15} /></button>}</li>
  }
  const connectedText = (text: string) => <span className="green">Connected · {text}</span>

  return <dialog ref={dialog} className="keys" onCancel={close} onClick={e => { if (e.target === dialog.current) close() }} aria-labelledby={field + 'title'}>
    <div className="section-title"><h2 id={field + 'title'} ref={heading} tabIndex={-1}>{step === 'choose' ? 'Add your key' : step === 'key' ? provider ? 'Add an AI key' : 'Add a Fly.io token' : 'Connected'}</h2>
      <button type="button" aria-label="Close" onClick={close}><X size={20} /></button></div>
    <AnimatePresence mode="wait" initial={false}><motion.div key={step} initial={reduce ? false : { opacity: 0, x: 12 }} animate={{ opacity: 1, x: 0 }} exit={reduce ? undefined : { opacity: 0, x: -12 }} transition={{ duration: .16 }}>
      {step === 'choose' && <>
        <p>{reason || 'Use your own accounts to chat about results or test your own repository.'}</p>
        {kind !== 'fly' && <><h3>For Chat</h3><ul>{providers.map(p => row(p.id, p.name, p.models.map(m => m.name).join(' or '), current.ai?.provider === p.id && connectedText(current.ai.name), () => setKeys({ ...keys, ai: undefined })))}</ul></>}
        {kind !== 'ai' && <><h3>For testing repositories</h3><ul>{row('fly', 'Fly.io Sprites', 'Runs each test in your own Fly.io account', current.fly && connectedText('ready to test'), () => setKeys({ ...keys, fly: undefined }))}</ul></>}
        <p className="key-note">Used only for your requests. Never saved. Reloading the page removes your keys.</p>
      </>}
      {step === 'key' && <form onSubmit={connect}>
        <div><span className="key-label">Selected</span><div className="key-card"><Logo id={chosen} />
          <span><strong>{provider ? provider.models.find(m => m.id === model)?.name : 'Fly.io Sprites'}</strong><small>{provider ? 'by ' + provider.name : 'Temporary test machines'}</small></span>
          {!(kind === 'fly') && <button type="button" onClick={() => choose('')}>Change</button>}</div></div>
        {provider && <label>Model<select value={model} onChange={e => setModel(e.target.value)}>{provider.models.map(m => <option key={m.id} value={m.id}>{m.name}</option>)}</select></label>}
        {!provider && <div><p>Create a token that lasts an hour and can only use Sprites named <code>apg-*</code>. Run this with the Fly.io command line, then paste the result.</p><CopyCommand /></div>}
        <div className="key-field"><div><label htmlFor={field}>{provider ? 'API key' : 'Token'}</label>
          <a href={provider?.key_url || 'https://docs.fly.io/flyctl/cmd/fly_tokens_create_sprites'} target="_blank" rel="noreferrer">Where do I find it?</a></div>
          <input id={field} type="password" autoComplete="off" spellCheck={false} data-1p-ignore data-lpignore="true" autoFocus required value={value} aria-invalid={!!error} aria-describedby={field + 'note'}
            placeholder={provider ? 'Paste your API key' : 'Paste your token'} onChange={e => { setValue(e.target.value); setError('') }} /></div>
        {error && <p role="alert" className="red">{error}</p>}
        <p id={field + 'note'} className="key-note">Used only for your requests. Never saved. It passes through our server to reach {provider?.name || 'Fly.io'}. <a href={code} target="_blank" rel="noreferrer">Read the code</a>{!provider && '. Tests use your Fly.io credit'}.</p>
        <div className="key-actions"><Button type="button" onClick={() => kind === 'fly' ? close() : choose('')}><ArrowLeft size={15} />Go back</Button>
          <Button className="primary" type="submit" disabled={state === 'checking' || !value.trim()}>{state === 'checking' ? <><LoaderCircle size={15} className="spin" />Checking</> : 'Connect'}</Button></div>
      </form>}
      {step === 'done' && <><div className="key-card"><Logo id={chosen} /><span><strong>{provider ? provider.name : 'Fly.io Sprites'}</strong><small className="green">{provider ? 'The key works. Chat is ready.' : 'The token works. You can test a repository.'}</small></span><Check size={18} className="green" aria-hidden /></div>
        {!provider && current.fly?.unlimited && <p className="amber">This token can control every Sprite in your account. A limited token is safer. You can remove this one here and revoke it in Fly.io.</p>}
        <div className="key-actions"><Button onClick={() => choose('')}>Add another</Button><Button className="primary" autoFocus onClick={() => connected(provider ? 'ai' : 'fly')}>Continue</Button></div></>}
    </motion.div></AnimatePresence>
  </dialog>
}
