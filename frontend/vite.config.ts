import { defineConfig, type Connect, type Plugin } from 'vite'
import react from '@vitejs/plugin-react'
import tailwind from '@tailwindcss/vite'

const redirect: Connect.NextHandleFunction = (request, response, next) => {
  if (request.url?.split('?')[0] !== '/app') return next()
  response.writeHead(302, { Location: '/app/' }).end()
}
const appRedirect: Plugin = {
  name: 'app-redirect',
  configureServer: server => { server.middlewares.use(redirect) },
  configurePreviewServer: server => { server.middlewares.use(redirect) }
}

export default defineConfig(({ mode }) => {
  // The landing build is a static page for public hosting. It contains no app code.
  const landing = mode === 'landing'
  return {
    plugins: [react(), tailwind(), appRedirect],
    base: landing ? './' : '/',
    publicDir: landing ? false : 'public',
    resolve: { alias: { '@': new URL('./src', import.meta.url).pathname.replace(/^\/(\w:)/, '$1') } },
    build: {
      outDir: landing ? 'dist-landing' : 'dist',
      rollupOptions: { input: landing ? ['index.html'] : ['index.html', 'app/index.html'] }
    },
    server: { proxy: { '/api': 'http://127.0.0.1:8000' } }
  }
})
