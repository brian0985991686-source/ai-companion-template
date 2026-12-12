// 📚 陪我讀書（番茄鐘陪伴模式）：☰ →「陪我讀書」才載入（ui.js）。
// 專心時：她安靜陪你，畫面只剩倒數，Live2D 停止繪圖、她主動傳的話也先不跳（body.gm-open），一秒只更新一次數字，很省電。
// 休息時：畫面縮到下面，她出現跟你聊天（雲端 study.py 用她的語氣講一句，有聲音就念出來）。
// 連續坐太久（預設 50 分鐘）：休息時她會叫你站起來動一動，要按「我起來了」才算。
// 時間用「幾點結束」記，鎖螢幕再回來也對；鎖螢幕時時間到了，雲端會從 Discord 叫你。
const W = window.whale
const UI = W.ui
const KEY = 'study_state'
const SET = 'study_settings'

const css = document.createElement('style')
css.textContent = `
.st-wrap{position:fixed;inset:0;z-index:62;background:#0e1420;color:#e8eef8;display:flex;flex-direction:column;align-items:center;justify-content:center;
  padding:calc(var(--safe-t) + 12px) 18px calc(var(--safe-b) + 16px);font-family:var(--font);transition:top .25s}
.st-wrap.hidden{display:none}
.st-wrap.mini{inset:auto 0 0 0;top:auto;border-radius:22px 22px 0 0;background:var(--surface-solid);color:var(--text);box-shadow:0 -10px 30px rgba(0,0,0,.35);padding-top:14px;justify-content:flex-start}
.st-x{position:absolute;top:calc(var(--safe-t) + 10px);right:14px;width:38px;height:38px;border-radius:50%;border:1px solid rgba(255,255,255,.2);background:transparent;color:inherit;font-size:16px}
.st-wrap.mini .st-x{top:10px;border-color:var(--border)}
.st-task{font-size:15px;opacity:.75;margin-bottom:6px;text-align:center}
.st-time{font-size:min(24vw,108px);font-weight:200;letter-spacing:2px;font-variant-numeric:tabular-nums;line-height:1}
.st-wrap.mini .st-time{font-size:44px;font-weight:300}
.st-sub{font-size:14px;opacity:.7;margin:10px 0 18px;text-align:center;min-height:20px;line-height:1.6}
.st-row{display:flex;gap:10px;flex-wrap:wrap;justify-content:center}
.st-btn{min-height:46px;padding:0 20px;border-radius:14px;border:1px solid rgba(255,255,255,.22);background:rgba(255,255,255,.06);color:inherit;font-size:16px}
.st-wrap.mini .st-btn{border-color:var(--border);background:var(--surface-2)}
.st-btn.pri,.st-wrap.mini .st-btn.pri{background:var(--tint);border-color:transparent;color:var(--on-tint,#fff);font-weight:700}
.st-form{width:min(92vw,380px);display:flex;flex-direction:column;gap:12px}
.st-form label{font-size:13px;opacity:.75}
.st-form input{height:46px;border-radius:12px;border:1px solid rgba(255,255,255,.2);background:rgba(255,255,255,.06);color:inherit;font-size:17px;padding:0 12px}
.st-seg{display:flex;gap:6px;flex-wrap:wrap}
.st-seg button{flex:1;min-height:38px;border-radius:999px;border:1px solid rgba(255,255,255,.2);background:transparent;color:inherit;font-size:14px}
.st-seg button.on{background:var(--tint);border-color:transparent;color:var(--on-tint,#fff);font-weight:700}
.st-dots{font-size:18px;letter-spacing:4px;margin-top:14px;opacity:.85}
.st-stand{background:rgba(255,179,71,.15);border:1px solid #ffb347;border-radius:14px;padding:10px 14px;margin:0 0 12px;font-size:14px;line-height:1.7;text-align:left}
.st-today{font-size:13px;opacity:.65;margin-top:16px;text-align:center}
.st-banner{position:absolute;bottom:calc(var(--safe-b) + 90px);left:50%;transform:translateX(-50%);background:rgba(255,179,71,.2);border:1px solid #ffb347;border-radius:12px;padding:8px 14px;font-size:14px}
`
document.head.appendChild(css)

const wrap = document.createElement('div')
wrap.className = 'st-wrap hidden'
wrap.setAttribute('role', 'dialog')
wrap.setAttribute('aria-label', '陪我讀書')
document.body.appendChild(wrap)

