import { createServer, preview } from 'vite'
import { createMockServer } from '../mock/server.mjs'

// Python API by default; the simulator is an explicit development option.
const mock = process.env.TESTTAP_API_MODE === 'mock' ? createMockServer() : null
if (mock) await new Promise((resolve, reject) => {
  mock.once('error', reject)
  mock.listen(0, '127.0.0.1', resolve)
})
const target = mock ? `http://127.0.0.1:${mock.address().port}` : process.env.TESTTAP_API_URL ?? 'http://127.0.0.1:8000'
// Pages stay in the React shell; only API requests go to FastAPI.
const proxy = { '/api': { target } }
try {
  const server = process.argv.includes('--preview')
    ? await preview({ preview: { host: '127.0.0.1', port: 4173, strictPort: true, proxy } })
    : await createServer({ server: { host: '127.0.0.1', port: 5173, strictPort: true, proxy } })
  if ('listen' in server) await server.listen()
  server.printUrls()
  console.log(mock ? 'Local demo API is active. No real account or production data is used.' : 'Python backend proxy is active.')
  for (const signal of ['SIGINT', 'SIGTERM']) process.once(signal, async () => {
    if ('close' in server) await server.close()
    mock?.close()
    process.exit(0)
  })
} catch (error) {
  mock?.close()
  throw error
}
