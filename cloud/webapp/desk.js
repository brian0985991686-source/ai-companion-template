// 🖥️ 電腦版用的網頁（由 app.js 載入）
//
// 電腦版有兩種方式用到這個網頁，都是「桌面模式」（?desk=1）：
//   1. 嵌在電腦聊天視窗裡（?embed=1）：聊天視窗按 ☰ 點一個功能，面板直接從視窗下面滑上來，跟手機一樣。
//      網頁背景是透明的，看得到後面的聊天；她說的話、表情用 postMessage 交給聊天視窗，再轉給桌面上的她。
//   2. 另開 Edge 小視窗（聊天視窗嵌不進去時的備案）：她說的話用「本機網路」直接送給聊天程式。
// 網址是 你的網址/desk?code=一次性通行碼#port=8765&key=…，伺服器認得通行碼就直接登入（不用再輸入網頁密碼）。
//
// 桌面模式跟手機版的差別：不載入網頁上的 Live2D（她已經在你的桌面上）、她的表情和嘴巴交給桌面上的她、
// 「手機桌面小工具」這種只在手機有用的功能藏起來。
// 手機也能用 #open=功能名稱 直接打開某一個功能（例如 你的網址/#open=習慣打卡）。
const W = window.whale || {}
const html = document.documentElement
const DESK = html.classList.contains('desk')
const EMBED = html.classList.contains('embed') && window.parent !== window
const ss = (() => { try { return window.sessionStorage } catch { return null } })()

