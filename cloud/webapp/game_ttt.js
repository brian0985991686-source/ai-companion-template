// ⭕ 井字棋：你是 ✕，她是 ○。她用 minimax，但偶爾會失誤（不然你永遠贏不了）。
const css = `
.tt-board button.her{box-shadow:inset 0 0 0 3px #ffd400;animation:ttPulse .7s ease-in-out 3}
@keyframes ttPulse{50%{box-shadow:inset 0 0 0 3px #ffd400,0 0 12px 4px rgba(255,212,0,.85)}}
.tt-board{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;width:min(82vw,320px);margin:6px auto 0}
.tt-board button{aspect-ratio:1;border-radius:16px;border:1px solid var(--border);background:var(--surface-2);font-size:44px;font-weight:800;color:var(--text)}
.tt-board button.x{color:var(--tint)}
.tt-board button.o{color:var(--pink)}
.tt-board button.win{background:rgba(255,182,72,.28)}
`
const LINES = [[0, 1, 2], [3, 4, 5], [6, 7, 8], [0, 3, 6], [1, 4, 7], [2, 5, 8], [0, 4, 8], [2, 4, 6]]
const winner = (b) => {
  for (const l of LINES) if (b[l[0]] && b[l[0]] === b[l[1]] && b[l[0]] === b[l[2]]) return { p: b[l[0]], line: l }
  return b.every(Boolean) ? { p: 'draw' } : null
}
function minimax(b, me, turn) {
  const w = winner(b)
  if (w) return { s: w.p === 'draw' ? 0 : w.p === me ? 10 : -10 }
  let best = { s: turn === me ? -99 : 99, i: -1 }
  for (let i = 0; i < 9; i++) {
    if (b[i]) continue
    b[i] = turn
    const r = minimax(b, me, turn === 'o' ? 'x' : 'o')
    b[i] = ''
    const s = r.s * 0.9
    if (turn === me ? s > best.s : s < best.s) best = { s, i }
  }
  return best
}

export default function start(ctx) {
  const st = document.createElement('style'); st.textContent = css; ctx.root.appendChild(st)
  const score = document.createElement('div'); score.className = 'gm-score'
  const board = document.createElement('div'); board.className = 'tt-board'
  const btns = document.createElement('div'); btns.className = 'gm-btns'
  ctx.root.append(score, board, btns)
  let b, busy, over, youFirst = true, herLast = -1
  const tally = { you: 0, her: 0, draw: 0 }
  const cells = []
  for (let i = 0; i < 9; i++) {
    const c = document.createElement('button'); c.type = 'button'; c.setAttribute('aria-label', `第 ${i + 1} 格`)
    c.addEventListener('click', () => play(i))
    cells.push(c); board.appendChild(c)
  }
  const draw = (w) => {
    b.forEach((v, i) => {
      cells[i].textContent = v === 'x' ? '✕' : v === 'o' ? '○' : ''
      cells[i].className = (v || '') + (w?.line?.includes(i) ? ' win' : '') + (i === herLast ? ' her' : '')
    })
    score.textContent = `你 ${tally.you}・她 ${tally.her}・平手 ${tally.draw}`
  }
  const end = (w) => {
    over = true
    draw(w)
    if (w.p === 'x') { tally.you++; ctx.finish('win', `${ctx.owner}${tally.you}：妳${tally.her}`) }
    else if (w.p === 'o') { tally.her++; ctx.finish('lose', `${ctx.owner}${tally.you}：妳${tally.her}`) }
    else { tally.draw++; ctx.finish('draw', '井字棋平手') }
    draw(w)
    btns.innerHTML = ''
    const again = document.createElement('button'); again.type = 'button'; again.className = 'gm-btn pri'; again.textContent = '再一局'
    again.addEventListener('click', newGame)
    btns.appendChild(again)
  }
  const herMove = () => {
    busy = true
    setTimeout(() => {
      if (!ctx.alive()) return
      const empty = b.map((v, i) => (v ? -1 : i)).filter((i) => i >= 0)
      let i
      if (Math.random() < 0.22) i = empty[Math.floor(Math.random() * empty.length)]   // 偶爾失誤
      else i = minimax(b, 'o', 'o').i
      // 擋到你快連線的那一格：嘴一句
      const blocked = LINES.some((l) => l.includes(i) && l.filter((k) => b[k] === 'x').length === 2)
      b[i] = 'o'; herLast = i
      busy = false
      const w = winner(b)
      if (w) return end(w)
      draw()
      if (blocked && Math.random() < 0.6) ctx.react('他想連線被妳擋住了', '', ['想得美。', '我看到了喔。', '這裡？不給你。', '笨蛋，太明顯了。'])
    }, 700 + Math.random() * 400)
  }
  function play(i) {
    if (over || busy || b[i]) return
    ctx.started()
    b[i] = 'x'; herLast = -1
    const w = winner(b)
    if (w) return end(w)
    draw()
    herMove()
  }
  function newGame() {
    ctx.again()
    b = Array(9).fill(''); over = false; busy = false; herLast = -1
    btns.innerHTML = ''
    draw()
    youFirst = !youFirst
    if (!youFirst) { ctx.line(ctx.pick(['這局我先。', '換我先下。'])); herMove() }
  }
  youFirst = false
  newGame()
  ctx.say('開始玩井字棋（他是叉，妳是圈）', '', 'start')
}
