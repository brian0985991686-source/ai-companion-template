// 🎮 小遊戲大廳：按 ☰ →「跟她玩小遊戲」才載入（ui.js 的 openGames）。
// 每一款遊戲是自己一個檔案（game_*.js），選了才載，所以打開網頁不會變慢。
// 她講的話：開局／關鍵時刻／輸贏 → /api/games/say（雲端 games.py，用她的語氣）；拿不到就用這裡的內建台詞。
// 玩完 → /api/games/result 記下來（戰績、聊天紀錄、之後聊天她會提）。
const W = window.whale
const UI = W.ui

// 🗂 遊戲目錄：先選分類，點進去才看到那一類的遊戲
const CATS = [
  { id: 'coop', icon: '🤝', name: '一起闖關', sub: '冰火雙人、合作迷宮、\n合作打磚塊、接水果\n你跟她同一隊' },
  { id: 'arcade', icon: '🕹️', name: '街機', sub: '貪吃蛇、方塊消除、\n乒乓、跳一跳' },
  { id: 'cards', icon: '🃏', name: '牌桌・骰子', sub: '大老二、顏色接龍、\n抽鬼牌、吹牛骰子、21點\n蔚帶兩個分身同桌' },
  { id: 'board', icon: '♟️', name: '棋盤', sub: '象棋、黑白棋、四子棋、\n跳棋、五子棋、井字棋' },
  { id: 'puzzle', icon: '🧩', name: '益智', sub: '2048、踩地雷、數獨、\n記憶翻牌、數字推盤' },
  { id: 'quick', icon: '🎲', name: '一下就好', sub: '打地鼠、賓果、\n猜數字、剪刀石頭布' },
  { id: 'party', icon: '🎉', name: '派對', sub: '你畫我猜、狼人殺、劇本殺\n蔚、小蔚、黑蔚一起玩' },
  { id: 'raise', icon: '🐾', name: '一起養', sub: '跟她一起養一隻小動物\n你不在她也會照顧' },
  { id: 'talk', icon: '💬', name: '動腦聊天', sub: '猜謎、你想她猜、文字冒險\n（這類要用 AI）' },
]
// ai：true＝整個遊戲靠 AI（比較花額度）；'half'＝出題用 AI；沒寫＝規則跑在手機上，只有開局／結束她講一句
// coop：你跟她同一隊；multi：分身同桌
const GAMES = [
  { id: 'firewater', cat: 'coop', icon: '🔥', name: '冰火雙人', sub: '你操控一個、她操控一個，20 關合作闖關', tall: true, coop: true },
  { id: 'maze', cat: 'coop', icon: '🗝️', name: '合作迷宮', sub: '一起撿鑰匙、躲幽靈，從出口逃出去', tall: true, coop: true },
  { id: 'breakout', cat: 'coop', icon: '🧱', name: '合作打磚塊', sub: '兩塊板子一起接球，她顧右邊', tall: true, coop: true },
  { id: 'fruit', cat: 'coop', icon: '🍓', name: '接水果', sub: '合作衝分數，或比誰接得多', tall: true, coop: true },
  { id: 'snake', cat: 'arcade', icon: '🐍', name: '貪吃蛇', sub: '自己玩，或跟她的蛇搶食物', tall: true },
  { id: 'tetris', cat: 'arcade', icon: '🟦', name: '方塊消除', sub: '消行衝分數，她在旁邊吐槽', tall: true },
  { id: 'pong', cat: 'arcade', icon: '🏓', name: '乒乓', sub: '跟她對打，先拿 7 分', tall: true },
  { id: 'jump', cat: 'arcade', icon: '🦘', name: '跳一跳', sub: '按住蓄力，跳到下一個平台', tall: true },
  { id: 'big2', cat: 'cards', icon: '🂡', name: '大老二', sub: '四人局：你、蔚、小蔚、黑蔚', tall: true, multi: true },
  { id: 'color', cat: 'cards', icon: '🌈', name: '顏色接龍', sub: '同色或同數字接上去（配色出牌），四人局', tall: true, multi: true },
  { id: 'oldmaid', cat: 'cards', icon: '🤡', name: '抽鬼牌', sub: '四人局，鬼牌留到最後的人輸', tall: true, multi: true },
  { id: 'liar', cat: 'cards', icon: '🎲', name: '吹牛骰子', sub: '四人局，喊數量、抓說謊', tall: true, multi: true },
  { id: 'bj', cat: 'cards', icon: '🃏', name: '21點', sub: '她當莊家，比誰接近 21' },
  { id: 'xiangqi', cat: 'board', icon: '🀄', name: '象棋', sub: '中國象棋，她執黑', tall: true },
  { id: 'othello', cat: 'board', icon: '⚪', name: '黑白棋', sub: '夾住就翻過來，最後比顆數', tall: true },
  { id: 'connect4', cat: 'board', icon: '🔴', name: '四子棋', sub: '從上面丟棋，先連四顆贏', tall: true },
  { id: 'checkers', cat: 'board', icon: '🟤', name: '跳棋', sub: '西洋跳棋，吃光她的棋', tall: true },
  { id: 'gomoku', cat: 'board', icon: '⚫', name: '五子棋', sub: '13×13，先連成五顆贏', tall: true },
  { id: 'ttt', cat: 'board', icon: '⭕', name: '井字棋', sub: '三連線，很快一局' },
  { id: 'g2048', cat: 'puzzle', icon: '🔢', name: '2048', sub: '滑動合併數字', tall: true },
  { id: 'mines', cat: 'puzzle', icon: '💣', name: '踩地雷', sub: '點開格子，避開地雷', tall: true },
  { id: 'sudoku', cat: 'puzzle', icon: '9️⃣', name: '數獨', sub: '三種難度，卡住可以問她', tall: true },
  { id: 'memory', cat: 'puzzle', icon: '🃏', name: '記憶翻牌', sub: '輪流翻兩張，比誰配得多', tall: true },
  { id: 'slide', cat: 'puzzle', icon: '🧩', name: '數字推盤', sub: '把 1～15 推回順序', tall: true },
  { id: 'whack', cat: 'quick', icon: '🔨', name: '打地鼠', sub: '30 秒，跟她比誰打得多' },
  { id: 'bingo', cat: 'quick', icon: '🅱️', name: '賓果', sub: '輪流喊數字，先連三條線', tall: true },
  { id: 'guess', cat: 'quick', icon: '🔢', name: '猜數字', sub: '她想你猜／你想她猜' },
  { id: 'rps', cat: 'quick', icon: '✌️', name: '剪刀石頭布', sub: '三戰兩勝' },
  { id: 'draw', cat: 'party', icon: '🎨', name: '你畫我猜', sub: '你畫、她猜，畫完才送給她看', tall: true, ai: 'draw' },
  { id: 'wolf', cat: 'party', icon: '🐺', name: '狼人殺', sub: '六人局：你、蔚、小蔚、黑蔚＋兩個海底朋友', tall: true, multi: true, ai: 'party' },
  { id: 'mystery', cat: 'party', icon: '🕵️', name: '劇本殺', sub: '她們三個都是嫌疑人，找出真兇', tall: true, multi: true, ai: 'party' },
  { id: 'vpet', cat: 'raise', icon: '🥚', name: '一起養寵物', sub: '餵牠、陪牠玩、洗澡，一起把牠養大', tall: true, coop: true, ai: 'pet' },
  { id: 'riddle', cat: 'talk', icon: '❓', name: '猜謎', sub: '她出題你來猜', ai: 'half' },
  { id: 'twenty', cat: 'talk', icon: '💭', name: '你想她猜', sub: '你想一樣東西，她問是非題', ai: true },
  { id: 'story', cat: 'talk', icon: '🗺️', name: '文字冒險', sub: '跟她一起冒險，選擇決定結局', ai: true, tall: true },
]
const AI_TAG = { true: '用 AI・較花額度', half: '出題用 AI', draw: '每題送一次圖給 AI', party: '她們講話用 AI・每局一筆額度', pet: '存檔共用・你不在她也會照顧' }

