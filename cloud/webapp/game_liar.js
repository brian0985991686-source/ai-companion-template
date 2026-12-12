// 🎲 吹牛骰子：你＋蔚＋小蔚＋黑蔚，每人 5 顆骰子蓋著。
// 輪流喊「全桌至少有幾個幾」，下一個人要喊更大（個數更多，或同個數點數更大），不信就喊「開！」。
// 1 點是萬用（算任何點數）。開了之後數數看：夠的話喊開的人輸，不夠的話喊的人輸。輸的人少一顆骰子。
// 有人骰子輸光就結束：骰子剩最多的贏。
// 分身怎麼喊、要不要開，全部是規則算的（照個性：小蔚愛亂喊、黑蔚很會算）；只有整局結束時蔚本人講一句（1 次 AI）。
import { SEATS, useCss, makeSeats, sleep } from '/table.js'

const FACE = ['', '⚀', '⚁', '⚂', '⚃', '⚄', '⚅']
const CSS = `
.ld-dice{display:flex;justify-content:center;gap:4px;font-size:34px;line-height:1;min-height:40px}
.ld-dice span.hit{color:var(--tint);text-shadow:0 0 6px rgba(77,163,255,.6)}
.ld-dice.sm{font-size:22px;min-height:24px}
.ld-bid{font-size:20px;font-weight:800}
.ld-bid small{font-size:13px;font-weight:400;color:var(--text-2)}
.ld-reveal{display:grid;grid-template-columns:auto 1fr;gap:2px 8px;align-items:center;font-size:13px}
.ld-pick{display:flex;flex-direction:column;align-items:center;gap:8px;margin-top:6px}
.ld-row{display:flex;gap:6px;align-items:center;justify-content:center;flex-wrap:wrap}
.ld-row button{min-width:44px;height:44px;border-radius:12px;border:1px solid var(--border);background:var(--surface-2);color:var(--text);font-size:24px}
.ld-row button.on{background:var(--tint);color:#fff;border-color:transparent}
.ld-row button[disabled]{opacity:.35}
.ld-q{font-size:22px;font-weight:800;min-width:64px;text-align:center}
`
// 個性：challenge＝多不相信才開（越小越愛開），bluff＝亂喊的機率
const PERS = { 1: { challenge: 1.0, bluff: 0.15 }, 2: { challenge: 1.7, bluff: 0.4 }, 3: { challenge: 0.55, bluff: 0.05 } }
const TALK = {
  bid: { 1: ['我喊這個。', '跟不跟？', '哼。'], 2: ['嘿嘿～我喊這個！', '小蔚覺得有喔！', '大膽一點！'], 3: ['……這個。', '機率站在我這邊。', '嗯。'] },
  open: { 1: ['開！我不信。', '騙人，開！'], 2: ['開開開！', '我覺得你在騙人！'], 3: ['開。', '……不可能。'] },
  lose: { 1: ['……算你厲害。', '這次不算。'], 2: ['嗚嗚，又少一顆。', '欸——'], 3: ['……計算失誤。', '嗯，記住了。'] },
  win: { 1: ['嘿，就說吧。', '乖乖認輸。'], 2: ['耶！猜對了！', '嘿嘿嘿。'], 3: ['如我所料。', '數學。'] },
}
const pk = (a) => a[(Math.random() * a.length) | 0]

