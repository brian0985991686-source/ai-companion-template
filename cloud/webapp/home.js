// 🏠 主畫面（新版）：
//   1. 上面那排透明小膠囊（vitals.js：課表、心情、在哪、肚子、生理期、🤒）點一下 → 打開「今天」面板：
//      今天剩下的課、下一個提醒、她的心情／在幹嘛／肚子條／生理期／生病，加上 餵她、她的一天、行事曆 捷徑
//   2. ＋ 快捷列：照片、貼圖、互動、餵她、遊戲、讀書、畫圖…（點了等於按原本的按鈕）
//   3. 打字列一直都在：有字才出現 ↑ 送出，沒字時是 🎙️ 點一下錄音
// 🔋 省電：面板打開時才抓資料（1 分鐘內不重抓），不花 AI 額度。
const W = window.whale
const $ = (s, r = document) => r.querySelector(s)
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))

const box = $('#today')
let open = false
let data = { w: null, s: null }

async function get(url) {
  try {
    const r = await fetch(url, { credentials: 'same-origin', headers: W?.apiHeaders?.() || {} })
    if (!r.ok) return null
    return await r.json()
  } catch { return null }
}
function splitNow(t) {              // "微積分 @E301（10:10–12:00）" → { what, time }
  const m = String(t || '').match(/^(.*?)（([^）]*)）\s*$/)
  return m ? { what: m[1], time: m[2] } : { what: String(t || ''), time: '' }
}
function splitNext(t) {             // "13:20 英文" → { hm, what }
  const m = String(t || '').match(/^(\d{1,2}:\d{2})\s*(.*)$/)
  return m ? { hm: m[1], what: m[2] } : { hm: '', what: String(t || '') }
}

// ---------- 今天面板（點上面那排小膠囊打開） ----------
function render() {
  if (!open) { box.classList.add('hidden'); syncChips(); return }
  const w = data.w || {}, s = data.s
  const tl = []
  if (s?.has) {
    for (const n of (s.now || []).map(splitNow)) tl.push(`<li class="now"><b>現在</b><span>${esc(n.what)}　${esc(n.time)}</span></li>`)
    for (const n of (s.next || []).map(splitNext)) tl.push(`<li><b>${esc(n.hm)}</b><span>${esc(n.what)}</span></li>`)
  } else if (w.class_now || w.class_next) {
    if (w.class_now) tl.push(`<li class="now"><b>現在</b><span>${esc(w.class_now.what)}　→${esc(w.class_now.end)}</span></li>`)
    if (w.class_next) tl.push(`<li><b>${esc(w.class_next.hm)}</b><span>${esc(w.class_next.what)}</span></li>`)
  }
  const tm = w.class_tomorrow
  const lines = []
  const h = w.hunger
  if (h) {
    const v = Math.max(0, Math.min(100, h.value ?? 50))
    const col = v < 15 ? '#ff5b6e' : v < 35 ? '#ffb648' : '#3fd27c'
    lines.push(`<div class="td-line td-hunger"><span>${esc(h.emoji || '🍙')} 肚子：${esc(h.label || '')}</span><i class="td-meter"><b style="width:${Math.max(4, v)}%;background:${col}"></b></i></div>`)
    if (h.last?.what) lines.push(`<div class="td-line td-sub">上一次吃：${esc(h.last.what)}${h.skipped ? `・${esc(typeof h.skipped === 'string' ? h.skipped : '剛剛跳過一餐（還很飽）')}` : ''}</div>`)
  }
  if (w.period) lines.push(`<div class="td-line td-pink"><i class="pdot"></i>${esc(w.period.text || (w.period.soon ? '生理期快來了' : `生理期第 ${w.period.day} 天`))}${w.period.soon ? '，可能比較容易煩' : '，身體不太舒服，對她溫柔一點'}</div>`)
  if (w.sick) lines.push(`<div class="td-line td-warn">🤒 ${esc(w.sick.name)}${w.sick.severity != null ? `（嚴重度 ${esc(w.sick.severity)}）` : ''}</div>`)

  box.classList.remove('hidden')
  box.innerHTML = `<div class="td-more" role="dialog" aria-label="今天">
    <div class="td-head"><b>今天</b><button type="button" class="td-x" data-act="close" aria-label="收起">✕</button></div>
    <div class="td-cols">
      <section>
        <h5>📚 我的課表</h5>
        ${tl.length ? `<ul class="td-tl">${tl.join('')}</ul>`
          : `<div class="td-line">${s && !s.has ? '還沒上傳課表' : '今天沒課了'}${tm ? `<div class="td-sub">明天 ${esc(tm.hm)} ${esc(tm.what)}</div>` : ''}</div>`}
        ${w.next ? `<h5>${w.next.alarm ? '⏰' : '🔔'} 下一個提醒</h5><div class="td-line">${esc(w.next.when)}　${esc(w.next.title)}${w.next.late ? '（過了）' : ''}</div>` : ''}
      </section>
      <section class="${w.period ? 'period' : ''}">
        <h5>🐋 ${esc(w.name || '蔚')}現在</h5>
        <div class="td-line td-big">${esc(w.emoji || '🙂')} ${esc(w.mood || '—')}</div>
        ${w.doing ? `<div class="td-line td-sub">${esc(w.doing)}${w.where ? '・📍' + esc(w.where) : ''}</div>` : ''}
        ${lines.join('')}
      </section>
    </div>
    <div class="td-acts">
      <button type="button" data-go="身體">🍙 餵她・照顧她</button>
      <button type="button" data-go="她的一天">🗺️ 她的一天</button>
      <button type="button" data-act="cal">${s && !s.has ? '📋 上傳課表' : '📅 行事曆'}</button>
    </div>
  </div>`
  syncChips()
}
function syncChips() {
  const v = $('#vitals')
  if (v) { v.classList.toggle('open', open); v.setAttribute('aria-expanded', String(open)) }
}