const QUIET = ['📖 她在旁邊看自己的書', '✏️ 她在旁邊寫東西，偶爾偷看你', '🎧 她戴著耳機，安靜陪你', '😴 她趴在桌上看你讀', '🍵 她幫你倒了一杯水，沒吵你']
const BACK = ['剛剛跑去滑手機了吼。', '你去哪了？專心一點。', '回來了？繼續。']
const pick = (a) => a[Math.floor(Math.random() * a.length)]
const pad = (n) => String(n).padStart(2, '0')
const fmt = (ms) => { const s = Math.max(0, Math.round(ms / 1000)); return `${pad(Math.floor(s / 60))}:${pad(s % 60)}` }

let cfg = Object.assign({ task: '', focus: 25, brk: 5, long: 15, stand: 50 }, safe(() => JSON.parse(localStorage.getItem(SET))) || {})
let st = safe(() => JSON.parse(localStorage.getItem(KEY))) || null
let tick = 0, hiddenAt = 0, quietI = 0, banner = false, today = null
function safe(fn) { try { return fn() } catch { return null } }
const save = () => { if (st) localStorage.setItem(KEY, JSON.stringify(st)); else localStorage.removeItem(KEY) }

async function post(body) {
  try {
    const r = await fetch('/api/study', {
      method: 'POST', credentials: 'same-origin', headers: W.apiHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ session: st?.session, task: st?.task, brk: st?.brk, ...body }),
    })
    return r.ok ? await r.json() : {}
  } catch { return {} }
}
// 她講一句：休息時才有聲音和 Live2D；專心時就只在畫面上小小顯示
async function talk(kind, detail = '', fb) {
  const j = await post({ kind, detail, phase: st?.phase, end_at: st ? Math.round(st.endAt / 1000) : 0 })
  const line = j.line || fb
  if (!line) return
  const sub = wrap.querySelector('.st-sub')
  if (sub) sub.textContent = '🐋 ' + line
  if (st?.phase !== 'focus') W.speak?.(line, { subtitle: true, actions: j.actions || [] })
}
const buzz = (p = [200, 100, 200]) => { try { navigator.vibrate?.(p) } catch {} }

// ---------------- 畫面 ----------------
function setup() {
  wrap.className = 'st-wrap'
  document.body.classList.remove('gm-open')
  const seg = (k, opts, unit) => `<div class="st-seg" data-k="${k}">${opts.map((v) => `<button type="button" data-v="${v}" class="${cfg[k] === v ? 'on' : ''}">${v}${unit}</button>`).join('')}</div>`
  wrap.innerHTML = `<button class="st-x" type="button" aria-label="關閉">✕</button>
    <div class="st-form">
      <div style="font-size:22px;font-weight:800;text-align:center">📚 陪我讀書</div>
      <div style="font-size:13px;opacity:.7;text-align:center;line-height:1.6">專心的時候她安靜陪你，休息才聊天。<br>坐太久她會叫你起來動一動。</div>
      <label>要讀／要做什麼（可以不填）</label><input maxlength="30" placeholder="例如：數學考卷、報告" value="">
      <label>專心多久</label>${seg('focus', [25, 45, 50, 60], ' 分')}
      <label>休息多久（每 4 輪長休息 ${cfg.long} 分）</label>${seg('brk', [5, 10, 15], ' 分')}
      <label>坐多久要叫你起來動</label>${seg('stand', [30, 50, 60, 90], ' 分')}
      <button type="button" class="st-btn pri" data-go>開始</button>
      <div class="st-today"></div>
    </div>`
  wrap.querySelector('input').value = cfg.task || ''
  wrap.querySelectorAll('.st-seg').forEach((s) => s.addEventListener('click', (e) => {
    const b = e.target.closest('button'); if (!b) return
    cfg[s.dataset.k] = +b.dataset.v
    s.querySelectorAll('button').forEach((x) => x.classList.toggle('on', x === b))
  }))
  wrap.querySelector('[data-go]').addEventListener('click', () => {
    cfg.task = wrap.querySelector('input').value.trim()
    localStorage.setItem(SET, JSON.stringify(cfg))
    begin()
  })
  wrap.querySelector('.st-x').addEventListener('click', close)
  fetch('/api/study', { credentials: 'same-origin', headers: W.apiHeaders() }).then((r) => r.json()).then((j) => {
    today = j
    const el = wrap.querySelector('.st-today')
    if (el && j.today) el.textContent = `今天 ${j.today.pomos || 0} 個番茄鐘・${j.today.min || 0} 分鐘　這 7 天 ${j.week?.min || 0} 分鐘`
  }).catch(() => {})
}

