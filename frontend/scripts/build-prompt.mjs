// Writes the chat instructions used by the backend. With --check it only verifies they are current.
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { join } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { build } from 'esbuild'

const here = fileURLToPath(new URL('.', import.meta.url))
process.env.NODE_ENV = 'production'
const target = new URL('../../backend/app/chat_prompt.txt', import.meta.url)
const temp = mkdtempSync(join(here, '../node_modules/.prompt-'))
try {
  const outfile = join(temp, 'schema.mjs')
  await build({ entryPoints: [join(here, '../src/chat-schema.ts')], outfile, bundle: true, packages: 'external', format: 'esm', platform: 'node', logLevel: 'error' })
  const { buildLibrary, promptOptions } = await import(pathToFileURL(outfile))
  const prompt = buildLibrary().prompt(promptOptions).trim() + '\n'
  if (!process.argv.includes('--check')) writeFileSync(target, prompt)
  else if (readFileSync(target, 'utf8').replaceAll('\r\n', '\n') !== prompt) {
    console.error('backend/app/chat_prompt.txt is out of date. Run npm run prompt.')
    process.exitCode = 1
  }
} finally { rmSync(temp, { recursive: true, force: true }) }
