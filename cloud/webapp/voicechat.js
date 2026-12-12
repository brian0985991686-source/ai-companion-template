// 🎙️ 聊天裡的語音訊息（像 LINE）：
//  ・你按住說話 → 聊天紀錄裡是一顆「▶ 0:04」的語音泡泡（下面小字是辨識出來的字）。
//  ・你用說的，她就用語音回（就算 🔊 關著），她那句也是一顆語音泡泡，點了就重播。
//  ・💬 聊天紀錄最下面多一顆「按住說話」，不用切回主畫面。
// 錄音只存在這支手機（IndexedDB，最近 60 則），不會傳到伺服器存起來（伺服器只拿去辨識成字）。
const W = window.whale
const KEEP = 60
const PREF = 'whale_voice_reply'

const css = document.createElement('style')
css.textContent = `
.vc-pill{display:flex;align-items:center;gap:8px;min-width:120px;padding:6px 10px;margin:-2px -4px 6px;border-radius:14px;border:none;color:inherit;background:rgba(255,255,255,.14);font-size:14px}
.msg.user .vc-pill{background:rgba(255,255,255,.22)}
.vc-pill .pl{width:26px;height:26px;border-radius:50%;display:grid;place-items:center;background:rgba(255,255,255,.9);color:#1d3557;font-size:12px;flex:none}
.vc-wave{display:flex;align-items:center;gap:2px;flex:1;height:18px}
.vc-wave i{display:block;width:3px;border-radius:2px;background:currentColor;opacity:.75}
.vc-pill.playing .vc-wave i{animation:vcw .8s ease-in-out infinite alternate}
@keyframes vcw{to{transform:scaleY(.35)}}
.msg.vc-has .vc-tx{display:block;font-size:13px;opacity:.78}
.vc-dock{display:flex;gap:8px;align-items:center;padding:10px 4px calc(env(safe-area-inset-bottom) + 4px);border-top:1px solid rgba(255,255,255,.08)}
.vc-hold{flex:1;height:46px;border-radius:23px;border:1px solid rgba(255,255,255,.22);background:rgba(255,255,255,.08);color:inherit;font-size:16px;touch-action:none;user-select:none;-webkit-user-select:none}
.vc-hold.rec{background:rgba(255,80,110,.35);border-color:rgba(255,130,150,.7)}
.vc-opt{font-size:12px;opacity:.75;display:flex;align-items:center;gap:4px;white-space:nowrap}
`
document.head.appendChild(css)

// ---------------- IndexedDB ----------------
let dbp = null
function db() {
  dbp = dbp || new Promise((ok, bad) => {
    const r = indexedDB.open('wei_voice', 1)
    r.onupgradeneeded = () => r.result.createObjectStore('msgs', { keyPath: 'id', autoIncrement: true })
    r.onsuccess = () => ok(r.result)
    r.onerror = () => bad(r.error)
  })
  return dbp
}
async function all() {
  const d = await db()
  return new Promise((ok) => {
    const q = d.transaction('msgs').objectStore('msgs').getAll()
    q.onsuccess = () => ok(q.result || [])
    q.onerror = () => ok([])
  })
}
async function put(rec) {
  const d = await db()
  await new Promise((ok) => {
    const tx = d.transaction('msgs', 'readwrite')
    const st = tx.objectStore('msgs')
    st.add(rec)
    const c = st.getAllKeys()
    c.onsuccess = () => { const ks = c.result || []; for (const k of ks.slice(0, Math.max(0, ks.length - KEEP))) st.delete(k) }
    tx.oncomplete = ok
    tx.onerror = ok
  })
  cache = null
}

// 聊天紀錄裡的字跟存的錄音對起來：去掉【動作】[標記] 和空白，比前 24 個字
const norm = (t) => String(t || '').replace(/【[^】]*】|\[[^\]]*\]|<@!?\d+>/g, '').replace(/\s+/g, '').slice(0, 24)
let cache = null
async function records() {
  if (!cache) cache = await all().catch(() => [])
  return cache
}

function b64Blob(b64, type = 'audio/mpeg') {
  const bin = atob(b64)
  const u = new Uint8Array(bin.length)
  for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i)
  return new Blob([u], { type })
}

// app.js 每次聊完會呼叫
W.onExchange = async ({ text, voice, secs, reply, audio }) => {
  try {
    if (voice && text) await put({ role: 'user', key: norm(text), blob: voice, secs: secs || 1, ts: Date.now() })
    if (voice && audio && reply) {
      const blob = b64Blob(audio)
      await put({ role: 'assistant', key: norm(reply), blob, secs: Math.max(1, Math.round(reply.length * 0.24)), ts: Date.now() })
    }
  } catch (e) { console.warn('[voicechat] 存錄音失敗', e) }
  if (voice && !document.getElementById('history-drawer')?.classList.contains('hidden')) {
    try { await W.loadHistory?.() } catch {}
  }
}

