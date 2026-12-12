// 📅 行事曆：側拉面板裡新增待辦、看清單、完成／延後／編輯／刪除（都可以復原）。
// 時間到了雲端（reminders.py）會叫她提醒你，沒按完成就隔一段時間再催；Discord 也會收到。
// 網頁開著時每分鐘看一次，有新提醒就從上面跳出橫幅。由 ui.js 載入。
const W = window.whale
const root = document.getElementById('tab-cal')
const badge = document.getElementById('cal-badge')
const banner = document.getElementById('remind-banner')
const SEEN_KEY = 'whale_rem_seen'

const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))
const pad = (n) => String(n).padStart(2, '0')
const toLocal = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
// 一律用台灣時間（伺服器也是），手機時區不同也不會跑掉
function twNow() {
  const n = new Date()
  return new Date(n.getTime() + (n.getTimezoneOffset() + 480) * 60000)
}
const REPEAT = { none: '不重複', daily: '每天', weekly: '每週', monthly: '每月' }
const LEAD = { 0: '準時', 10: '提前 10 分鐘', 30: '提前 30 分鐘', 60: '提前 1 小時', 1440: '提前 1 天' }

let state = { items: [], alerts: [] }
let editing = null           // 正在編輯的 id
let openId = null            // 展開動作列的 id
let showDone = false
let dueTouched = false

async function api(body) {
  const opt = { credentials: 'same-origin', headers: W.apiHeaders({ 'Content-Type': 'application/json' }) }
  if (body) Object.assign(opt, { method: 'POST', body: JSON.stringify(body) })
  const r = await fetch('/api/reminders', opt)
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(j.error || ('HTTP ' + r.status))
  return j
}

// ---------------- 畫面 ----------------
root.innerHTML = `
  <div class="list-title" id="cal-form-title">新增待辦</div>
  <form class="cal-form" id="cal-form" autocomplete="off">
    <label>要做什麼
      <input type="text" id="cal-title" maxlength="80" placeholder="例如：明天下午3點 交報告" enterkeyhint="done" required>
    </label>
    <div class="cal-guess" id="cal-guess" aria-live="polite"></div>
    <label style="flex-direction:row;align-items:center;gap:8px"><input type="checkbox" id="cal-alarm" style="width:auto">⏰ 當鬧鐘（沒理她就每 2 分鐘叫一次，半夜也會叫）</label>
    <label>什麼時候（台灣時間）
      <input type="datetime-local" id="cal-due" required>
    </label>
    <div class="cal-quick" id="cal-quick">
      <button type="button" data-q="30m">30 分鐘後</button>
      <button type="button" data-q="1h">1 小時後</button>
      <button type="button" data-q="tonight">今晚 8 點</button>
      <button type="button" data-q="tmr">明天 9 點</button>
    </div>
    <button type="button" class="cal-more" id="cal-more-btn" aria-expanded="false">更多選項（提前提醒、重複、備註）</button>
    <div id="cal-more" class="hidden" style="display:flex;flex-direction:column;gap:10px">
      <div class="cal-2col">
        <label>提醒
          <select id="cal-lead">${Object.entries(LEAD).map(([v, t]) => `<option value="${v}">${t}</option>`).join('')}</select>
        </label>
        <label>重複
          <select id="cal-repeat">${Object.entries(REPEAT).map(([v, t]) => `<option value="${v}">${t}</option>`).join('')}</select>
        </label>
      </div>
      <label>備註（她提醒時會參考）
        <textarea id="cal-note" maxlength="200" placeholder="可以不寫"></textarea>
      </label>
    </div>
    <div class="cal-btns">
      <button type="button" id="cal-cancel" class="hidden">取消</button>
      <button type="submit" class="primary" id="cal-save">加入</button>
    </div>
  </form>
  <div id="cal-lists"><div class="cal-empty">讀取中…</div></div>
  <p class="foot-hint">時間到了她會在這裡跳出提醒，也會在 Discord 叫你；沒按「完成」她會隔 30 分鐘～2 小時再催一次（半夜 0～8 點不再催）。Discord 那則提醒按 ✅ 也算完成。</p>
`
const f = {
  form: root.querySelector('#cal-form'), title: root.querySelector('#cal-title'), due: root.querySelector('#cal-due'),
  guess: root.querySelector('#cal-guess'), lead: root.querySelector('#cal-lead'), repeat: root.querySelector('#cal-repeat'),
  note: root.querySelector('#cal-note'), save: root.querySelector('#cal-save'), cancel: root.querySelector('#cal-cancel'),
  more: root.querySelector('#cal-more'), moreBtn: root.querySelector('#cal-more-btn'), head: root.querySelector('#cal-form-title'),
  lists: root.querySelector('#cal-lists'), alarm: root.querySelector('#cal-alarm'),
}

