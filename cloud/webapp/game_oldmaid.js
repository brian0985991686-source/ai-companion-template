// 🃏 抽鬼牌：你＋蔚＋小蔚＋黑蔚。52 張加 1 張鬼牌發完，同點數兩張成對就丟掉。
// 輪流從下一家手上蓋著抽一張，配成對就丟。先丟完的先下桌，最後鬼牌在誰手上誰輸。
// 分身怎麼抽、抽到鬼牌的反應都是內建的（不花 AI）；只有整局結束時蔚本人講一句（1 次 AI）。
import { SEATS, useCss, makeSeats, pokerCard, fitHand, sleep } from '/table.js'

const RANK = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K']
const JOKER = { r: -1, s: null }
const lbl = (c) => (c.r < 0 ? '鬼' : RANK[c.r])
const name = (c) => (c.r < 0 ? '鬼牌' : ['♣', '♦', '♥', '♠'][c.s] + RANK[c.r])

function newDeck() {
  const d = [JOKER]
  for (let r = 0; r < 13; r++) for (let s = 0; s < 4; s++) d.push({ r, s })
  for (let i = d.length - 1; i > 0; i--) { const j = Math.random() * (i + 1) | 0;[d[i], d[j]] = [d[j], d[i]] }
  return d
}
// 把成對的丟掉，回傳丟了幾對
function dropPairs(h) {
  let n = 0
  for (let r = 0; r < 13; r++) {
    let same = h.filter((c) => c.r === r)
    while (same.length >= 2) {
      h.splice(h.indexOf(same[0]), 1); h.splice(h.indexOf(same[1]), 1)
      same = same.slice(2); n++
    }
  }
  return n
}

const CSS = `
.om-lab{font-size:12px;color:var(--text-2);text-align:center;margin-top:2px}
.om-from{display:flex;justify-content:center;padding:6px 0 2px;min-height:66px}
.om-from .pc.back{cursor:pointer}
.om-from .pc.back:active{transform:translateY(-8px)}
`