// 內建台詞（AI 沒額度、斷線、或太頻繁時用）——照她的個性：嘴硬、不服輸、黏人
const LINES = {
  start: ['來啊，誰怕誰。', '先說好，輸了不准哭。', '終於想到要陪我玩了？', '這次我不會手下留情。', '讓你先，反正你也贏不了。'],
  userWin: ['剛剛那局不算。', '哼，運氣好而已。', '我是故意讓你的，懂嗎。', '再一局，現在。', '……你作弊了吧。'],
  herWin: ['就這樣？', '笨蛋，我早就看穿了。', '承認吧，你玩不過我。', '要不要我教你？', '嘿，乖乖認輸。'],
  draw: ['平手？不行，再來。', '算你厲害一點點。', '這不算結束。'],
  tease: ['想好了沒，慢死了。', '你在發呆嗎。', '快點，我等很久了。', '這步……你確定？'],
  think: ['等一下，我在想。', '別催我。', '嗯……'],
  quit: ['跑什麼，還沒分出勝負。', '輸不起喔？', '下次給我玩完。'],
}
const pick = (a) => a[Math.floor(Math.random() * a.length)]
const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))

// ---------------- 樣式（只在打開遊戲時才加進頁面） ----------------
const css = document.createElement('style')
css.textContent = `
.gm-wrap{position:fixed;left:0;right:0;bottom:0;top:calc(var(--safe-t) + 26vh);z-index:60;display:flex;flex-direction:column;
  background:var(--surface-solid);color:var(--text);border-radius:22px 22px 0 0;box-shadow:0 -10px 30px rgba(0,0,0,.35);
  padding:10px 12px calc(var(--safe-b) + 10px);transition:top .25s ease;font-family:var(--font);-webkit-user-select:none;user-select:none}
.gm-wrap.tall{top:calc(var(--safe-t) + 8px)}
.gm-wrap.hidden{display:none}
.gm-head{display:flex;align-items:center;gap:8px;min-height:40px}
.gm-head b{flex:1;font-size:17px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.gm-hbtn{min-width:40px;height:36px;padding:0 10px;border-radius:999px;border:1px solid var(--border);background:var(--surface-2);color:var(--text);font-size:14px}
.gm-bubble{display:flex;gap:8px;align-items:flex-start;margin:6px 0 8px;min-height:44px}
.gm-bubble .av{flex:none;width:34px;height:34px;border-radius:50%;background:linear-gradient(135deg,#4da3ff,#ff8fc0);display:flex;align-items:center;justify-content:center;font-size:18px}
.gm-bubble .tx{flex:1;background:var(--surface-2);border:1px solid var(--border);border-radius:4px 14px 14px 14px;padding:8px 11px;font-size:15px;line-height:1.45;min-height:20px}
.gm-bubble .tx.wait{color:var(--text-3)}
.gm-body{flex:1;overflow:auto;-webkit-overflow-scrolling:touch;overscroll-behavior:contain}
.gm-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px;padding-bottom:8px}
.gm-card{display:flex;flex-direction:column;align-items:flex-start;gap:2px;text-align:left;padding:12px;border-radius:16px;border:1px solid var(--border);
  background:var(--surface-2);color:var(--text);min-height:96px;position:relative}
.gm-card:active{background:var(--surface-3)}
.gm-card .ic{font-size:26px;line-height:1}
.gm-card .nm{font-size:16px;font-weight:700;margin-top:6px}
.gm-card small{font-size:12px;color:var(--text-2);line-height:1.35}
.gm-card .rec{position:absolute;top:10px;right:10px;font-size:11px;color:var(--text-3)}
.gm-card[disabled]{opacity:.45}
.gm-card .tag{font-size:11px;color:var(--text-3);margin-top:4px}
.gm-card.cat{min-height:110px}
.gm-card.cat small{white-space:pre-line}
.gm-card .multi{position:absolute;top:10px;right:10px;font-size:13px;letter-spacing:-3px}
.gm-sec{font-size:13px;color:var(--text-3);margin:12px 2px 6px}
.gm-recent{font-size:13px;color:var(--text-2);line-height:1.7}
.gm-btns{display:flex;flex-wrap:wrap;gap:8px;justify-content:center;margin-top:10px}
.gm-btn{min-height:44px;padding:0 18px;border-radius:14px;border:1px solid var(--border);background:var(--surface-2);color:var(--text);font-size:16px}
.gm-btn.pri{background:var(--tint);border-color:transparent;color:var(--on-tint);font-weight:700}
.gm-btn:active{filter:brightness(.9)}
.gm-btn[disabled]{opacity:.4}
.gm-score{text-align:center;font-size:14px;color:var(--text-2);margin:2px 0 8px}
.gm-big{text-align:center;font-size:20px;font-weight:800;margin:10px 0}
.gm-input{display:flex;gap:8px;margin-top:10px}
.gm-input input{flex:1;min-width:0;height:46px;border-radius:12px;border:1px solid var(--border);background:var(--surface-2);color:var(--text);font-size:17px;padding:0 12px}
.gm-hint{font-size:12px;color:var(--text-3);text-align:center;margin-top:8px}
.gm-think{display:inline-block;letter-spacing:2px;animation:gm-dots 1s steps(4) infinite;overflow:hidden;vertical-align:bottom;width:2.2em;white-space:nowrap}
@keyframes gm-dots{0%{width:0}100%{width:2.2em}}
.gm-pop{animation:gm-pop .35s ease}
@keyframes gm-pop{0%{transform:scale(.6);opacity:0}100%{transform:scale(1);opacity:1}}
`
document.head.appendChild(css)

