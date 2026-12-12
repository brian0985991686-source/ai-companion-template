// 🗝️ 合作迷宮：你跟蔚一起撿完鑰匙，出口才會開；兩個都走到出口就過關。幽靈碰到會扣一顆共用的愛心。
// 蔚自己找最近、你沒在拿的鑰匙，會繞開幽靈（BFS，手機上算，不叫 AI）。過關時她講一句。
// 省電：一格一格走的遊戲，只跑 15 幀。
import { useCss, makeCanvas, makeOverlay, makeLoop, makeDpad, onSwipe, roomBelow, rnd, shuffle, pick } from '/arcade.js'

useCss('mz', '')

const DIRS = { up: [0, -1], down: [0, 1], left: [-1, 0], right: [1, 0] }

function carve(n) {
  // n×n 的格子（奇數），1＝牆
  const g = Array.from({ length: n }, () => Array(n).fill(1))
  const st = [[1, 1]]
  g[1][1] = 0
  while (st.length) {
    const [x, y] = st[st.length - 1]
    const nb = shuffle([[2, 0], [-2, 0], [0, 2], [0, -2]]).map(([dx, dy]) => [x + dx, y + dy, dx, dy])
      .filter(([a, b]) => a > 0 && b > 0 && a < n - 1 && b < n - 1 && g[b][a])
    if (!nb.length) { st.pop(); continue }
    const [a, b, dx, dy] = nb[0]
    g[y + dy / 2][x + dx / 2] = 0; g[b][a] = 0
    st.push([a, b])
  }
  // 多打幾個洞，路線不會只有一條（才躲得開幽靈）
  for (let k = 0; k < n * 1.2; k++) {
    const x = 1 + rnd(n - 2), y = 1 + rnd(n - 2)
    if (g[y][x] && ((g[y][x - 1] === 0 && g[y][x + 1] === 0) || (g[y - 1][x] === 0 && g[y + 1][x] === 0))) g[y][x] = 0
  }
  return g
}

function bfs(g, from, block) {
  const n = g.length, dist = new Map(), prev = new Map()
  const key = (x, y) => y * n + x
  dist.set(key(...from), 0)
  const q = [from]
  while (q.length) {
    const [x, y] = q.shift()
    for (const [dx, dy] of Object.values(DIRS)) {
      const a = x + dx, b = y + dy, k = key(a, b)
      if (g[b]?.[a] !== 0 || dist.has(k) || block?.(a, b)) continue
      dist.set(k, dist.get(key(x, y)) + 1); prev.set(k, [x, y]); q.push([a, b])
    }
  }
  return { dist: (x, y) => dist.get(key(x, y)), firstStep(to) {
    let k = key(...to); if (!prev.has(k)) return null
    let cur = to
    while (true) { const p = prev.get(key(...cur)); if (p[0] === from[0] && p[1] === from[1]) return cur; cur = p }
  } }
}