export default function start(ctx) {
  useCss(CSS)
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  const seats = makeSeats(ui)
  const mid = document.createElement('div'); mid.className = 'tb-mid'; ui.appendChild(mid)
  const hint = document.createElement('div'); hint.className = 'tb-hint'; ui.appendChild(hint)
  const mine = document.createElement('div'); mine.className = 'ld-dice'; ui.appendChild(mine)
  const pickBox = document.createElement('div'); pickBox.className = 'ld-pick'; ui.appendChild(pickBox)
  const tools = document.createElement('div'); tools.className = 'gm-btns'; ui.appendChild(tools)

  let dice, count, bid, bidder, turn, over, wake, gen = 0, pickQ, pickF, history
  const alive = () => [0, 1, 2, 3].filter((i) => count[i] > 0)
  const totalDice = () => alive().reduce((s, i) => s + count[i], 0)
  const nextAlive = (i) => { for (let k = 1; k <= 4; k++) { const j = (i + k) % 4; if (count[j] > 0) return j } return i }
  const higher = (q, f) => !bid || q > bid.q || (q === bid.q && f > bid.f)
  const minQ = (f) => (!bid ? Math.max(alive().length, 1) : f > bid.f ? bid.q : bid.q + 1)
  const name = (i) => (i === 0 ? '你' : SEATS[i].name)

  function roll() { dice = [0, 1, 2, 3].map((i) => Array.from({ length: count[i] }, () => 1 + ((Math.random() * 6) | 0))) }
  function newGame() {
    gen++; count = [5, 5, 5, 5]; over = false; history = []
    tools.innerHTML = ''
    roll(); bid = null; bidder = -1; turn = (Math.random() * 4) | 0
    render()
    seats.talk(1, 'start'); seats.talk(2, 'start', 0.6); seats.talk(3, 'start', 0.5)
    loop()
  }
  function render(reveal) {
    for (let i = 1; i < 4; i++) {
      seats.count(i, count[i] ? `🎲 <b>${count[i]}</b> 顆` : '出局')
      seats.out(i, !count[i])
    }
    seats.turn(over || reveal ? -1 : turn)
    mine.innerHTML = dice[0].map((d) => `<span class="${reveal && (d === reveal.f || d === 1) ? 'hit' : ''}">${FACE[d]}</span>`).join('') || '<small>你沒有骰子了</small>'
    mid.innerHTML = ''
    if (reveal) {
      const box = document.createElement('div'); box.className = 'ld-reveal'
      for (let i = 1; i < 4; i++) if (dice[i].length) box.insertAdjacentHTML('beforeend', `<span>${SEATS[i].av}</span><span class="ld-dice sm" style="justify-content:flex-start">${dice[i].map((d) => `<span class="${d === reveal.f || d === 1 ? 'hit' : ''}">${FACE[d]}</span>`).join('')}</span>`)
      mid.appendChild(box)
      mid.insertAdjacentHTML('beforeend', `<div class="who">喊的是 ${reveal.q} 個 ${FACE[reveal.f]}，實際有 <b>${reveal.n}</b> 個（含 ⚀）</div>`)
    }
    if (!reveal && !over) hint.textContent = turn === 0 ? (bid ? '喊更大，或不信就「開！」' : '你先喊：全桌至少有幾個幾') : turn > 0 ? `${name(turn)}在想…` : hint.textContent
    if (reveal) {
      // 上面已經畫好
    } else if (bid) {
      mid.innerHTML = `<div class="who">${name(bidder)}喊</div><div class="ld-bid">${bid.q} 個 ${FACE[bid.f]} <small>（全桌共 ${totalDice()} 顆）</small></div>`
    } else mid.innerHTML = `<div class="who">${turn === 0 ? '你先喊' : name(turn) + '先喊'}（全桌共 ${totalDice()} 顆，⚀ 算萬用）</div>`
    renderPick()
  }
  function renderPick() {
    pickBox.innerHTML = ''
    if (over || turn !== 0 || !count[0]) return
    if (pickF == null || !higher(pickQ, pickF)) { pickF = bid ? bid.f : 2; pickQ = minQ(pickF); if (!higher(pickQ, pickF)) pickQ++ }
    const r1 = document.createElement('div'); r1.className = 'ld-row'
    r1.innerHTML = `<button type="button" data-q="-1" aria-label="少一個">−</button><span class="ld-q">${pickQ} 個</span><button type="button" data-q="1" aria-label="多一個">＋</button>`
    const r2 = document.createElement('div'); r2.className = 'ld-row'
    for (let f = 2; f <= 6; f++) r2.insertAdjacentHTML('beforeend', `<button type="button" data-f="${f}" class="${f === pickF ? 'on' : ''}">${FACE[f]}</button>`)
    const r3 = document.createElement('div'); r3.className = 'gm-btns'
    r3.innerHTML = `<button type="button" class="gm-btn pri" data-go="bid" ${higher(pickQ, pickF) && pickQ <= totalDice() ? '' : 'disabled'}>喊 ${pickQ} 個 ${FACE[pickF]}</button>` +
      (bid ? '<button type="button" class="gm-btn" data-go="open">開！</button>' : '')
    pickBox.append(r1, r2, r3)
  }
  pickBox.addEventListener('click', (e) => {
    const t = e.target.closest('button'); if (!t || turn !== 0 || over) return
    if (t.dataset.q) { pickQ = Math.max(1, Math.min(totalDice(), pickQ + +t.dataset.q)); renderPick() }
    if (t.dataset.f) { pickF = +t.dataset.f; if (!higher(pickQ, pickF)) pickQ = minQ(pickF); renderPick() }
    if (t.dataset.go === 'bid' && higher(pickQ, pickF)) { ctx.started(); doBid(0, pickQ, pickF) }
    if (t.dataset.go === 'open' && bid) { ctx.started(); doOpen(0) }
  })

  function doBid(i, q, f) {
    bid = { q, f }; bidder = i; history.push({ i, q, f })
    if (i > 0) seats.say(i, pk(TALK.bid[i]))
    turn = nextAlive(i)
    render()
    wake?.()
  }
  async function doOpen(i) {
    const my = gen
    const n = dice.flat().filter((d) => d === bid.f || d === 1).length
    if (i > 0) seats.say(i, pk(TALK.open[i]))
    hint.textContent = `${name(i)}喊開！`
    turn = -1
    render({ ...bid, n })
    const loser = n >= bid.q ? i : bidder
    const winner = loser === i ? bidder : i
    await sleep(900); if (my !== gen) return
    hint.textContent = `${n >= bid.q ? '夠！' : '不夠！'}${name(loser)}輸了，少一顆骰子`
    count[loser]--
    if (loser > 0) seats.say(loser, pk(TALK.lose[loser])); else if (Math.random() < 0.6) ctx.react('吹牛骰子開牌，他輸了少一顆骰子', `他剩${count[0]}顆`, ['哈，你輸了。', '少一顆囉。', '太好騙了吧。'], { prio: true })
    if (winner > 0 && loser !== winner) setTimeout(() => seats.say(winner, pk(TALK.win[winner])), 1200)
    await sleep(2600); if (my !== gen || !ctx.alive()) return
    if (count.some((c) => c === 0) || alive().length < 2) return end(loser)
    roll(); bid = null; bidder = -1; turn = loser; pickF = null; history = []
    hint.textContent = ''
    render()
    wake?.()
  }

  // 分身怎麼決定
  function aiAct(i) {
    const p = PERS[i]
    const my = dice[i]
    const unknown = totalDice() - my.length
    const have = (f) => my.filter((d) => d === f || d === 1).length
    // 別人喊過這個點數：多半手上有一點（黑蔚會這樣想）
    const told = (f) => (i === 3 ? history.filter((h) => h.i !== i && h.f === f).length * 0.5 : 0)
    const expect = (f) => have(f) + unknown / 3 + told(f)
    if (bid) {
      const e = expect(bid.f)
      if (bid.q > e + p.challenge + (Math.random() - 0.5) * 0.6) return { open: true }
    }
    // 找最划算的喊法
    let best = null, bv = -1e9
    for (let f = 2; f <= 6; f++) {
      const q = minQ(f)
      if (q > totalDice()) continue
      const v = expect(f) - q + Math.random() * 0.3
      if (v > bv) { bv = v; best = { q, f } }
    }
    if (!best) return { open: true }
    if (Math.random() < p.bluff) { const f = 2 + ((Math.random() * 5) | 0); const q = minQ(f) + (Math.random() < 0.5 ? 1 : 0); if (q <= totalDice()) best = { q, f } }
    // 太離譜了還不如開
    if (bid && bv < -1.8 - p.challenge) return { open: true }
    return best
  }

  async function loop() {
    const my = gen
    while (!over && my === gen && ctx.alive()) {
      if (turn === 0) {
        await new Promise((ok) => { wake = ok })
        wake = null
        continue
      }
      if (turn < 0) { await new Promise((ok) => { wake = ok }); wake = null; continue }
      render()
      await sleep(900 + Math.random() * 700)
      if (my !== gen || over || turn <= 0) continue
      const a = aiAct(turn)
      if (a.open) await doOpen(turn)
      else doBid(turn, a.q, a.f)
    }
  }

  const tally = (() => { try { return JSON.parse(localStorage.getItem('liar_tally')) || [0, 0, 0, 0] } catch { return [0, 0, 0, 0] } })()
  function end(loser) {
    over = true; turn = -1; render()
    const maxOther = Math.max(...[1, 2, 3].map((i) => count[i]))
    const res = loser === 0 ? 'lose' : count[0] >= maxOther ? 'win' : 'end'
    const top = [0, 1, 2, 3].filter((i) => count[i] === Math.max(...count))
    top.forEach((i) => tally[i]++)
    try { localStorage.setItem('liar_tally', JSON.stringify(tally)) } catch {}
    hint.textContent = `${name(loser)}骰子輸光了！剩最多的是：${top.map(name).join('、')}`
    for (let i = 1; i < 4; i++) seats.talk(i, top.includes(i) ? 'win' : 'lose', 0.7)
    ctx.finish(res, `吹牛骰子：${name(loser).replace('你', ctx.owner)}先輸光，剩下骰子 ${ctx.owner}${count[0]}、妳${count[1]}、小蔚${count[2]}、黑蔚${count[3]}`,
      res === 'win' ? `${ctx.owner}吹牛骰子贏了妳和兩個分身` : res === 'lose' ? `${ctx.owner}吹牛骰子先輸光` : '吹牛骰子玩完了')
    tools.innerHTML = ''
    const a = document.createElement('button'); a.type = 'button'; a.className = 'gm-btn pri'; a.textContent = '再一局'
    a.addEventListener('click', () => { ctx.again(); hint.textContent = ''; newGame() }); tools.appendChild(a)
  }
  newGame()
  ctx.status = () => `骰子數 他${count[0]}、妳${count[1]}、小蔚${count[2]}、黑蔚${count[3]}`
  ctx.say('要跟妳和兩個分身玩吹牛骰子', '', ['騙人的時候眼睛不要飄喔。', '我看得出來你在吹牛。'])
  return () => { gen++; wake?.() }
}
