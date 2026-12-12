// 🟤 跳棋（西洋跳棋 8×8）：斜著走一格；跳過對方的棋就吃掉，能吃一定要吃，可以連跳；走到底變成王（可以往回走）。
// 你執紅在下面先走，她執黑。她往下看幾步（手機上算，不叫 AI）；吃掉你一片時會講內建台詞，結束時講一句。
import { useCss, makeSeg, pick, MV, markMove, markPick, clearMarks } from '/arcade.js'

useCss('ck', `
.ck-board{display:grid;grid-template-columns:repeat(8,1fr);width:min(94vw,380px,52vh);aspect-ratio:1;margin:6px auto 0;border-radius:8px;overflow:hidden;border:3px solid #6b4423}
.ck-board button{border:0;padding:0;position:relative;background:#f0d9b5}
.ck-board button.d{background:#a87b4f}
.ck-board button.mv{background:#7fb069}
.ck-board button.sel{background:#e0b84a}
.ck-board i{position:absolute;inset:12%;border-radius:50%;display:flex;align-items:center;justify-content:center;font-style:normal;font-size:clamp(12px,4vw,20px);color:#ffd54f}
.ck-board i.r{background:radial-gradient(circle at 35% 30%,#ff8a80,#c62828 70%);box-shadow:0 2px 3px rgba(0,0,0,.4)}
.ck-board i.k{background:radial-gradient(circle at 35% 30%,#777,#1a1a1a 70%);box-shadow:0 2px 3px rgba(0,0,0,.4)}
`)
// 棋子：1＝你、2＝你的王、-1＝她、-2＝她的王
const own = (v, p) => v * p > 0
function stepsOf(b, i) {
  const v = b[i], p = Math.sign(v), x = i % 8, y = (i / 8) | 0
  const dirs = Math.abs(v) === 2 ? [[1, 1], [-1, 1], [1, -1], [-1, -1]] : p > 0 ? [[1, -1], [-1, -1]] : [[1, 1], [-1, 1]]
  const mv = [], jp = []
  for (const [dx, dy] of dirs) {
    const a = x + dx, c = y + dy
    if (a < 0 || c < 0 || a > 7 || c > 7) continue
    const t = c * 8 + a
    if (!b[t]) mv.push({ from: i, to: t, caps: [] })
    else if (!own(b[t], p)) {
      const a2 = a + dx, c2 = c + dy
      if (a2 >= 0 && c2 >= 0 && a2 <= 7 && c2 <= 7 && !b[c2 * 8 + a2]) jp.push({ from: i, to: c2 * 8 + a2, caps: [t] })
    }
  }
  return { mv, jp }
}
// 連跳：展開成完整的一步
function jumpsFrom(b, i) {
  const out = []
  const rec = (bb, at, path, caps) => {
    const { jp } = stepsOf(bb, at)
    let more = false
    for (const j of jp) {
      if (caps.includes(j.caps[0])) continue
      more = true
      const nb = bb.slice(); nb[j.to] = nb[at]; nb[at] = 0; nb[j.caps[0]] = 0
      const promoted = (nb[j.to] === 1 && j.to < 8) || (nb[j.to] === -1 && j.to >= 56)
      if (promoted) { out.push({ from: i, to: j.to, caps: [...caps, j.caps[0]], path: [...path, j.to] }); continue }
      rec(nb, j.to, [...path, j.to], [...caps, j.caps[0]])
    }
    if (!more && caps.length) out.push({ from: i, to: at, caps, path })
  }
  rec(b, i, [], [])
  return out
}
function allMoves(b, p) {
  const jumps = [], moves = []
  for (let i = 0; i < 64; i++) if (own(b[i], p)) { jumps.push(...jumpsFrom(b, i)); moves.push(...stepsOf(b, i).mv) }
  return jumps.length ? jumps : moves
}
function apply(b, m) {
  const n = b.slice()
  n[m.to] = n[m.from]; n[m.from] = 0
  for (const c of m.caps) n[c] = 0
  if (n[m.to] === 1 && m.to < 8) n[m.to] = 2
  if (n[m.to] === -1 && m.to >= 56) n[m.to] = -2
  return n
}
function evalB(b, p) {
  let s = 0
  for (let i = 0; i < 64; i++) {
    const v = b[i]; if (!v) continue
    const y = (i / 8) | 0
    let w = Math.abs(v) === 2 ? 30 : 10 + (v > 0 ? (7 - y) : y) * 0.5
    if (i % 8 === 0 || i % 8 === 7) w += 0.5
    s += Math.sign(v) * w
  }
  return s * p
}
function search(b, p, d, a, be) {
  const ms = allMoves(b, p)
  if (!ms.length) return -1000 - d
  if (!d) return evalB(b, p)
  for (const m of ms) {
    const v = -search(apply(b, m), -p, d - 1, -be, -a)
    if (v > a) a = v
    if (a >= be) break
  }
  return a
}