export default function start(ctx) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  const hud = document.createElement('div'); hud.className = 'ac-hud'; ui.appendChild(hud)
  const SZ = 300
  const cv = makeCanvas(ui, SZ, SZ, { maxH: roomBelow(ui, 215) })
  const ov = makeOverlay(cv.box)
  const keys = makeDpad(ui, (k) => { tryMove(k); holdT = -0.18 })
  const unSw = onSwipe(cv.cv, (d) => { if (DIRS[d]) tryMove(d) })

  let lvl = 1, g, n, cell, you, her, keysOn, ghosts, exit, hearts, over, holdT = 0, herT = 0, ghT = 0, t = 0, inv = { you: 0, her: 0 }

  function newLevel() {
    n = Math.min(21, 11 + (lvl - 1) * 2)
    g = carve(n)
    cell = SZ / n
    you = { x: 1, y: 1 }; her = { x: 1, y: 1 }
    const free = []
    for (let y = 1; y < n - 1; y++) for (let x = 1; x < n - 1; x++) if (!g[y][x] && x + y > 6) free.push([x, y])
    shuffle(free)
    exit = { x: n - 2, y: n - 2 }
    keysOn = free.filter(([x, y]) => !(x === exit.x && y === exit.y)).slice(0, 3 + lvl).map(([x, y]) => ({ x, y, got: false }))
    ghosts = free.filter(([x, y]) => x + y > n).slice(0, Math.min(4, lvl)).map(([x, y]) => ({ x, y, d: 'left' }))
    hearts = lvl === 1 ? 3 : Math.max(hearts, 2)
    over = false; t = 0; inv = { you: 0, her: 0 }
    hudText()
  }
  const left = () => keysOn.filter((k) => !k.got).length
  function hudText() {
    hud.innerHTML = `<span>第 <b>${lvl}</b> 層</span><span>🗝️ 還差 <b>${left()}</b></span><span>${'❤️'.repeat(Math.max(0, hearts))}</span>`
  }

  const open = (x, y) => g[y]?.[x] === 0
  function tryMove(d) {
    if (over || !loop.running) return
    const [dx, dy] = DIRS[d]
    if (open(you.x + dx, you.y + dy)) { you.x += dx; you.y += dy; after('you') }
  }
  function after(who) {
    const p = who === 'you' ? you : her
    for (const k of keysOn) if (!k.got && k.x === p.x && k.y === p.y) {
      k.got = true; hudText()
      if (who === 'her') ctx.react('妳在迷宮裡撿到一把鑰匙', `還差${left()}把`, ['拿到一把！', '這把是我的。', '嘿，比你快。'])
      if (!left()) ctx.line('鑰匙齊了！去出口！')
    }
    checkGhost()
    if (!left() && you.x === exit.x && you.y === exit.y && her.x === exit.x && her.y === exit.y) win()
  }
  function checkGhost() {
    for (const [who, p] of [['you', you], ['her', her]]) {
      if (inv[who] > 0) continue
      if (ghosts.some((q) => q.x === p.x && q.y === p.y)) {
        hearts--; inv[who] = 2; p.x = 1; p.y = 1; hudText()
        ctx.react(who === 'you' ? '他被幽靈抓到，扣了一顆共用的愛心' : '妳被幽靈抓到，扣了一顆共用的愛心', `剩${hearts}顆心`, [who === 'you' ? pick(['小心幽靈啦！', '笨蛋，被抓到了吧。']) : pick(['嗚……被抓了。', '剛剛那隻偷襲我！'])], { prio: true })
        if (hearts <= 0) lose()
      }
    }
  }

  // 蔚：撿最近、你比較遠的鑰匙；鑰匙齊了就去出口；離幽靈太近就換條路
  function herStep() {
    const danger = (a, b) => ghosts.some((q) => Math.abs(q.x - a) + Math.abs(q.y - b) <= (inv.her > 0 ? 0 : 1))
    let target
    if (!left()) target = exit
    else {
      const mine = bfs(g, [her.x, her.y]), yours = bfs(g, [you.x, you.y])
      let best = null, bd = 1e9
      for (const k of keysOn) {
        if (k.got) continue
        const dh = mine.dist(k.x, k.y) ?? 999, dy = yours.dist(k.x, k.y) ?? 999
        const sc = dy < dh - 1 ? dh + 20 : dh          // 你明顯比較近的鑰匙：她讓給你
        if (sc < bd) { bd = sc; best = k }
      }
      target = best
    }
    if (!target) return
    if (her.x === target.x && her.y === target.y) return
    let path = bfs(g, [her.x, her.y], (a, b) => danger(a, b))
    let nx = path.firstStep([target.x, target.y])
    if (!nx) { path = bfs(g, [her.x, her.y]); nx = path.firstStep([target.x, target.y]) }
    if (!nx || (danger(nx[0], nx[1]) && Math.random() < 0.8)) return
    her.x = nx[0]; her.y = nx[1]; after('her')
  }
  function ghostStep() {
    for (const q of ghosts) {
      const opts = Object.entries(DIRS).filter(([, [dx, dy]]) => open(q.x + dx, q.y + dy))
      // 不回頭（除非死路），偶爾追近的人
      const back = { up: 'down', down: 'up', left: 'right', right: 'left' }[q.d]
      let cand = opts.filter(([d]) => d !== back)
      if (!cand.length) cand = opts
      let ch = pick(cand)
      if (Math.random() < 0.35) {
        const tgt = Math.abs(you.x - q.x) + Math.abs(you.y - q.y) < Math.abs(her.x - q.x) + Math.abs(her.y - q.y) ? you : her
        cand.sort((a, b) => (Math.abs(q.x + a[1][0] - tgt.x) + Math.abs(q.y + a[1][1] - tgt.y)) - (Math.abs(q.x + b[1][0] - tgt.x) + Math.abs(q.y + b[1][1] - tgt.y)))
        ch = cand[0]
      }
      if (ch) { q.d = ch[0]; q.x += ch[1][0]; q.y += ch[1][1] }
    }
    checkGhost()
  }

  function update(dt) {
    if (over) return
    t += dt
    inv.you = Math.max(0, inv.you - dt); inv.her = Math.max(0, inv.her - dt)
    for (const d of ['up', 'down', 'left', 'right']) if (keys.held === d) { holdT += dt; if (holdT > 0.14) { holdT = 0; tryMove(d) } }
    herT += dt; if (herT > 0.26) { herT = 0; herStep() }
    ghT += dt; if (ghT > Math.max(0.32, 0.55 - lvl * 0.04)) { ghT = 0; ghostStep() }
  }
  function draw() {
    const c = cv.g
    c.fillStyle = '#0d1626'; c.fillRect(0, 0, SZ, SZ)
    c.fillStyle = '#2b3d5c'
    for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) if (g[y][x]) c.fillRect(x * cell, y * cell, cell + 0.5, cell + 0.5)
    const ctr = (p) => [p.x * cell + cell / 2, p.y * cell + cell / 2]
    // 出口
    c.fillStyle = left() ? '#555' : '#6fcf97'
    c.fillRect(exit.x * cell + 2, exit.y * cell + 2, cell - 4, cell - 4)
    c.font = `${cell * 0.7}px sans-serif`; c.textAlign = 'center'; c.textBaseline = 'middle'
    c.fillText(left() ? '🔒' : '🚪', ...ctr(exit))
    for (const k of keysOn) if (!k.got) c.fillText('🗝️', ...ctr(k))
    for (const q of ghosts) c.fillText('👻', ...ctr(q))
    const blink = (who) => inv[who] > 0 && Math.floor(t * 8) % 2
    if (!blink('her')) { c.fillStyle = '#ff8fc0'; c.beginPath(); c.arc(...ctr(her), cell * 0.36, 0, 7); c.fill(); c.fillStyle = '#fff'; c.font = `bold ${cell * 0.42}px sans-serif`; c.fillText('蔚', ...ctr(her)) }
    if (!blink('you')) { c.fillStyle = '#4da3ff'; c.beginPath(); c.arc(...ctr(you), cell * 0.36, 0, 7); c.fill(); c.fillStyle = '#fff'; c.font = `bold ${cell * 0.42}px sans-serif`; c.fillText('你', ...ctr(you)) }
  }
  const loop = makeLoop({ fps: 15, update, draw, onAutoPause: () => ov.show('<b>暫停中</b>', [['繼續', go]]) })
  function go() { ov.hide(); loop.start() }

  function win() {
    over = true; loop.pause()
    ctx.finish('end', `合作迷宮第${lvl}層一起逃出去了，剩${hearts}顆心`, `跟${ctx.owner}合作逃出迷宮第${lvl}層`, ['出來了！我們很強嘛。', '下一層也交給我。', '你剛剛差點被抓，我有看到喔。'])
    ov.show(`<b>🎉 第 ${lvl} 層逃出來了！</b><span>${Math.floor(t)} 秒・剩 ${hearts} 顆心</span>`, [['下一層', () => { ctx.again(); lvl++; newLevel(); draw(); go() }]])
  }
  function lose() {
    over = true; loop.pause()
    ctx.finish('end', `合作迷宮在第${lvl}層愛心用完了`, `跟${ctx.owner}在迷宮第${lvl}層被幽靈抓光愛心`, ['都是幽靈太多了啦。', '再一次，這次你跟緊我。'])
    ov.show(`<b>愛心用完了…</b><span>到第 ${lvl} 層</span>`, [['從第一層重來', () => { ctx.again(); lvl = 1; newLevel(); draw(); go() }]])
  }

  newLevel(); draw()
  ov.show('<b>合作迷宮</b><span>一起撿完 🗝️，出口才會開。<br>兩個都走到 🚪 才算過關。<br>👻 碰到會扣共用的愛心。<br>滑畫面或用下面的搖桿走。</span>', [['開始', () => { ctx.started(); go() }]])
  ctx.status = () => `迷宮第${lvl}層，鑰匙還差${left()}把，剩${hearts}顆心`
  ctx.say('要跟我一起逃出迷宮', '合作遊戲，一起撿鑰匙躲幽靈', ['鑰匙我負責拿，你別被抓就好。', '跟緊喔，迷路我不管你。'])
  return () => { loop.destroy(); keys.destroy(); cv.destroy(); unSw() }
}
