// 版面整理：右邊側拉選單（📅 行事曆＋☰ 功能）、底部面板的「完成」與背景遮罩、可以復原的小提示。
// 由 app.js 載入。其他功能（extras / life / news）照舊把按鈕加進 #topbar .top-actions（已經藏起來），
// 這裡會自動把它們整理成選單裡的一列一列，點了等於按原本的按鈕，所以原本的功能都不用改。
const W = window.whale
const $ = (s, r = document) => r.querySelector(s)

const drawer = $('#side-drawer')
const scrim = $('#drawer-scrim')
const btnMenu = $('#btn-menu')
const btnCal = $('#btn-calendar')
const legacy = $('#topbar .top-actions')
const tabMenu = $('#tab-menu')
const tabs = { cal: $('#tab-cal'), menu: tabMenu }

// ---------------- 側拉選單 ----------------
let lastFocus = null
function openDrawer(tab = 'cal') {
  closeSheets()
  setTab(tab)
  lastFocus = document.activeElement
  drawer.classList.add('open')
  drawer.setAttribute('aria-hidden', 'false')
  scrim.classList.remove('hidden')
  btnMenu.setAttribute('aria-expanded', 'true')
  setTimeout(() => $('.seg button[aria-selected="true"]', drawer)?.focus({ preventScroll: true }), 300)
  window.dispatchEvent(new CustomEvent('whale:drawer', { detail: { open: true, tab } }))
}
function closeDrawer() {
  drawer.classList.remove('open')
  drawer.setAttribute('aria-hidden', 'true')
  scrim.classList.add('hidden')
  btnMenu.setAttribute('aria-expanded', 'false')
  try { lastFocus?.focus?.({ preventScroll: true }) } catch {}
  window.dispatchEvent(new CustomEvent('whale:drawer', { detail: { open: false } }))
}
const drawerOpen = () => drawer.classList.contains('open')
function setTab(tab) {
  for (const b of drawer.querySelectorAll('.seg button')) b.setAttribute('aria-selected', String(b.dataset.tab === tab))
  for (const [k, el] of Object.entries(tabs)) el.classList.toggle('hidden', k !== tab)
  drawer.dataset.tab = tab
  if (tab === 'menu') buildMenu()
}
for (const b of drawer.querySelectorAll('.seg button')) b.addEventListener('click', () => setTab(b.dataset.tab))
btnMenu.addEventListener('click', () => (drawerOpen() && drawer.dataset.tab === 'menu' ? closeDrawer() : openDrawer('menu')))
btnCal.addEventListener('click', () => (drawerOpen() && drawer.dataset.tab === 'cal' ? closeDrawer() : openDrawer('cal')))
$('#btn-close-drawer').addEventListener('click', closeDrawer)
scrim.addEventListener('click', closeDrawer)

// 往右滑可以關掉側拉（跟 iOS 返回手勢同方向）
let sx = 0, sy = 0, dragging = false
drawer.addEventListener('touchstart', (e) => {
  const t = e.touches[0]; sx = t.clientX; sy = t.clientY; dragging = true
}, { passive: true })
drawer.addEventListener('touchmove', (e) => {
  if (!dragging) return
  const t = e.touches[0]
  const dx = t.clientX - sx, dy = t.clientY - sy
  if (Math.abs(dy) > Math.abs(dx) * 0.8) { dragging = false; drawer.style.transform = ''; return }
  if (dx > 0) drawer.style.transform = `translateX(${dx}px)`
}, { passive: true })
drawer.addEventListener('touchend', (e) => {
  if (!dragging) return
  dragging = false
  const dx = e.changedTouches[0].clientX - sx
  drawer.style.transform = ''
  if (dx > 90) closeDrawer()
})

