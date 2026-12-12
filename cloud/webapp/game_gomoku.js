// ⚫ 五子棋：13×13，你執黑（先下），她執白。她會看攻守打分數下棋；「普通」會偶爾放水，「認真」不放水。
const N = 13
const css = `
.gk-top{display:flex;align-items:center;justify-content:center;gap:8px;margin-bottom:6px;flex-wrap:wrap}
.gk-seg{display:inline-flex;border:1px solid var(--border);border-radius:999px;overflow:hidden}
.gk-seg button{height:32px;padding:0 12px;border:0;background:transparent;color:var(--text-2);font-size:13px}
.gk-seg button[aria-pressed="true"]{background:var(--tint);color:var(--on-tint)}
.gk-board{--c:calc(min(100vw - 44px, 60vh, 520px) / ${N});display:grid;grid-template-columns:repeat(${N},var(--c));grid-template-rows:repeat(${N},var(--c));
  margin:0 auto;width:max-content;background:#e2b871;border-radius:10px;padding:4px;box-shadow:inset 0 0 0 1px rgba(0,0,0,.25);touch-action:manipulation}
.gk-board div{position:relative}
.gk-board div::before{content:"";position:absolute;left:0;right:0;top:50%;height:1px;background:rgba(60,35,10,.55)}
.gk-board div::after{content:"";position:absolute;top:0;bottom:0;left:50%;width:1px;background:rgba(60,35,10,.55)}
.gk-board div.l::before{left:50%}.gk-board div.r::before{right:50%}
.gk-board div.t::after{top:50%}.gk-board div.b::after{bottom:50%}
.gk-board div.star>i.dot{position:absolute;left:50%;top:50%;width:5px;height:5px;margin:-2.5px;border-radius:50%;background:rgba(60,35,10,.8);z-index:1}
.gk-board s{position:absolute;inset:7%;border-radius:50%;z-index:2;text-decoration:none}
.gk-board s.k{background:radial-gradient(circle at 35% 30%,#666,#111 70%);box-shadow:1px 2px 2px rgba(0,0,0,.4)}
.gk-board s.w{background:radial-gradient(circle at 35% 30%,#fff,#d8d8d8 75%);box-shadow:1px 2px 2px rgba(0,0,0,.35)}
.gk-board s.last::after{content:"";position:absolute;left:50%;top:50%;width:24%;height:24%;margin:-12%;border-radius:50%;background:#ff4f6d}
.gk-board s.win{outline:3px solid #ffb648;outline-offset:-1px}
.gk-board s.her{box-shadow:0 0 0 3px #ffd400,1px 2px 2px rgba(0,0,0,.35);animation:gkPulse .7s ease-in-out 3}
.gk-board s.ghost{opacity:.5;animation:gkGhost .3s ease-in-out infinite alternate;box-shadow:0 0 0 3px #ffd400}
@keyframes gkPulse{0%,100%{box-shadow:0 0 0 3px #ffd400}50%{box-shadow:0 0 0 3px #ffd400,0 0 12px 5px rgba(255,212,0,.9)}}
@keyframes gkGhost{to{opacity:.9;transform:scale(1.1)}}
.gk-tip{text-align:center;font-size:13px;color:#e0a800;min-height:18px;margin-top:4px}
`
const DIRS = [[1, 0], [0, 1], [1, 1], [1, -1]]
const STAR = new Set([[3, 3], [3, 9], [9, 3], [9, 9], [6, 6]].map(([x, y]) => y * N + x))

