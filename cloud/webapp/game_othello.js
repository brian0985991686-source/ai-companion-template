// ⚪ 黑白棋：你執黑先下，夾住對方的棋就翻過來，最後比顆數。沒地方下就跳過。
// 她用「位置分數＋行動力」往下看幾步（難度不同看的步數不同），手機上算，不叫 AI。結束時講一句。
import { useCss, makeSeg, pick, MV, markMove, clearMarks } from '/arcade.js'

useCss('ot', `
.ot-board{display:grid;grid-template-columns:repeat(8,1fr);gap:2px;width:min(94vw,380px,52vh);aspect-ratio:1;margin:6px auto 0;background:#1d5e3a;padding:4px;border-radius:10px}
.ot-board button{border:0;background:#2e8b57;border-radius:3px;padding:0;position:relative}
.ot-board i{position:absolute;inset:10%;border-radius:50%;transition:background .25s}
.ot-board i.k{background:radial-gradient(circle at 35% 30%,#666,#111 70%)}
.ot-board i.w{background:radial-gradient(circle at 35% 30%,#fff,#d0d0d0 75%)}
.ot-board i.hint{inset:38%;background:rgba(0,0,0,.25)}
.ot-board i.last{box-shadow:0 0 0 2px #ff4f6d}
.ot-board button.mv-to i.w{box-shadow:0 0 0 3px #ffd400}
`)
const WT = [
  100, -20, 10, 5, 5, 10, -20, 100, -20, -50, -2, -2, -2, -2, -50, -20, 10, -2, 1, 1, 1, 1, -2, 10, 5, -2, 1, 0, 0, 1, -2, 5,
  5, -2, 1, 0, 0, 1, -2, 5, 10, -2, 1, 1, 1, 1, -2, 10, -20, -50, -2, -2, -2, -2, -50, -20, 100, -20, 10, 5, 5, 10, -20, 100,
]
const D8 = [[1, 0], [-1, 0], [0, 1], [0, -1], [1, 1], [1, -1], [-1, 1], [-1, -1]]
function flips(b, i, p) {
  if (b[i]) return []
  const x = i % 8, y = (i / 8) | 0, out = []
  for (const [dx, dy] of D8) {
    const line = []
    let a = x + dx, c = y + dy
    while (a >= 0 && c >= 0 && a < 8 && c < 8 && b[c * 8 + a] === -p) { line.push(c * 8 + a); a += dx; c += dy }
    if (line.length && a >= 0 && c >= 0 && a < 8 && c < 8 && b[c * 8 + a] === p) out.push(...line)
  }
  return out
}
const moves = (b, p) => { const m = []; for (let i = 0; i < 64; i++) { const f = flips(b, i, p); if (f.length) m.push([i, f]) } return m }
function play(b, i, f, p) { const n = b.slice(); n[i] = p; for (const j of f) n[j] = p; return n }
function evalB(b, p) {
  let s = 0
  for (let i = 0; i < 64; i++) s += b[i] * WT[i]
  s += (moves(b, 1).length - moves(b, -1).length) * 4
  return s * p
}
function search(b, p, d, a, be) {
  const ms = moves(b, p)
  if (!d) return evalB(b, p)
  if (!ms.length) {
    if (!moves(b, -p).length) { const c = b.reduce((x, y) => x + y, 0) * p; return c > 0 ? 9999 : c < 0 ? -9999 : 0 }
    return -search(b, -p, d - 1, -be, -a)
  }
  for (const [i, f] of ms) {
    const v = -search(play(b, i, f, p), -p, d - 1, -be, -a)
    if (v > a) a = v
    if (a >= be) break
  }
  return a
}

