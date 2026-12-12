// 🌈 顏色接龍（配色出牌類玩法）：你＋蔚＋小蔚＋黑蔚，每人 7 張。
// 出的牌要跟桌上「同顏色」或「同數字／同符號」。功能牌：⊘ 跳過、⇄ 迴轉、+2、🌈 變色、+4 變色。
// 抽不到能出的就抽一張。剩兩張要出牌前記得按「喊：最後一張！」，沒喊被抓到要罰抽 2 張。誰先出完誰贏。
// 分身怎麼出牌全部是規則算的（不花 AI）；只有整局結束時蔚本人講一句（1 次 AI）。
import { SEATS, useCss, makeSeats, sleep } from '/table.js'

const COLORS = [
  { id: 0, name: '海洋藍', bg: '#2f7de1' },
  { id: 1, name: '珊瑚粉', bg: '#f0628c' },
  { id: 2, name: '沙灘黃', bg: '#e8a92a' },
  { id: 3, name: '海草綠', bg: '#2fa86a' },
]
const SYM = { skip: '⊘', rev: '⇄', d2: '+2', w: '🌈', w4: '+4' }
const NAME = { skip: '跳過', rev: '迴轉', d2: '+2', w: '變色', w4: '+4 變色' }

function newDeck() {
  const d = []
  for (let c = 0; c < 4; c++) {
    d.push({ c, v: 0 })
    for (let n = 1; n <= 9; n++) d.push({ c, v: n }, { c, v: n })
    for (const v of ['skip', 'rev', 'd2']) d.push({ c, v }, { c, v })
  }
  for (let i = 0; i < 4; i++) d.push({ c: -1, v: 'w' }, { c: -1, v: 'w4' })
  for (let i = d.length - 1; i > 0; i--) { const j = Math.random() * (i + 1) | 0;[d[i], d[j]] = [d[j], d[i]] }
  return d
}
const wild = (k) => k.v === 'w' || k.v === 'w4'
const action = (k) => typeof k.v === 'string'
const txt = (k) => (typeof k.v === 'number' ? String(k.v) : SYM[k.v])
const say = (k) => (wild(k) ? NAME[k.v] : `${COLORS[k.c].name}${typeof k.v === 'number' ? k.v : NAME[k.v]}`)

const CSS = `
.cl-top{display:flex;align-items:center;justify-content:center;gap:14px}
.cl-card{flex:none;width:52px;height:76px;border-radius:9px;color:#fff;display:flex;align-items:center;justify-content:center;font-weight:900;font-size:20px;
  border:3px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,.35);text-shadow:0 1px 2px rgba(0,0,0,.35);position:relative;transition:transform .12s}
.cl-card.wild{background:conic-gradient(#2f7de1 0 25%,#f0628c 0 50%,#e8a92a 0 75%,#2fa86a 0)}
.cl-card.big{width:62px;height:90px;font-size:28px}
.cl-card.no{filter:saturate(.35) brightness(.8)}
button.cl-card:not(.no):active{transform:translateY(-6px)}
.cl-pile{background:repeating-linear-gradient(45deg,#16345e 0 6px,#204a85 6px 12px)!important;font-size:15px;flex-direction:column;line-height:1.3}
.cl-pile small{font-size:12px;font-weight:600;opacity:.85}
.cl-pile[disabled]{opacity:.6}
.cl-now{font-size:13px;color:var(--text-2);text-align:center}
.cl-now i{display:inline-block;width:12px;height:12px;border-radius:50%;vertical-align:-1px;margin-right:4px}
.cl-hand{display:flex;flex-wrap:wrap;justify-content:center;gap:6px;padding:8px 0 4px}
.cl-pickc{display:flex;gap:10px;justify-content:center;margin-top:8px}
.cl-pickc button{width:56px;height:56px;border-radius:50%;border:3px solid #fff;box-shadow:0 2px 6px rgba(0,0,0,.35);color:#fff;font-size:12px;font-weight:700}
.cl-dir{font-size:12px;color:var(--text-3);text-align:center}
`