function defaultDue() {
  const d = twNow()
  d.setMinutes(0, 0, 0)
  d.setHours(d.getHours() + 1)
  return toLocal(d)
}
function resetForm() {
  editing = null
  dueTouched = false
  f.form.reset()
  f.due.value = defaultDue()
  f.guess.textContent = ''
  f.save.textContent = '加入'
  f.head.textContent = '新增待辦'
  f.cancel.classList.add('hidden')
}
resetForm()

f.moreBtn.addEventListener('click', () => {
  const open = f.more.classList.toggle('hidden') === false
  f.moreBtn.setAttribute('aria-expanded', String(open))
  f.moreBtn.textContent = open ? '收起更多選項' : '更多選項（提前提醒、重複、備註）'
})
f.due.addEventListener('input', () => { dueTouched = true; f.guess.textContent = '' })
root.querySelector('#cal-quick').addEventListener('click', (e) => {
  const q = e.target.closest('button')?.dataset.q
  if (!q) return
  const d = twNow()
  if (q === '30m') d.setMinutes(d.getMinutes() + 30)
  if (q === '1h') d.setHours(d.getHours() + 1)
  if (q === 'tonight') { d.setHours(20, 0, 0, 0); if (d <= twNow()) d.setDate(d.getDate() + 1) }
  if (q === 'tmr') { d.setDate(d.getDate() + 1); d.setHours(9, 0, 0, 0) }
  f.due.value = toLocal(d)
  dueTouched = true
  f.guess.textContent = ''
})

// 打字時順便抓時間：「明天下午3點交報告」→ 時間自動填好
let guessTimer = 0
let guessed = null
f.title.addEventListener('input', () => {
  clearTimeout(guessTimer)
  guessed = null
  if (dueTouched || editing) return
  const t = f.title.value.trim()
  if (t.length < 3) { f.guess.textContent = ''; return }
  guessTimer = setTimeout(async () => {
    try {
      const r = await api({ op: 'parse', text: t })
      if (r.due && r.title && f.title.value.trim() === t) {
        guessed = r
        f.due.value = r.due.replace(' ', 'T')
        f.guess.textContent = `✓ 抓到時間了：${r.due.slice(5).replace('-', '/')}，事情是「${r.title}」`
      } else if (!dueTouched) {
        f.guess.textContent = ''
      }
    } catch { /* 抓不到就算了，手動選時間 */ }
  }, 500)
})

f.cancel.addEventListener('click', resetForm)
f.form.addEventListener('submit', async (e) => {
  e.preventDefault()
  let title = f.title.value.trim()
  if (!title) { f.title.focus(); return }
  if (guessed && !dueTouched && f.title.value.trim()) title = guessed.title || title
  if (!f.due.value) { f.due.focus(); return }
  const body = { title, due: f.due.value, lead: Number(f.lead.value), repeat: f.repeat.value, note: f.note.value.trim(), alarm: f.alarm.checked ? 1 : 0 }
  f.save.disabled = true
  f.save.textContent = editing ? '儲存中…' : '加入中…'
  try {
    const r = await api(editing ? { op: 'edit', id: editing, ...body } : { op: 'add', ...body })
    const added = !editing && r.item
    take(r)
    resetForm()
    W.ui.toast(r.message || '好了', added ? { undo: () => act('delete', added.id, { silent: true }) } : {})
  } catch (err) {
    W.ui.toast('沒存成：' + err.message)
  } finally {
    f.save.disabled = false
    if (!editing) f.save.textContent = '加入'
  }
})

function startEdit(x) {
  editing = x.id
  f.title.value = x.title
  f.due.value = x.due.replace(' ', 'T')
  f.lead.value = String(x.lead || 0)
  f.repeat.value = x.repeat || 'none'
  f.note.value = x.note || ''
  f.alarm.checked = !!x.alarm
  dueTouched = true
  f.guess.textContent = ''
  f.save.textContent = '儲存'
  f.head.textContent = '編輯待辦'
  f.cancel.classList.remove('hidden')
  if (x.lead || (x.repeat && x.repeat !== 'none') || x.note) { f.more.classList.remove('hidden'); f.moreBtn.setAttribute('aria-expanded', 'true') }
  root.closest('.sd-body')?.scrollTo({ top: 0, behavior: 'smooth' })
  f.title.focus({ preventScroll: true })
}

