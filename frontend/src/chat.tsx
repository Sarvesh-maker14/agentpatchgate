import { useEffect, useRef, useState } from 'react'
import { createParser, Renderer } from '@openuidev/react-lang'
import { ShieldCheck } from 'lucide-react'
import AIConversation from './components/smoothui/ai-conversation'
import AILoader from './components/smoothui/ai-loader'
import AIMessage from './components/smoothui/ai-message'
import AIPromptInput from './components/smoothui/ai-prompt-input'
import AISuggestions from './components/smoothui/ai-suggestions'
import AIToolCall from './components/smoothui/ai-tool-call'
import { Button } from './components/button'
import { keyHeaders } from './keys'
import { ChatContext, library, type ChatHost } from './chat-library'
import './chat.css'

type Tool = { id: string; name: string; status: 'running' | 'success' | 'error'; note?: string }
type Message = { id: number; role: 'user' | 'assistant'; content: string; tools: Tool[]; error?: string; streaming?: boolean }

const parser = createParser(library.toJSONSchema(), library.root)
const toolNames: Record<string, string> = { list_runs: 'Look up runs', get_run: 'Read a result', find_advisories: 'Read advisories', find_issues: 'Read other checks', check_policy: 'Check policy rules' }
const suggestions = [
  { id: 'why', label: 'Why was the last patch rejected?' }, { id: 'matter', label: 'Which findings from my latest scan matter most?' },
  { id: 'policy', label: 'Draft a policy: read issues, never merge, ask before email' }, { id: 'scan', label: 'Scan superfly/spritebot' }
]