// ---------- 讀網址 # 後面的參數（不會送到伺服器） ----------
const hp = new URLSearchParams(location.hash.replace(/^#/, ''))
if (DESK && ss) {
  if (/^\d{2,5}$/.test(hp.get('port') || '')) ss.setItem('whale_desk_port', hp.get('port'))
  if (/^[\w-]{16,80}$/.test(hp.get('key') || '')) ss.setItem('whale_desk_key', hp.get('key'))
}
const want = (hp.get('open') || '').trim()
if (hp.has('open') || hp.has('port') || hp.has('key')) {
  try { history.replaceState(null, '', location.pathname + location.search) } catch {}
}
const PORT = ss?.getItem('whale_desk_port') || ''
const PARENT = PORT ? `http://127.0.0.1:${PORT}` : ''      // 聊天視窗的網址（只跟它講話）

// ---------- 把她講的話、表情轉給桌面上的她 ----------
let fails = 0
let warned = false
async function relay(body) {
  if (!DESK) return
  if (EMBED) {                                     // 嵌在聊天視窗裡：直接交給聊天視窗
    if (PARENT) try { window.parent.postMessage({ whale: 'line', ...body }, PARENT) } catch {}
    return
  }
  // 另開的小視窗：瀏覽器第一次會問「允許存取本機網路上的裝置」，按允許桌面上的她才會跟著動
  const key = ss?.getItem('whale_desk_key')
  if (!PORT || !key || fails >= 3) return
  try {
    const r = await fetch(`${PARENT}/api/webline`, {
      method: 'POST',
      mode: 'cors',
      credentials: 'omit',
      headers: { 'Content-Type': 'text/plain' },     // 簡單請求：不用預檢
      body: JSON.stringify({ ...body, key }),
      targetAddressSpace: 'loopback',                // 新版 Chrome／Edge 的「本機網路存取」
    })
    fails = r.ok ? 0 : fails + 1
  } catch {
    fails++
  }
  if (fails >= 3 && !warned) {
    warned = true
    W.ui?.toast?.('桌面上的她收不到這裡的動作（瀏覽器擋了本機連線，或聊天程式關了）。這個視窗照樣能用。')
  }
}
window.whaleDesk = { on: DESK, embed: EMBED, relay }

// ---------- 打開指定的功能 ----------
const legacy = document.querySelector('#topbar .top-actions')
const ALIAS = {                       // 短名字也認得
  遊戲: '小遊戲', games: '小遊戲', 相簿: '回憶相簿', 待辦: '一起的待辦', 記帳: '理財小本本', 小本本: '理財小本本',
  打卡: '習慣打卡', 睡眠: '睡眠紀錄', 週報: '每週報告', 讀書: '陪我讀書', 番茄鐘: '陪我讀書', 禮物: '禮物商店',
  聽歌: '一起聽歌', 運勢: '每日運勢', 日記: '日記本', 位置: '我的位置', 天氣: '我的位置', 新聞: '她分享的新聞',
  一天: '她的一天', 餵她: '身體', 換裝: '互動與換裝', 互動: '互動與換裝', 畫圖: '畫圖／梗圖／影片', 電話: '語音通話',
  講電話: '語音通話', 聲音: '聲線', 備份: '備份還原', 額度: '用量', 紀錄: '聊天紀錄',
}
function findBtn(name) {
  if (!legacy) return null
  const t = ALIAS[name] || name
  return [...legacy.querySelectorAll('button')].find((b) => (b.title || b.getAttribute('aria-label') || '') === t) || null
}
function openFeature(name) {
  if (!name) return
  if (EMBED) watchClose()
  if (name === 'menu' || name === '功能' || name === '選單') return W.ui?.openDrawer?.('menu')
  if (name === 'cal' || name === '行事曆') return W.ui?.openDrawer?.('cal')
  const t0 = Date.now()
  const tryIt = () => {
    const b = findBtn(name)
    if (b) { W.ui?.closeDrawer?.(); W.ui?.closeSheets?.(); b.click(); return }
    if (Date.now() - t0 < 12000) setTimeout(tryIt, 300)   // 有些功能的按鈕要等模組載完才出現
    else W.ui?.openDrawer?.('menu')
  }
  tryIt()
}
W.openFeature = openFeature

// ---------- 嵌在聊天視窗裡：面板關掉了就告訴聊天視窗收起來 ----------
const OPEN_SEL = '#quick-panel, .wx-sheet, .lf-sheet, .nw-sheet, .ks-sheet, .vc-sheet, .wx-overlay, #history-drawer, ' +
  '.gm-wrap, .st-wrap:not(.mini), .gl-box, #auth-modal, #side-drawer.open'
function anyOpen() {
  for (const el of document.querySelectorAll(OPEN_SEL)) {
    if (el.classList.contains('hidden')) continue
    if (el.id === 'side-drawer' || el.offsetHeight > 20) return true
  }
  return false
}
let watchTimer = 0
function watchClose() {
  clearInterval(watchTimer)
  let seen = false
  let quiet = 0
  const t0 = Date.now()
  watchTimer = setInterval(() => {
    if (anyOpen()) { seen = true; quiet = 0; return }
    quiet++
    // 開過又關了（或 6 秒都沒開起來，例如另開新視窗的功能）→ 收起來
    if ((seen && quiet >= 2) || (!seen && Date.now() - t0 > 6000)) {
      clearInterval(watchTimer)
      try { window.parent.postMessage({ whale: 'closed' }, PARENT) } catch {}
    }
  }, 400)
}

// ---------- 桌面模式的畫面 ----------
const PHONE_ONLY = ['桌面小工具']     // 手機主畫面／鎖定畫面的小工具：電腦用不到
function hidePhoneOnly() {
  if (!legacy) return
  for (const b of legacy.querySelectorAll('button')) if (PHONE_ONLY.includes(b.title)) b.remove()
}

if (DESK) {
  const css = document.createElement('style')
  css.textContent = `
html.desk #stage{display:grid;place-items:center;pointer-events:none}
.desk-hello{max-width:300px;margin:0 16px;padding:16px 18px;border-radius:18px;text-align:center;line-height:1.6;
  background:rgba(10,24,48,.55);color:#eaf3ff;font-size:14px;box-shadow:0 8px 30px rgba(0,0,0,.25);pointer-events:auto}
.desk-hello b{display:block;font-size:16px;margin-bottom:4px}
.desk-hello button{margin-top:10px;padding:8px 18px;border:none;border-radius:14px;font:inherit;color:#fff;cursor:pointer;
  background:linear-gradient(135deg,#3d9bff,#6a7bff)}
/* 嵌在電腦聊天視窗裡：透明背景，只留面板 */
html.embed,html.embed body,html.embed #app{background:transparent !important}
html.embed{color-scheme:normal !important}   /* 跟聊天視窗一樣，iframe 才會是透明的 */
html.embed #stage-bg,html.embed #stage,html.embed #topbar,html.embed #today,html.embed #remind-banner,
html.embed #bottom-dock .composer,html.embed #tray,html.embed #subtitle-box,html.embed .desk-hello,html.embed #vitals{display:none !important}
`
  document.head.appendChild(css)
  const stage = document.getElementById('stage')
  if (stage && !EMBED) {
    const card = document.createElement('div')
    card.className = 'desk-hello'
    card.innerHTML = '<b>🖥️ 電腦版・全部功能</b>她在你的桌面上。<br>這個視窗跟手機版是同一份資料：遊戲、相簿、記帳、打卡……都在 ☰ 裡。<br><button type="button">打開 ☰ 功能</button>'
    card.querySelector('button').addEventListener('click', () => W.ui?.openDrawer?.('menu'))
    stage.appendChild(card)
  }
  hidePhoneOnly()
  if (legacy) new MutationObserver(hidePhoneOnly).observe(legacy, { childList: true })
}

// 登入好才打開（還沒登入時按鈕會被擋）
const ready = () => Promise.resolve(W.authReady)
if (EMBED) {
  // 聊天視窗叫我開哪個功能
  window.addEventListener('message', (e) => {
    if (!PARENT || e.origin !== PARENT || e.source !== window.parent) return
    const d = e.data || {}
    if (d.whale === 'open') ready().then(() => openFeature(String(d.name || 'menu')))
    else if (d.whale === 'close') { clearInterval(watchTimer); W.ui?.closeSheets?.(); W.ui?.closeDrawer?.() }
  })
  if (PARENT) {
    // 還要輸入密碼（雲端還沒更新）：跟聊天視窗說一聲，讓你看得到密碼框
    setTimeout(() => {
      const m = document.getElementById('auth-modal')
      if (m && !m.classList.contains('hidden')) try { window.parent.postMessage({ whale: 'needauth' }, PARENT) } catch {}
    }, 2500)
    ready().then(() => setTimeout(() => { try { window.parent.postMessage({ whale: 'ready' }, PARENT) } catch {} }, 300))
  }
} else if (want) ready().then(() => setTimeout(() => openFeature(want), 600))
else if (DESK && location.hash !== '#games') ready().then(() => setTimeout(() => W.ui?.openDrawer?.('menu'), 600))
