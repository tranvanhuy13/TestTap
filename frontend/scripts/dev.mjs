import { createServer, preview } from 'vite'
import { createMockServer } from '../mock/server.mjs'

// Development only. The production application will use the Python API.
const mock = createMockServer()
await new Promise((resolve, reject) => {
  mock.once('error', reject)
  mock.listen(0, '127.0.0.1', resolve)
})
const address = mock.address()
const proxy = { '/api': { target: `http://127.0.0.1:${address.port}` } }
try {
  const server = process.argv.includes('--preview')
    ? await preview({ preview: { host: '127.0.0.1', port: 4173, strictPort: true, proxy } })
    : await createServer({ server: { host: '127.0.0.1', port: 5173, strictPort: true, proxy } })
  if ('listen' in server) await server.listen()
  server.printUrls()
  console.log('Local demo API is active. No real account or production data is used.')
  for (const signal of ['SIGINT', 'SIGTERM']) process.once(signal, async () => {
    if ('close' in server) await server.close()
    mock.close()
    process.exit(0)
  })
} catch (error) {
  mock.close()
  throw error
}