// ---------------- ☰ 功能列表（由藏起來的舊按鈕產生） ----------------
const MENU = [
  // [按鈕 title, 顯示名稱, 說明, 分組]
  ['互動與換裝', '互動與換裝', '換表情、動作、裙子、尾巴', '跟她互動'],
  ['畫圖／梗圖／影片', '畫圖・梗圖・找影片', '叫她畫一張或找影片', '跟她互動'],
  ['身體', '她的身體・餵她吃', '週期、生病、食物和藥', '跟她互動'],
  ['小遊戲', '跟她玩小遊戲', '五子棋、猜謎、21點、文字冒險…', '跟她互動'],
  ['陪我讀書', '陪我讀書・番茄鐘', '她安靜陪你專心，休息才聊天', '跟她互動'],
  ['禮物商店', '小禮物商店', '用遊戲贏的金幣買東西送她', '跟她互動'],
  ['一起聽歌', '一起聽歌', '分享歌曲，她聽完給評論', '跟她互動'],
  ['晚安語音', '晚安語音', '睡覺時間她用聲音說晚安（可開關）', '跟她互動'],
  ['每日運勢', '每日抽籤運勢', '她幫你抽今天的籤、幸運色和幸運物', '跟她互動'],
  ['語音通話', '跟她講電話', '不用按住，講完她就回、回完再聽你說', '跟她互動'],
  ['她的一天', '她的一天', '今天在哪、行程、自拍', '她的近況'],
  ['她分享的新聞', '她分享的新聞', '今天讀完傳給你的', '她的近況'],
  ['心情', '她的心情', '八種情緒和最近的變化', '她的近況'],
  ['記憶星圖', '記憶星圖', '她記得的事（三邊共用）', '她的近況'],
  ['回憶相簿', '回憶相簿', '每週的戰績、名句、她的自拍', '她的近況'],
  ['日記本', '日記本', '每天聊了什麼，可以往回翻', '她的近況'],
  ['一起的待辦', '一起的待辦', '任務＋開始／截止日期，做完加好感度', '生活'],
  ['紀念日', '紀念日倒數', '認識幾天、生日、考試倒數', '生活'],
  ['我的位置', '我的位置・天氣', '讓她知道你在哪、今天要不要帶傘', '生活'],
  ['理財小本本', '理財小本本', '跟她說花了多少，她幫你記', '生活'],
  ['習慣打卡', '習慣打卡', '每天打卡、連續天數，斷了她會鼓勵你', '生活'],
  ['睡眠紀錄', '睡眠紀錄', '幾點睡幾點起（自動算的）、這週趨勢', '生活'],
  ['每週報告', '每週報告', '讀書、專注、睡眠、習慣的一週總結＋她的評語', '生活'],
  ['桌面小工具', '手機桌面小工具', '主畫面、鎖定畫面看她的狀態', '生活'],
  ['聊天紀錄', '聊天紀錄', '跟 Discord 同步', '生活'],
  ['語音開關', '她說話有聲音', '', '設定'],
  ['聲線', '她的聲線', '換聲音、英文腔、試聽（字幕還是中文）', '設定'],
  ['設定', '設定', '待機動作、搖一搖、忘記密碼', '設定'],
  ['主題', '主題・房間背景', '配色、深淺色、夜間變暗、換房間', '設定'],
  ['用量', 'AI 用量', '今天用了多少額度', '設定'],
  ['備份還原', '備份・還原', '全部資料存成一個檔，換手機不怕丟', '設定'],
]
// 格子裡的短名字（長名字放在說明裡）
const SHORT = {
  '互動與換裝': '互動換裝', '畫圖／梗圖／影片': '畫圖影片', '身體': '餵她・身體', '小遊戲': '小遊戲', '陪我讀書': '陪我讀書',
  '她的一天': '她的一天', '她分享的新聞': '她的新聞', '心情': '她的心情', '記憶星圖': '記憶星圖', '回憶相簿': '回憶相簿',
  '理財小本本': '小本本', '桌面小工具': '桌面小工具', '聊天紀錄': '聊天紀錄', '聲線': '她的聲線', '設定': '設定',
  '日記本': '日記本', '禮物商店': '禮物商店', '一起聽歌': '一起聽歌', '晚安語音': '晚安語音', '每日運勢': '每日運勢', '一起的待辦': '待辦清單', '紀念日': '紀念日', '我的位置': '位置天氣', '主題': '主題', '用量': 'AI 用量', '備份還原': '備份還原',
  '語音通話': '講電話', '習慣打卡': '習慣打卡', '睡眠紀錄': '睡眠紀錄', '每週報告': '每週報告',
}
const GROUPS = ['跟她互動', '她的近況', '生活', '聊天', '設定', '其他']

