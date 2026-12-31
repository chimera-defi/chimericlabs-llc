// Internal systemd socket only. There is no network read or reset interface.
import { createServer } from 'node:http'
import { DatabaseSync } from 'node:sqlite'
import { join } from 'node:path'
import { pathToFileURL } from 'node:url'

const origin = 'https://chimericlabs.xyz'
const sources = ['filmkit', 'x', 'other', 'unknown']
const events = ['visit', 'start', 'finish', 'whale', 'both',
                'extra-finish', 'extra-whale', 'extra-both']
const allowed = new Map(sources.flatMap(src => events.map(ev => [src + ':' + ev, [src, ev]])))

export function openCounts(filename) {
  const db = new DatabaseSync(filename)
  db.exec('PRAGMA busy_timeout=1500')
  db.exec('CREATE TABLE IF NOT EXISTS totals (' +
    'day TEXT NOT NULL, source TEXT NOT NULL, metric TEXT NOT NULL, n INTEGER NOT NULL, ' +
    'PRIMARY KEY (day, source, metric)) WITHOUT ROWID, STRICT')
  const increment = db.prepare("INSERT INTO totals VALUES (date('now'), ?, ?, 1) " +
    "ON CONFLICT(day, source, metric) DO UPDATE SET n=n+1")
  return {
    add: (src, metric) => increment.run(src, metric),
    close: () => db.close()
  }
}

export function collector(store) {
  // A global burst budget bounds disk traffic without keying on IP or device.
  let tokens = 200, last = performance.now()
  function permit() {
    const now = performance.now()
    tokens = Math.min(200, tokens + (now - last) / 25)
    last = now
    if (tokens < 1) return false
    tokens--
    return true
  }
  const server = createServer({
    maxHeaderSize: 8192, headersTimeout: 4000, requestTimeout: 5000,
    connectionsCheckingInterval: 1000, keepAliveTimeout: 3000
  }, async (req, res) => {
    res.setHeader('Cache-Control', 'no-store')
    res.setHeader('X-Content-Type-Options', 'nosniff')
    function end(code) {
      res.writeHead(code)
      res.end()
    }
    const h = req.headers
    if (req.url !== '/breach/v1/count') return end(404)
    if (req.method !== 'POST') return end(405)
    if (h.origin !== origin || h.cookie !== undefined || h.authorization !== undefined) return end(403)
    res.setHeader('Access-Control-Allow-Origin', origin)
    if (h['content-type']?.split(';')[0].trim().toLowerCase() !== 'text/plain' ||
        h['content-encoding']) return end(415)
    const size = Number(h['content-length'])
    if (!(size > 0 && size <= 32) || h['transfer-encoding']) return end(413)
    try {
      let payload = ''
      for await (const chunk of req) {
        payload += chunk.toString('latin1')
        if (payload.length > 32) return end(413)
      }
      if (payload.length !== size) return end(400)
      if (payload === 'check') return end(204) // connectivity only, no write
      const fields = allowed.get(payload)
      if (!fields) return end(400)
      if (!permit()) return end(429)
      store.add(...fields)
      end(204)
    } catch {
      if (!res.headersSent) end(503)
    }
  })
  server.maxConnections = 64
  return server
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  if (process.env.LISTEN_PID !== String(process.pid) || process.env.LISTEN_FDS !== '1' ||
      !process.env.STATE_DIRECTORY) throw new Error('Expected systemd socket and state directory')
  const counts = openCounts(join(process.env.STATE_DIRECTORY, 'counts.sqlite'))
  const server = collector(counts)
  server.listen({fd: 3})
  process.once('SIGTERM', () => server.close(() => counts.close()))
}