export default function start(ctx) {
  useCss(CSS)
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  ctx.status = () => hands && `手牌 他${hands[0].length}張、妳${hands[1].length}張、小蔚${hands[2].length}張、黑蔚${hands[3].length}張`
  const seats = makeSeats(ui)
  const mid = document.createElement('div'); mid.className = 'tb-mid'; ui.appendChild(mid)
  const hint = document.createElement('div'); hint.className = 'tb-hint'; ui.appendChild(hint)
  const lab = document.createElement('div'); lab.className = 'om-lab'; lab.textContent = '你的牌'; ui.appendChild(lab)
  const handBox = document.createElement('div'); handBox.className = 'tb-hand'; ui.appendChild(handBox)
  const tools = document.createElement('div'); tools.className = 'gm-btns'; ui.appendChild(tools)
  const onResize = () => { fitHand(handBox); const f = mid.querySelector('.om-from'); if (f) fitHand(f, 34) }
  window.addEventListener('resize', onResize)

  let hands, turn, over, out, wake, tally
  try { tally = JSON.parse(localStorage.getItem('oldmaid_tally')) || [0, 0, 0, 0] } catch { tally = [0, 0, 0, 0] }
  const setHint = (t, err) => { hint.textContent = t || ''; hint.classList.toggle('err', !!err) }
  const alive = () => [0, 1, 2, 3].filter((i) => hands[i].length > 0)
  const nextAlive = (i) => { for (let k = 1; k <= 4; k++) { const j = (i + k) % 4; if (hands[j].length) return j } return -1 }

  function render(target) {
    for (let i = 1; i < 4; i++) {
      seats.count(i, hands[i].length ? `剩 <b>${hands[i].length}</b> 張　輸 ${tally[i]}` : `下桌了（第 ${out.indexOf(i) + 1} 名）`)
      seats.out(i, !hands[i].length)
    }
    seats.turn(over ? -1 : turn)
    mid.innerHTML = ''
    if (!over && turn === 0 && target > 0) {
      const t = document.createElement('div'); t.className = 'who'; t.textContent = `從${SEATS[target].name}手上抽一張（點一張）`
      const row = document.createElement('div'); row.className = 'om-from'
      hands[target].forEach((c, idx) => {
        const b = pokerCard('', 0, { button: true, back: true, small: true })
        b.addEventListener('click', () => userDraw(target, idx))
        row.appendChild(b)
      })
      mid.append(t, row)
      requestAnimationFrame(() => fitHand(row, 34))
    } else {
      const t = document.createElement('div'); t.className = 'who'
      t.textContent = over ? '' : turn === 0 ? '' : `${SEATS[turn].name}正在從${SEATS[nextAlive(turn)]?.name || ''}手上抽牌…`
      mid.appendChild(t)
    }
    handBox.innerHTML = ''
    hands[0].sort((a, b) => a.r - b.r)
    for (const c of hands[0]) handBox.appendChild(pokerCard(lbl(c), c.s))
    requestAnimationFrame(() => fitHand(handBox))
    lab.textContent = hands[0].length ? `你的牌（${hands[0].length} 張）` : `你下桌了（第 ${out.indexOf(0) + 1} 名），看她們抽`
    tools.innerHTML = ''
    if (over) {
      const b = document.createElement('button'); b.type = 'button'; b.className = 'gm-btn pri'; b.textContent = '再來一局'
      b.addEventListener('click', deal); tools.appendChild(b)
    }
  }

  function take(from, to, idx) {
    const [c] = hands[from].splice(idx, 1)
    hands[to].push(c)
    const before = hands[to].length
    dropPairs(hands[to])
    const paired = hands[to].length < before
    if (to > 0) hands[to].sort(() => Math.random() - 0.5)     // 分身的牌蓋著，每次都洗一下
    if (c.r < 0) {                                  // 鬼牌換手
      if (to > 0) seats.talk(to, 'joker', 0.9)
      if (from > 0) seats.talk(from, 'relief', 0.9)
    }
    for (const i of [from, to]) if (!hands[i].length && !out.includes(i)) out.push(i)
    return { c, paired }
  }
  async function end() {
    over = true
    const loser = alive()[0]
    tally[loser]++
    localStorage.setItem('oldmaid_tally', JSON.stringify(tally))
    render()
    const rank = out.map((i) => SEATS[i].name).join('、')
    if (loser === 0) {
      setHint('鬼牌最後在你手上……你輸了')
      for (const i of [1, 2, 3]) seats.talk(i, 'win', 0.6)
      await ctx.finish('lose', `抽鬼牌四人局，鬼牌最後在${ctx.owner}手上，下桌順序：${rank}`,
        `抽鬼牌四人局，鬼牌最後留在${ctx.owner}手上，他輸了`)
    } else {
      setHint(`鬼牌最後在${SEATS[loser].name}手上！你第 ${out.indexOf(0) + 1} 個下桌`)
      seats.talk(loser, 'lose')
      await ctx.finish('win', `抽鬼牌四人局，鬼牌最後在${SEATS[loser].name}手上，${ctx.owner}第 ${out.indexOf(0) + 1} 個下桌`,
        `抽鬼牌四人局，鬼牌最後在${loser === 1 ? '妳（蔚本人）' : '妳的分身' + SEATS[loser].name}手上，${ctx.owner}沒拿到鬼牌`)
    }
  }

  async function loop() {
    const me = ctx.alive
    while (!over && me()) {
      if (alive().length <= 1) { await end(); return }
      if (!hands[turn].length) { turn = nextAlive(turn); continue }
      const from = nextAlive(turn)
      if (turn === 0) {
        render(from)
        await new Promise((r) => { wake = r })
        wake = null
      } else {
        render()
        await sleep(800 + Math.random() * 500)
        if (over || !me()) return
        const idx = Math.floor(Math.random() * hands[from].length)
        const { c, paired } = take(from, turn, idx)
        if (from === 0) setHint(`${SEATS[turn].name}從你這抽走了 ${name(c)}${paired ? '，配成一對丟了' : ''}`)
        else if (paired) seats.talk(turn, 'play', 0.2)
      }
      if (over || !me()) return
      turn = nextAlive(turn)
    }
  }

  function userDraw(from, idx) {
    if (turn !== 0 || over) return
    ctx.started()
    const { c, paired } = take(from, 0, idx)
    setHint(c.r < 0 ? `你抽到鬼牌了！（不要被她們看出來）` : `你抽到 ${name(c)}${paired ? '，配成一對丟掉' : ''}`)
    wake?.()
  }

  function deal() {
    const d = newDeck()
    hands = [[], [], [], []]
    d.forEach((c, i) => hands[i % 4].push(c))
    hands.forEach(dropPairs)
    // 你的牌照順序排會被看出鬼牌在哪——別人的牌是蓋著的，順序打亂
    for (let i = 1; i < 4; i++) hands[i].sort(() => Math.random() - 0.5)
    out = []; over = false; turn = Math.random() * 4 | 0
    ctx.again()
    setHint(`${SEATS[turn].name}先抽`)
    ctx.line(['鬼牌在誰手上，看臉就知道了。', '抽到鬼牌不准哭。', '我是不會被你看穿的。'][Math.random() * 3 | 0])
    setTimeout(() => seats.talk(1 + (Math.random() * 3 | 0), 'start'), 900)
    loop()
  }
  deal()

  return () => { over = true; window.removeEventListener('resize', onResize); wake?.() }
}