function rowFor(btn) {
  const title = btn.title || btn.getAttribute('aria-label') || '功能'
  const m = MENU.find((x) => x[0] === title)
  const icon = (btn.textContent || '').trim().slice(0, 4) || '•'
  return { btn, title, icon, label: m ? m[1] : title, short: SHORT[title], sub: m ? m[2] : '', group: m ? m[3] : '其他', order: m ? MENU.indexOf(m) : 99 }
}

// 新版：每一組是一格一格的圖示（像手機主畫面），語音開關、背景、毛玻璃這種「切換」留成列表
function buildMenu() {
  const rows = [...legacy.querySelectorAll('button')].map(rowFor).sort((a, b) => a.order - b.order)
  tabMenu.innerHTML = ''
  for (const g of GROUPS) {
    const inG = rows.filter((r) => r.group === g)
    const toggles = inG.filter((r) => r.btn.id === 'btn-tts-toggle')
    const tiles = inG.filter((r) => r.btn.id !== 'btn-tts-toggle')
    if (!inG.length && g !== '設定') continue
    const h = document.createElement('div')
    h.className = 'list-title'
    h.textContent = g
    tabMenu.appendChild(h)
    if (tiles.length) {
      const grid = document.createElement('div')
      grid.className = 'tiles'
      grid.dataset.g = g
      for (const r of tiles) grid.appendChild(makeTile(r))
      tabMenu.appendChild(grid)
    }
    const list = document.createElement('div')
    list.className = 'list'
    for (const r of toggles) list.appendChild(makeRow(r))
    if (g === '設定') list.append(bgRow(), blurRow())
    if (list.children.length) tabMenu.appendChild(list)
  }
  const foot = document.createElement('p')
  foot.className = 'foot-hint'
  foot.textContent = '小技巧：打字或說「提醒我明天下午3點交報告」，她會自己記進行事曆。下面 ＋ 也有常用的捷徑。'
  tabMenu.appendChild(foot)
  // 版本號：更新後打開這裡看一下，日期／編號變了就代表手機拿到新版了
  const ver = document.createElement('p')
  ver.className = 'foot-hint'
  ver.style.cssText = 'opacity:.6;text-align:center;margin-top:4px'
  const v = window.whale?.version?.() || ''
  ver.textContent = v ? `版本 ${v}` : '版本：讀取中…（登入後才看得到）'
  tabMenu.appendChild(ver)
}

function makeTile(r) {
  const b = document.createElement('button')
  b.type = 'button'
  b.className = 'tile'
  b.innerHTML = '<span class="ti" aria-hidden="true"></span><span class="tl"></span>'
  b.querySelector('.ti').textContent = r.icon
  b.querySelector('.tl').textContent = r.short || r.label
  b.setAttribute('aria-label', r.sub ? `${r.label}：${r.sub}` : r.label)
  b.title = r.sub || r.label
  b.addEventListener('click', () => {
    closeDrawer()
    setTimeout(() => r.btn.click(), 120)
  })
  return b
}

// 🪟 毛玻璃：好看但比較耗電（Live2D 每一幀都要重算模糊），預設關
const BLUR_KEY = 'whale_blur'
document.documentElement.classList.toggle('blur', localStorage.getItem(BLUR_KEY) === '1')
function blurRow() {
  const b = document.createElement('button')
  b.type = 'button'
  b.className = 'row'
  b.setAttribute('role', 'switch')
  b.innerHTML = '<span class="ri" aria-hidden="true">🪟</span><span class="rt"><span class="rl">毛玻璃效果</span><small>比較好看，但比較耗電、手機容易熱</small></span><span class="switch"></span>'
  const sync = () => {
    const on = localStorage.getItem(BLUR_KEY) === '1'
    b.querySelector('.switch').classList.toggle('on', on)
    b.setAttribute('aria-checked', String(on))
    document.documentElement.classList.toggle('blur', on)
  }
  sync()
  b.addEventListener('click', () => {
    localStorage.setItem(BLUR_KEY, localStorage.getItem(BLUR_KEY) === '1' ? '0' : '1')
    sync()
    toast(localStorage.getItem(BLUR_KEY) === '1' ? '毛玻璃開了（比較耗電）' : '毛玻璃關了（省電）')
  })
  return b
}

