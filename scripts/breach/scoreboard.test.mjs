import test from 'node:test'
import assert from 'node:assert/strict'
import {mkdtempSync, rmSync, readFileSync} from 'node:fs'
import {join} from 'node:path'
import {tmpdir} from 'node:os'
import {execFileSync} from 'node:child_process'
import {DatabaseSync} from 'node:sqlite'
import {once} from 'node:events'
import {request} from 'node:http'
import {gunzipSync} from 'node:zlib'
import {referral, permitted, scoreboard} from '../../demos/breach/scoreboard.js'
import {collector, openCounts} from './collector.mjs'

const home = 'https://chimericlabs.xyz'
const game = home + '/demos/breach/'
const source = (query, ref) => referral(new URL(game + query), ref)
test('Only fixed source labels leave the browser, including existing untagged X links', () => {
  for (const url of ['https://x.com/', 'https://mobile.twitter.com/u', 'https://t.co/a?b=1']) {
    assert.equal(source('',url), 'x')
  }
  for (const url of [home+'/research/filmkit/#gptina',home+'/watch/research-filmkit/gptina/']) {
    assert.equal(source('', url), 'filmkit')
  }
  for (const url of ['https://notx.com/', 'https://x.com.example.org/', home+'/research/filmkit-fake/',
    'https://other.example/research/filmkit/']) assert.equal(source('', url), 'other')
  for (const url of ['', 'invalid', 'data:text/plain,x.com']) assert.equal(source('', url), 'unknown')
  assert.equal(source('?src=x',''), 'x')
  assert.equal(source('?utm_source=Twitter', ''), 'x')
  assert.equal(source('?src=filmkit', ''), 'filmkit')
  assert.equal(source('?src=secret&name=alice', ''), 'unknown')
})

test('The counter only runs on a first-party top-level page, with opt outs', () => {
  const win = {}
  win.top = win
  const page = new URL(game)
  assert.equal(permitted(page, {}, win), true)
  for (const nav of [{globalPrivacyControl:true},{doNotTrack:'1'},{webdriver:true}]) {
    assert.equal(permitted(page,nav,win),false)
  }
  assert.equal(permitted(page, {}, {top:win}), false)
  assert.equal(permitted(new URL('file:///BREACH.html'), {}, win), false)
  assert.equal(permitted(new URL(game+'?stats=off'), {}, win), false)
})

const run = {mode:'run',reset:true}, hit = {mode:'run',hit:true}, done = {mode:'finish', result:true}
const win = {...done,whaleResult:true}
function trace(states) {
  const messages = []
  const page = scoreboard(x=>messages.push(x))
  page.visit()
  page.visit()
  for (const state of states) page.read(state)
  return messages
}

test('Replay, outfit preview, failed launch and loading are never a start', () => {
  assert.deepEqual(trace([{mode:'loading'},{mode:'error'},{mode:'home'},
    {...run,replay:true},{...hit,replay:true},{...win,replay:true}, {mode:'pause'}]), ['visit'])
})

test('Pause, resume, duplicate HUD changes and a finish are counted once', () => {
  assert.deepEqual(trace([run,run,{mode:'pause'},run,hit,{mode:'pause'},hit,win,win]),
    ['visit','start','whale','finish','both'])
})

test('An abandoned landing and a different missed finish never make a win', () => {
  assert.deepEqual(trace([run,hit,{mode:'home'},run,done]), ['visit','start','whale','finish'])
  assert.deepEqual(trace([run,hit,run,done]), ['visit','start','whale','finish'])
  assert.deepEqual(trace([run,hit]), ['visit','start','whale'])
  assert.deepEqual(trace([run,hit,run,hit,win]), ['visit','start','whale','extra-whale','finish','both'])
  assert.deepEqual(trace([run,hit,{mode:'run'}, {mode:'finish',result:false},win]),
    ['visit','start','whale','finish','both'])
  assert.deepEqual(trace([run,done]), ['visit','start','finish'])
})

test('Retry totals are separate from visit counts, including skipped HUD frames', () => {
  assert.deepEqual(trace([run,done,run,win,run,hit,win]),
    ['visit','start','finish','whale','extra-finish','both','extra-whale','extra-finish','extra-both'])
})

