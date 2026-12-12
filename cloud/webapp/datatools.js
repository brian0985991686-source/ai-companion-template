// 📊 AI 用量、💾 備份還原：☰ → 設定 那一區。
// 另外：網頁開著時每 5 分鐘跟伺服器說一聲「他還醒著」（很晚還沒睡她才會叫你去睡，care.py）。
import { W, esc, makeSheet, openSheet, api, addButton, toast } from '/panels.js'

// ---------------- 💓 還醒著 ----------------
let lastSeen = 0
function seen() {
  if (document.hidden || Date.now() - lastSeen < 5 * 60 * 1000) return
  lastSeen = Date.now()
  fetch('/api/care/seen', { method: 'POST', credentials: 'same-origin', headers: W.apiHeaders() }).catch(() => {})
}
setTimeout(seen, 5000)
document.addEventListener('visibilitychange', seen)
setInterval(seen, 60 * 1000)

// ---------------- 📊 用量 ----------------
const U = makeSheet('AI 用量')
const NAME = { gemini: 'Gemini', groq: 'Groq', openrouter: 'OpenRouter', mistral: 'Mistral', nvidia: 'NVIDIA' }
const PURPOSE = { chat: '聊天和其他', diary: '日記' }
const fmt = (n) => Number(n || 0).toLocaleString('en-US')

function renderUsage(u) {
  const b = U.body
  const provs = Object.entries(u.providers || {})
  U.sub.textContent = '今天 ' + u.day.slice(5).replace('-', '/') + '・token 是用字數估的'
  let h = ''
  if (u.warned) h += `<div class="ks-card" style="border-color:rgba(255,150,100,.5)">⚠️ 今天已經提醒過你：${u.warned === 'hit' ? '主要的 AI 被擋「額度用完」了，現在用備用的。' : u.warned === 'save' ? '快用完了，已經自動換成便宜的模型撐到明天。' : '主要的 AI 快到你設的上限了。'}</div>`
  if ((u.saving || []).length) h += `<div class="ks-card" style="border-color:rgba(120,200,255,.5)">🔋 省額度模式中：${esc(u.saving.join('、'))}（便宜模型優先，明天自動恢復）</div>`
  if (!provs.length) h += '<div class="ks-card ks-hint">今天還沒叫過 AI（或剛重新部署）。</div>'
  for (const [p, x] of provs.sort((a, b) => (b[0] === u.primary) - (a[0] === u.primary) || b[1].ok - a[1].ok)) {
    const pct = x.limit ? Math.min(100, Math.round((x.ok / x.limit) * 100)) : null
    h += `<div class="ks-card"><div class="ks-row"><b style="color:#fff">${esc(NAME[p] || p)}</b>${p === u.primary ? '<small class="ks-hint">主要</small>' : '<small class="ks-hint">備用</small>'}<span class="ks-sp"></span>
      <span class="ks-big" style="font-size:20px">${fmt(x.ok)}</span><small class="ks-hint">${x.limit ? ' / ' + fmt(x.limit) + ' 次' : ' 次'}</small></div>
      ${pct !== null ? `<div class="pn-meter" role="meter" aria-valuenow="${pct}" aria-valuemin="0" aria-valuemax="100"><i class="${pct >= u.warn_pct ? 'hot' : ''}" style="width:${pct}%"></i></div>` : ''}
      <div class="ks-hint" style="margin-top:6px">大約 ${fmt(x.tin + x.tout)} token（送出 ${fmt(x.tin)}、回來 ${fmt(x.tout)}）${x.fail ? `・失敗 ${x.fail} 次` : ''}${x.quota ? `・<b style="color:#ffb648">被擋額度 ${x.quota} 次</b>` : ''}</div>
      ${x.models.length > 1 ? `<div class="ks-hint">${x.models.map((m) => `${esc(m.model)}：${m.ok}`).join('・')}</div>` : ''}</div>`
  }
  const pu = Object.entries(u.purposes || {})
  if (pu.length) h += `<div class="ks-hint" style="margin:0 2px 10px">用在：${pu.map(([k, v]) => `${PURPOSE[k] || k} ${v} 次`).join('・')}</div>`
  const max = Math.max(1, ...u.week.map((d) => d.ok))
  h += `<div class="ks-card"><b style="color:#fff">最近 7 天</b><div style="display:flex;align-items:flex-end;gap:6px;height:90px;margin-top:10px">${u.week.map((d) =>
    `<div style="flex:1;text-align:center"><div title="${d.ok} 次" style="height:${Math.round((d.ok / max) * 64) + 2}px;border-radius:4px;background:linear-gradient(#ff8fc0,#5fb0ff)"></div><small class="ks-hint">${d.day.slice(8)}</small></div>`).join('')}</div>
    <div class="ks-hint">每根是那天成功叫 AI 的次數。</div></div>`
  h += `<div class="ks-hint">上限是你在 Render 設的 <code>USAGE_LIMITS</code>（例如 <code>gemini=1000</code>），到 ${u.warn_pct}% 她會先預告，到 ${u.save_pct || 90}% 自動換便宜的模型（<code>USAGE_SAVE</code>，0 = 不換）。各家免費額度常常改，請看你自己的後台。</div>`
  b.innerHTML = h
}