export default function start(ctx) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  let lv = 'mid'
  try { lv = localStorage.getItem('othello_lv') || 'mid' } catch {}
  makeSeg(ui, [['easy', '簡單'], ['mid', '普通'], ['hard', '認真']], lv, (v) => { lv = v; try { localStorage.setItem('othello_lv', v) } catch {} })
  const hud = document.createElement('div'); hud.className = 'ac-hud'; ui.appendChild(hud)
  const board = document.createElement('div'); board.className = 'ot-board'; ui.appendChild(board)
  const btns = document.createElement('div'); btns.className = 'gm-btns'; ui.appendChild(btns)
  const cells = []
  for (let i = 0; i < 64; i++) {
    const c = document.createElement('button'); c.type = 'button'; c.appendChild(document.createElement('i'))
    c.addEventListener('click', () => userMove(i))
    board.appendChild(c); cells.push(c)
  }
  let b, turn, last, over, busy, herNote = ''
  function reset() {
    b = Array(64).fill(0); b[27] = b[36] = -1; b[28] = b[35] = 1
    turn = 1; last = -1; over = false; busy = false; btns.innerHTML = ''; clearMarks(cells); render()
  }
  function render() {
    const hint = turn === 1 && !over ? new Set(moves(b, 1).map(([i]) => i)) : new Set()
    cells.forEach((c, i) => {
      c.firstChild.className = b[i] === 1 ? 'k' : b[i] === -1 ? 'w' : hint.has(i) ? 'hint' : ''
      if (i === last) c.firstChild.classList.add('last')
    })
    const k = b.filter((v) => v === 1).length, w = b.filter((v) => v === -1).length
    hud.innerHTML = `<span>你⚫ <b>${k}</b></span><span>${over ? '結束' : turn === 1 ? (herNote || '輪到你') : '她在想…'}</span><span>蔚⚪ <b>${w}</b></span>`
  }
  function userMove(i) {
    if (over || busy || turn !== 1) return
    const f = flips(b, i, 1)
    if (!f.length) return
    ctx.started()
    b = play(b, i, f, 1); last = i; clearMarks(cells); herNote = ''
    if (f.length >= 6) ctx.react('他一次翻了妳好多顆棋', '', ['欸！一次翻那麼多！', '……你給我記住。'])
    next(-1)
  }
  function next(p) {
    turn = p
    if (!moves(b, p).length) {
      if (!moves(b, -p).length) return end()
      if (p === -1) ctx.line(pick(['……我沒地方下，你再下一次。', '跳過我？哼。']))
      else ctx.line(pick(['你沒地方下了，換我。', '嘿嘿，你被我封住了。']))
      turn = -p
    }
    render()
    if (turn === -1) { busy = true; setTimeout(herMove, MV.think + 250) }
  }
  function herMove() {
    if (!ctx.alive() || over) return
    const ms = moves(b, -1)
    const depth = { easy: 1, mid: 3, hard: 5 }[lv]
    let bestI = ms[0], bv = -1e9
    for (const m of ms) {
      let v = -search(play(b, m[0], m[1], -1), 1, depth - 1, -1e9, 1e9)
      if (lv === 'easy') v += Math.random() * 60
      if (v > bv) { bv = v; bestI = m }
    }
    b = play(b, bestI[0], bestI[1], -1); last = bestI[0]
    markMove(cells, null, bestI[0], bestI[1])
    herNote = `她下在黃框・翻了${bestI[1].length}顆`
    if ([0, 7, 56, 63].includes(bestI[0])) ctx.react('妳搶到了角落', '', ['角落是我的了。', '嘿，搶到角。'])
    busy = false
    next(1)
  }
  function end() {
    over = true; render()
    const k = b.filter((v) => v === 1).length, w = b.filter((v) => v === -1).length
    const res = k > w ? 'win' : k < w ? 'lose' : 'draw'
    ctx.finish(res, `黑白棋 ${ctx.owner}${k}顆：妳${w}顆`)
    const a = document.createElement('button'); a.type = 'button'; a.className = 'gm-btn pri'; a.textContent = '再一局'
    a.addEventListener('click', () => { ctx.again(); reset() }); btns.appendChild(a)
  }
  reset()
  ctx.status = () => `他黑${b.filter((v) => v === 1).length}顆、妳白${b.filter((v) => v === -1).length}顆`
  ctx.say('要跟我下黑白棋', '', 'start')
}