test('Shipped player retains the scoreboard contract', () => {
  const html = readFileSync(new URL('../../demos/breach/game.card.html', import.meta.url),'utf8')
  const capsule = html.match(/<script id="capsule" [^>]*>([A-Za-z0-9+/=]+)<\/script>/)[1]
  const data = JSON.parse(gunzipSync(Buffer.from(capsule,'base64')))
  const ui = data.sources['Interface.mjs']
  for (const bit of ["root.dataset.mode = mode", "root.classList.toggle('br-watch'", 'br-whale',
    "stampsDOM[i].dataset.state = state", "v.hits?.[3] ? 'Whale rider'", 'show(ui.results, result)',
    'data-ui="heading"', 'data-ui="results"']) assert(ui.includes(bit), 'Recheck HUD: ' + bit)
  assert.match(data.sources['Line.mjs'], /if\(i===3\)s\.caught=hit/)
})

async function fixture(t) {
  const dir = mkdtempSync(join(tmpdir(), 'breach-check-'))
  const path = join(dir,'counts.sqlite'), socketPath = join(dir,'counter.sock')
  const db = openCounts(path)
  const server = collector(db)
  server.listen(socketPath)
  await once(server, 'listening')
  t.after(async () => {
    server.closeAllConnections()
    await new Promise(resolve => server.close(resolve))
    db.close()
    rmSync(dir, {recursive:true, force:true})
  })
  function send(body, {origin=home, route='/breach/v1/count', method='POST', headers={}} = {}) {
    return new Promise((resolve,reject)=>{
      const r = request({socketPath, method, path:route, headers:{
        origin, 'content-type':'text/plain;charset=UTF-8','content-length':Buffer.byteLength(body),...headers
      }}, response=>{
        let data=''
        response.on('data',chunk=>{data+=chunk})
        response.on('end',()=>resolve({status:response.statusCode,headers:response.headers,data}))
      })
      r.on('error',reject)
      r.end(body)
    })
  }
  return {send,path}
}

test('Only exact allowlisted aggregate events on the site-origin POST can write', async t=>{
  const {send,path} = await fixture(t)
  const check = await send('check')
  assert.equal(check.status,204)
  assert.equal(check.headers['access-control-allow-origin'],home)
  assert.equal(check.headers['set-cookie'],undefined)
  assert.equal(check.headers['access-control-allow-credentials'],undefined)
  for (const [body,opts,status] of [
    ['x:visit',{origin:'https://other.example'},403],['',{method:'GET'},405],
    ['x:visit',{route:'/breach/v1/count?name=alice'},404], ['x:visit',{route:'/totals'},404],
    ['x:visit',{headers:{'content-type':'application/json'}},415],
    ['x:visit',{headers:{cookie:'player=alice'}},403],['x:visit',{headers:{authorization:'foo'}},403],
    ['x:visit',{headers:{cookie:''}},403],
    ['x:visit:alice',{},400], ['filmkit:bad',{},400],['name:visit',{},400],
    ['x:visit\n',{},400],['x:visit'.repeat(10),{},413]
  ]) {
    const response = await send(body,opts)
    assert.equal(response.status,status)
    assert.equal(response.data,'')
  }
  const reader = new DatabaseSync(path, {readOnly:true})
  assert.deepEqual(reader.prepare('SELECT * FROM totals').all(), [])
  reader.close()
})

test('Parallel requests sum into fixed buckets, survive reopening, and read back privately', async t=>{
  const {send,path} = await fixture(t)
  const events = Array(16).fill('x:visit').concat('x:start','x:finish','x:whale','x:both',
     'x:extra-finish','x:extra-whale','x:extra-both','filmkit:visit','filmkit:start','other:visit')
  const results = await Promise.all(events.map(e => send(e,{headers:{'user-agent':'fixture-private','x-forwarded-for':'192.0.2.40'}})))
  assert(results.every(r=>r.status===204 && r.data===''))
  const reader = new DatabaseSync(path,{readOnly:true})
  assert.deepEqual(reader.prepare('PRAGMA table_info(totals)').all().map(c=>c.name),['day','source','metric','n'])
  assert.equal(reader.prepare('SELECT count(*) AS n FROM totals').get().n, 11)
  reader.close()
  const script = "import runpy,sys,sqlite3,json; r=runpy.run_path('scripts/breach/report.py'); print(json.dumps(r['summary'](sqlite3.connect(sys.argv[1]),'')))"
  const report = JSON.parse(execFileSync('python3',['-B','-c',script,path]))
  assert.deepEqual(report.x, {visit:16,start:1,finish:1,whale:1,both:1,all_finishes:2,all_landings:2,all_both:2})
  assert.equal(report.filmkit.visit,1)
  assert.equal(report.total.visit,18)
  assert.equal(report.total.start,2)
  assert.equal(report.unknown.visit,0)
  const file = readFileSync(path)
  assert(!file.includes('fixture-private') && !file.includes('192.0.2.40'))
})