function makeRow(r) {
  const b = document.createElement('button')
  b.type = 'button'
  b.className = 'row'
  const isTts = r.btn.id === 'btn-tts-toggle'
  b.innerHTML = '<span class="ri" aria-hidden="true"></span><span class="rt"><span class="rl"></span><small></small></span>'
  b.querySelector('.ri').textContent = isTts ? '🔊' : r.icon
  b.querySelector('.rl').textContent = r.label
  const sm = b.querySelector('small')
  if (r.sub) sm.textContent = r.sub
  else sm.remove()
  if (isTts) {
    const sw = document.createElement('span')
    const sync = () => {
      const on = (r.btn.textContent || '').includes('🔊')
      sw.className = 'switch' + (on ? ' on' : '')
      b.setAttribute('role', 'switch')
      b.setAttribute('aria-checked', String(on))
      b.querySelector('.ri').textContent = on ? '🔊' : '🔇'
    }
    sync()
    b.appendChild(sw)
    b.addEventListener('click', () => { r.btn.click(); sync(); toast((r.btn.textContent || '').includes('🔊') ? '語音開了' : '語音關了，只顯示字幕') })
  } else {
    const ch = document.createElement('span')
    ch.className = 'chev'
    ch.setAttribute('aria-hidden', 'true')
    ch.textContent = '›'
    b.appendChild(ch)
    b.addEventListener('click', () => {
      closeDrawer()
      setTimeout(() => r.btn.click(), 120)        // 側拉收起來後再打開那個面板
    })
  }
  return b
}
new MutationObserver(() => { if (drawerOpen() && drawer.dataset.tab === 'menu') buildMenu() })
  .observe(legacy, { childList: true })

// ---------------- 底部面板：加「完成」、背景遮罩、點外面就關 ----------------
const SHEETS = '#quick-panel, .wx-sheet, .lf-sheet, .nw-sheet, .ks-sheet, .vc-sheet'
const sheetScrim = document.createElement('div')
sheetScrim.className = 'scrim hidden'
sheetScrim.style.zIndex = '55'
document.body.appendChild(sheetScrim)
function closeSheets() {
  document.querySelectorAll(SHEETS).forEach((el) => el.classList.add('hidden'))
}
sheetScrim.addEventListener('click', closeSheets)

// 🐛 一次只開一個面板：各面板自己關別人的清單都不完整（例如開著紀念日再開小本本，兩個疊在一起、關不乾淨）
let wasOpen = new Set()
function oneSheetOnly() {
  const open = [...document.querySelectorAll(SHEETS)].filter((el) => !el.classList.contains('hidden'))
  const fresh = open.filter((el) => !wasOpen.has(el))
  if (fresh.length) for (const el of open) if (el !== fresh[fresh.length - 1]) el.classList.add('hidden')
  wasOpen = new Set(open.filter((el) => !el.classList.contains('hidden')))
}

function decorate() {
  oneSheetOnly()
  let anyOpen = false
  for (const el of document.querySelectorAll(SHEETS)) {
    if (!el.querySelector(':scope > .sheet-done') && !el.querySelector('.lf-close, .nw-close, .ks-close, .vc-close')) {
      const done = document.createElement('button')
      done.type = 'button'
      done.className = 'sheet-done'
      done.textContent = '完成'
      done.addEventListener('click', () => el.classList.add('hidden'))
      el.appendChild(done)
    }
    if (!el.getAttribute('role')) el.setAttribute('role', 'dialog')
    if (!el.classList.contains('hidden')) anyOpen = true
  }
  sheetScrim.classList.toggle('hidden', !anyOpen)
}
let decoTimer = 0
new MutationObserver(() => { cancelAnimationFrame(decoTimer); decoTimer = requestAnimationFrame(decorate) })
  .observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['class'] })
decorate()

