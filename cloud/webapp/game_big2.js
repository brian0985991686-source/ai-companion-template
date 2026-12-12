// 🂡 大老二（台灣規則）：你＋蔚＋小蔚＋黑蔚，四個人各 13 張。
// 大小：3 最小 … K、A、2 最大；花色 ♣ < ♦ < ♥ < ♠。拿到 ♣3 的人先出，第一手要包含 ♣3。
// 可以出：單張、對子、三條、五張牌型（順子 < 同花 < 葫蘆 < 鐵支 < 同花順）。
// 鐵支、同花順可以壓單張、對子、三條。其他三家都「過」，最後出牌的人重新出。誰先出完誰贏。
// 分身怎麼出牌全部是規則算的（不花 AI）；分身的話也是內建台詞。只有整局結束時蔚本人講一句（1 次 AI）。
import { SEATS, useCss, makeSeats, pokerCard, fitHand, sleep } from '/table.js'

const RANK = ['3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K', 'A', '2']
const TYPE_TW = { 1: '單張', 2: '對子', 3: '三條', 51: '順子', 52: '同花', 53: '葫蘆', 54: '鐵支', 55: '同花順' }
const v = (c) => c.r * 4 + c.s
const label = (c) => RANK[c.r]

function deck() {
  const d = []
  for (let r = 0; r < 13; r++) for (let s = 0; s < 4; s++) d.push({ r, s })
  for (let i = d.length - 1; i > 0; i--) { const j = Math.random() * (i + 1) | 0;[d[i], d[j]] = [d[j], d[i]] }
  return d
}

// 順子：A2345、23456 也算。強度：34567 最小 … 10JQKA，再來 A2345，最大 23456
function straightStrength(cards) {
  const rs = cards.map((c) => c.r).sort((a, b) => a - b)
  for (let i = 1; i < 5; i++) if (rs[i] === rs[i - 1]) return 0
  const toR = (n) => (n === 1 || n === 14 ? 11 : n === 2 ? 12 : n - 3)
  for (let start = 1; start <= 10; start++) {
    const need = [0, 1, 2, 3, 4].map((k) => toR(start + k)).sort((a, b) => a - b)
    if (need.every((x, i) => x === rs[i])) return start >= 3 ? start : start === 1 ? 11 : 12
  }
  return 0
}

// 看一組牌是什麼牌型：{ t: 牌型, n: 張數, k: 比大小用的值 }；不成牌型回 null
export function classify(cards) {
  const n = cards.length
  if (!n) return null
  const cs = [...cards].sort((a, b) => v(a) - v(b))
  const top = cs[n - 1]
  if (n === 1) return { t: 1, n, k: v(top) }
  if (n === 2) return cs[0].r === cs[1].r ? { t: 2, n, k: v(top) } : null
  if (n === 3) return cs[0].r === cs[2].r ? { t: 3, n, k: top.r } : null
  if (n !== 5) return null
  const cnt = {}
  for (const c of cs) cnt[c.r] = (cnt[c.r] || 0) + 1
  const groups = Object.entries(cnt).sort((a, b) => b[1] - a[1])
  const flush = cs.every((c) => c.s === cs[0].s)
  const st = straightStrength(cs)
  // 順子裡「最大的那張」：A2345、23456 是那張 2
  const stTop = st >= 11 ? cs.find((c) => c.r === 12) : top
  if (st && flush) return { t: 55, n, k: st * 4 + stTop.s }
  if (groups[0][1] === 4) return { t: 54, n, k: +groups[0][0] }
  if (groups[0][1] === 3 && groups[1][1] === 2) return { t: 53, n, k: +groups[0][0] }
  if (flush) return { t: 52, n, k: v(top) }
  if (st) return { t: 51, n, k: st * 4 + stTop.s }
  return null
}
const isBomb = (c) => c && (c.t === 54 || c.t === 55)
// a 能不能壓 b（b 是桌上的；null＝自由出）
export function beats(a, b) {
  if (!a) return false
  if (!b) return true
  if (a.n === b.n) {
    if (a.n < 5) return a.t === b.t && a.k > b.k
    return a.t > b.t || (a.t === b.t && a.k > b.k)
  }
  return isBomb(a) && b.n < 5
}