// ---------------- 外框 ----------------
const wrap = document.createElement('div')
wrap.className = 'gm-wrap hidden'
wrap.setAttribute('role', 'dialog')
wrap.setAttribute('aria-label', '小遊戲')
wrap.innerHTML = `<div class="gm-head">
    <button class="gm-hbtn" type="button" data-act="lobby" aria-label="回上一頁">‹ 目錄</button>
    <b>蔚的遊戲間</b>
    <button class="gm-hbtn" type="button" data-act="size" aria-label="放大／縮小">⤢</button>
    <button class="gm-hbtn" type="button" data-act="close" aria-label="關閉">✕</button>
  </div>
  <div class="gm-bubble"><div class="av" aria-hidden="true">🐋</div><div class="tx" aria-live="polite"></div></div>
  <div class="gm-body"></div>`
document.body.appendChild(wrap)
const elTitle = wrap.querySelector('.gm-head b')
const elBack = wrap.querySelector('[data-act="lobby"]')
const elTx = wrap.querySelector('.gm-bubble .tx')
const elBody = wrap.querySelector('.gm-body')

let current = null        // { id, cleanup, finished }
let info = { on: true, ai: true, stats: {}, recent: [], owner: '你' }
let sayGen = 0

wrap.addEventListener('click', (e) => {
  const act = e.target.closest('[data-act]')?.dataset.act
  if (act === 'close') close()
  else if (act === 'lobby') { if (current) lobby(); else { view = null; renderLobby() } }
  else if (act === 'size') wrap.classList.toggle('tall')
})

