// 手機版的額外功能：⭐ 記憶星圖、🎨 畫圖／梗圖／找影片、⚙ 設定
// 由 app.js 最後一行載入；用 window.whale 提供的接口，不直接碰 Live2D。
const W = window.whale
const bar = document.querySelector('#topbar .top-actions')

const css = document.createElement('style')
css.textContent = `
.wx-overlay{position:fixed;inset:0;z-index:60;background:rgba(5,12,28,.86);display:flex;flex-direction:column}
.wx-overlay.hidden{display:none}
.wx-head{display:flex;align-items:center;justify-content:space-between;padding:calc(env(safe-area-inset-top) + 10px) 14px 8px;color:#dbe8ff;font-size:15px}
.wx-head button{background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.18);color:#fff;border-radius:999px;width:36px;height:36px;font-size:16px}
.wx-frame{flex:1;border:0;width:100%;background:transparent}
.wx-sheet{position:fixed;left:10px;right:10px;top:calc(env(safe-area-inset-top) + 64px);z-index:55;padding:14px;border-radius:18px;color:#dbe8ff}
.wx-sheet.hidden{display:none}
.wx-sheet h4{margin:0 0 10px;font-size:14px;color:#9db7d6;font-weight:600}
.wx-sheet input[type=text]{width:100%;box-sizing:border-box;padding:10px 12px;border-radius:12px;border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.08);color:#fff;font-size:16px}
.wx-row{display:flex;gap:8px;margin-top:10px;flex-wrap:wrap}
.wx-row button,.wx-btn{flex:1;min-width:90px;padding:10px 8px;border-radius:12px;border:1px solid rgba(120,180,255,.35);background:rgba(60,120,220,.35);color:#fff;font-size:15px}
.wx-hint{font-size:12px;color:#8ea7c7;margin-top:8px;line-height:1.5}
.wx-set{display:flex;align-items:center;justify-content:space-between;padding:10px 2px;border-bottom:1px solid rgba(255,255,255,.08);font-size:15px}
.wx-set input[type=checkbox]{width:22px;height:22px}
.wx-set input[type=range]{width:46%}
.wx-videos{flex:1;overflow:auto;padding:4px 14px 20px}
.wx-videos a{display:block;padding:12px 14px;margin:8px 0;border-radius:12px;background:rgba(255,255,255,.08);color:#dbe8ff;text-decoration:none;font-size:15px;line-height:1.4}
.wx-videos a small{display:block;color:#7f9bbf;font-size:12px;margin-top:4px;word-break:break-all}
.wx-bar{height:8px;border-radius:6px;background:rgba(255,255,255,.1);overflow:hidden;flex:1;margin:0 10px}
.wx-bar i{display:block;height:100%;background:linear-gradient(90deg,#4aa3ff,#ff7eb6)}
.wx-line{display:flex;align-items:center;font-size:14px;padding:5px 0}
.wx-line b{width:64px;font-weight:500;color:#cfe0ff}
.wx-line span{width:56px;text-align:right;color:#8ea7c7;font-size:12px}
.wx-big{font-size:34px;font-weight:700;color:#fff}
.wx-scroll{max-height:62vh;overflow:auto}
.wx-chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}
.wx-chips button{padding:7px 10px;border-radius:999px;border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.08);color:#fff;font-size:13px}
.wx-sub{font-size:13px;color:#9db7d6;margin:12px 0 4px}
`
document.head.appendChild(css)

function iconBtn(emoji, title, onClick) {
  const b = document.createElement('button')
  b.className = 'icon-btn'
  b.textContent = emoji
  b.title = title
  b.setAttribute('aria-label', title)
  b.addEventListener('click', onClick)
  bar.insertBefore(b, bar.firstChild)
  return b
}

function overlay(title) {
  const el = document.createElement('div')
  el.className = 'wx-overlay hidden'
  el.innerHTML = `<div class="wx-head"><span></span><button type="button" aria-label="關閉">✕</button></div>`
  el.querySelector('span').textContent = title
  el.querySelector('button').addEventListener('click', () => el.classList.add('hidden'))
  document.body.appendChild(el)
  return el
}