function Answer({ message }: { message: Message }) {
  const structured = /^\s*(```[\w-]*\s*)?[\w$]+\s*=/.test(message.content)
  // Show the words when a reply is not valid OpenUI, instead of an empty message.
  const broken = !message.streaming && structured && !parser.parse(message.content).root
  if (!structured || broken) {
    const text = broken ? 'The assistant’s answer could not be displayed. Try asking again.' : message.content
    return text ? <div className="chat-text"><p>{text}</p></div> : null
  }
  return <div className="chat-cards"><Renderer response={message.content} library={library} isStreaming={!!message.streaming} /></div>
}

export function Chat({ host, configured, draft, setDraft, addKey }: { host: Omit<ChatHost, 'ask'>; configured: boolean; draft: string; setDraft: (value: string) => void; addKey?: () => void }) {
  const [messages, setMessages] = useState<Message[]>([])
  const request = useRef<AbortController>(undefined)
  const box = useRef<HTMLDivElement>(null)
  const busy = messages.at(-1)?.streaming
  useEffect(() => () => request.current?.abort(), [])

  function ask(question: string) {
    setDraft(question)
    box.current?.querySelector('textarea')?.focus()
  }
  async function send(question: string, history = messages) {
    if (busy || !question.trim() || question.length > 2000) return
    setDraft('')
    const id = Date.now()
    const update = (change: (m: Message) => Partial<Message>) => setMessages(list => list.map(m => m.id === id + 1 ? { ...m, ...change(m) } : m))
    setMessages([...history, { id, role: 'user', content: question, tools: [] }, { id: id + 1, role: 'assistant', content: '', tools: [], streaming: true }])
    const past = history.filter(m => m.content && !m.error).slice(-20).map(({ role, content }) => ({ role, content: content.slice(0, 8000) }))
    const controller = request.current = new AbortController()
    try {
      const response = await fetch('/api/chat', { method: 'POST', headers: { 'Content-Type': 'application/json', ...keyHeaders('ai') }, signal: controller.signal,
        body: JSON.stringify({ messages: [...past, { role: 'user', content: question }], runs: host.runs.filter(r => r.private).slice(0, 10).map(r => r.id) }) })
      if (!response.ok || !response.body) throw new Error(response.status === 401 ? 'Add your AI key again.' : 'The chat request was not accepted.')
      const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
      let buffer = '', finished = false
      for (;;) {
        const { done, value } = await reader.read()
        if (done) break
        const parts = (buffer + value).split('\n\n')
        buffer = parts.pop()!
        for (const part of parts) {
          const event = JSON.parse(part.slice(6))
          if (event.type === 'text') update(m => ({ content: m.content + event.text }))
          if (event.type === 'reset') update(() => ({ content: '' }))
          if (event.type === 'tool') update(m => ({ tools: [...m.tools.filter(t => t.id !== event.id), event] }))
          if (event.type === 'error') update(() => ({ error: event.message, content: '' }))
          if (event.type === 'error' || event.type === 'done') finished = true
        }
      }
      if (!finished) throw new Error('The connection ended early. Try again.')
    } catch (error) {
      const stopped = controller.signal.aborted
      update(() => ({ content: '', error: stopped ? 'Stopped.' : error instanceof TypeError ? addKey ? 'The app could not be reached. Try again.' : 'The backend is unavailable. Start it and try again.' : String((error as Error).message) }))
    } finally {
      update(m => ({ streaming: false, tools: m.tools.map(t => t.status === 'running' ? { ...t, status: 'error' } : t) }))
    }
  }
  const retry = (index: number) => send(messages[index - 1].content, messages.slice(0, index - 1))

  if (!configured && addKey) return <div className="chat-setup"><h1>Chat uses your own AI key</h1>
    <p>Ask about the results in plain language. Choose Google Gemini, OpenAI or Anthropic Claude. Everything else here works without a key.</p>
    <div className="actions"><Button className="primary" onClick={addKey}>Add your AI key</Button></div></div>
  if (!configured) return <div className="chat-setup"><h1>Chat is not set up yet</h1>
    <p>Chat uses an AI model to explain your results. Everything else in AgentPatchGate works without it.</p>
    <ol><li>Create an API key with your AI provider.</li><li>Copy <code>.env.example</code> to <code>.env</code>. Keep the key only in <code>.env</code>.</li>
      <li>Set <code>APG_LLM_URL</code>, <code>APG_LLM_MODEL</code> and <code>APG_LLM_KEY</code>.</li><li>Restart the backend and reload this page.</li></ol></div>

  return <ChatContext.Provider value={{ ...host, ask }}><div className="chat" ref={box}>
    <AIConversation className="chat-thread" followKey={messages.at(-1)?.id} contentKey={messages.map(m => m.content.length + m.tools.length + (m.error || '')).join()}>
      <div className="chat-column">
        {!messages.length && <div className="chat-empty"><h1>What would you like to know?</h1><p>Ask about your results, draft a policy or start a scan.</p>
          <AISuggestions suggestions={suggestions} onSelect={s => ask(s.label)} /></div>}
        {messages.map((m, index) => m.role === 'user' ? <AIMessage key={m.id} from="user">{m.content}</AIMessage>
          : <AIMessage key={m.id} bubble={false} className="chat-answer" avatar={<span className="chat-avatar"><ShieldCheck size={17} aria-hidden /></span>}
            onRetry={busy || index < messages.length - 1 ? undefined : () => retry(index)}>
            <small className="chat-label">AI summary</small>
            {!!m.tools.length && <div className="chat-tools">{m.tools.map(t => <AIToolCall key={t.id} name={toolNames[t.name] || t.name} status={t.status} summary={t.note} />)}</div>}
            {m.streaming && !m.content && <AILoader label="Thinking" />}
            {m.error ? <p className="chat-error" role="alert">{m.error}</p> : <Answer message={m} />}
          </AIMessage>)}
      </div>
    </AIConversation>
    <div className="chat-column chat-composer">
      <AIPromptInput aria-label="Message" placeholder="Ask about a result, or name a repository to scan" value={draft} onValueChange={setDraft} maxLength={2000}
        state={busy ? 'streaming' : 'idle'} onSubmit={value => send(value)} onStop={() => request.current?.abort()}>
        {!!messages.length && !busy && <Button className="icon chat-clear" onClick={() => setMessages([])}>New chat</Button>}</AIPromptInput>
      <small>Your messages, repository, package and file names, advisory details and results go to your AI provider. On a free plan, the provider may use them to improve its products. AI can make mistakes. Fixed rules make the release decisions.</small>
    </div>
  </div></ChatContext.Provider>
}
