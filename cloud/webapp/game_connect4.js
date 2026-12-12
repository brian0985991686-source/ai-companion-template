// 🔴 四子棋：點一欄把棋丟下去，先連成四顆（橫、直、斜）贏。你🔴先，她🟡。
// 她用 minimax 往下看幾步（難度不同步數不同），手機上算，不叫 AI。結束時講一句。
import { useCss, makeSeg, pick, MV } from '/arcade.js'

useCss('c4', `
.c4-board{display:grid;grid-template-columns:repeat(7,1fr);gap:4px;width:min(94vw,380px,58vh);aspect-ratio:7/6;margin:8px auto 0;background:#1f5fbf;padding:6px;border-radius:14px}
.c4-board button{border:0;border-radius:50%;background:var(--surface-solid);padding:0}
.c4-board button.r{background:radial-gradient(circle at 35% 30%,#ff8a8a,#e0303a 70%)}
.c4-board button.y{background:radial-gradient(circle at 35% 30%,#fff3a0,#f5c400 70%)}
.c4-board button.win{box-shadow:0 0 0 3px #fff inset}
.c4-board button.drop{animation:c4drop .25s ease-in}
.c4-board button.mv-to{box-shadow:0 0 0 3px #fff inset,0 0 0 3px #ffd400!important;animation:c4drop .35s ease-in,mvPulse .7s ease-in-out .35s 3}
.c4-board button.hov{box-shadow:0 0 0 3px rgba(255,212,0,.8) inset!important}
@keyframes c4drop{0%{transform:translateY(-200%)}100%{transform:none}}
`)
const C = 7, R = 6
function winLine(b) {
  for (let r = 0; r < R; r++) for (let c = 0; c < C; c++) {
    const p = b[r * C + c]
    if (!p) continue
    for (const [dc, dr] of [[1, 0], [0, 1], [1, 1], [1, -1]]) {
      const line = [r * C + c]
      for (let k = 1; k < 4; k++) { const cc = c + dc * k, rr = r + dr * k; if (cc < 0 || rr < 0 || cc >= C || rr >= R || b[rr * C + cc] !== p) break; line.push(rr * C + cc) }
      if (line.length === 4) return { p, line }
    }
  }
  return null
}
const drop = (b, c) => { for (let r = R - 1; r >= 0; r--) if (!b[r * C + c]) return r * C + c; return -1 }
function score(b, p) {
  let s = 0
  for (let r = 0; r < R; r++) if (b[r * C + 3] === p) s += 3
  for (let r = 0; r < R; r++) for (let c = 0; c < C; c++) for (const [dc, dr] of [[1, 0], [0, 1], [1, 1], [1, -1]]) {
    let mine = 0, theirs = 0, ok = true
    for (let k = 0; k < 4; k++) { const cc = c + dc * k, rr = r + dr * k; if (cc < 0 || rr < 0 || cc >= C || rr >= R) { ok = false; break } const v = b[rr * C + cc]; if (v === p) mine++; else if (v) theirs++ }
    if (!ok || (mine && theirs)) continue
    s += mine === 3 ? 6 : mine === 2 ? 2 : 0
    s -= theirs === 3 ? 8 : theirs === 2 ? 2 : 0
  }
  return s
}
function negamax(b, p, d, a, be) {
  const w = winLine(b)
  if (w) return w.p === p ? 10000 + d : -10000 - d
  if (!d) return score(b, p)
  let any = false
  for (const c of [3, 2, 4, 1, 5, 0, 6]) {
    const i = drop(b, c); if (i < 0) continue
    any = true
    b[i] = p
    const v = -negamax(b, p === 1 ? 2 : 1, d - 1, -be, -a)
    b[i] = 0
    if (v > a) a = v
    if (a >= be) break
  }
  return any ? a : 0
}

