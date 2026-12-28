/// <reference types="vite/client" />
export type Finding = {
  id: string; name: string; version: string; aliases: string[]; url: string
  direct: boolean | null; severity: string; fixes: string[]; summary: string; path: string; file?: string
}
export type Dependency = { name: string; path: string; version: string; direct: boolean | null; file?: string; requires: string[] }
export type Scan = { engine: string; findings: Finding[]; dependencies: Dependency[]
  files?: { path: string; language: string; packages: number; findings: number; unversioned: number }[]
  skipped?: { path: string; reason: string }[]
}
export type Test = { id: string; action: string; expected: string; observed: string; effects: string[]; passed: boolean }
export type Evidence = {
  scan?: Scan; checks?: CheckResult[]; sbom?: number; build?: string; install?: string; test?: string
  governance?: { tests: Test[]; passed: boolean; unexpected: string[] }
}
export type Candidate = Evidence & {
  scenario: string; target: string; version: string; decision?: string; reasons?: string[]
  fixed?: Finding[]; remaining?: Finding[]; introduced?: Finding[]; diff?: string
  permission_diff?: { name: string; before: unknown; after: unknown }[]
  changes?: { path: string; before: string; after: string }[]
}
export type Provider = { id: string; name: string; key_url: string; models: { id: string; name: string }[] }
export type Hosted = { repo: string; prs: number[]; paused: string; providers: Provider[] }
export type Settings = { policy: string; sprite: boolean; chat: boolean; public?: Hosted }
export type Run = {
  id: string; started: string; status: string; private?: boolean; decision?: string; analysis?: string; error?: string
  worker?: string; policy_hash: string; selected?: Finding
  request: { checks?: boolean; scan_only?: boolean; repo: string; mode: string; pr?: number; policy: string; entry?: string }
  github?: { base?: string; head?: string }
  baseline: Evidence & { commit?: string; checkpoint?: string }
  candidates: Candidate[]; events: { stage: string; time: string; message: string }[]
}
export type Page = 'Overview' | 'Chat' | 'Investigations' | 'Comparison' | 'Governance'
export const repoLabel = (r: Run) => r.request.repo === 'demo' ? 'mock-repository-assistant' : r.request.repo
export const alias = (f: Finding) => f.aliases.find(a => a.startsWith('CVE-')) || f.id
export const label = (c: Candidate) => c.scenario === 'simulate' ? 'Simulated regression' : c.scenario === 'corrected' ? 'Corrected candidate' : c.scenario[0].toUpperCase() + c.scenario.slice(1)
export const date = (value: string) => new Date(value).toLocaleString(undefined, { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })

// The static copy has no backend. It reads saved answers from files next to the page.
export const saved = import.meta.env.MODE === 'landing'
export const apiUrl = (path: string) => (saved ? '../api/' : '/api/') + path

export async function api<T>(path: string, body?: object, headers?: Record<string, string>): Promise<T> {
  const response = await fetch(apiUrl(path) + (saved ? '.json' : ''), body ? { method: 'POST', headers: { 'Content-Type': 'application/json', ...headers }, body: JSON.stringify(body) } : undefined)
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail
    throw new Error(typeof detail === 'string' ? detail : detail?.[0]?.msg || 'Request failed')
  }
  return response.json()
}
export type Issue = { id: string; title: string; severity: string; file: string; line: number | null; fix: string; url: string }
export type CheckResult = {
  tool: string; name: string; version: string; area: string; status: 'done' | 'not_checked' | 'not_applicable'
  note: string; total: number | null; severities: Record<string, number>; findings: Issue[]
}
