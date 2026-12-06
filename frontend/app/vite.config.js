import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const repoRoot = path.resolve(__dirname, '../..')

function resolveChangelogPath() {
  const candidates = [
    path.resolve(__dirname, 'CHANGELOG.md'),
    path.resolve(repoRoot, 'CHANGELOG.md'),
  ]
  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) return candidate
  }
  throw new Error('CHANGELOG.md not found (checked app root and repo root)')
}

function changelogPlugin() {
  const virtualId = 'virtual:changelog'
  const resolvedVirtualId = `\0${virtualId}`

  return {
    name: 'changelog-md',
    resolveId(id) {
      if (id === virtualId) return resolvedVirtualId
    },
    load(id) {
      if (id !== resolvedVirtualId) return null
      const filePath = resolveChangelogPath()
      const content = fs.readFileSync(filePath, 'utf8')
      return `export default ${JSON.stringify(content)}`
    },
    configureServer(server) {
      const filePath = resolveChangelogPath()
      server.watcher.add(filePath)
      server.watcher.on('change', (changed) => {
        if (path.resolve(changed) !== filePath) return
        const mod = server.moduleGraph.getModuleById(resolvedVirtualId)
        if (mod) server.reloadModule(mod)
      })
    },
  }
}

export default defineConfig({
  plugins: [react(), changelogPlugin()],
  server: {
    port: 5173,
    fs: {
      allow: [__dirname, repoRoot],
    },
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/media': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/admin': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
      '/static': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
  },
})