export default function start(ctx) {
  useCss(CSS)
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  ctx.status = () => hands && `手牌 他${hands[0].length}張、妳${hands[1].length}張、小蔚${hands[2].length}張、黑蔚${hands[3].length}張`
  const seats = makeSeats(ui)
  const mid = document.createElement('div'); mid.className = 'tb-mid'; ui.appendChild(mid)
  const hint = document.createElement('div'); hint.className = 'tb-hint'; ui.appendChild(hint)
  const handBox = document.createElement('div'); handBox.className = 'cl-hand'; ui.appendChild(handBox)
  const tools = document.createElement('div'); tools.className = 'gm-btns'; ui.appendChild(tools)

  let pile, disc, hands, turn, dir, color, over, drew, called, wake, picking, tally
  try { tally = JSON.parse(localStorage.getItem('color_tally')) || [0, 0, 0, 0] } catch { tally = [0, 0, 0, 0] }
  const setHint = (t, err) => { hint.textContent = t || ''; hint.classList.toggle('err', !!err) }
  const top = () => disc[disc.length - 1]
  const ok = (k) => wild(k) || k.c === color || (k.v === top().v)
  const nextOf = (i, step = 1) => (i + dir * step + 8) % 4

  function draw(i, n) {
    const got = []
    for (let k = 0; k < n; k++) {
      if (!pile.length) {                         // 牌抽完：把出過的牌洗回去
        const keep = disc.pop()
        pile = disc.sort(() => Math.random() - 0.5); disc = [keep]
        if (!pile.length) break
      }
      const c = pile.pop(); hands[i].push(c); got.push(c)
    }
    return got
  }
  const cardEl = (k, opt = {}) => {
    const el = document.createElement(opt.button ? 'button' : 'div')
    if (opt.button) el.type = 'button'
    el.className = 'cl-card' + (wild(k) ? ' wild' : '') + (opt.big ? ' big' : '')
    if (!wild(k)) el.style.background = COLORS[k.c].bg
    el.textContent = txt(k)
    el.setAttribute('aria-label', say(k))
    return el
  }

  function render() {
    hands[0].sort((a, b) => (a.c - b.c) || (String(a.v) < String(b.v) ? -1 : 1))   // 同色放一起
    for (let i = 1; i < 4; i++) seats.count(i, `剩 <b>${hands[i].length}</b> 張${hands[i].length === 1 ? '・最後一張！' : ''}　贏 ${tally[i]}`)
    seats.turn(over ? -1 : turn)
    mid.innerHTML = ''
    const row = document.createElement('div'); row.className = 'cl-top'
    const pl = document.createElement('button'); pl.type = 'button'; pl.className = 'cl-card big cl-pile'; pl.innerHTML = `抽牌<small>剩 ${pile.length}</small>`
    pl.setAttribute('aria-label', '抽一張牌')
    pl.disabled = turn !== 0 || over || drew || picking
    pl.addEventListener('click', userDraw)
    row.append(pl, cardEl(top(), { big: true }))
    const now = document.createElement('div'); now.className = 'cl-now'
    now.innerHTML = `現在顏色：<i style="background:${COLORS[color].bg}"></i>${COLORS[color].name}`
    const d = document.createElement('div'); d.className = 'cl-dir'
    d.textContent = `順序：你 ${dir > 0 ? '→ 蔚 → 小蔚 → 黑蔚 →' : '← 蔚 ← 小蔚 ← 黑蔚 ←'} 你`
    mid.append(row, now, d)
    handBox.innerHTML = ''
    for (const k of hands[0]) {
      const b = cardEl(k, { button: true })
      const can = turn === 0 && !over && !picking && ok(k) && (!drew || k === drew)
      if (!can) b.classList.add('no')
      b.addEventListener('click', () => userPlay(k))
      handBox.appendChild(b)
    }
    tools.innerHTML = ''
    const mk = (t, fn, pri, dis) => {
      const b = document.createElement('button'); b.type = 'button'; b.className = 'gm-btn' + (pri ? ' pri' : ''); b.textContent = t
      b.disabled = !!dis; b.addEventListener('click', fn); tools.appendChild(b)
    }
    if (over) { mk('再來一局', deal, true); return }
    if (picking) return
    if (turn === 0 && hands[0].length === 2) mk(called ? '✓ 已經喊了' : '喊：最後一張！', () => { called = true; ctx.line('哼，聽到了。'); render() }, !called, called)
    if (turn === 0 && drew) mk('不出，換下一個', () => { drew = null; advance(); wake?.() })
  }

  // 出一張牌的效果（誰出的都一樣）
  function apply(i, k, chosen) {
    hands[i].splice(hands[i].indexOf(k), 1)
    disc.push(k)
    color = wild(k) ? chosen : k.c
    let skip = false
    const victim = nextOf(i)
    if (k.v === 'rev') { dir = -dir }
    if (k.v === 'skip') skip = true
    if (k.v === 'd2') { draw(victim, 2); skip = true }
    if (k.v === 'w4') { draw(victim, 4); skip = true }
    if ((k.v === 'd2' || k.v === 'w4' || k.v === 'skip') && victim !== 0) seats.talk(victim, k.v === 'skip' ? 'hurt' : 'draw', 0.8)
    if ((k.v === 'd2' || k.v === 'w4') && victim === 0) setHint(`你被${SEATS[i].name}罰抽 ${k.v === 'd2' ? 2 : 4} 張`)
    turn = nextOf(i, skip ? 2 : 1)
  }
  function advance() { turn = nextOf(turn) }

  async function end(w) {
    over = true
    tally[w]++
    localStorage.setItem('color_tally', JSON.stringify(tally))
    render()
    const left = [1, 2, 3].filter((i) => i !== w).map((i) => `${SEATS[i].name}剩 ${hands[i].length} 張`).join('、')
    if (w === 0) {
      setHint(`你先出完了！（${left}）`)
      for (const i of [1, 2, 3]) seats.talk(i, 'lose', 0.7)
      await ctx.finish('win', `顏色接龍四人局，${ctx.owner}先出完，${left}`, `${ctx.owner}在顏色接龍四人局裡先出完、贏了妳和兩個分身`)
    } else {
      setHint(`${SEATS[w].name}先出完了（你剩 ${hands[0].length} 張）`)
      seats.talk(w, 'win')
      await ctx.finish('lose', `顏色接龍四人局，${SEATS[w].name}贏，${ctx.owner}剩 ${hands[0].length} 張`,
        `顏色接龍四人局，${w === 1 ? '妳（蔚本人）' : '妳的分身' + SEATS[w].name}先出完贏了，${ctx.owner}還剩 ${hands[0].length} 張`)
    }
  }

  // 分身出哪張（規則）
  function aiPick(i) {
    const who = SEATS[i].id
    const h = hands[i]
    const can = h.filter(ok)
    if (!can.length) return null
    const nx = nextOf(i)
    const danger = hands[nx].length <= 2
    const mean = can.filter((k) => k.v === 'd2' || k.v === 'w4' || k.v === 'skip')
    if ((danger || (who === 'hei' && nx === 0)) && mean.length) return mean.find((k) => !wild(k)) || mean[0]
    const normal = can.filter((k) => !wild(k))
    if (who === 'xiao' && normal.length) return normal[Math.floor(Math.random() * normal.length)]
    if (normal.length) {
      // 出手上最多的顏色；同顏色先出數字大的（被抓到少扣分），功能牌留一點
      const cnt = [0, 0, 0, 0]; h.forEach((k) => k.c >= 0 && cnt[k.c]++)
      normal.sort((a, b) => (cnt[b.c] - cnt[a.c]) || ((action(a) ? 1 : 0) - (action(b) ? 1 : 0)) || ((+b.v || 0) - (+a.v || 0)))
      return normal[0]
    }
    return can.find((k) => k.v === 'w') || can[0]
  }
  const bestColor = (h) => {
    const cnt = [0, 0, 0, 0]; h.forEach((k) => k.c >= 0 && cnt[k.c]++)
    return cnt.indexOf(Math.max(...cnt))
  }

  async function aiTurn(i) {
    let k = aiPick(i)
    if (!k) {
      const [g] = draw(i, 1)
      seats.talk(i, 'draw', 0.25)
      if (g && ok(g)) k = g
      else { advance(); return }
      await sleep(400)
    }
    const big = k.v === 'w4' || k.v === 'd2'
    apply(i, k, bestColor(hands[i]))
    seats.talk(i, big ? 'big' : 'play', big ? 0.8 : 0.2)
    if (hands[i].length === 1) seats.talk(i, 'last')
  }

  async function loop() {
    const me = ctx.alive
    while (!over && me()) {
      render()
      if (turn === 0) {
        if (!hint.textContent || !hint.classList.contains('err')) setHint(drew ? '抽到的這張可以出，要出嗎？' : '點一張能出的牌，沒有就點「抽牌」')
        await new Promise((r) => { wake = r })
        wake = null
        continue
      }
      await sleep(700 + Math.random() * 500)
      if (over || !me()) return
      const i = turn
      await aiTurn(i)
      if (!hands[i].length) { await end(i); return }
    }
  }

  function userDraw() {
    if (turn !== 0 || over || drew || picking) return
    ctx.started()
    const [g] = draw(0, 1)
    called = false
    if (g && ok(g)) { drew = g; setHint(`抽到${say(g)}，可以直接出`); render(); return }
    setHint(g ? `抽到${say(g)}，不能出，換下一個` : '牌抽完了')
    advance()
    wake?.()
  }
  async function userPlay(k) {
    if (turn !== 0 || over || picking || !ok(k) || (drew && k !== drew)) return
    ctx.started()
    let chosen = color
    if (wild(k)) {
      picking = true
      render()
      chosen = await new Promise((r) => {
        const box = document.createElement('div'); box.className = 'cl-pickc'
        for (const c of COLORS) {
          const b = document.createElement('button'); b.type = 'button'; b.style.background = c.bg; b.textContent = c.name
          b.addEventListener('click', () => { box.remove(); r(c.id) })
          box.appendChild(b)
        }
        setHint('選一個顏色')
        tools.appendChild(box)
      })
      picking = false
    }
    const before = hands[0].length
    drew = null
    apply(0, k, chosen)
    setHint('')
    if (!hands[0].length) { end(0); wake?.(); return }
    if (before === 2 && !called && Math.random() < 0.8) {      // 沒喊：被黑蔚抓到
      draw(0, 2)
      seats.say(3, '你沒喊。抽兩張。')
      setHint('你剩一張卻沒喊「最後一張」，被黑蔚抓到，罰抽 2 張', true)
    }
    called = false
    wake?.()
  }

  function deal() {
    pile = newDeck(); disc = []
    hands = [[], [], [], []]
    for (let i = 0; i < 4; i++) draw(i, 7)
    let first = pile.pop()
    while (wild(first) || action(first)) { pile.unshift(first); first = pile.pop() }
    disc.push(first); color = first.c
    dir = 1; turn = 0; over = false; drew = null; called = false; picking = false
    ctx.again()
    setHint('')
    ctx.line(['你先。出不了就抽，別拖。', '四個人一起，不准哭。', '先說好，+4 丟你不准生氣。'][Math.random() * 3 | 0])
    setTimeout(() => seats.talk(1 + (Math.random() * 3 | 0), 'start'), 900)
    loop()
  }
  deal()

  return () => { over = true; wake?.() }
}
