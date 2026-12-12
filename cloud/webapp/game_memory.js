// 🃏 記憶翻牌：輪流翻兩張，一樣就收走、再翻一次；最後比誰收得多。
// 蔚會記得翻過的牌，但記憶不完美（難度不同記得的機率不同）。全部規則算的，結束時她講一句（1 次 AI）。
import { useCss, makeSeg, shuffle, pick } from '/arcade.js'

useCss('mm', `
.mm-grid{display:grid;gap:6px;width:min(94vw,380px);margin:8px auto 0}
.mm-grid button{aspect-ratio:3/4;border-radius:10px;border:0;font-size:clamp(22px,8vw,34px);background:linear-gradient(135deg,#4da3ff,#ff8fc0);color:transparent;transition:transform .2s;padding:0}
.mm-grid button.up{background:#fff;color:#000;transform:rotateY(0)}
.mm-grid button.gone{opacity:.25;background:#fff;color:#000}
.mm-grid button.her{box-shadow:0 0 0 3px #ff8fc0 inset}
.mm-grid button.you{box-shadow:0 0 0 3px #4da3ff inset}
`)
const EMO = ['🐋', '🐬', '🦈', '🐙', '🦀', '🐠', '🐢', '🦑', '🐳', '🪼', '🦭', '🐡']
const LV = { easy: [16, 0.45], mid: [20, 0.7], hard: [24, 0.92] }
const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms))

export default function start(ctx) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  let lv = 'mid'
  makeSeg(ui, [['easy', '健忘的蔚'], ['mid', '普通'], ['hard', '過目不忘']], lv, (v) => { lv = v; ctx.again(); reset() })
  const hud = document.createElement('div'); hud.className = 'ac-hud'; ui.appendChild(hud)
  const grid = document.createElement('div'); grid.className = 'mm-grid'; ui.appendChild(grid)
  const btns = document.createElement('div'); btns.className = 'gm-btns'; ui.appendChild(btns)

  let cards, state, turn, sc, mem, sel, busy, gen = 0
  function reset() {
    const [n] = LV[lv]
    const em = shuffle(EMO.slice()).slice(0, n / 2)
    cards = shuffle([...em, ...em]).map((e) => ({ e, up: false, gone: false, who: '' }))
    grid.style.gridTemplateColumns = `repeat(${n === 16 ? 4 : n === 20 ? 5 : 6},1fr)`
    turn = 'you'; sc = { you: 0, her: 0 }; mem = new Map(); sel = []; busy = false; gen++
    btns.innerHTML = ''
    grid.innerHTML = ''
    cards.forEach((c, i) => {
      const b = document.createElement('button'); b.type = 'button'; b.setAttribute('aria-label', '第' + (i + 1) + '張')
      b.addEventListener('click', () => { if (turn === 'you' && !busy) flip(i) })
      grid.appendChild(b)
    })
    render()
  }
  function render() {
    cards.forEach((c, i) => {
      const b = grid.children[i]
      b.textContent = c.up || c.gone ? c.e : ''
      b.className = (c.gone ? 'gone ' + c.who : c.up ? 'up' : '')
    })
    hud.innerHTML = `<span>你 <b>${sc.you}</b> 對</span><span>${turn === 'you' ? '輪到你翻' : '蔚在翻…'}</span><span>蔚 <b>${sc.her}</b> 對</span>`
  }
  function see(i) {
    // 她看到這張；記不記得住看難度
    if (Math.random() < LV[lv][1]) mem.set(i, cards[i].e)
  }
  async function flip(i) {
    const c = cards[i]
    if (c.up || c.gone) return
    ctx.started()
    c.up = true; sel.push(i); see(i); render()
    if (sel.length < 2) return
    busy = true
    const [a, b] = sel; sel = []
    const my = gen
    await sleep(750)
    if (my !== gen || !ctx.alive()) return
    if (cards[a].e === cards[b].e) {
      cards[a].gone = cards[b].gone = true; cards[a].who = cards[b].who = turn
      sc[turn]++; mem.delete(a); mem.delete(b)
      if (turn === 'her') ctx.react('妳翻到一對、配對成功', '', ['嘿，記得清清楚楚。', '這對是我的。', '再一次換我。'])
    } else {
      cards[a].up = cards[b].up = false
      if (turn === 'her' && Math.random() < 0.4) ctx.react('妳記錯了沒配到', '', ['……剛剛記錯了。', '欸，不是這張嗎。'])
      turn = turn === 'you' ? 'her' : 'you'
    }
    busy = false
    render()
    if (cards.every((x) => x.gone)) return end()
    if (turn === 'her') herTurn()
  }
  async function herTurn() {
    const my = gen
    await sleep(600)
    if (my !== gen || !ctx.alive()) return
    const left = cards.map((c, i) => (!c.gone ? i : -1)).filter((i) => i >= 0)
    // 記得的一對？
    let pair = null
    const seen = [...mem.entries()].filter(([i]) => !cards[i].gone)
    for (let x = 0; x < seen.length && !pair; x++) for (let y = x + 1; y < seen.length; y++) if (seen[x][1] === seen[y][1]) { pair = [seen[x][0], seen[y][0]]; break }
    let first = pair ? pair[0] : pick(left.filter((i) => !mem.has(i)).length ? left.filter((i) => !mem.has(i)) : left)
    await flip(first)
    await sleep(500)
    if (my !== gen || !ctx.alive()) return
    let second = pair ? pair[1] : null
    if (second == null) {
      const match = [...mem.entries()].find(([i, e]) => i !== first && !cards[i].gone && e === cards[first].e)
      second = match ? match[0] : pick(left.filter((i) => i !== first && !mem.has(i)).length ? left.filter((i) => i !== first && !mem.has(i)) : left.filter((i) => i !== first))
    }
    await flip(second)
  }
  function end() {
    const res = sc.you > sc.her ? 'win' : sc.you < sc.her ? 'lose' : 'draw'
    ctx.finish(res, `記憶翻牌 ${ctx.owner}${sc.you}對：妳${sc.her}對`)
    hud.innerHTML = `<span style="width:100%;text-align:center"><b>${res === 'win' ? '你贏了！' : res === 'lose' ? '她贏了！' : '平手'}</b>　${sc.you}：${sc.her}</span>`
    btns.innerHTML = ''
    const a = document.createElement('button'); a.type = 'button'; a.className = 'gm-btn pri'; a.textContent = '再一局'
    a.addEventListener('click', () => { ctx.again(); reset() }); btns.appendChild(a)
  }
  reset()
  ctx.status = () => `他${sc.you}對、妳${sc.her}對`
  ctx.say('要跟我比記憶翻牌', '', ['我記性很好喔，你完了。', '你先翻。'])
  return () => { gen++ }
}