function sheet(title) {
  const el = document.createElement('div')
  el.className = 'wx-sheet glass hidden'
  el.innerHTML = '<h4></h4>'
  el.querySelector('h4').textContent = title
  document.body.appendChild(el)
  return el
}
const sheets = []
function toggleSheet(el) {
  const open = el.classList.contains('hidden')
  sheets.forEach((s) => s.classList.add('hidden'))
  document.getElementById('quick-panel')?.classList.add('hidden')
  if (open) el.classList.remove('hidden')
}

// ---------------- ⚙ 設定 ----------------
const setSheet = sheet('設定（只存在這支手機）')
sheets.push(setSheet)
setSheet.insertAdjacentHTML('beforeend', `
  <label class="wx-set">待機動作（自己動來動去）<input type="checkbox" data-k="idleMotion"></label>
  <label class="wx-set">待機小台詞<input type="checkbox" data-k="idleLines"></label>
  <label class="wx-set">搖一搖會有反應<input type="checkbox" data-k="shake"></label>
  <label class="wx-set">搖晃靈敏度<input type="range" min="12" max="40" step="2" data-k="shakeLevel"></label>
  <label class="wx-set">一直用 60 幀（比較順，但手機會比較燙）<input type="checkbox" data-k="smooth"></label>
  <div class="wx-hint">靈敏度往左＝輕輕搖就有反應，往右＝要用力搖。<br>沒開「一直用 60 幀」時：她站著不動用 30 幀省電，你摸她、她講話或做動作時自動變 60 幀。</div>
  <div class="wx-row"><button type="button" id="wx-forget">讓這台手機忘記密碼</button></div>
`)
for (const inp of setSheet.querySelectorAll('input[data-k]')) {
  const k = inp.dataset.k
  if (inp.type === 'checkbox') inp.checked = !!W.settings[k]
  else inp.value = 52 - (Number(W.settings[k]) || 22)          // 左＝靈敏（門檻低）
  inp.addEventListener('change', () => {
    W.saveSettings({ [k]: inp.type === 'checkbox' ? inp.checked : 52 - Number(inp.value) })
  })
}
setSheet.querySelector('#wx-forget').addEventListener('click', () => {
  if (window.confirm('要讓這台手機忘記密碼嗎？下次打開要重新輸入。')) W.forgetDevice()
})

// ---------------- 🎨 畫圖／梗圖／影片 ----------------
const drawSheet = sheet('叫她畫圖、做梗圖、找影片')
sheets.push(drawSheet)
drawSheet.insertAdjacentHTML('beforeend', `
  <input type="text" id="wx-draw-text" placeholder="例如：穿雨衣的鯨魚、今天好累、AutoCAD 教學" enterkeyhint="go">
  <div class="wx-row">
    <button type="button" data-cmd="/畫 ">🎨 畫圖</button>
    <button type="button" data-cmd="/做梗圖 ">😂 做梗圖</button>
    <button type="button" data-cmd="/影片 ">📺 找影片</button>
  </div>
  <div class="wx-hint">畫圖大約要等 20～60 秒。畫好會跳出來，長按圖片可以存到相簿。聊天時直接說「畫一隻…」「找…的影片」也可以。</div>
`)
const drawInput = drawSheet.querySelector('#wx-draw-text')
for (const b of drawSheet.querySelectorAll('button[data-cmd]')) {
  b.addEventListener('click', () => {
    const v = drawInput.value.trim()
    if (!v) { drawInput.focus(); return }
    drawInput.value = ''
    drawSheet.classList.add('hidden')
    W.showSubtitle(b.dataset.cmd.includes('影片') ? '我找找看……' : '等我一下，畫畫中……', 0)
    W.sendChat(b.dataset.cmd + v)
  })
}