// 在 (x,y) 放 p 之後，這一個方向的連子數和兩端是否空著
function lineInfo(b, x, y, dx, dy, p) {
  let n = 1, open = 0
  for (const s of [1, -1]) {
    let i = 1
    while (true) {
      const X = x + dx * i * s, Y = y + dy * i * s
      if (X < 0 || Y < 0 || X >= N || Y >= N) break
      const v = b[Y * N + X]
      if (v === p) { n++; i++; continue }
      if (v === 0) open++
      break
    }
  }
  return { n, open }
}
function shape(n, open) {
  if (n >= 5) return 1e6
  if (open === 0) return 0
  if (n === 4) return open === 2 ? 5e4 : 6e3
  if (n === 3) return open === 2 ? 5e3 : 300
  if (n === 2) return open === 2 ? 200 : 20
  return open === 2 ? 10 : 2
}
function cellScore(b, x, y, p) {
  let s = 0, threes = 0, fours = 0
  for (const [dx, dy] of DIRS) {
    const { n, open } = lineInfo(b, x, y, dx, dy, p)
    s += shape(n, open)
    if (n === 4 && open >= 1) fours++
    if (n === 3 && open === 2) threes++
  }
  if (fours >= 2 || (fours && threes)) s += 3e4      // 雙四、四三
  else if (threes >= 2) s += 8e3                     // 雙三
  return s
}
function near(b, i) {
  const x = i % N, y = (i / N) | 0
  for (let dy = -2; dy <= 2; dy++) for (let dx = -2; dx <= 2; dx++) {
    const X = x + dx, Y = y + dy
    if (X >= 0 && Y >= 0 && X < N && Y < N && b[Y * N + X]) return true
  }
  return false
}
function bestMove(b, me, level) {
  const foe = me === 1 ? 2 : 1
  const cands = []
  for (let i = 0; i < N * N; i++) {
    if (b[i] || !near(b, i)) continue
    const x = i % N, y = (i / N) | 0
    const atk = cellScore(b, x, y, me), def = cellScore(b, x, y, foe)
    cands.push({ i, s: atk * 1.15 + def + Math.random() * 6, atk, def })
  }
  if (!cands.length) return { i: (N * N) >> 1 }
  cands.sort((a, b2) => b2.s - a.s)
  // 普通：沒有生死關頭時，偶爾挑第 2～3 好的
  if (level === 'easy' && cands[0].s < 4e4 && Math.random() < 0.35) return cands[Math.min(cands.length - 1, 1 + (Math.random() * 2 | 0))]
  return cands[0]
}
function five(b, i) {
  const p = b[i], x = i % N, y = (i / N) | 0
  for (const [dx, dy] of DIRS) {
    const cells = [i]
    for (const s of [1, -1]) {
      let k = 1
      while (true) {
        const X = x + dx * k * s, Y = y + dy * k * s
        if (X < 0 || Y < 0 || X >= N || Y >= N || b[Y * N + X] !== p) break
        cells.push(Y * N + X); k++
      }
    }
    if (cells.length >= 5) return cells
  }
  return null
}