function itemHTML(x) {
  const done = x.status === 'done'
  const meta = []
  meta.push(done ? (x.missed ? '沒叫醒' : '完成了') : x.due_text)
  if (x.alarm) meta.unshift('⏰ 鬧鐘')
  if (x.repeat && x.repeat !== 'none') meta.push('🔁 ' + REPEAT[x.repeat])
  if (!done && x.lead) meta.push('⏰ ' + LEAD[x.lead])
  if (!done && x.snoozed) meta.push('💤 延後中')
  if (!done && x.nags) meta.push(`催過 ${x.nags} 次`)
  const acts = openId === x.id ? (done
    ? `<div class="cal-acts"><button type="button" data-a="undo">↩︎ 放回待辦</button><button type="button" class="danger" data-a="delete">刪除</button></div>`
    : `<div class="cal-acts"><button type="button" data-a="snooze30">💤 30 分鐘後</button><button type="button" data-a="snooze60">1 小時後</button>
       <button type="button" data-a="tmr">明天再說</button><button type="button" data-a="edit">編輯</button><button type="button" class="danger" data-a="delete">刪除</button></div>`) : ''
  return `<div class="cal-item${done ? ' done' : ''}" data-id="${esc(x.id)}">
    <button type="button" class="cal-check" data-a="${done ? 'undo' : 'done'}" aria-label="${done ? '標回未完成' : '標成完成'}：${esc(x.title)}"><i></i></button>
    <button type="button" class="cal-main" data-a="toggle" aria-expanded="${openId === x.id}">
      <b>${esc(x.title)}</b>
      <small class="${x.overdue ? 'late' : ''}">${x.overdue ? '⚠️ 過了・' : ''}${esc(meta.join('・'))}</small>
      ${x.note ? `<span class="note">${esc(x.note)}</span>` : ''}
    </button>
  </div>${acts}`
}

function render() {
  const items = state.items || []
  const open = items.filter((x) => x.status === 'open')
  const late = open.filter((x) => x.overdue)
  const today = twNow()
  const todayStr = `${today.getFullYear()}-${pad(today.getMonth() + 1)}-${pad(today.getDate())}`
  const todays = open.filter((x) => !x.overdue && x.due.startsWith(todayStr))
  const later = open.filter((x) => !x.overdue && !x.due.startsWith(todayStr))
  const done = items.filter((x) => x.status === 'done').slice(0, 15)
  const sec = (title, arr) => arr.length ? `<div class="list-title">${title}</div><div class="list">${arr.map(itemHTML).join('')}</div>` : ''
  let h = ''
  h += sec(`⚠️ 過了還沒做（${late.length}）`, late)
  h += sec('今天', todays)
  h += sec('之後', later)
  if (!open.length) h += '<div class="list-title">待辦</div><div class="list"><div class="cal-empty">沒有待辦。上面打一件事，她會準時提醒你。</div></div>'
  if (done.length) {
    h += `<button type="button" class="cal-more" id="cal-toggle-done" style="margin:14px 6px 0" aria-expanded="${showDone}">${showDone ? '隱藏' : '顯示'}已完成（${done.length}）</button>`
    if (showDone) h += `<div class="list" style="margin-top:6px">${done.map(itemHTML).join('')}</div>`
  }
  f.lists.innerHTML = h
  f.lists.querySelector('#cal-toggle-done')?.addEventListener('click', () => { showDone = !showDone; render() })
  badge.textContent = late.length > 9 ? '9+' : String(late.length)
  badge.classList.toggle('hidden', !late.length)
  document.getElementById('btn-calendar')?.setAttribute('aria-label', late.length ? `行事曆，${late.length} 件過了還沒做` : '行事曆')
}

function take(r) {
  if (r && Array.isArray(r.items)) {
    state = r
    render()
    checkAlerts()
  }
}

async function act(a, id, opt = {}) {
  const x = (state.items || []).find((y) => y.id === id)
  try {
    let r
    if (a === 'done') {
      r = await api({ op: 'done', id })
      if (!opt.silent) W.ui.toast(r.message || '完成', { undo: () => act('undo', id, { silent: true }) })
    } else if (a === 'undo') {
      r = await api({ op: 'undo', id })
      if (!opt.silent) W.ui.toast('放回待辦了')
    } else if (a === 'delete') {
      r = await api({ op: 'delete', id })
      if (!opt.silent) W.ui.toast(`刪掉「${x?.title || ''}」了`, { undo: () => act('restore', id, { silent: true }) })
    } else if (a === 'restore') {
      r = await api({ op: 'restore', id })
    } else if (a.startsWith('snooze')) {
      r = await api({ op: 'snooze', id, minutes: Number(a.slice(6)) || 30 })
      if (!opt.silent) W.ui.toast(r.message || '好')
    } else if (a === 'tmr') {
      const d = twNow(); d.setDate(d.getDate() + 1); d.setHours(9, 0, 0, 0)
      r = await api({ op: 'edit', id, due: toLocal(d) })
      if (!opt.silent) W.ui.toast('改到明天 9 點了', { undo: () => api({ op: 'edit', id, due: x.due.replace(' ', 'T') }).then(take) })
    }
    openId = null
    take(r)
  } catch (e) {
    W.ui.toast('沒成功：' + e.message)
  }
}

