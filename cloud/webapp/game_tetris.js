// 🟦 方塊消除：消行衝分數。蔚在旁邊看，一次消四行、快堆滿時會講話（內建台詞）；結束時講一句（1 次 AI）。
// 操作：搖桿＋按鈕，或在方塊區：點一下＝轉、左右滑＝移動、往下滑＝直接落下。
// 省電：30 幀，畫面只有方塊在動。
import { useCss, makeCanvas, makeOverlay, makeLoop, makeStick, onSwipe, roomBelow, shuffle, pick, best } from '/arcade.js'

useCss('tt', `.tt-wrap{display:flex;gap:8px;align-items:flex-start;justify-content:center}
.tt-side{width:64px;font-size:12px;color:var(--text-2);text-align:center}
.tt-side canvas{width:64px;height:64px;background:#0d1626;border-radius:10px;margin-top:4px}
.tt-side b{display:block;font-size:17px;color:var(--text);margin-bottom:8px}
`)

const COLS = 10, ROWS = 20, CS = 15
const SHAPES = {
  I: [[0, 1], [1, 1], [2, 1], [3, 1]], O: [[1, 0], [2, 0], [1, 1], [2, 1]], T: [[1, 0], [0, 1], [1, 1], [2, 1]],
  S: [[1, 0], [2, 0], [0, 1], [1, 1]], Z: [[0, 0], [1, 0], [1, 1], [2, 1]], J: [[0, 0], [0, 1], [1, 1], [2, 1]], L: [[2, 0], [0, 1], [1, 1], [2, 1]],
}
const COL = { I: '#4dd0e1', O: '#ffd54f', T: '#ba68c8', S: '#81c784', Z: '#e57373', J: '#64b5f6', L: '#ffb74d' }
const rot = (cells, k, size) => cells.map(([x, y]) => { for (let i = 0; i < k; i++) [x, y] = [size - 1 - y, x]; return [x, y] })