box.addEventListener('click', (e) => {
  const go = e.target.closest('[data-go]')
  if (go) { setOpen(false); return clickLegacy(go.dataset.go) }
  const a = e.target.closest('[data-act]')?.dataset.act
  if (a === 'close') setOpen(false)
  else if (a === 'cal') { setOpen(false); W.ui?.openDrawer('cal') }
})
function setOpen(v) {
  open = v
  render()
  if (v) refresh(false)
}
// 上面那排小膠囊（vitals.js）：點了不再只跳一句說明，改成打開／收起「今天」面板
document.addEventListener('click', (e) => {
  if (!e.target.closest('#vitals')) return
  e.stopPropagation()
  setOpen(!open)
}, true)
document.addEventListener('pointerdown', (e) => {
  if (open && !e.target.closest('#today, #vitals')) setOpen(false)
}, true)

let loading = false, last = 0
async function refresh(force) {
  if (loading || document.hidden) return
  if (!force && Date.now() - last < 60000) return
  loading = true
  try {
    const [w, s] = await Promise.all([get('/api/widget'), get('/api/schedule')])
    data = { w: w && !w.error ? w : data.w, s: s && !s.error ? s : data.s }
    last = Date.now()
    if (open) render()
  } finally { loading = false }
}
document.addEventListener('visibilitychange', () => { if (document.hidden && open) setOpen(false) })

// ---------- 打字列：有字才出現 ↑，沒字是 🎙️ ----------
const input = $('#text-input')
const send = $('#btn-send')
const tap = $('#btn-tap-talk')
function syncSend() {
  const has = !!input.value.trim()
  send.classList.toggle('hidden', !has)
  tap.classList.toggle('hidden', has)
}
input.addEventListener('input', syncSend)
input.addEventListener('keydown', (e) => { if (e.key === 'Enter') setTimeout(syncSend, 0) })
send.addEventListener('click', () => setTimeout(syncSend, 0))
syncSend()
// 舊版會把打字列藏起來：現在一直顯示
$('#text-input-bar').classList.remove('hidden')

// ---------- ＋ 快捷列 ----------
const tray = $('#tray')
const plus = $('#btn-plus')
const legacy = $('#topbar .top-actions')
const TRAY = [            // [原本按鈕的 title, 圖示, 名字]
  ['互動與換裝', '✨', '互動'],
  ['身體', '🍙', '餵她'],
  ['小遊戲', '🎮', '遊戲'],
  ['陪我讀書', '📚', '陪讀'],
  ['畫圖／梗圖／影片', '🎨', '畫圖'],
  ['她的一天', '🗺️', '她的一天'],
  ['聊天紀錄', '💬', '紀錄'],
]
function clickLegacy(title) {
  const b = [...legacy.querySelectorAll('button')].find((x) => x.title === title)
  if (!b) { W.ui?.toast?.('這個功能還沒載入，等一下再試'); return false }
  closeTray()
  setTimeout(() => b.click(), 60)
  return true
}
function item(icon, label, onClick, node) {
  const it = document.createElement('button')
  it.type = 'button'
  it.className = 'tr-item'
  it.setAttribute('aria-label', label)
  const ic = node || Object.assign(document.createElement('span'), { className: 'tr-btn', textContent: icon })
  ic.setAttribute?.('aria-hidden', 'true')
  if (node) node.tabIndex = -1
  it.append(ic, Object.assign(document.createElement('span'), { textContent: label }))
  it.addEventListener('click', onClick)
  return it
}
function buildTray() {
  tray.innerHTML = ''
  // media.js 的 📷 傳照片、😀 貼圖：原本塞在打字列裡，搬到快捷列（按鈕本身不變）
  for (const wm of document.querySelectorAll('.wm-btn')) {
    const label = wm.title === '傳照片' ? '照片' : wm.title || '貼圖'
    tray.appendChild(item('', label, () => { closeTray(false); wm.click() }, wm))
  }
  for (const [title, icon, label] of TRAY) {
    if (![...legacy.querySelectorAll('button')].some((x) => x.title === title)) continue
    tray.appendChild(item(icon, label, () => clickLegacy(title)))
  }
  tray.appendChild(item('⋯', '全部', () => { closeTray(); W.ui?.openDrawer('menu') }))
}
function openTray() {
  buildTray()
  tray.classList.remove('hidden')
  plus.setAttribute('aria-expanded', 'true')
}
function closeTray() {
  tray.classList.add('hidden')
  plus.setAttribute('aria-expanded', 'false')
}
plus.addEventListener('click', () => (tray.classList.contains('hidden') ? openTray() : closeTray()))
document.addEventListener('pointerdown', (e) => {
  if (!tray.classList.contains('hidden') && !e.target.closest('#tray, #btn-plus')) closeTray()
}, true)
// media.js 晚一點才把 📷 😀 加進打字列：一出現就先收起來（打開 ＋ 時才搬過去）
const bar = $('#text-input-bar')
function stashMedia() {
  for (const wm of bar.querySelectorAll('.wm-btn')) { wm.remove(); (W._wmStash ||= []).push(wm) }
  if (W._wmStash?.length) {
    const hold = $('#wm-hold') || Object.assign(document.createElement('div'), { id: 'wm-hold', hidden: true })
    if (!hold.isConnected) document.body.appendChild(hold)
    for (const wm of W._wmStash.splice(0)) hold.appendChild(wm)
  }
}
new MutationObserver(stashMedia).observe(bar, { childList: true })
stashMedia()

export { refresh, setOpen }