// ---------------- 跟雲端講話 ----------------
async function post(path, body, ms = 15000) {
  const ctl = new AbortController()
  const t = setTimeout(() => ctl.abort(), ms)
  try {
    const r = await fetch(path, {
      method: 'POST', credentials: 'same-origin', signal: ctl.signal,
      headers: W.apiHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify(body),
    })
    const j = await r.json().catch(() => ({}))
    if (!r.ok) throw new Error(j.error || 'HTTP ' + r.status)
    return j
  } finally { clearTimeout(t) }
}

// 她講一句（不叫 AI）
function line(text, actions) {
  if (!text) return
  sayGen++
  elTx.classList.remove('wait')
  elTx.textContent = text
  elTx.classList.remove('gm-pop'); void elTx.offsetWidth; elTx.classList.add('gm-pop')
  W.speak?.(text, { subtitle: false, actions })
}
// 請 AI 用她的語氣講（先跳「…」，拿不到就用內建台詞）
async function say(event, detail = '', fallback = 'tease', game = current?.id, phase = 'mid') {
  const my = ++sayGen
  const me = current
  const fb = Array.isArray(fallback) ? fallback : (LINES[fallback] || LINES.tease)
  elTx.classList.add('wait')
  elTx.innerHTML = '<span class="gm-think">…</span>'
  let text = null, actions = []
  if (info.ai !== false && (!me || me.left > (phase === 'mid' ? 4500 : 1500))) {
    try {
      if (me) me.lastAi = Date.now()
      const j = await post('/api/games/say', { game, event, detail: phase === 'start' ? detail : facts(me, detail), session: me?.session, phase }, 9000)
      text = j.line; actions = j.actions || []
      if (me && typeof j.left === 'number') me.left = j.left
    } catch {}
  }
  if (my !== sayGen) return                // 已經講下一句了
  sayGen--                                 // 讓 line() 的 ++ 回到同一代
  line(text || pick(fb), actions)
}
// 遊戲進行中的反應：預算和冷卻夠就請 AI 用她的語氣講（不跳「…」、不擋遊戲），不夠就馬上講內建台詞。
// 每局預算在雲端算（GAMES_TOKEN_BUDGET，預設 1.5 萬 token），這裡先粗略擋一下、省得白跑一趟。
const GAP = { normal: 12000, prio: 6000 }
function react(event, detail = '', fallback = 'tease', opt = {}) {
  const me = current
  const fb = Array.isArray(fallback) ? fallback : (LINES[fallback] || LINES.tease)
  const now = Date.now()
  const ok = me && info.ai !== false && !me.finished && !me.inflight && me.left > 4500 && !document.hidden &&
    now - (me.lastAi || 0) > (opt.prio ? GAP.prio : GAP.normal)
  if (!ok) { if (fb.length && !opt.aiOnly) line(pick(fb)); return }
  me.lastAi = now; me.inflight = true
  const my = ++sayGen
  post('/api/games/say', { game: me.id, event, detail: facts(me, detail), session: me.session, phase: 'mid' }, 8000)
    .then((j) => {
      if (typeof j.left === 'number') me.left = j.left
      if (current !== me || my !== sayGen) return
      sayGen--
      if (j.line) line(j.line, j.actions || [])
      else if (fb.length && !opt.aiOnly) line(pick(fb))
    })
    .catch(() => { if (current === me && my === sayGen && fb.length && !opt.aiOnly) { sayGen--; line(pick(fb)) } })
    .finally(() => { me.inflight = false })
}
// 她講話一定要對得上局面：遊戲有給 status() 的話，每次都把「現在的局面」一起送上去
function facts(me, detail) {
  let st = ''
  try { st = me?.status?.() || '' } catch {}
  if (!st || st === false) return detail || ''
  return detail ? `${detail}｜目前局面：${st}` : `目前局面：${st}`
}
const newSession = () => Math.random().toString(36).slice(2, 10) + Date.now().toString(36)
// 陪玩：玩得正起勁（25 秒內有碰畫面）又一陣子沒聊天，就順口講一句（照遊戲給的局面）
let lastInput = 0
wrap.addEventListener('pointerdown', () => { lastInput = Date.now() }, true)
window.addEventListener('keydown', () => { lastInput = Date.now() }, true)
setInterval(() => {
  const me = current
  if (!me || !me.started || me.finished || document.hidden || wrap.classList.contains('hidden')) return
  if (Date.now() - lastInput > 25000 || Date.now() - (me.lastAi || 0) < 20000 || Date.now() - me.t0 < 15000) return
  // 沒有局面可以講就不講（以前會沒頭沒腦亂聊）
  let st = ''
  try { st = me.status?.() || '' } catch {}
  if (!st) return
  react('遊戲還在進行，照現在的局面講一句（只能講局面裡有的事）', '', [], { aiOnly: true })
}, 5000)
function ai(kind, payload, ms = 30000) {
  return post('/api/games/ai', { kind, ...payload }, ms)
}
async function result(res, detail = '', extra = '') {
  if (!current || current.finished) return
  current.finished = true
  const g = current.id
  try {
    const j = await post('/api/games/result', { game: g, result: res, detail, line: extra })
    if (j.stats) info.stats[g] = j.stats
    if (j.stats?.coins_gained) W.ui?.toast?.(`🪙 +${j.stats.coins_gained}（共 ${j.stats.coins}）`)   // 💝 together.py：玩遊戲拿金幣
  } catch (e) { console.warn('[games] 記錄失敗', e) }
}