function begin() {
  const now = Date.now()
  st = { session: Math.random().toString(36).slice(2, 10) + now.toString(36), task: cfg.task, focus: cfg.focus, brk: cfg.brk, long: cfg.long,
    stand: cfg.stand, phase: 'focus', endAt: now + cfg.focus * 60000, round: 1, sitStart: now, pomos: 0, stood: true }
  save()
  render()
  talk('start', `要讀：${st.task || '沒說'}，專心 ${st.focus} 分鐘`, '好，開始。我不吵你。')
}

function render() {
  clearInterval(tick)
  if (!st) return setup()
  const focus = st.phase === 'focus'
  wrap.className = 'st-wrap' + (focus ? '' : ' mini')
  document.body.classList.toggle('gm-open', focus)          // 專心時 Live2D 停止繪圖、她主動傳的話先不跳
  window.dispatchEvent(new CustomEvent('whale:games', { detail: { open: focus } }))
  const label = { focus: `第 ${st.round} 輪・專心`, break: st.round % 4 === 0 ? '長休息' : '休息', ready: '休息結束' }[st.phase]
  const needStand = st.phase !== 'focus' && !st.stood
  wrap.innerHTML = `<button class="st-x" type="button" aria-label="結束">✕</button>
    <div class="st-task">${st.task ? '📖 ' + esc(st.task) + '・' : ''}${label}</div>
    ${needStand ? `<div class="st-stand">🧍 坐了 <b>${Math.round((Date.now() - st.sitStart) / 60000)}</b> 分鐘了，起來：<br>・站起來伸懶腰 ・轉轉脖子和肩膀 ・去倒杯水、走一走</div>` : ''}
    <div class="st-time">${st.phase === 'ready' ? '00:00' : fmt(st.endAt - Date.now())}</div>
    <div class="st-sub">${focus ? QUIET[quietI % QUIET.length] : ''}</div>
    <div class="st-row"></div>
    <div class="st-dots">${'🍅'.repeat(st.pomos % 4 || (st.pomos ? 4 : 0))}${'・'.repeat(4 - (st.pomos % 4 || (st.pomos ? 4 : 0)))}</div>`
  const row = wrap.querySelector('.st-row')
  const btn = (t, fn, pri) => { const b = document.createElement('button'); b.type = 'button'; b.className = 'st-btn' + (pri ? ' pri' : ''); b.textContent = t; b.addEventListener('click', fn); row.appendChild(b) }
  if (focus) btn('提早休息', () => toBreak(true))
  if (needStand) btn('我起來了', () => { st.stood = true; st.sitStart = Date.now(); save(); render(); W.speak?.(pick(['乖。', '這才對。', '動一動舒服多了吧。']), { subtitle: true }) }, true)
  if (st.phase === 'break') btn('不休息了，繼續讀', () => toFocus())
  if (st.phase === 'ready') btn('開始下一輪', () => toFocus(), true)
  btn('結束', finish)
  wrap.querySelector('.st-x').addEventListener('click', finish)
  const timeEl = wrap.querySelector('.st-time')
  tick = setInterval(() => {
    if (document.hidden || !st) return
    const left = st.endAt - Date.now()
    if (st.phase !== 'ready') timeEl.textContent = fmt(left)
    if (st.phase === 'focus') {
      // 每 5 分鐘換一下她在做什麼（不叫 AI）
      const q = Math.floor((Date.now() - (st.endAt - st.focus * 60000)) / 300000)
      if (q !== quietI) { quietI = q; const s = wrap.querySelector('.st-sub'); if (s && !s.textContent.startsWith('🐋')) s.textContent = QUIET[q % QUIET.length] }
      // 坐超過門檻 30 分鐘還在專心：小小提醒一次（不叫 AI）
      if (!banner && Date.now() - st.sitStart > (st.stand + 30) * 60000) {
        banner = true; buzz([120])
        wrap.insertAdjacentHTML('beforeend', '<div class="st-banner">🐋 坐太久了，這輪結束一定要起來動。</div>')
      }
      if (left <= 0) toBreak(false)
    } else if (st.phase === 'break' && left <= 0) toReady()
  }, 1000)
}
const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))