function* combos(arr, k, start = 0, cur = []) {
  if (cur.length === k) { yield [...cur]; return }
  for (let i = start; i <= arr.length - (k - cur.length); i++) { cur.push(arr[i]); yield* combos(arr, k, i + 1, cur); cur.pop() }
}
// 手上所有能出的組合
function allPlays(hand) {
  const out = []
  for (const k of [1, 2, 3, 5]) {
    if (hand.length < k) continue
    for (const cs of combos(hand, k)) {
      const c = classify(cs)
      if (c) out.push({ cards: cs, c })
    }
  }
  return out
}
const hasClub3 = (cs) => cs.some((x) => x.r === 0 && x.s === 0)

// 分身怎麼出（規則，不用 AI）。who：wei / xiao / hei
function choose(who, hand, table, first, counts, me) {
  let plays = allPlays(hand).filter((p) => beats(p.c, table && table.c))   // table 是 { cards, c }
  if (first) plays = plays.filter((p) => hasClub3(p.cards))
  if (!plays.length) return null
  const minOther = Math.min(...counts.filter((_, i) => i !== me && counts[i] > 0))
  const danger = minOther <= 2                               // 有人快出完了：要擋
  const costly = (p) => p.cards.some((c) => c.r === 12) || isBomb(p.c)   // 用到 2 或炸彈
  // 拆對子／三條的代價：單張出的牌如果是成對的，盡量不要拆
  const same = (r) => hand.filter((c) => c.r === r).length
  const breaks = (p) => (p.c.n === 1 && same(p.cards[0].r) >= 2 ? 1 : 0) + (p.c.n === 2 && same(p.cards[0].r) >= 3 ? 1 : 0)
  const low = (a, b) => (breaks(a) - breaks(b)) || (a.c.n === b.c.n ? (a.c.t - b.c.t) || (a.c.k - b.c.k) : 0)
  if (!table) {
    // 自己出：先丟五張牌型（越小越好），再對子，再單張，2 和炸彈留到最後
    const cheap = plays.filter((p) => !costly(p))
    const pool = cheap.length ? cheap : plays
    const by = (n) => pool.filter((p) => p.c.n === n && !(n === 5 && isBomb(p.c))).sort(low)
    if (danger) {                                             // 對手快沒了：出多張的，或出最大的單張
      const multi = [...by(5), ...by(3), ...by(2)]
      if (multi.length) return multi[0]
      return plays.filter((p) => p.c.n === 1).sort((a, b) => b.c.k - a.c.k)[0]
    }
    if (who === 'xiao' && Math.random() < 0.25) return pool[Math.floor(Math.random() * pool.length)]
    return by(5)[0] || by(3)[0] || by(2)[0] || by(1)[0] || pool.sort(low)[0]
  }
  plays.sort(low)
  if (danger) return plays[plays.length - 1]                   // 擋人：出最大的
  if (who === 'xiao') return Math.random() < 0.3 ? plays[Math.floor(Math.random() * plays.length)] : plays[0]
  const best = plays[0]
  if (costly(best) && hand.length > 4) {
    if (who === 'hei' && Math.random() < 0.75) return null      // 黑蔚：2 和炸彈留著
    if (who === 'wei' && Math.random() < 0.45) return null
  }
  return best
}

const CSS = `
.b2-tools{display:flex;justify-content:center;gap:6px;flex-wrap:wrap;margin-top:6px}
.b2-tools .gm-btn{min-height:42px;padding:0 14px;font-size:15px}
`