addButton('📊', '用量', async () => {
  if (!openSheet(U)) return
  U.body.innerHTML = '<div class="ks-hint">讀取中…</div>'
  try { renderUsage(await api('/api/usage')) } catch (e) { U.body.innerHTML = `<div class="ks-card ks-hint">${esc(e.message)}</div>` }
})

// ---------------- 💾 備份還原 ----------------
const B = makeSheet('備份・還原')
let picked = null

function renderBackup(msg = '') {
  B.sub.textContent = '記憶、聊天、日記、記帳、遊戲戰績、行事曆…全部'
  B.body.innerHTML = `
    <div class="ks-card"><b style="color:#fff">💾 下載備份</b>
      <div class="ks-hint" style="margin:6px 0">整個資料庫存成一個 .db.gz 檔。換手機、重新部署、想留一份都可以用。<br>⚠️ 裡面有全部聊天紀錄，自己收好，不要傳給別人。</div>
      <button class="ks-btn" id="bk-dl" type="button">下載備份</button></div>
    <div class="ks-card"><b style="color:#fff">♻️ 從檔案還原</b>
      <div class="ks-hint" style="margin:6px 0">選之前下載的檔案。會<b>蓋掉現在所有資料</b>；還原後 10 分鐘內可以撤銷。</div>
      <input type="file" id="bk-file" accept=".gz,application/gzip,application/x-gzip" class="pn-in" style="width:100%">
      <div id="bk-check" class="ks-hint" style="margin-top:6px"></div>
      <div class="ks-row" style="margin-top:8px"><input id="bk-yes" class="pn-in" placeholder="打「還原」確認" style="flex:1" maxlength="4">
      <button class="ks-btn danger" id="bk-go" type="button" disabled>還原</button></div>
      <button class="ks-btn ghost" id="bk-undo" type="button" style="margin-top:8px">撤銷剛剛的還原</button></div>
    <div id="bk-msg" class="ks-hint">${esc(msg)}</div>`
  const $ = (id) => B.body.querySelector(id)
  $('#bk-dl').addEventListener('click', download)
  const sync = () => { $('#bk-go').disabled = !(picked && picked.ok && $('#bk-yes').value.trim() === '還原') }
  $('#bk-yes').addEventListener('input', sync)
  $('#bk-file').addEventListener('change', async (e) => {
    const f = e.target.files?.[0]
    picked = null
    sync()
    if (!f) return
    $('#bk-check').textContent = '檢查檔案中…'
    try {
      const fd = new FormData()
      fd.append('file', f)
      const j = await api('/api/backup/restore?check=1', { method: 'POST', body: fd })
      picked = { file: f, ok: true }
      $('#bk-check').textContent = '✅ 看起來沒問題：' + j.msg
    } catch (err) {
      $('#bk-check').textContent = '❌ ' + err.message
    }
    sync()
  })
  $('#bk-go').addEventListener('click', async () => {
    $('#bk-go').disabled = true
    try {
      const fd = new FormData()
      fd.append('file', picked.file)
      const j = await api('/api/backup/restore', { method: 'POST', body: fd })
      picked = null
      renderBackup(j.msg + (j.pushed ? '。也已經傳一份到 Discord 備份頻道了。' : '。Discord 備份等一下會自動補上。') + ' 重新整理網頁就會看到。')
    } catch (err) { toast(err.message); sync() }
  })
  $('#bk-undo').addEventListener('click', async () => {
    try { const j = await api('/api/backup/restore?undo=1', { method: 'POST' }); renderBackup(j.msg) } catch (err) { toast(err.message) }
  })
}

async function download() {
  const btn = B.body.querySelector('#bk-dl')
  btn.disabled = true
  btn.textContent = '打包中…'
  try {
    const r = await fetch('/api/backup', { credentials: 'same-origin', headers: W.apiHeaders() })
    if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || ('HTTP ' + r.status))
    const blob = await r.blob()
    const name = (r.headers.get('Content-Disposition') || '').match(/filename="([^"]+)"/)?.[1] || 'wei-backup.db.gz'
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = name
    document.body.appendChild(a)
    a.click()
    a.remove()
    setTimeout(() => URL.revokeObjectURL(url), 60000)
    toast(`備份好了（${Math.round(blob.size / 1024)} KB）`)
  } catch (e) {
    toast('備份失敗：' + e.message)
  } finally {
    btn.disabled = false
    btn.textContent = '下載備份'
  }
}

addButton('💾', '備份還原', () => { if (openSheet(B)) renderBackup() })