// 影片結果：列表，點一下開 YouTube
const videoView = overlay('她撈到的影片')
const videoList = document.createElement('div')
videoList.className = 'wx-videos'
videoView.appendChild(videoList)
W.showVideos = (items) => {
  videoList.innerHTML = ''
  if (!items || !items.length) return
  for (const it of items) {
    if (!/^https:\/\//.test(it.url || '')) continue
    const a = document.createElement('a')
    a.href = it.url
    a.target = '_blank'
    a.rel = 'noopener'
    a.textContent = it.title || it.url
    const sm = document.createElement('small')
    sm.textContent = it.url
    a.appendChild(sm)
    videoList.appendChild(a)
  }
  videoView.classList.remove('hidden')
}

// ---------------- ⭐ 記憶星圖 ----------------
const mapView = overlay('記憶星圖（跟桌面、Discord 共用）')
let mapFrame = null
function openMap() {
  sheets.forEach((s) => s.classList.add('hidden'))
  if (!mapFrame) {
    mapFrame = document.createElement('iframe')
    mapFrame.className = 'wx-frame'
    mapView.appendChild(mapFrame)
  }
  mapFrame.src = '/memory-map?t=' + Date.now()     // 每次打開都重新讀
  mapView.classList.remove('hidden')
}


// ---------------- 💗 心情、🧪 身體（存在雲端，手機、桌面、Discord 共用） ----------------
async function getJSON(url, opt = {}) {
  const r = await fetch(url, { credentials: 'same-origin', headers: W.apiHeaders({ 'Content-Type': 'application/json' }), ...opt })
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(j.error || ('HTTP ' + r.status))
  return j
}
const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))
const meter = (v) => `<div class="wx-bar"><i style="width:${Math.max(0, Math.min(100, Number(v) || 0))}%"></i></div>`

const moodSheet = sheet('她的心情（三邊共用）')
sheets.push(moodSheet)
const moodBody = document.createElement('div')
moodBody.className = 'wx-scroll'
moodSheet.appendChild(moodBody)
async function openMood() {
  toggleSheet(moodSheet)
  if (moodSheet.classList.contains('hidden')) return
  moodBody.innerHTML = '<div class="wx-hint">讀取中…</div>'
  try {
    const m = await getJSON('/api/mood')
    moodBody.innerHTML = `
      <div class="wx-line"><span class="wx-big" style="width:auto;text-align:left;color:#fff;font-size:34px">${esc(m.mood)}</span>
        <b style="width:auto;margin-left:10px">${esc(m.label)}</b></div>
      ${meter(m.mood)}
      ${m.reason ? `<div class="wx-hint">最近：${esc(m.reason)}</div>` : ''}
      <div class="wx-sub">八種情緒</div>
      ${(m.dims || []).map((d) => `<div class="wx-line"><b>${esc(d.name)}</b>${meter(d.value)}<span>${esc(d.value)}</span></div>`).join('')}
      ${(m.timeline || []).length ? '<div class="wx-sub">最近的變化</div>' + m.timeline.map((t) =>
        `<div class="wx-hint">${t.ago < 60 ? t.ago + ' 分鐘前' : Math.round(t.ago / 60) + ' 小時前'}　${t.delta > 0 ? '+' : ''}${esc(t.delta)}　${esc(t.reason)}</div>`).join('') : ''}
      <div class="wx-hint">每聊一輪她會自己判一次心情，過幾個鐘頭會慢慢回到平常。</div>`
  } catch (e) {
    moodBody.innerHTML = `<div class="wx-hint">讀不到：${esc(e.message)}</div>`
  }
}