export default function start(ctx) {
  useCss(CSS)
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  ctx.status = () => hands && `手牌 他${hands[0].length}張、妳${hands[1].length}張、小蔚${hands[2].length}張、黑蔚${hands[3].length}張`
  const seatsBox = document.createElement('div'); ui.appendChild(seatsBox)
  const seats = makeSeats(seatsBox)
  const mid = document.createElement('div'); mid.className = 'tb-mid'; ui.appendChild(mid)
  const hint = document.createElement('div'); hint.className = 'tb-hint'; ui.appendChild(hint)
  const handBox = document.createElement('div'); handBox.className = 'tb-hand'; ui.appendChild(handBox)
  const tools = document.createElement('div'); tools.className = 'b2-tools'; ui.appendChild(tools)
  const onResize = () => fitHand(handBox)
  window.addEventListener('resize', onResize)

  let hands, table, tableBy, lastBy, passes, turn, first, over, sel, sortBySuit = false, wake = null, tally
  try { tally = JSON.parse(localStorage.getItem('big2_tally')) || [0, 0, 0, 0] } catch { tally = [0, 0, 0, 0] }

  const setHint = (t, err) => { hint.textContent = t || ''; hint.classList.toggle('err', !!err) }
  const counts = () => hands.map((h) => h.length)
  function sortHand(h) {
    h.sort((a, b) => (sortBySuit ? (a.s - b.s) || (a.r - b.r) : v(a) - v(b)))
  }
  function renderSeats() {
    for (let i = 1; i < 4; i++) seats.count(i, `剩 <b>${hands[i].length}</b> 張${hands[i].length === 1 ? '・報牌！' : ''}　贏 ${tally[i]}`)
    seats.turn(over ? -1 : turn)
  }
  function renderMid() {
    mid.innerHTML = ''
    if (!table) {
      const t = document.createElement('div'); t.className = 'who'
      t.textContent = over ? '' : (turn === 0 ? (first ? '你有 ♣3，你先出（要包含 ♣3）' : '輪到你自由出牌') : `${SEATS[turn].name}自由出牌中…`)
      mid.appendChild(t)
      return
    }
    const row = document.createElement('div'); row.className = 'tb-row'
    for (const c of [...table.cards].sort((a, b) => v(a) - v(b))) row.appendChild(pokerCard(label(c), c.s, { small: true }))
    const who = document.createElement('div'); who.className = 'who'
    who.textContent = `${SEATS[tableBy].name}出的${TYPE_TW[table.c.t]}` + (passes ? `（${passes} 人過）` : '')
    mid.append(row, who)
  }
  function renderHand() {
    handBox.innerHTML = ''
    sortHand(hands[0])
    for (const c of hands[0]) {
      const b = pokerCard(label(c), c.s, { button: true })
      if (sel.has(c)) b.classList.add('sel')
      b.addEventListener('click', () => {
        if (over) return
        sel.has(c) ? sel.delete(c) : sel.add(c)
        b.classList.toggle('sel')
        const cl = classify([...sel])
        setHint(sel.size ? (cl ? `選了：${TYPE_TW[cl.t]}` : '這幾張不成牌型') : '')
      })
      handBox.appendChild(b)
    }
    requestAnimationFrame(() => fitHand(handBox))
  }
  function renderTools() {
    tools.innerHTML = ''
    const mk = (t, fn, pri, dis) => {
      const b = document.createElement('button'); b.type = 'button'; b.className = 'gm-btn' + (pri ? ' pri' : ''); b.textContent = t
      b.disabled = !!dis; b.addEventListener('click', fn); tools.appendChild(b)
    }
    if (over) {
      mk('再來一局', deal, true)
      return
    }
    const mine = turn === 0
    mk('出牌', play, true, !mine)
    mk('過', pass, false, !mine || !table)
    mk('提示', tip, false, !mine)
    mk(sortBySuit ? '照點數排' : '照花色排', () => { sortBySuit = !sortBySuit; renderHand() })
  }
  const render = () => { renderSeats(); renderMid(); renderHand(); renderTools() }

  function put(i, p) {
    for (const c of p.cards) hands[i].splice(hands[i].indexOf(c), 1)
    table = p; tableBy = i; lastBy = i; passes = 0; first = false
  }
  function next() {
    turn = (turn + 1) % 4
    if (passes >= 3) { table = null; passes = 0; turn = lastBy }   // 大家都過：最後出牌的人重新出
  }
  async function end(winner) {
    over = true
    tally[winner]++
    localStorage.setItem('big2_tally', JSON.stringify(tally))
    render()
    const left = [1, 2, 3].filter((i) => i !== winner).map((i) => `${SEATS[i].name}剩 ${hands[i].length} 張`).join('、')
    if (winner === 0) {
      setHint(`你先出完了！（${left}）`)
      for (const i of [1, 2, 3]) seats.talk(i, 'lose', 0.8)
      await ctx.finish('win', `大老二四人局，${ctx.owner}第一個出完，${left}`, `${ctx.owner}在大老二四人局裡先出完、贏了妳和兩個分身`)
    } else {
      setHint(`${SEATS[winner].name}先出完了（你剩 ${hands[0].length} 張）`)
      seats.talk(winner, 'win')
      const res = winner === 1 ? '妳（蔚本人）先出完贏了' : `妳的分身${SEATS[winner].name}先出完贏了`
      await ctx.finish('lose', `大老二四人局，${SEATS[winner].name}贏，${ctx.owner}剩 ${hands[0].length} 張`, `大老二四人局，${res}，${ctx.owner}還剩 ${hands[0].length} 張`)
    }
  }

  async function loop() {
    const me = ctx.alive
    while (!over && me()) {
      render()
      if (turn === 0) {
        setHint(table ? '選牌壓過去，或按「過」' : (first ? '第一手要包含 ♣3' : '自由出牌'))
        await new Promise((ok) => { wake = ok })
        wake = null
        if (over || !me()) return
        continue
      }
      await sleep(650 + Math.random() * 500)
      if (!me() || over) return
      const who = SEATS[turn].id
      const p = choose(who, hands[turn], table, first, counts(), turn)
      if (!p) {
        passes++
        seats.talk(turn, 'pass', 0.35)
      } else {
        const victim = table ? tableBy : -1
        put(turn, p)
        if (isBomb(p.c) || p.cards.some((c) => c.r === 12)) seats.talk(turn, 'big', 0.8)
        else seats.talk(turn, 'play', 0.25)
        if (victim > 0 && victim !== turn && isBomb(p.c)) seats.talk(victim, 'hurt', 0.6)
        if (hands[turn].length === 1) seats.talk(turn, 'last')
        if (!hands[turn].length) { await end(turn); return }
      }
      next()
    }
  }

  function play() {
    if (turn !== 0 || over) return
    const cs = [...sel]
    const cl = classify(cs)
    if (!cl) return setHint('這幾張不成牌型（單張、對子、三條或五張牌型）', true)
    if (first && !hasClub3(cs)) return setHint('第一手要包含 ♣3', true)
    if (!beats(cl, table && table.c)) return setHint(table ? `壓不過桌上的${TYPE_TW[table.c.t]}` : '不能這樣出', true)
    const victim = table ? tableBy : -1
    put(0, { cards: cs, c: cl })
    sel = new Set()
    ctx.started()
    if (victim > 0 && (isBomb(cl) || cs.some((c) => c.r === 12))) seats.talk(victim, 'hurt', 0.8)
    if (!hands[0].length) { end(0); wake?.(); return }
    next()
    wake?.()
  }
  function pass() {
    if (turn !== 0 || over || !table) return
    passes++
    sel = new Set()
    ctx.started()
    next()
    wake?.()
  }
  function tip() {
    const p = choose('wei', hands[0], table, first, counts(), 0) ||
      allPlays(hands[0]).filter((x) => beats(x.c, table && table.c) && (!first || hasClub3(x.cards))).sort((a, b) => a.c.k - b.c.k)[0]
    sel = new Set(p ? p.cards : [])
    renderHand()
    setHint(p ? `可以出：${TYPE_TW[p.c.t]}` : '壓不過，只能過')
  }

  function deal() {
    const d = deck()
    hands = [0, 1, 2, 3].map((i) => d.slice(i * 13, i * 13 + 13))
    table = null; tableBy = -1; lastBy = 0; passes = 0; over = false; first = true; sel = new Set()
    turn = hands.findIndex((h) => hasClub3(h))
    ctx.again()
    for (let i = 1; i < 4; i++) seats.out(i, false)
    render()
    const opener = SEATS[turn]
    ctx.line(turn === 0 ? '你有梅花 3，你先。快點。' : `${opener.name}有梅花 3，${opener.name}先出。`)
    setTimeout(() => seats.talk(1 + (Math.random() * 3 | 0), 'start'), 900)
    loop()
  }
  deal()

  return () => { over = true; window.removeEventListener('resize', onResize); wake?.() }
}