// ---------------- 大廳 ----------------
function recText(s) {
  if (!s || !s.played) return ''
  if (s.win || s.lose) return `${s.win}勝${s.lose}敗`
  return `玩過 ${s.played} 次`
}
const AGO = (t) => {
  const m = Math.floor((Date.now() / 1000 - t) / 60)
  return m < 60 ? `${Math.max(1, m)} 分鐘前` : m < 1440 ? `${Math.floor(m / 60)} 小時前` : `${Math.floor(m / 1440)} 天前`
}
const RES = { win: '你贏', lose: '她贏', draw: '平手', end: '玩完', quit: '沒玩完' }

let view = null           // null＝目錄；'cards' 之類＝那一類的遊戲列表

function card(icon, name, sub, extra = '') {
  const b = document.createElement('button')
  b.type = 'button'
  b.className = 'gm-card'
  b.innerHTML = `<span class="ic" aria-hidden="true">${icon}</span><span class="nm">${esc(name)}</span><small>${esc(sub)}</small>${extra}`
  return b
}
function renderRecent() {
  if (!info.recent?.length) return
  const h = document.createElement('div')
  h.className = 'gm-sec'
  h.textContent = '最近玩過（她都記得）'
  const box = document.createElement('div')
  box.className = 'gm-recent'
  box.innerHTML = info.recent.slice(0, 5).map((x) => {
    const g = GAMES.find((y) => y.id === x.game)
    const r = (x.n || 1) > 1 ? `${x.n} 局（你贏 ${x.w || 0}、她贏 ${x.l || 0}）` : (RES[x.result] || '')
    return `${esc(AGO(x.at))}・${esc(g?.name || x.game)}・${esc(r)}${(x.n || 1) === 1 && x.detail ? '・' + esc(x.detail) : ''}`
  }).join('<br>')
  elBody.append(h, box)
}
function renderLobby() {
  elBody.innerHTML = ''
  const grid = document.createElement('div')
  grid.className = 'gm-grid'
  if (!view) {
    elTitle.textContent = '蔚的遊戲間'
    elBack.style.visibility = 'hidden'
    for (const c of CATS) {
      const n = GAMES.filter((g) => g.cat === c.id).length
      const b = card(c.icon, c.name, c.sub, `<span class="rec">${n} 款</span>`)
      b.classList.add('cat')
      b.addEventListener('click', () => { view = c.id; renderLobby() })
      grid.appendChild(b)
    }
    elBody.appendChild(grid)
    renderRecent()
    return
  }
  const cat = CATS.find((c) => c.id === view)
  elTitle.textContent = `${cat.icon} ${cat.name}`
  elBack.textContent = '‹ 目錄'
  elBack.style.visibility = ''
  for (const g of GAMES.filter((x) => x.cat === view)) {
    const needAi = (g.ai === true || g.ai === 'party' || g.ai === 'draw') && info.ai === false
    const tag = needAi ? '' : `<span class="tag">${g.ai ? AI_TAG[g.ai] : g.multi ? '分身同桌・免 AI' : g.coop ? '跟她同隊・免 AI' : '免 AI'}</span>`
    const b = card(g.icon, g.name, needAi ? '要開 AI 才能玩（GAMES_AI）' : g.sub,
      `${tag}<span class="rec">${esc(recText(info.stats?.[g.id]))}</span>`)
    if (g.multi && !info.stats?.[g.id]?.played) b.insertAdjacentHTML('beforeend', '<span class="multi" aria-hidden="true">🐋🐬🦈</span>')
    if (needAi) b.disabled = true
    b.addEventListener('click', () => startGame(g))
    grid.appendChild(b)
  }
  elBody.appendChild(grid)
}

