import { Buffer } from 'node:buffer'
import process from 'node:process'
import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

/**
 * Sert api/answer.js en local (dev et preview) comme le fait Vercel, avec la clé
 * du .env à la racine du dépôt. Elle reste côté serveur : seules les variables
 * VITE_* passent dans le navigateur.
 */
function demoApi() {
  const mount = async server => {
    const env = loadEnv('', new URL('..', import.meta.url).pathname, ['VERTEX_'])
    Object.assign(process.env, env)
    const { default: handler } = await import('./api/answer.js')
    server.middlewares.use('/api/answer', async (req, res) => {
      const parts = []
      for await (const part of req) parts.push(part)
      try {
        req.body = JSON.parse(Buffer.concat(parts).toString() || '{}')
      } catch {
        req.body = {}
      }
      res.status = code => {
        res.statusCode = code
        return res
      }
      res.json = payload => {
        res.setHeader('Content-Type', 'application/json')
        res.end(JSON.stringify(payload))
      }
      await handler(req, res)
    })
  }
  return { name: 'demo-api', configureServer: mount, configurePreviewServer: mount }
}

export default defineConfig({
  plugins: [react(), ...(process.env.VITE_DEMO_OFFLINE === '1' ? [demoApi()] : [])],
  server: {
    proxy: process.env.VITE_DEMO_OFFLINE === '1' ? undefined : {
      '/api': {
        target: 'http://localhost:5000',
        changeOrigin: true,
      },
    },
  },
})