export default function start(ctx) {
  const st = document.createElement('style'); st.textContent = css; ctx.root.appendChild(st)
  const top = document.createElement('div'); top.className = 'gk-top'
  top.innerHTML = `<span class="gm-score" style="margin:0"></span><span class="gk-seg" role="group" aria-label="她的程度">
    <button type="button" data-l="easy">普通</button><button type="button" data-l="hard">認真</button></span>`
  const score = top.querySelector('.gm-score')
  const board = document.createElement('div'); board.className = 'gk-board'
  const btns = document.createElement('div'); btns.className = 'gm-btns'
  const tip = document.createElement('div'); tip.className = 'gk-tip'
  ctx.root.append(top, board, tip, btns)
  let level = localStorage.getItem('gk_level') || 'easy'
  const segs = [...top.querySelectorAll('[data-l]')]
  const syncSeg = () => segs.forEach((s) => s.setAttribute('aria-pressed', String(s.dataset.l === level)))
  segs.forEach((s) => s.addEventListener('click', () => {
    if (s.dataset.l === level) return
    level = s.dataset.l; localStorage.setItem('gk_level', level); syncSeg()
    ctx.line(level === 'hard' ? '認真？你確定？下一手開始我不讓了。' : '好啦，讓你一點。')
  }))
  syncSeg()

  const cells = []
  for (let i = 0; i < N * N; i++) {
    const d = document.createElement('div')
    const x = i % N, y = (i / N) | 0
    d.className = (x === 0 ? 'l ' : x === N - 1 ? 'r ' : '') + (y === 0 ? 't ' : y === N - 1 ? 'b ' : '') + (STAR.has(i) ? 'star' : '')
    if (STAR.has(i)) d.innerHTML = '<i class="dot"></i>'
    d.dataset.i = i
    cells.push(d); board.appendChild(d)
  }
  let b, hist, over, busy, undos, moves
  const tally = { you: 0, her: 0 }
  const name = () => ctx.owner
  const put = (i, p) => {
    b[i] = p; hist.push(i); moves++
    cells.forEach((c) => c.querySelector('s.last')?.classList.remove('last', 'her'))
    const s = document.createElement('s'); s.className = (p === 1 ? 'k' : 'w') + ' last' + (p === 2 ? ' her' : '')
    tip.textContent = p === 2 ? '黃圈是她剛下的・換你' : ''
    cells[i].appendChild(s)
  }
  const unput = (i) => { b[i] = 0; cells[i].querySelector('s')?.remove() }
  const scoreText = () => { score.textContent = `你 ${tally.you}・她 ${tally.her}・第 ${Math.ceil(moves / 2) || 1} 手` }

  board.addEventListener('click', (e) => {
    const d = e.target.closest('[data-i]')
    if (!d || over || busy) return
    const i = +d.dataset.i
    if (b[i]) return
    ctx.started()
    put(i, 1)
    scoreText()
    const w = five(b, i)
    if (w) return end('win', w)
    herTurn()
  })

  let saidThreat = false
  function herTurn() {
    busy = true
    setTimeout(() => {
      if (!ctx.alive()) return
      const mv = bestMove(b, 2, level)
      // 先在那格出現半透明的棋閃一下，再真的下
      const gh = document.createElement('s'); gh.className = 'w ghost'; cells[mv.i].appendChild(gh)
      setTimeout(() => {
        gh.remove()
        if (!ctx.alive() || over) return
        herPlaced(mv)
      }, 550)
    }, 650 + Math.random() * 350)
  }
  function herPlaced(mv) {
      put(mv.i, 2)
      busy = false
      scoreText()
      const w = five(b, mv.i)
      if (w) return end('lose', w)
      if (moves >= N * N) return end('draw')
      // 關鍵時刻嘴一句：她做出活四／衝四，或擋掉你的活三以上
      if (mv.atk >= 5e4 && !saidThreat) { saidThreat = true; ctx.say('妳下出了活四，下一手就要贏了', '', ['你擋得住嗎？', '看到了沒，要贏了喔。']) }
      else if (mv.def >= 5e3 && Math.random() < 0.45) ctx.react('他想偷襲被妳擋住了', '', ['想偷襲？被我看到了。', '這裡我先拿走。', '你那幾顆太明顯了啦。', '擋。'])
      else if (moves === 20 && Math.random() < 0.6) ctx.say('下到一半，局勢膠著', '', 'tease')
  }
  function end(res, line, resign) {
    over = true
    if (line) line.forEach((k) => cells[k].querySelector('s')?.classList.add('win'))
    if (res === 'win') tally.you++
    if (res === 'lose') tally.her++
    scoreText()
    const hand = Math.ceil(moves / 2)
    const detail = `第 ${hand} 手${res === 'win' ? `被${name()}連成五子` : res === 'lose' ? (resign ? `${name()}認輸` : '妳連成五子') : '下滿平手'}，${level === 'hard' ? '認真模式' : '普通模式'}`
    ctx.finish(res, detail, res === 'win' ? `五子棋輸給${name()}了（${detail}${undos < 1 ? `，他還悔過棋` : ''}）` : res === 'lose' ? `五子棋贏了${name()}（${detail}）` : '五子棋下到平手')
    btnRow(true)
  }
  function btnRow(after) {
    btns.innerHTML = ''
    if (after) {
      const a = document.createElement('button'); a.type = 'button'; a.className = 'gm-btn pri'; a.textContent = '再一局'
      a.addEventListener('click', newGame); btns.appendChild(a)
      return
    }
    const u = document.createElement('button'); u.type = 'button'; u.className = 'gm-btn'; u.textContent = '悔棋'
    u.addEventListener('click', () => {
      if (over || busy || hist.length < 2) return
      if (undos <= 0) return ctx.line(ctx.pick(['只能悔一次，別想。', '不行，落子無悔。']))
      undos--
      unput(hist.pop()); unput(hist.pop()); moves -= 2
      const last = hist[hist.length - 1]
      if (last !== undefined) cells[last].querySelector('s')?.classList.add('last')
      scoreText()
      ctx.react('他悔棋，妳答應了', '', ['又悔棋，真拿你沒辦法。', '這次放過你，下不為例。', '……好啦，給你一次。'])
    })
    const r = document.createElement('button'); r.type = 'button'; r.className = 'gm-btn'; r.textContent = '認輸'
    r.addEventListener('click', () => { if (!over && moves > 0) end('lose', null, true) })
    btns.append(u, r)
  }
  function newGame() {
    ctx.again()
    b = new Array(N * N).fill(0); hist = []; over = false; busy = false; undos = 1; moves = 0; saidThreat = false
    cells.forEach((c) => c.querySelector('s')?.remove())
    scoreText(); btnRow(false)
  }
  newGame()
  ctx.status = () => `五子棋下了${moves || 0}手`
  ctx.say('開始下五子棋（他黑子先下，妳白子）', level === 'hard' ? '他選了認真模式' : '', 'start')
}