f.lists.addEventListener('click', (e) => {
  const b = e.target.closest('button[data-a]')
  if (!b) return
  const row = b.closest('.cal-item') || b.closest('.cal-acts')?.previousElementSibling
  const id = row?.dataset.id
  if (!id) return
  const a = b.dataset.a
  if (a === 'toggle') { openId = openId === id ? null : id; render(); return }
  if (a === 'edit') { const x = state.items.find((y) => y.id === id); openId = null; render(); if (x) startEdit(x); return }
  act(a, id)
})

// ---------------- 時間到：橫幅＋字幕 ----------------
function seen() { return Number(localStorage.getItem(SEEN_KEY) || 0) }
function checkAlerts() {
  const al = (state.alerts || []).filter((a) => a.at > seen())
  if (!al.length) return
  const last = al[al.length - 1]
  localStorage.setItem(SEEN_KEY, String(last.at))
  // 太久以前的（例如昨天的）就不跳了，只更新清單
  if ((state.server_time || Date.now() / 1000) - last.at > 3 * 3600) return
  const ids = (last.ids || []).filter((id) => state.items.some((x) => x.id === id && x.status === 'open'))
  if (!ids.length) return
  showBanner(last.line, ids, !!last.alarm)
}

// 鬧鐘：嗶嗶聲（手機要先點過畫面一次，瀏覽器才准出聲）
let actx = null
document.addEventListener('pointerdown', () => { try { actx = actx || new (window.AudioContext || window.webkitAudioContext)(); actx.resume?.() } catch {} }, { once: true })
function beep(times = 6) {
  try {
    actx = actx || new (window.AudioContext || window.webkitAudioContext)()
    for (let i = 0; i < times; i++) {
      const o = actx.createOscillator(), g = actx.createGain()
      o.frequency.value = 880; o.connect(g); g.connect(actx.destination)
      const t = actx.currentTime + i * 0.5
      g.gain.setValueAtTime(0.25, t); g.gain.setValueAtTime(0, t + 0.25)
      o.start(t); o.stop(t + 0.3)
    }
  } catch {}
}

function showBanner(line, ids, alarm = false) {
  banner.innerHTML = alarm
    ? `<div class="rb-who">⏰ 鬧鐘：蔚在叫你</div><div class="rb-line"></div>
    <div class="rb-acts"><button type="button" class="primary" data-b="done">✓ 我醒了</button>
    <button type="button" data-b="snooze">💤 賴床 10 分</button></div>`
    : `<div class="rb-who">📅 蔚在提醒你</div><div class="rb-line"></div>
    <div class="rb-acts"><button type="button" class="primary" data-b="done">✓ 做完了</button>
    <button type="button" data-b="snooze">💤 30分後</button><button type="button" data-b="close" aria-label="先關掉這個提醒">關掉</button></div>`
  if (alarm) beep()
  banner.querySelector('.rb-line').textContent = line
  banner.classList.remove('hidden')
  W.showSubtitle?.(line, 9000)
  try { navigator.vibrate?.(alarm ? [400, 200, 400, 200, 400, 200, 400] : [120, 80, 120]) } catch {}
  banner.onclick = async (e) => {
    const k = e.target.closest('button')?.dataset.b
    if (!k) return
    banner.classList.add('hidden')
    if (k === 'done') for (const id of ids) await act('done', id)
    if (k === 'snooze') for (const id of ids) await act(alarm ? 'snooze10' : 'snooze30', id)
  }
}

// ---------------- 讀取：打開側拉時、每分鐘、回到這個分頁時 ----------------
async function refresh() {
  try { take(await api()) } catch (e) {
    if (!(state.items || []).length) f.lists.innerHTML = `<div class="cal-empty">讀不到：${esc(e.message)}</div>`
  }
}
window.addEventListener('whale:drawer', (e) => { if (e.detail.open && e.detail.tab === 'cal') refresh() })
document.addEventListener('visibilitychange', () => { if (!document.hidden) refresh() })
setInterval(() => { if (!document.hidden) refresh() }, 60000)   // 提醒／鬧鐘要準時：玩遊戲時也照樣檢查（一分鐘一次很小的請求）
setTimeout(refresh, 1500)

// 聊天說「提醒我…」記好之後，清單也更新
W.onReminderAdded = (item) => {
  refresh()
  W.ui.toast(`已加入行事曆：${item.title}`, { undo: () => act('delete', item.id, { silent: true }), undoLabel: '取消' })
}