function toBreak(early) {
  const now = Date.now()
  const startedAt = st.endAt - st.focus * 60000
  const mins = Math.max(0, Math.round((Math.min(now, st.endAt) - startedAt) / 60000))
  // 鎖螢幕錯過了：休息從原本該結束的時間算
  const from = early ? now : Math.min(now, st.endAt)
  const full = !early || mins >= st.focus * 0.6
  if (full) st.pomos++
  const long = full && st.pomos % 4 === 0
  st.phase = 'break'
  st.endAt = from + (long ? st.long : st.brk) * 60000
  const sat = Math.round((now - st.sitStart) / 60000)
  st.stood = sat < st.stand
  banner = false
  save()
  buzz()
  render()
  if (st.endAt <= now) return toReady()
  const detail = `第 ${st.round} 輪專心了 ${mins} 分鐘${early ? '（提早休息）' : ''}，今天這段第 ${st.pomos} 個番茄鐘，已經連續坐了 ${sat} 分鐘，在讀：${st.task || '沒說'}`
  post({ kind: st.stood ? 'break' : 'stand', minutes: full ? mins : 0, phase: 'break', end_at: Math.round(st.endAt / 1000), detail }).then((j) => {
    const line = j.line || (st?.stood === false ? '坐太久了，站起來動一動。' : '時間到，休息一下。')
    const s = wrap.querySelector('.st-sub'); if (s) s.textContent = '🐋 ' + line
    W.speak?.(line, { subtitle: true, actions: j.actions || [] })
  })
}
function toReady() {
  st.phase = 'ready'
  save(); buzz(); render()
  const lazy = !st.stood ? '他剛剛休息根本沒起來動' : ''
  talk('back', `休息結束，接下來第 ${st.round + 1} 輪。${lazy}`, lazy ? '你剛剛根本沒起來吧。回去讀。' : '休息結束，回來。')
}
function toFocus() {
  const now = Date.now()
  st.round++
  st.phase = 'focus'
  st.endAt = now + st.focus * 60000
  if (!st.stood) { /* 沒起來就繼續算坐著的時間 */ } else if (now - st.sitStart > 60000) st.sitStart = now
  quietI = 0
  save(); render()
  post({ kind: 'phase', phase: 'focus', end_at: Math.round(st.endAt / 1000) })
}
async function finish() {
  if (!st) return close()
  if (st.phase === 'focus') {
    const mins = Math.round((Date.now() - (st.endAt - st.focus * 60000)) / 60000)
    if (mins >= st.focus * 0.6) { st.pomos++; await post({ kind: 'stand', minutes: mins, quiet: 1 }) }
  }
  clearInterval(tick)
  const j = await post({ kind: 'end', detail: `第 ${st.round} 輪結束` })
  const sum = j.summary || { pomos: st.pomos, min: 0 }
  st = null; save()
  document.body.classList.remove('gm-open')
  window.dispatchEvent(new CustomEvent('whale:games', { detail: { open: false } }))
  wrap.className = 'st-wrap mini'
  wrap.innerHTML = `<button class="st-x" type="button" aria-label="關閉">✕</button>
    <div style="font-size:20px;font-weight:800;margin:6px 0">今天辛苦了</div>
    <div class="st-sub">這段 ${sum.pomos} 個番茄鐘・${sum.min} 分鐘</div>
    <div class="st-row"><button type="button" class="st-btn pri">好</button></div>`
  wrap.querySelectorAll('button').forEach((b) => b.addEventListener('click', close))
  if (j.line) W.speak?.(j.line, { subtitle: true, actions: j.actions || [] })
}
function close() {
  clearInterval(tick)
  wrap.classList.add('hidden')
  if (!st) {
    document.body.classList.remove('gm-open')
    window.dispatchEvent(new CustomEvent('whale:games', { detail: { open: false } }))
  }
}

// 切走又回來：專心時偷跑去滑手機超過 2 分鐘，她會唸一句（內建，不花 AI）；時間也馬上更新
document.addEventListener('visibilitychange', () => {
  if (!st) return
  if (document.hidden) { hiddenAt = Date.now(); return }
  const away = Date.now() - hiddenAt
  if (st.phase === 'focus' && st.endAt > Date.now() && hiddenAt && away > 120000) {
    const s = wrap.querySelector('.st-sub'); if (s) s.textContent = '🐋 ' + pick(BACK)
  }
  hiddenAt = 0
  if (!wrap.classList.contains('hidden')) render()
  // 讓 tick 立刻處理錯過的時間點
  if (st.phase === 'focus' && st.endAt <= Date.now()) toBreak(false)
  else if (st.phase === 'break' && st.endAt <= Date.now()) toReady()
})

export function open() {
  UI?.closeSheets?.()
  UI?.closeDrawer?.()
  wrap.classList.remove('hidden')
  if (st) render(); else setup()
}
// 重新整理網頁時還在讀書：接著顯示
export function resume() {
  if (!st) return
  if (Date.now() - st.endAt > 6 * 3600000) { st = null; save(); return }
  open()
  if (st.phase === 'focus' && st.endAt <= Date.now()) toBreak(false)
  else if (st.phase === 'break' && st.endAt <= Date.now()) toReady()
}