// Esc（接鍵盤時）：先關面板，再關側拉
document.addEventListener('keydown', (e) => {
  if (e.key !== 'Escape') return
  const open = [...document.querySelectorAll(SHEETS + ', .wx-overlay, #history-drawer')].filter((x) => !x.classList.contains('hidden'))
  if (open.length) open.forEach((x) => x.classList.add('hidden'))
  else if (drawerOpen()) closeDrawer()
})

// ---------------- 小提示（可以復原） ----------------
const elToast = $('#toast')
let toastTimer = 0
function toast(text, opt = {}) {
  clearTimeout(toastTimer)
  elToast.innerHTML = ''
  const span = document.createElement('span')
  span.textContent = text
  elToast.appendChild(span)
  if (opt.undo) {
    const b = document.createElement('button')
    b.type = 'button'
    b.textContent = opt.undoLabel || '復原'
    b.addEventListener('click', () => { elToast.classList.add('hidden'); opt.undo() })
    elToast.appendChild(b)
  }
  elToast.classList.remove('hidden')
  toastTimer = setTimeout(() => elToast.classList.add('hidden'), opt.ms || (opt.undo ? 6000 : 2600))
}

// ---------------- 🌅 背景：依台北時間換房間（白天／黃昏／夜晚），淡入淡出 ----------------
const BG = {
  // 背景圖不隨模板附上（請放自己有權使用的圖到 webapp/bg-day.webp 等）；沒有圖就用 fallback 漸層
  day: { url: '/bg-day.webp', name: '白天', fallback: 'linear-gradient(180deg, #bfe3ff 0%, #eaf6ff 60%, #fdf6e9 100%)' },
  dusk: { url: '/bg-dusk.webp', name: '黃昏', fallback: 'linear-gradient(180deg, #3b2a5c 0%, #d9785f 60%, #f6c28b 100%)' },
  night: { url: '/bg-night.webp', name: '夜晚', fallback: 'linear-gradient(180deg, #050b1f 0%, #10224a 60%, #1d3466 100%)' },
  // 🎨 主題面板（theme.js）多的房間：不用圖檔的漸層，和你自己選的照片
  sea: { css: 'radial-gradient(120% 80% at 50% 110%, #2bb3c9 0%, #0d5c8c 45%, #06243f 100%)', name: '海底' },
  stars: { css: 'radial-gradient(1.5px 1.5px at 20% 30%, #fff 50%, transparent 51%), radial-gradient(1px 1px at 70% 20%, #fff 50%, transparent 51%), radial-gradient(1.5px 1.5px at 40% 60%, #cfe3ff 50%, transparent 51%), radial-gradient(1px 1px at 85% 55%, #fff 50%, transparent 51%), radial-gradient(1px 1px at 10% 75%, #fff 50%, transparent 51%), linear-gradient(#0b1030, #2a1f55 70%, #4b2f6b)', name: '星空' },
  sakura: { css: 'linear-gradient(160deg, #ffe4ef 0%, #ffc2d9 45%, #f39bbf 100%)', name: '粉色房間' },
  custom: { name: '我的照片' },
}
const BG_KEY = 'whale_bg'                    // auto / day / dusk / night / sea / stars / sakura / custom（存在這支手機）
const BG_MODES = ['auto', 'day', 'dusk', 'night']   // 設定列點一下輪流換的這幾個
const bgHost = document.getElementById('stage-bg')
const bgLayers = [0, 1].map(() => {
  const d = document.createElement('div')
  d.className = 'bg-layer'
  bgHost.appendChild(d)
  return d
})
let bgFront = 0
let bgNow = ''
function twHour() {
  const n = new Date()
  const t = new Date(n.getTime() + (n.getTimezoneOffset() + 480) * 60000)
  return t.getHours() + t.getMinutes() / 60
}
function bgAuto() {
  const h = twHour()
  if (h >= 6 && h < 16) return 'day'
  if (h >= 16 && h < 19) return 'dusk'
  return 'night'
}
const BG_CUSTOM = 'whale_bg_custom'          // 自己選的照片（縮小過的 data URL）
const bgMode = () => {
  const m = localStorage.getItem(BG_KEY)
  if (m === 'custom' && !localStorage.getItem(BG_CUSTOM)) return 'auto'
  return m === 'auto' || BG[m] ? m : 'auto'
}
function applyBg(force = false) {
  const want = bgMode() === 'auto' ? bgAuto() : bgMode()
  if (want === bgNow && !force) return
  const swap = (image) => {
    const back = bgLayers[1 - bgFront]
    back.style.backgroundImage = image
    back.classList.add('on')
    bgLayers[bgFront].classList.remove('on')
    bgFront = 1 - bgFront
    bgNow = want
    document.documentElement.dataset.bg = ['day', 'dusk', 'night'].includes(want) ? want : (want === 'sakura' ? 'day' : 'night')
  }
  if (BG[want].css) return swap(BG[want].css)
  const url = want === 'custom' ? localStorage.getItem(BG_CUSTOM) : BG[want].url
  const img = new Image()
  img.onload = () => swap(`url("${url}")`)    // 圖載好才換，不會閃一下黑
  img.onerror = () => { if (BG[want] && BG[want].fallback) swap(BG[want].fallback) }
  img.src = url
}
applyBg()
setInterval(() => { if (!document.hidden) applyBg() }, 300000)   // 🔋 5 分鐘看一次就夠（換白天／黃昏／夜晚）
document.addEventListener('visibilitychange', () => { if (!document.hidden) applyBg() })

