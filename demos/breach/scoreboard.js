// Hosted page only. Read the existing manual-play scoreboard, without altering the player.
const home = 'https://chimericlabs.xyz'
const receiver = 'https://share.chimericlabs.xyz/breach/v1/count'

export function referral(url, referringPage) {
  const params = url.searchParams
  for (const key of ['src', 'utm_source']) {
    const value = params.get(key)?.toLowerCase()
    if (value === 'x' || value === 'twitter') return 'x'
    if (value === 'filmkit') return 'filmkit'
  }
  if (!referringPage) return 'unknown'
  try {
    const from = new URL(referringPage)
    if (!['http:', 'https:'].includes(from.protocol)) return 'unknown'
    if (/(^|\.)(t\.co|x\.com|twitter\.com)$/.test(from.hostname)) return 'x'
    if (from.origin === home &&
        /^\/(?:research\/filmkit|watch\/research-filmkit)(?:\/|$)/.test(from.pathname)) return 'filmkit'
    return 'other'
  } catch { return 'unknown' }
}

// A visit is a visible, top-level page load. No persistent identity, even per tab.
export function scoreboard(send) {
  const seen = new Set()
  function mark(name) {
    if (!seen.has(name)) {
      seen.add(name)
      send(name)
    } else if (name !== 'visit' && name !== 'start') {
      send('extra-' + name)
    }
  }
  let lastHit = false, lastFinish = false
  function read({mode, replay, hit, reset, result, whaleResult}) {
    if (replay || !['run', 'pause', 'finish'].includes(mode)) {
      lastHit = lastFinish = false
      return
    }
    if (mode === 'pause') return
    const complete = mode === 'finish' && result
    if (mode !== 'run' && !complete) return
    mark('visit')
    mark('start')
    // The finish heading is authoritative even if a slow frame skipped the stamp.
    // Keep a hit through a cosmetic stamp change. A fresh course resets it to next.
    if (!complete && (lastFinish || reset)) lastHit = false
    const landed = complete ? whaleResult : hit || lastHit
    if (landed && !lastHit) mark('whale')
    if (complete && !lastFinish) {
      mark('finish')
      if (landed) mark('both')
    }
    lastHit = landed
    lastFinish = complete
  }
  return {visit: () => mark('visit'), read}
}

function observePlayer(doc, read) {
  const app = doc?.getElementById('app')
  if (!app) return
  const connect = () => {
    const root = app.querySelector('.br-root')
    const stamp = root?.querySelector('.br-stamp.br-whale')
    const result = root?.querySelector('[data-ui="results"]')
    const heading = root?.querySelector('[data-ui="heading"]')
    if (!stamp || !result || !heading) return
    observer.disconnect()
    const update = () => read({
      mode: root.dataset.mode,
      replay: root.classList.contains('br-watch'),
      hit: stamp.dataset.state === 'hit',
      reset: stamp.dataset.state === 'next',
      result: !result.hidden && ['Whale rider', 'Missed the whale'].includes(heading.textContent),
      whaleResult: heading.textContent === 'Whale rider'
    })
    // No ticking timer, canvas sampling, keystrokes or per-frame observers.
    const changes = new MutationObserver(update)
    changes.observe(root, {attributeFilter: ['data-mode', 'class']})
    changes.observe(stamp, {attributeFilter: ['data-state']})
    changes.observe(result, {attributeFilter: ['hidden']})
    changes.observe(heading, {childList: true, characterData: true, subtree: true})
    update()
  }
  const observer = new MutationObserver(connect)
  observer.observe(app, {childList: true, subtree: true})
  connect()
}

export function permitted(url, nav, win) {
  return url.origin === home && win === win.top && url.searchParams.get('stats') !== 'off' &&
    !nav.globalPrivacyControl && nav.doNotTrack !== '1' && win.doNotTrack !== '1' && !nav.webdriver
}

export function attach(frame, client = navigator) {
  const page = new URL(location.href)
  if (!frame || !permitted(page, client, window)) return
  const source = referral(page, document.referrer)
  const counter = scoreboard(metric => {
    // Best effort, never wait for a response or persist an offline queue.
    try {
      fetch(receiver, {
        method: 'POST', body: source + ':' + metric,
        referrerPolicy: 'no-referrer', credentials: 'omit', mode: 'cors',
        keepalive: true, cache: 'no-store', redirect: 'error'
      }).catch(() => {})
    } catch {}
  })
  function visible() {
    if (document.visibilityState !== 'visible' || document.prerendering) return
    document.removeEventListener('visibilitychange', visible)
    document.removeEventListener('prerenderingchange', visible)
    counter.visit()
    let attached
    function ready() {
      const doc = frame.contentDocument
      if (!doc?.getElementById('app') || doc === attached) return
      attached = doc
      counter.read({mode: 'home'})
      observePlayer(doc, counter.read)
    }
    frame.addEventListener('load', ready)
    ready()
  }
  document.addEventListener('visibilitychange', visible)
  document.addEventListener('prerenderingchange', visible)
  visible()
}