export default function start(ctx) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  let lv = 'mid'
  try { lv = localStorage.getItem('ck_lv') || 'mid' } catch {}
  makeSeg(ui, [['easy', '簡單'], ['mid', '普通'], ['hard', '認真']], lv, (v) => { lv = v; try { localStorage.setItem('ck_lv', v) } catch {} })
  const hud = document.createElement('div'); hud.className = 'ac-hud'; ui.appendChild(hud)
  const board = document.createElement('div'); board.className = 'ck-board'; ui.appendChild(board)
  const btns = document.createElement('div'); btns.className = 'gm-btns'; ui.appendChild(btns)
  const cells = []
  for (let i = 0; i < 64; i++) {
    const c = document.createElement('button'); c.type = 'button'
    if (((i % 8) + ((i / 8) | 0)) % 2) c.classList.add('d')
    c.appendChild(document.createElement('i'))
    c.addEventListener('click', () => tap(i))
    board.appendChild(c); cells.push(c)
  }
  let b, turn, sel, legal, over, quiet, herNote = ''
  function reset() {
    b = Array(64).fill(0)
    for (let i = 0; i < 64; i++) if (((i % 8) + ((i / 8) | 0)) % 2) { const y = (i / 8) | 0; if (y < 3) b[i] = -1; if (y > 4) b[i] = 1 }
    turn = 1; sel = -1; over = false; quiet = 0; btns.innerHTML = ''; herNote = ''; clearMarks(cells)
    legal = allMoves(b, 1); render()
  }
  function render() {
    const tg = sel >= 0 ? new Set(legal.filter((m) => m.from === sel).map((m) => m.to)) : new Set()
    const from = new Set(legal.map((m) => m.from))
    cells.forEach((c, i) => {
      const v = b[i], k = c.firstChild
      k.className = v > 0 ? 'r' : v < 0 ? 'k' : ''
      k.textContent = Math.abs(v) === 2 ? '♛' : ''
      c.classList.toggle('sel', i === sel)
      c.classList.toggle('mv', tg.has(i) || (turn === 1 && sel < 0 && from.has(i) && legal[0]?.caps.length > 0))
    })
    const me = b.filter((v) => v > 0).length, her = b.filter((v) => v < 0).length
    const must = turn === 1 && legal[0]?.caps.length ? '・一定要吃' : ''
    hud.innerHTML = `<span>你🔴 <b>${me}</b></span><span>${over ? '結束' : turn === 1 ? (herNote || '輪到你') + must : '她在想…'}</span><span>蔚⚫ <b>${her}</b></span>`
  }
  function tap(i) {
    if (over || turn !== 1) return
    if (own(b[i], 1) && legal.some((m) => m.from === i)) { sel = i; render(); return }
    if (sel < 0) return
    const ms = legal.filter((m) => m.from === sel && m.to === i)
    if (!ms.length) return
    const m = ms.sort((x, y) => y.caps.length - x.caps.length)[0]
    ctx.started()
    b = apply(b, m); sel = -1; herNote = ''; clearMarks(cells)
    if (m.caps.length >= 2) ctx.react('他連跳吃了妳好幾顆', '', ['連跳？！', '……好啦，那一下很帥。'], { prio: true })
    quiet = m.caps.length ? 0 : quiet + 1
    after(-1)
  }
  function after(p) {
    turn = p
    legal = allMoves(b, p)
    render()
    if (!legal.length) return end(p === 1 ? 'lose' : 'win')
    if (quiet >= 60) return end('draw')
    if (p === -1) setTimeout(herMove, MV.think)
  }
  function herMove() {
    if (!ctx.alive() || over) return
    const depth = { easy: 2, mid: 4, hard: 6 }[lv]
    let bm = legal[0], bv = -1e9
    for (const m of legal) {
      let v = -search(apply(b, m), 1, depth - 1, -1e9, 1e9)
      if (lv === 'easy') v += Math.random() * 8
      if (v > bv) { bv = v; bm = m }
    }
    // 先把要動的那顆拿起來閃一下，再放下去（看得到她從哪走到哪）
    markPick(cells, bm.from)
    setTimeout(() => {
      if (!ctx.alive() || over) return
      b = apply(b, bm)
      markMove(cells, bm.from, bm.to, bm.caps)
      herNote = bm.caps.length ? `她從虛線框跳到黃框・吃了${bm.caps.length}顆` : '她從虛線框走到黃框'
      herDone(bm)
    }, MV.pick)
  }
  function herDone(bm) {
    if (bm.caps.length) ctx.react('妳吃掉了他的棋', '', [pick(bm.caps.length > 1 ? ['兩顆！嘿嘿。', '連跳，看清楚了嗎。'] : ['吃掉。', '這顆我收下了。', '你沒看到嗎？'])])
    quiet = bm.caps.length ? 0 : quiet + 1
    after(1)
  }
  function end(res) {
    over = true; render()
    const me = b.filter((v) => v > 0).length, her = b.filter((v) => v < 0).length
    ctx.finish(res, `跳棋${res === 'draw' ? '和局' : ''}，${ctx.owner}剩${me}顆、妳剩${her}顆`)
    const a = document.createElement('button'); a.type = 'button'; a.className = 'gm-btn pri'; a.textContent = '再一局'
    a.addEventListener('click', () => { ctx.again(); reset() }); btns.appendChild(a)
  }
  reset()
  ctx.status = () => `他剩${b.filter((v) => v > 0).length}顆、妳剩${b.filter((v) => v < 0).length}顆`
  ctx.say('要跟我下西洋跳棋', '', 'start')
}
