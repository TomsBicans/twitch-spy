import { once } from 'node:events'
import process from 'node:process'
import { createServer } from 'vite'

const server = await createServer({
  server: { host: '127.0.0.1', port: 5173, strictPort: true },
})

try {
  await server.listen()
  server.printUrls()
  const shutdown = once(process.stdin, 'end')
  process.stdin.resume()
  await shutdown
} finally {
  await server.close()
}
