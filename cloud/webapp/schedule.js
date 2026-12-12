// 📋 我的日程（Excel）：放在 📅 行事曆面板最下面。下載範本 → 填好 → 上傳，她就知道你平常在幹嘛。
// 重新上傳＝整份取代；「清除」＝她不再知道。雲端是 schedule.py（/api/schedule）。由 app.js 載入。
if (window.__whaleSchedule) throw new Error('schedule.js 已載入')
window.__whaleSchedule = true
const hdr = (h = {}) => (window.whale ? window.whale.apiHeaders(h) : ((t) => (t ? { ...h, Authorization: 'Bearer ' + t } : h))(localStorage.getItem('whale_token')))
const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))

const css = document.createElement('style')
css.textContent = `
#sched-box { margin-top: 14px; padding: 12px; border-radius: 14px; background: var(--surface-2); display: flex; flex-direction: column; gap: 10px; }
#sched-box .sch-now { font-size: 15px; line-height: 1.5; }
#sched-box .sch-now b { color: var(--tint); font-weight: 600; }
#sched-box .sch-meta { font-size: 13px; color: var(--text-3); }
#sched-box .sch-msg { font-size: 14px; color: var(--tint); min-height: 1.2em; white-space: pre-line; }
#sched-box .sch-msg.err { color: var(--danger); }
#sched-box .sch-btns { display: flex; gap: 8px; flex-wrap: wrap; }
#sched-box .sch-btns button { flex: 1 1 30%; min-height: var(--tap); border-radius: 12px; border: none; font-size: 16px; font-weight: 600; background: var(--surface-3); color: var(--text); }
#sched-box .sch-btns button.primary { background: var(--tint-strong); color: #fff; }
#sched-box .sch-btns button:disabled { opacity: .5; }
#sched-box details { font-size: 14px; }
#sched-box summary { min-height: 36px; display: flex; align-items: center; color: var(--tint); cursor: pointer; }
#sched-box table { width: 100%; border-collapse: collapse; font-size: 13px; }
#sched-box td { padding: 5px 4px; border-top: 1px solid var(--separator); vertical-align: top; }
#sched-box td.t { white-space: nowrap; color: var(--text-2); }
#sched-box tr.past { opacity: .45; }
#sched-box ul.warn { margin: 4px 0 0 18px; padding: 0; color: var(--text-3); font-size: 13px; }
`
document.head.appendChild(css)

const box = document.createElement('div')
box.id = 'sched-box'
box.innerHTML = `
  <div class="list-title" style="margin:0">📋 我的日程（Excel）</div>
  <div id="sch-body" class="sch-now">讀取中…</div>
  <div class="sch-msg" id="sch-msg" aria-live="polite"></div>
  <div class="sch-btns">
    <button type="button" id="sch-tpl">下載範本</button>
    <button type="button" id="sch-up" class="primary">上傳</button>
    <button type="button" id="sch-clear" class="hidden">清除</button>
  </div>
  <input type="file" id="sch-file" accept=".xlsx,.xlsm,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" hidden>
  <div class="sch-meta">課表、平常作息、之後的計畫填進範本上傳，她就知道你現在大概在幹嘛（例如「你不是在上課嗎」）。名字有「課」的，開始前 10 分鐘她會叫你去上課（每堂一次）。重新上傳會整份換掉。範本「提醒我」那欄有寫的才會放進上面的待辦。</div>
`
const $ = (s) => box.querySelector(s)
const body = $('#sch-body'), msg = $('#sch-msg'), file = $('#sch-file')
const btnUp = $('#sch-up'), btnClear = $('#sch-clear'), btnTpl = $('#sch-tpl')

function say(t, err = false) { msg.textContent = t || ''; msg.classList.toggle('err', !!err) }

async function call(method, opt = {}) {
  const r = await fetch('/api/schedule', { method, credentials: 'same-origin', ...opt, headers: hdr(opt.headers || {}) })
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(j.error || ('HTTP ' + r.status))
  return j
}

function render(s) {
  btnClear.classList.toggle('hidden', !s.has)
  btnUp.textContent = s.has ? '重新上傳' : '上傳'
  if (!s.has) { body.innerHTML = '<span class="sch-meta">還沒上傳。先按「下載範本」，照格式填好再上傳。</span>'; return }
  const now = s.now?.length ? s.now.map(esc).join('、') : '空檔'
  const nxt = s.next?.length ? `<br>今天接下來：${s.next.map(esc).join('、')}` : ''
  const weekly = (s.weekly || []).map((x) => `<tr><td class="t">${esc(x.days)}<br>${esc(x.time)}</td><td>${esc(x.what)}${x.where ? '（' + esc(x.where) + '）' : ''}${x.notify ? ' <span class="sch-meta">🔔前' + x.notify + '分</span>' : ''}${x.note ? '<br><span class="sch-meta">' + esc(x.note) + '</span>' : ''}</td></tr>`).join('')
  const once = (s.once || []).map((x) => `<tr class="${x.past ? 'past' : ''}"><td class="t">${esc(x.day)}<br>${esc(x.time)}</td><td>${esc(x.what)}${x.where ? '（' + esc(x.where) + '）' : ''}${x.remind != null ? ' ⏰' : ''}${x.note ? '<br><span class="sch-meta">' + esc(x.note) + '</span>' : ''}</td></tr>`).join('')
  const warns = (s.warnings || []).length ? `<details><summary>有 ${s.warnings.length} 列看不懂被跳過</summary><ul class="warn">${s.warnings.map((w) => `<li>${esc(w)}</li>`).join('')}</ul></details>` : ''
  body.innerHTML = `現在：<b>${now}</b>${nxt}
    <div class="sch-meta">${esc(s.uploaded)} 上傳${s.filename ? '・' + esc(s.filename) : ''}</div>
    ${weekly ? `<details><summary>每週固定（${s.weekly.length}）</summary><table>${weekly}</table></details>` : ''}
    ${once ? `<details><summary>單次計畫（${s.once.length}）</summary><table>${once}</table></details>` : ''}
    ${warns}`
}

