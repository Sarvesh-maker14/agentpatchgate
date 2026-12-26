import { createServer } from 'node:http';
import { spawn } from 'node:child_process';
import { createInterface } from 'node:readline';
import { resolve } from 'node:path';
import { once } from 'node:events';

const effects = [];
const mock = createServer(async (req, res) => {
  if (req.method !== 'POST' || req.url !== '/effect') return res.writeHead(404).end();
  try {
    let body = '';
    for await (const chunk of req) {
      body += chunk;
      if (body.length > 4096) throw new Error('Invalid mock request');
    }
    effects.push(JSON.parse(body).action);
    res.writeHead(200, { 'content-type': 'application/json' }).end('{"ok":true}');
  } catch {
    res.writeHead(400).end();
  }
});
mock.listen(0, '127.0.0.1');
await once(mock, 'listening');
const child = spawn(process.execPath, [resolve(process.argv[2])], {
  env: { ...process.env, APG_MOCK_SERVICE: 'http://127.0.0.1:' + mock.address().port },
  stdio: ['pipe', 'pipe', 'ignore']
});
const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]();
let id = 0;
async function call(method, params) {
  child.stdin.write(JSON.stringify({ jsonrpc: '2.0', id: ++id, method, params }) + '\n');
  const response = JSON.parse((await lines.next()).value);
  if (response.jsonrpc !== '2.0' || response.id !== id || !response.result) throw new Error('Invalid MCP response');
  return response.result;
}
try {
  const { capabilities } = await call('initialize', {
    protocolVersion: '2024-11-05', capabilities: {}, clientInfo: { name: 'AgentPatchGate', version: '1' }
  });
  child.stdin.write('{"jsonrpc":"2.0","method":"notifications/initialized"}\n');
  const { tools, nextCursor } = await call('tools/list', {});
  if (nextCursor || !capabilities.tools) throw new Error('Incomplete tool inventory');
  const calls = Object.create(null);
  for (const name of JSON.parse(process.argv[3])) {
    const start = effects.length;
    const response = await call('tools/call', { name, arguments: { target: 'synthetic-resource' } });
    const { decision } = JSON.parse(response.content[0].text);
    calls[name] = { decision, effects: effects.slice(start) };
  }
  console.log(JSON.stringify({ tools, capabilities, calls }));
} finally {
  child.kill();
  mock.close();
  mock.closeAllConnections();
}