export default function start(ctx) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  let lv = 'mid'
  try { lv = localStorage.getItem('c4_lv') || 'mid' } catch {}
  makeSeg(ui, [['easy', '簡單'], ['mid', '普通'], ['hard', '認真']], lv, (v) => { lv = v; try { localStorage.setItem('c4_lv', v) } catch {} })
  const hud = document.createElement('div'); hud.className = 'ac-hud'; ui.appendChild(hud)
  const board = document.createElement('div'); board.className = 'c4-board'; ui.appendChild(board)
  const btns = document.createElement('div'); btns.className = 'gm-btns'; ui.appendChild(btns)
  const cells = []
  for (let i = 0; i < R * C; i++) {
    const c = document.createElement('button'); c.type = 'button'
    c.addEventListener('click', () => userMove(i % C))
    board.appendChild(c); cells.push(c)
  }
  let b, turn, over, last, herLast = -1, aimCol = -1, tally = { you: 0, her: 0 }
  function reset() { b = Array(R * C).fill(0); turn = 1; over = false; last = -1; herLast = -1; aimCol = -1; btns.innerHTML = ''; render() }
  function render(w) {
    cells.forEach((c, i) => { c.className = (b[i] === 1 ? 'r' : b[i] === 2 ? 'y' : '') + (i === herLast ? ' mv-to' : i === last ? ' drop' : '') + (aimCol >= 0 && i % C === aimCol && !b[i] ? ' hov' : '') + (w?.line.includes(i) ? ' win' : '') })
    hud.innerHTML = `<span>你🔴 <b>${tally.you}</b> 勝</span><span>${over ? '' : turn === 1 ? (herLast >= 0 ? '她丟在黃框・換你' : '點一欄丟棋') : '她在想…'}</span><span>蔚🟡 <b>${tally.her}</b> 勝</span>`
  }
  function put(c, p) { const i = drop(b, c); if (i < 0) return false; b[i] = p; last = i; return true }
  function check() {
    const w = winLine(b)
    if (w || b.every(Boolean)) {
      over = true
      if (w?.p === 1) tally.you++; else if (w?.p === 2) tally.her++
      render(w)
      const res = !w ? 'draw' : w.p === 1 ? 'win' : 'lose'
      ctx.finish(res, `四子棋 ${ctx.owner}${tally.you}：妳${tally.her}`)
      const a = document.createElement('button'); a.type = 'button'; a.className = 'gm-btn pri'; a.textContent = '再一局'
      a.addEventListener('click', () => { ctx.again(); reset() }); btns.appendChild(a)
      return true
    }
    return false
  }
  function userMove(c) {
    if (over || turn !== 1) return
    if (!put(c, 1)) return
    herLast = -1
    ctx.started()
    render()
    if (check()) return
    turn = 2; render()
    setTimeout(herMove, MV.think)
  }
  function herMove() {
    if (!ctx.alive() || over) return
    const depth = { easy: 2, mid: 5, hard: 6 }[lv]
    let bc = 3, bv = -1e9
    for (const c of [3, 2, 4, 1, 5, 0, 6]) {
      const i = drop(b, c); if (i < 0) continue
      b[i] = 2
      let v = -negamax(b, 1, depth - 1, -1e9, 1e9)
      b[i] = 0
      if (lv === 'easy') v += Math.random() * 12
      if (v > bv) { bv = v; bc = c }
    }
    // 擋你：你下一步會贏的地方她會講
    const threat = [0, 1, 2, 3, 4, 5, 6].some((c) => { const i = drop(b, c); if (i < 0) return false; b[i] = 1; const w = winLine(b); b[i] = 0; return !!w })
    // 先在那一欄亮一下（她要丟這裡），再丟下去
    aimCol = bc; render()
    setTimeout(() => {
      if (!ctx.alive() || over) return
      aimCol = -1
      herDrop(bc, threat)
    }, MV.pick)
  }
  function herDrop(bc, threat) {
    put(bc, 2); herLast = last
    if (threat && Math.random() < 0.6) ctx.react('他差一步就連成四顆，被妳擋住了', '', ['想得美，擋住了。', '我看到了喔。'])
    turn = 1
    render()
    check()
  }
  reset()
  ctx.status = () => `四子棋 他${tally.you}勝、妳${tally.her}勝，這局下了${b.filter(Boolean).length}顆`
  ctx.say('要跟我下四子棋', '', 'start')
}