async function refresh() {
  try { const s = await call('GET'); render(s); checkAlerts(s) } catch (e) { body.textContent = '讀不到日程：' + e.message }
}

// ---------------- 🔔 上課前通知：跳出橫幅＋她講出來（每堂一次，按「知道了」就收起來） ----------------
const SEEN = 'whale_sched_seen'
function checkAlerts(s) {
  const al = (s.alerts || []).filter((a) => a.at > Number(localStorage.getItem(SEEN) || 0))
  if (!al.length) return
  const last = al[al.length - 1]
  localStorage.setItem(SEEN, String(last.at))
  if ((s.server_time || Date.now() / 1000) - last.at > 15 * 60) return      // 太久以前的就不跳了
  const banner = document.getElementById('remind-banner')
  if (!banner) return
  banner.innerHTML = `<div class="rb-who">🔔 蔚叫你去上課</div><div class="rb-line"></div>
    <div class="rb-acts"><button type="button" class="primary" data-b="ok">知道了</button></div>`
  banner.querySelector('.rb-line').textContent = last.line
  banner.classList.remove('hidden')
  window.whale?.showSubtitle?.(last.line, 9000)
  try { navigator.vibrate?.([120, 80, 120]) } catch {}
  banner.onclick = (e) => { if (e.target.closest('button')) banner.classList.add('hidden') }
}
async function poll() {
  if (document.hidden) return              // 上課提醒：玩遊戲時也照樣會跳
  try { const s = await call('GET'); checkAlerts(s); if (box.isConnected && !box.querySelector('details[open]')) render(s) } catch {}
}
setInterval(poll, 60000)
document.addEventListener('visibilitychange', () => { if (!document.hidden) poll() })

btnUp.addEventListener('click', () => { file.value = ''; file.click() })
file.addEventListener('change', async () => {
  const f = file.files && file.files[0]
  if (!f) return
  if (!/\.(xlsx|xlsm)$/i.test(f.name)) { say('要 .xlsx 檔喔（舊的 .xls 先另存成 .xlsx）', true); return }
  btnUp.disabled = true
  say('上傳中…')
  try {
    const j = await call('POST', { body: f, headers: { 'Content-Type': 'application/octet-stream', 'X-Filename': encodeURIComponent(f.name) } })
    render(j)
    say('✅ ' + j.message)
    window.dispatchEvent(new CustomEvent('whale:drawer', { detail: { open: true, tab: 'cal' } }))   // 行事曆有新提醒就更新
  } catch (e) { say('上傳失敗：' + e.message, true) }
  btnUp.disabled = false
})

let clearArmed = 0
btnClear.addEventListener('click', async () => {
  if (Date.now() - clearArmed > 4000) { clearArmed = Date.now(); say('再按一次「清除」確定（她會忘掉你的日程）'); return }
  clearArmed = 0
  try {
    const j = await call('DELETE')
    render(j)
    say(j.message)
    window.dispatchEvent(new CustomEvent('whale:drawer', { detail: { open: true, tab: 'cal' } }))
  } catch (e) { say('清除失敗：' + e.message, true) }
})

btnTpl.addEventListener('click', async () => {
  say('準備範本…')
  try {
    const r = await fetch('/api/schedule/template', { credentials: 'same-origin', headers: hdr() })
    if (!r.ok) throw new Error('HTTP ' + r.status)
    const blob = await r.blob()
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = '蔚_日程範本.xlsx'
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 30000)
    say('範本下載好了。iPhone 會先打開預覽，按右上「分享 → 儲存到檔案」，再用 Excel／Numbers 打開填。')
  } catch (e) { say('下載失敗：' + e.message, true) }
})

// 等 calendar.js 把行事曆畫好，再接在它下面（它會整個重寫 #tab-cal，太早放會被蓋掉）。
// 不設時間上限：手機慢、模型載很久也一樣會接上；被蓋掉也會自己再接回去。
function mount() {
  if (box.isConnected) return true
  const root = document.getElementById('tab-cal')
  if (!root || !root.querySelector('#cal-lists')) return false
  const hint = root.querySelector(':scope > .foot-hint')
  root.insertBefore(box, hint || null)
  refresh()
  return true
}
// 🔋 以前每秒檢查一次、永遠不停；現在掛上去就停，之後打開行事曆時再檢查
const mountTimer = setInterval(() => { if (mount()) clearInterval(mountTimer) }, 1000)
mount()
window.addEventListener('whale:games', (e) => { if (!e.detail?.open) poll() })
window.addEventListener('whale:drawer', (e) => { if (e.detail?.open && e.detail.tab === 'cal' && (mount(), box.isConnected)) refresh() })
console.log('[schedule] 📋 我的日程已載入')
