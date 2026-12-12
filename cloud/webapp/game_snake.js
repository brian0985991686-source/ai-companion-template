// 🐍 貪吃蛇：自己玩衝紀錄，或跟蔚的蛇在同一張地圖搶食物（90 秒，誰長誰贏，撞到就輸）。
// 她的蛇用 BFS 找食物、找不到就往空間最大的方向（規則算的，不叫 AI）。結束時她講一句。
// 省電：一格一格走，只跑 15 幀。
import { useCss, makeCanvas, makeOverlay, makeLoop, makeDpad, makeSeg, onSwipe, roomBelow, rnd, pick, best } from '/arcade.js'

useCss('sn', '')
const N = 20, SZ = 300, C = SZ / N
const D = { up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0] }
const OPP = { up: 'down', down: 'up', left: 'right', right: 'left' }

export default function start(ctx) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  let mode = 'vs'
  makeSeg(ui, [['vs', '⚔️ 跟她搶'], ['solo', '🐍 自己玩']], mode, (v) => { mode = v; if (!loop.running) { reset(); draw() } })
  const hud = document.createElement('div'); hud.className = 'ac-hud'; ui.appendChild(hud)
  const cv = makeCanvas(ui, SZ, SZ, { maxH: roomBelow(ui, 215) })
  const ov = makeOverlay(cv.box)
  const keys = makeDpad(ui, (k) => turn(k))
  const unSw = onSwipe(cv.cv, (d) => { if (D[d]) turn(d) }, 16)

  let you, her, food, t, acc, over, queue
  function reset() {
    you = { body: [[4, 10], [3, 10], [2, 10]], dir: 'right', alive: true, grow: 0 }
    her = mode === 'vs' ? { body: [[15, 9], [16, 9], [17, 9]], dir: 'left', alive: true, grow: 0 } : null
    queue = []
    food = []
    for (let i = 0; i < (mode === 'vs' ? 3 : 1); i++) addFood()
    t = mode === 'vs' ? 90 : 0; acc = 0; over = false
    hudText()
  }
  const occupied = (x, y) => [you, her].some((s) => s?.alive && s.body.some(([a, b]) => a === x && b === y))
  function addFood() {
    for (let k = 0; k < 200; k++) {
      const x = rnd(N), y = rnd(N)
      if (!occupied(x, y) && !food.some(([a, b]) => a === x && b === y)) { food.push([x, y]); return }
    }
  }
  function turn(d) {
    const last = queue.length ? queue[queue.length - 1] : you.dir
    if (d === last || d === OPP[last] || queue.length > 2) return
    queue.push(d)
  }
  function hudText() {
    hud.innerHTML = mode === 'vs'
      ? `<span>⏱ <b>${Math.ceil(t)}</b></span><span>你 <b>${you.body.length}</b> 節</span><span>蔚 <b>${her?.body.length || 0}</b> 節</span>`
      : `<span>長度 <b>${you.body.length}</b></span><span>最高 <b>${best('snake')}</b></span>`
  }

  // 她：先找最近的食物（不穿過任何蛇身）；走過去之後還有足夠空間才走，不然選空間最大的方向
  function space(x, y, blocked) {
    const seen = new Set([x + ',' + y]), q = [[x, y]]
    while (q.length && seen.size < 120) {
      const [a, b] = q.pop()
      for (const [dx, dy] of Object.values(D)) {
        const nx = a + dx, ny = b + dy, k = nx + ',' + ny
        if (nx < 0 || ny < 0 || nx >= N || ny >= N || seen.has(k) || blocked(nx, ny)) continue
        seen.add(k); q.push([nx, ny])
      }
    }
    return seen.size
  }
  function herThink() {
    const [hx, hy] = her.body[0]
    const tails = new Set([you, her].filter((s) => s?.alive).map((s) => s.body[s.body.length - 1].join(',')))
    const blocked = (x, y) => occupied(x, y) && !tails.has(x + ',' + y)
    // 你的頭下一步可能到的格子也避開
    const yh = you.body[0]
    const near = (x, y) => you.alive && Math.abs(x - yh[0]) + Math.abs(y - yh[1]) === 1
    const opts = Object.entries(D).filter(([d, [dx, dy]]) => {
      const x = hx + dx, y = hy + dy
      return d !== OPP[her.dir] && x >= 0 && y >= 0 && x < N && y < N && !blocked(x, y)
    })
    if (!opts.length) return
    // BFS 到食物
    const prev = new Map([[hx + ',' + hy, null]]), q = [[hx, hy]]
    let goal = null
    while (q.length && !goal) {
      const [a, b] = q.shift()
      for (const [dx, dy] of Object.values(D)) {
        const x = a + dx, y = b + dy, k = x + ',' + y
        if (x < 0 || y < 0 || x >= N || y >= N || prev.has(k) || blocked(x, y)) continue
        prev.set(k, [a, b]); q.push([x, y])
        if (food.some(([fx, fy]) => fx === x && fy === y)) { goal = [x, y]; break }
      }
    }
    let first = null
    if (goal) { let cur = goal; while (true) { const p = prev.get(cur.join(',')); if (p[0] === hx && p[1] === hy) { first = cur; break } cur = p } }
    const len = her.body.length
    let choice = null
    if (first) {
      const d = opts.find(([, [dx, dy]]) => hx + dx === first[0] && hy + dy === first[1])
      if (d && space(first[0], first[1], blocked) > len + 2 && !(near(first[0], first[1]) && Math.random() < 0.7)) choice = d[0]
    }
    if (!choice) {
      let bs = -1
      for (const [d, [dx, dy]] of opts) {
        const s = space(hx + dx, hy + dy, blocked) - (near(hx + dx, hy + dy) ? 30 : 0)
        if (s > bs) { bs = s; choice = d }
      }
    }
    // 偶爾發呆（不然太強）
    if (Math.random() < 0.03 && opts.length > 1) choice = pick(opts)[0]
    her.dir = choice
  }

  function moveSnake(s) {
    const [hx, hy] = s.body[0], [dx, dy] = D[s.dir]
    s.next = [hx + dx, hy + dy]
  }
  function tick() {
    if (queue.length) you.dir = queue.shift()
    if (her?.alive) herThink()
    for (const s of [you, her]) if (s?.alive) moveSnake(s)
    // 撞牆、撞身體、頭對頭
    for (const s of [you, her]) {
      if (!s?.alive) continue
      const [x, y] = s.next
      const hit = x < 0 || y < 0 || x >= N || y >= N || [you, her].some((o) => o?.alive && o.body.slice(0, o === s ? -1 : undefined).some(([a, b]) => a === x && b === y))
      s.dead = hit
    }
    if (her?.alive && you.next[0] === her.next[0] && you.next[1] === her.next[1]) { you.dead = true; her.dead = true }
    for (const s of [you, her]) {
      if (!s?.alive) continue
      if (s.dead) { s.alive = false; continue }
      s.body.unshift(s.next)
      const fi = food.findIndex(([a, b]) => a === s.next[0] && b === s.next[1])
      if (fi >= 0) { food.splice(fi, 1); s.grow += 1; addFood(); if (s === her && Math.random() < 0.5) ctx.react('妳的蛇吃到食物變長了', `妳${her.body.length}節、他${you.body.length}節`, ['好吃。', '這顆是我的。', '嘿嘿，又長了。']) }
      if (s.grow > 0) s.grow--; else s.body.pop()
    }
    hudText()
    if (!you.alive || (her && !her.alive)) end()
  }
  function update(dt) {
    if (over) return
    if (mode === 'vs') { t -= dt; if (t <= 0) { t = 0; return end() } }
    acc += dt
    const spd = mode === 'solo' ? Math.max(0.075, 0.14 - you.body.length * 0.002) : 0.12
    if (acc >= spd) { acc = 0; tick() }
  }
  function draw() {
    const g = cv.g
    g.fillStyle = '#0f1a2b'; g.fillRect(0, 0, SZ, SZ)
    g.fillStyle = 'rgba(255,255,255,.03)'
    for (let i = 0; i < N; i++) for (let j = (i % 2); j < N; j += 2) g.fillRect(i * C, j * C, C, C)
    g.fillStyle = '#ff5d73'
    for (const [x, y] of food) { g.beginPath(); g.arc(x * C + C / 2, y * C + C / 2, C * 0.38, 0, 7); g.fill() }
    for (const [s, col, head] of [[her, '#ff8fc0', '#ff5fa8'], [you, '#5bb8ff', '#1f8bff']]) {
      if (!s) continue
      g.globalAlpha = s.alive ? 1 : 0.35
      s.body.forEach(([x, y], i) => { g.fillStyle = i ? col : head; g.fillRect(x * C + 1, y * C + 1, C - 2, C - 2) })
      g.globalAlpha = 1
    }
  }
  const loop = makeLoop({ fps: 15, update, draw, onAutoPause: () => ov.show('<b>暫停中</b>', [['繼續', go]]) })
  function go() { ov.hide(); loop.start() }

  function end() {
    if (over) return
    over = true; loop.pause(); draw()
    if (mode === 'solo') {
      const b = best('snake', you.body.length)
      ctx.finish('end', `貪吃蛇長到${you.body.length}節（最高${b}）`, `${ctx.owner}自己玩貪吃蛇長到${you.body.length}節`, ['才這樣？我可以更長。', '撞牆了吧，笨蛋。'])
      ov.show(`<b>撞到了！</b><span>長度 ${you.body.length}・最高 ${b}</span>`, [['再一次', again]])
      return
    }
    let res
    if (!you.alive && her.alive) res = 'lose'
    else if (you.alive && !her.alive) res = 'win'
    else res = you.body.length > her.body.length ? 'win' : you.body.length < her.body.length ? 'lose' : 'draw'
    const why = !you.alive && !her.alive ? '兩條都撞了' : !you.alive ? '你撞到了' : !her.alive ? '蔚撞到了' : '時間到'
    ctx.finish(res, `貪吃蛇${why}，${ctx.owner}${you.body.length}節：妳${her.body.length}節`)
    ov.show(`<b>${res === 'win' ? '你贏了！' : res === 'lose' ? '她贏了！' : '平手'}</b><span>${why}<br>你 ${you.body.length} 節・蔚 ${her.body.length} 節</span>`, [['再一次', again]])
  }
  function again() { ctx.again(); reset(); go() }

  reset(); draw()
  ov.show('<b>貪吃蛇</b><span>滑畫面或用下面的搖桿轉彎。<br>跟她搶：90 秒，撞到就輸，時間到比長度。</span>', [['開始', () => { ctx.started(); go() }]])
  ctx.status = () => mode === 'vs' ? `剩${Math.ceil(t)}秒，他的蛇${you.body.length}節、妳的蛇${her?.body.length}節` : `他的蛇${you.body.length}節`
  ctx.say('要玩貪吃蛇', '', 'start')
  return () => { loop.destroy(); keys.destroy(); cv.destroy(); unSw() }
}