// 選單「設定」區多一列：點一下換 自動 → 白天 → 黃昏 → 夜晚
function bgRow() {
  const b = document.createElement('button')
  b.type = 'button'
  b.className = 'row'
  b.innerHTML = '<span class="ri" aria-hidden="true">🌅</span><span class="rt"><span class="rl">背景</span><small></small></span><span class="chev" aria-hidden="true">›</span>'
  const sync = () => {
    const m = bgMode()
    b.querySelector('small').textContent = m === 'auto'
      ? `自動（現在是${BG[bgAuto()].name}）・點一下換，更多在「主題」`
      : `固定${BG[m].name}・點一下換，更多在「主題」`
  }
  sync()
  b.addEventListener('click', () => {
    const next = BG_MODES[(BG_MODES.indexOf(bgMode()) + 1) % BG_MODES.length]   // 不在輪流清單裡的（海底、照片…）→ 回到自動
    localStorage.setItem(BG_KEY, next)
    applyBg()
    sync()
    toast(next === 'auto' ? '背景改成跟著時間自動換' : `背景固定成${BG[next].name}`)
  })
  return b
}

// ---------------- 🎮 小遊戲：載入中畫面（像遊戲那樣）＋選單入口 ----------------
// 打開網頁時不載任何遊戲；按「小遊戲」才載入大廳（games.js），選哪一款才載那一款（game_*.js）。
const LOAD_TIPS = [
  '小提示：五子棋她會認真，輸了會不承認',
  '小提示：21 點她當莊家，會偷偷看你的臉色',
  '小提示：猜謎猜不到可以要提示，但她會笑你',
  '小提示：你想她猜，最多 20 題她就要猜中',
  '小提示：文字冒險的選擇會決定結局',
  '小提示：玩過什麼她都會記得，之後會翻舊帳',
]
function gameLoading(title = '載入中') {
  const el = document.createElement('div')
  el.className = 'gl-screen'
  el.setAttribute('role', 'status')
  el.innerHTML = `<div class="gl-box">
    <div class="gl-title"></div>
    <div class="gl-sea"><span class="gl-fish" aria-hidden="true">🐋</span><span class="gl-bub b1"></span><span class="gl-bub b2"></span><span class="gl-bub b3"></span></div>
    <div class="gl-bar"><i></i></div>
    <div class="gl-pct">NOW LOADING… <b>0%</b></div>
    <div class="gl-tip"></div>
  </div>`
  el.querySelector('.gl-title').textContent = title
  const bar = el.querySelector('.gl-bar i')
  const fish = el.querySelector('.gl-fish')
  const pct = el.querySelector('.gl-pct b')
  const tip = el.querySelector('.gl-tip')
  let tipI = Math.floor(Math.random() * LOAD_TIPS.length)
  const nextTip = () => { tip.textContent = LOAD_TIPS[tipI++ % LOAD_TIPS.length] }
  nextTip()
  document.body.appendChild(el)
  requestAnimationFrame(() => el.classList.add('on'))
  const t0 = Date.now()
  let p = 0, finished = false
  const set = (v) => {
    p = v
    bar.style.width = p + '%'
    fish.style.left = `calc(${p}% - ${p * 0.36}px)`
    pct.textContent = Math.floor(p) + '%'
  }
  const timer = setInterval(() => { if (!finished) set(p + (92 - p) * 0.07) }, 120)   // 慢慢靠近 92%，載好才跑到 100%
  const tipTimer = setInterval(nextTip, 2600)
  return {
    text(t) { el.querySelector('.gl-title').textContent = t },
    async done() {
      if (finished) return
      finished = true
      clearInterval(timer)
      const wait = 650 - (Date.now() - t0)                 // 太快就讓畫面停一下，不會閃
      if (wait > 0) await new Promise((ok) => setTimeout(ok, wait))
      set(100)
      await new Promise((ok) => setTimeout(ok, 260))
      clearInterval(tipTimer)
      el.classList.remove('on')
      setTimeout(() => el.remove(), 300)
    },
    fail(msg) {
      finished = true
      clearInterval(timer); clearInterval(tipTimer)
      el.querySelector('.gl-pct').textContent = 'LOAD FAILED'
      tip.textContent = msg || '載入失敗，網路好像不太好'
      const b = document.createElement('button')
      b.type = 'button'; b.className = 'gl-close'; b.textContent = '關掉'
      b.addEventListener('click', () => el.remove())
      el.querySelector('.gl-box').appendChild(b)
    },
  }
}
let gamesMod = null
async function openGames() {
  if (gamesMod) return gamesMod.open()
  const ld = gameLoading('蔚的遊戲間')
  try {
    gamesMod = await import('/games.js')
    await ld.done()
    gamesMod.open()
  } catch (e) {
    console.warn('[games] 載入失敗', e)
    ld.fail('遊戲間載入失敗，確認 webapp/games.js 有推上去')
  }
}
{
  const b = document.createElement('button')
  b.className = 'icon-btn'
  b.type = 'button'
  b.title = '小遊戲'
  b.tabIndex = -1
  b.textContent = '🎮'
  b.addEventListener('click', openGames)
  legacy.appendChild(b)
}