export default function start(ctx) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  const hud = document.createElement('div'); hud.className = 'ac-hud'; ui.appendChild(hud)
  const wrap = document.createElement('div'); wrap.className = 'tt-wrap'; ui.appendChild(wrap)
  const main = document.createElement('div'); main.style.flex = '0 1 auto'; main.style.width = '230px'; wrap.appendChild(main)
  const side = document.createElement('div'); side.className = 'tt-side'; wrap.appendChild(side)
  side.innerHTML = '下一個<canvas width="128" height="128"></canvas><br><br>分數<b class="sc">0</b>行數<b class="ln">0</b>最高<b class="bs">0</b>'
  const nextG = side.querySelector('canvas').getContext('2d')
  const W = COLS * CS, H = ROWS * CS
  const cv = makeCanvas(main, W, H, { maxH: roomBelow(ui, 200), maxW: 230 })
  const ov = makeOverlay(cv.box)
  // 搖桿：左右移動、往下推＝加速、往上推＝轉；右邊 ⟳ 轉、⤓ 直接落到底
  const keys = makeStick(ui, { axes: '4', buttons: { b: ['⟳'], a: ['⤓'] }, onPress: (k) => press(k) })
  keys.el.classList.add('tt-pad')
  const unSw = onSwipe(cv.cv, (d) => { if (d === 'tap') press('b'); else if (d === 'left') press('left'); else if (d === 'right') press('right'); else if (d === 'down') press('a') }, 18)

  let board, cur, nextK, bag, score, lines, level, dropT, over, holdT, warned
  const newBoard = () => Array.from({ length: ROWS }, () => Array(COLS).fill(null))
  function takeNext() { if (!bag.length) bag = shuffle(Object.keys(SHAPES)); return bag.pop() }
  function spawn() {
    const k = nextK; nextK = takeNext()
    cur = { k, r: 0, x: 3, y: k === 'I' ? -1 : 0 }
    if (collide(cur)) end()
    drawNext()
  }
  const cells = (p) => (p.k === 'O' ? SHAPES.O : rot(SHAPES[p.k], p.r, p.k === 'I' ? 4 : 3)).map(([x, y]) => [x + p.x, y + p.y])
  const collide = (p) => cells(p).some(([x, y]) => x < 0 || x >= COLS || y >= ROWS || (y >= 0 && board[y][x]))
  function tryMove(dx, dy, dr = 0) {
    const p = { ...cur, x: cur.x + dx, y: cur.y + dy, r: (cur.r + dr + 4) % 4 }
    if (!collide(p)) { cur = p; return true }
    if (dr) for (const k of [-1, 1, -2, 2]) { const q = { ...p, x: p.x + k }; if (!collide(q)) { cur = q; return true } }
    return false
  }
  function lock() {
    for (const [x, y] of cells(cur)) { if (y < 0) return end(); board[y][x] = cur.k }
    let n = 0
    for (let y = ROWS - 1; y >= 0; y--) if (board[y].every(Boolean)) { board.splice(y, 1); board.unshift(Array(COLS).fill(null)); n++; y++ }
    if (n) {
      lines += n; score += [0, 100, 300, 500, 800][n] * level; level = 1 + Math.floor(lines / 10)
      if (n === 4) ctx.react('他一次消了四行', `${score}分`, ['四行！……還行啦。', '哇，你剛剛那個有點帥。', '運氣好而已。'], { prio: true })
    }
    const top = board.findIndex((row) => row.some(Boolean))
    if (top >= 0 && top < 5 && !warned) { warned = true; ctx.react('他方塊堆太高快滿了', '', ['快滿了快滿了！', '你堆太高了啦！'], { prio: true }) }
    if (top > 8) warned = false
    hudText(); spawn()
  }
  function press(k) {
    if (over || !loop.running) return
    if (k === 'left') tryMove(-1, 0)
    if (k === 'right') tryMove(1, 0)
    if (k === 'down') { if (!tryMove(0, 1)) lock(); else score += 1 }
    if (k === 'b' || k === 'up') tryMove(0, 0, 1)
    if (k === 'a') { let d = 0; while (tryMove(0, 1)) d++; score += d * 2; lock() }
    holdT = -0.17
    draw()
  }
  function hudText() {
    side.querySelector('.sc').textContent = score
    side.querySelector('.ln').textContent = lines
    side.querySelector('.bs').textContent = best('tetris')
    hud.innerHTML = `<span>等級 <b>${level}</b></span><span>點＝轉　滑＝移動　下滑＝落下</span>`
  }
  function drawNext() {
    nextG.fillStyle = '#0d1626'; nextG.fillRect(0, 0, 128, 128)
    nextG.fillStyle = COL[nextK]
    for (const [x, y] of SHAPES[nextK]) nextG.fillRect(16 + x * 24, 34 + y * 24, 22, 22)
  }
  function update(dt) {
    if (over) return
    holdT += dt
    if (holdT > 0.07) { holdT = 0; if (keys.left) tryMove(-1, 0); if (keys.right) tryMove(1, 0); if (keys.down) { if (!tryMove(0, 1)) lock() } }
    dropT += dt
    if (dropT > Math.max(0.08, 0.8 - (level - 1) * 0.07)) { dropT = 0; if (!tryMove(0, 1)) lock() }
  }
  function cellRect(g, x, y, c) { g.fillStyle = c; g.fillRect(x * CS + 0.5, y * CS + 0.5, CS - 1, CS - 1); g.fillStyle = 'rgba(255,255,255,.18)'; g.fillRect(x * CS + 1, y * CS + 1, CS - 2, 2) }
  function draw() {
    const g = cv.g
    g.fillStyle = '#0d1626'; g.fillRect(0, 0, W, H)
    g.fillStyle = 'rgba(255,255,255,.04)'
    for (let x = 1; x < COLS; x++) g.fillRect(x * CS, 0, 0.5, H)
    for (let y = 0; y < ROWS; y++) for (let x = 0; x < COLS; x++) if (board[y][x]) cellRect(g, x, y, COL[board[y][x]])
    if (cur && !over) {
      // 影子
      let gy = 0; while (!collide({ ...cur, y: cur.y + gy + 1 })) gy++
      g.globalAlpha = 0.22; for (const [x, y] of cells({ ...cur, y: cur.y + gy })) if (y >= 0) cellRect(g, x, y, COL[cur.k])
      g.globalAlpha = 1; for (const [x, y] of cells(cur)) if (y >= 0) cellRect(g, x, y, COL[cur.k])
    }
  }
  const loop = makeLoop({ fps: 30, update, draw, onAutoPause: () => ov.show('<b>暫停中</b>', [['繼續', go]]) })
  function go() { ov.hide(); loop.start() }

  function end() {
    if (over) return
    over = true; loop.pause()
    const b = best('tetris', score); hudText()
    ctx.finish('end', `方塊消除${score}分、消了${lines}行（最高${b}）`, `看${ctx.owner}玩方塊消除拿了${score}分`, ['堆滿了吧，換我來可能比較好。', '還不錯啦……一點點。'])
    ov.show(`<b>堆滿了！</b><span>${score} 分・${lines} 行<br>最高 ${b}</span>`, [['再一次', () => { ctx.again(); reset(); go() }]])
  }
  function reset() { board = newBoard(); bag = []; nextK = takeNext(); score = 0; lines = 0; level = 1; dropT = 0; over = false; holdT = 0; warned = false; spawn(); hudText() }

  reset(); draw()
  ov.show('<b>方塊消除</b><span>點方塊區＝轉、左右滑＝移動、往下滑＝直接落下。<br>也可以用下面的搖桿（往上推＝轉）和按鈕。</span>', [['開始', () => { ctx.started(); go() }]])
  ctx.status = () => `他${score}分、消了${lines}行、等級${level}`
  ctx.say('要玩方塊消除給妳看', '', ['我在旁邊看，不准亂放。', '來，讓我看看你多厲害。'])
  return () => { loop.destroy(); keys.destroy(); cv.destroy(); unSw() }
}