async function refresh() {
  try {
    const r = await fetch('/api/games', { credentials: 'same-origin', headers: W.apiHeaders() })
    if (r.ok) info = Object.assign(info, await r.json())
  } catch {}
  if (!current) renderLobby()
}

function stopCurrent(quit) {
  if (!current) return
  try { current.cleanup?.() } catch {}
  if (quit && !current.finished && current.started) {
    result('quit')
    line(pick(LINES.quit))
  }
  current = null
}

function lobby() {
  const from = current?.cat
  stopCurrent(true)
  // 從遊戲回來 → 回那一類；從分類回來 → 回目錄
  view = from || null
  wrap.classList.remove('tall')
  renderLobby()
  refresh()
}

async function startGame(g) {
  stopCurrent(true)
  const ld = UI.gameLoading(`${g.name}`)
  let mod
  try {
    mod = await import(`/game_${g.id}.js`)
  } catch (e) {
    console.warn('[games] 載入失敗', g.id, e)
    ld.fail(`${g.name}載入失敗，確認 webapp/game_${g.id}.js 有推上去`)
    return
  }
  current = { id: g.id, cat: g.cat, finished: false, started: false, session: newSession(), left: info.budget || 15000, lastAi: 0, t0: Date.now() }
  const me = current
  elTitle.textContent = `${g.icon} ${g.name}`
  elBack.textContent = '‹ ' + (CATS.find((c) => c.id === g.cat)?.name || '目錄')
  elBack.style.visibility = ''
  wrap.classList.toggle('tall', !!g.tall)
  elBody.innerHTML = ''
  const root = document.createElement('div')
  elBody.appendChild(root)
  const ctx = {
    root, line, ai, pick, esc, LINES, info,
    // 她講一句：第一次是開局（start），之後算遊戲中（mid）
    say(event, detail = '', fallback = 'tease', game = g.id) { const ph = me.saidStart ? 'mid' : 'start'; me.saidStart = true; return say(event, detail, fallback, game, ph) },
    react,
    set status(fn) { me.status = fn },
    owner: info.owner || '你',
    loading: UI.gameLoading,
    toast: UI.toast,
    started() { me.started = true },
    // 一局結束：記錄＋她講一句。res：win（你贏）/lose（她贏）/draw/end
    async finish(res, detail = '', event = '', fallback) {
      const fb = fallback || { win: 'userWin', lose: 'herWin', draw: 'draw' }[res] || 'tease'
      result(res, detail)
      await say(event || { win: `${ctx.owner}贏了這局`, lose: '妳贏了這局', draw: '平手' }[res] || '玩完了', detail, fb, g.id, 'end')
    },
    record(res, detail = '') { result(res, detail) },   // 只記錄，不請她講
    session: () => me.session,                          // 派對遊戲叫 AI 時帶著，雲端從這一局的額度扣
    setLeft(n) { if (typeof n === 'number') me.left = n },
    left: () => me.left,
    again() { me.finished = false; me.started = false; me.session = newSession(); me.left = info.budget || 15000; me.lastAi = Date.now(); me.t0 = Date.now() },
    alive: () => current === me,
  }
  try {
    const cleanup = await mod.default(ctx, ld)
    me.cleanup = cleanup
  } catch (e) {
    console.warn('[games] 開始失敗', e)
    ld.fail?.('遊戲開不起來：' + (e.message || e))
    return
  }
  ld.done()
}

function close() {
  stopCurrent(true)
  wrap.classList.add('hidden')
  document.body.classList.remove('gm-open')
  window.dispatchEvent(new CustomEvent('whale:games', { detail: { open: false } }))
}

export function open() {
  UI.closeSheets?.()
  UI.closeDrawer?.()
  wrap.classList.remove('hidden')
  document.body.classList.add('gm-open')
  window.dispatchEvent(new CustomEvent('whale:games', { detail: { open: true } }))
  if (!current) {
    lobby()
    if (!elTx.textContent) line(pick(['想玩什麼？選一個。', '要陪我玩？好啊。', '今天想輸哪一個？']))
  }
}