// 📚 陪我讀書（番茄鐘）：按了才載 study.js；重新整理時如果還在讀書就自動接著
let studyMod = null
async function openStudy() {
  try {
    studyMod = studyMod || await import('/study.js')
    studyMod.open()
  } catch (e) {
    console.warn('[study] 載入失敗', e)
    toast('陪讀模式載入失敗，確認 webapp/study.js 有推上去')
  }
}
{
  const b = document.createElement('button')
  b.className = 'icon-btn'
  b.type = 'button'
  b.title = '陪我讀書'
  b.tabIndex = -1
  b.textContent = '📚'
  b.addEventListener('click', openStudy)
  legacy.appendChild(b)
  if (localStorage.getItem('study_state')) import('/study.js').then((m) => { studyMod = m; m.resume() }).catch(() => {})
}

W.ui = {
  openDrawer, closeDrawer, setTab, toast, closeSheets, gameLoading, openGames, openStudy,
  // 🎨 theme.js 用：房間背景
  bg: {
    list: () => Object.entries(BG).map(([k, v]) => ({ key: k, name: v.name, url: v.url, css: v.css })),
    mode: bgMode,
    set: (m) => { localStorage.setItem(BG_KEY, m); applyBg(true) },
    setCustom: (dataUrl) => { localStorage.setItem(BG_CUSTOM, dataUrl); localStorage.setItem(BG_KEY, 'custom'); applyBg(true) },
    custom: () => localStorage.getItem(BG_CUSTOM),
  },
}

import('/calendar.js').catch((e) => console.warn('[calendar] 載入失敗', e))
import('/home.js').catch((e) => console.warn('[home] 載入失敗', e))      // 新版主畫面：今天面板、＋ 快捷列、打字列