// ---------------- 泡泡 ----------------
let playing = null
function stopPlaying() {
  if (!playing) return
  try { playing.stop() } catch {}
  playing.p.classList.remove('playing')
  playing.p.querySelector('.pl').textContent = '▶'
  playing = null
}
function play(pill, blob, role) {
  if (playing) { const same = playing.p === pill; stopPlaying(); if (same) return }
  pill.classList.add('playing')
  pill.querySelector('.pl').textContent = '❚❚'
  // 👄 她的語音：走 app.js 的播放路線，Live2D 嘴巴會跟著動（2026-12-08）
  if (role === 'assistant' && W.playBlob) {
    const me = { p: pill, stop: () => W.stopVoice?.() }
    playing = me
    const end = () => { if (playing === me) { pill.classList.remove('playing'); pill.querySelector('.pl').textContent = '▶'; playing = null } }
    const text = pill.parentElement?.querySelector('.vc-tx')?.textContent || ''
    W.playBlob(blob, text).then(() => {
      const t = setInterval(() => { if (playing !== me || !W.isAudioPlaying?.()) { clearInterval(t); end() } }, 200)
    }).catch(end)
    return
  }
  const url = URL.createObjectURL(blob)
  const a = new Audio(url)
  a.playsInline = true
  const end = () => { pill.classList.remove('playing'); pill.querySelector('.pl').textContent = '▶'; URL.revokeObjectURL(url); if (playing?.p === pill) playing = null }
  a.onended = end
  a.onerror = end
  a.onloadedmetadata = () => { if (isFinite(a.duration)) pill.querySelector('.sec').textContent = mmss(a.duration) }
  playing = { p: pill, stop: () => { a.pause(); URL.revokeObjectURL(url) } }
  a.play().catch(end)
}
const mmss = (s) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, '0')}`

async function decorate() {
  const list = document.getElementById('history-list')
  if (!list) return
  const msgs = [...list.querySelectorAll('.msg:not([data-vc])')]
  if (!msgs.length) return
  const recs = await records()
  const used = new Set()
  for (const el of msgs) {
    el.dataset.vc = '1'
    const role = el.classList.contains('user') ? 'user' : 'assistant'
    const k = norm(el.textContent)
    if (!k) continue
    const r = [...recs].reverse().find((x) => x.role === role && x.key === k && !used.has(x.id))
    if (!r) continue
    used.add(r.id)
    const text = el.textContent
    el.textContent = ''
    el.classList.add('vc-has')
    const pill = document.createElement('button')
    pill.type = 'button'
    pill.className = 'vc-pill'
    pill.setAttribute('aria-label', (role === 'user' ? '你的語音 ' : '她的語音 ') + mmss(r.secs))
    const bars = Array.from({ length: Math.min(22, 6 + r.secs * 2) }, (_, i) => `<i style="height:${6 + Math.round(Math.abs(Math.sin(i * 1.7 + r.secs)) * 12)}px"></i>`).join('')
    pill.innerHTML = `<span class="pl">▶</span><span class="vc-wave">${bars}</span><span class="sec">${mmss(r.secs)}</span>`
    pill.addEventListener('click', (e) => { e.stopPropagation(); play(pill, r.blob, role) })
    const tx = document.createElement('span')
    tx.className = 'vc-tx'
    tx.textContent = text.replace(/【[^】]*】/g, '').trim()
    el.append(pill, tx)
  }
}

function setup() {
  const list = document.getElementById('history-list')
  const sheet = document.querySelector('#history-drawer .drawer-sheet')
  if (!list || !sheet) return
  new MutationObserver(() => decorate()).observe(list, { childList: true })
  // 聊天紀錄最下面：按住說話
  const dock = document.createElement('div')
  dock.className = 'vc-dock'
  dock.innerHTML = `<button type="button" class="vc-hold" aria-label="按住說話，放開送出">🎤 按住說話</button>
    <label class="vc-opt"><input type="checkbox"> 她用語音回</label>`
  const hold = dock.querySelector('.vc-hold')
  const opt = dock.querySelector('input')
  opt.checked = localStorage.getItem(PREF) !== '0'
  opt.addEventListener('change', () => localStorage.setItem(PREF, opt.checked ? '1' : '0'))
  const down = (e) => { e.preventDefault(); hold.setPointerCapture?.(e.pointerId); hold.classList.add('rec'); hold.textContent = '🔴 放開送出'; W.startRecording?.() }
  const up = (e) => { e?.preventDefault?.(); if (!hold.classList.contains('rec')) return; hold.classList.remove('rec'); hold.textContent = '🎤 按住說話'; W.stopRecording?.() }
  hold.addEventListener('pointerdown', down)
  hold.addEventListener('pointerup', up)
  hold.addEventListener('pointercancel', up)
  hold.addEventListener('contextmenu', (e) => e.preventDefault())
  sheet.appendChild(dock)
  decorate()
}
setup()