const bodySheet = sheet('她的身體（三邊共用）')
sheets.push(bodySheet)
const bodyBody = document.createElement('div')
bodyBody.className = 'wx-scroll'
bodySheet.appendChild(bodyBody)
async function bodyOp(op) {
  if (op.op === 'drug') {                // 正常餵：當成你說的話送出，她會知道、會回你
    toggleSheet(bodySheet)
    W.feedTalk(op.name)
    return
  }
  try {
    const r = await getJSON('/api/body', { method: 'POST', body: JSON.stringify(op) })
    W.showSubtitle(r.message || (r.ok ? '好了' : '沒成功'), 3000)
  } catch (e) {
    W.showSubtitle('沒成功：' + e.message, 3000)
  }
  renderBody()
}
function chips(list, kind, op) {
  return (list || []).filter((d) => (d.kind || 'drug') === kind)
    .map((d) => `<button data-op="${op}" data-name="${esc(d.id)}">${esc(d.name)}</button>`).join('')
}
async function renderBody() {
  try {
    const b = await getJSON('/api/body')
    const sick = (b.sick || []).map((d) => `<div class="wx-hint">🤒 ${esc(d.name)}（${esc(d.severity)}）${d.curing ? '・好轉中' : ''}　${esc(d.body)}</div>`).join('')
    bodyBody.innerHTML = `
      <div class="wx-line"><b style="width:auto">週期第 ${esc(b.cycle.day)}/${esc(b.cycle.length)} 天・${esc(b.cycle.label)}</b></div>
      ${sick || '<div class="wx-hint">沒有生病</div>'}
      <div class="wx-sub">🍚 餵她吃（她會回一句）</div>
      <div class="wx-chips">${chips(b.drugs, 'food', 'drug')}</div>
      <div class="wx-sub">給她吃藥／喝東西</div>
      <div class="wx-chips">${chips(b.drugs, 'drug', 'drug')}${chips(b.drugs, 'med', 'drug')}</div>
      <div class="wx-sub">場景</div>
      <div class="wx-chips">${(b.scenes || []).map((d) => `<button data-op="scene" data-name="${esc(d.id)}">${esc(d.name)}</button>`).join('')}
        <button data-op="cure" data-name="全部">治好全部</button></div>
      <div class="wx-sub">激素（只影響她說話的語氣，不是醫學數值）</div>
      ${(b.items || []).map((h) => `<div class="wx-line"><b>${esc(h.name)}</b>${meter(h.value)}<span>${esc(h.level)}</span></div>`).join('')}`
    for (const btn of bodyBody.querySelectorAll('button[data-op]')) {
      btn.addEventListener('click', () => bodyOp({ op: btn.dataset.op, name: btn.dataset.name }))
    }
  } catch (e) {
    bodyBody.innerHTML = `<div class="wx-hint">讀不到：${esc(e.message)}</div>`
  }
}
function openBody() {
  toggleSheet(bodySheet)
  if (bodySheet.classList.contains('hidden')) return
  bodyBody.innerHTML = '<div class="wx-hint">讀取中…</div>'
  renderBody()
}

// 按鈕（insertBefore 會倒過來，所以由右到左加）
iconBtn('⚙️', '設定', () => toggleSheet(setSheet))
iconBtn('🎨', '畫圖／梗圖／影片', () => { toggleSheet(drawSheet); if (!drawSheet.classList.contains('hidden')) drawInput.focus() })
iconBtn('💗', '心情', openMood)
iconBtn('🧪', '身體', openBody)
iconBtn('⭐', '記憶星圖', openMap)

// 🗺️ 她的一天（life.js）
import('/life.js').catch((e) => console.warn('[life] 載入失敗', e))

// 📰 她分享的新聞（news.js）
import('/news.js').catch((e) => console.warn('[news] 載入失敗', e))

// 📒 理財小本本、📔 回憶相簿、📱 桌面小工具（keepsake.js）
import('/keepsake.js').catch((e) => console.warn('[keepsake] 載入失敗', e))

// 📍 我的位置、📓 日記本、🎨 主題、📊 用量、💾 備份還原、🎙️ 聊天裡的語音訊息（2026-12 新增）
// 💝 紀念日、一起的待辦、禮物商店、一起聽歌、晚安語音（together.js）
for (const m of ['/location.js', '/journal.js', '/theme.js', '/datatools.js', '/voicechat.js', '/together.js',
  '/lifelog.js', '/voicecall.js']) {   // ✅ 習慣打卡、😴 睡眠紀錄、📈 每週報告、📞 語音通話（2026-12-08）
  import(m).catch((e) => console.warn('[' + m + '] 載入失敗', e))
}
