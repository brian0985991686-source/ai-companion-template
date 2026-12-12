// 🔥💧 冰火雙人：關卡和物理（純計算，不碰畫面；game_firewater.js 負責畫和操控）
// 地圖 20×15 格，每格 16 點。共 20 關（第 6～20 關是原創關卡，都用「兩個角色都讓她操控」跑過模擬能過關）。
//   #  牆　　L 岩漿（火能踩、水會死）　W 水池（水能踩、火會死）　G 毒液（兩個都會死）
//   f  火的起點　w 水的起點　F 火的門　B 水的門（門畫在這格和上面一格）
//   r  紅寶石（火拿）　b 藍寶石（水拿）
//   1 2 踏板（有人站著才開）→ 對應的閘門 x y　　3 拉桿（碰一下就永遠開）→ 閘門 z
// 另一個角色由蔚操控（下面的 brain），不用寫死路線。

export const T = 16, COLS = 20, ROWS = 15
const G = 900, JUMP = 320, SPEED = 80, MAXV = 420
const CW = 10, CH = 14

// 關卡地圖不放在這裡：每一關是 webapp/fw_lv01.json～fw_lv20.json，要玩那一關才下載（不存進快取），
// 過關或換關之後就丟掉，手機上不會一直留著。這裡只留關卡名字給「選關」用。
export const LEVELS = ['熱身', '踏板', '拉桿', '分頭走', '一起出去', '階梯', '交換', '毒池', '捷徑', '接力', '上下層', '高處的拉桿', '冰火交錯', '三道門', '最後的塔', '毒液階梯', '換邊', '反方向的捷徑', '交換二', '大結局'].map((name) => ({ name }))

// 下載一關（不存快取）。失敗會丟錯誤，畫面上會顯示「下載失敗，再試一次」。
export async function loadLevel(i) {
  const n = String(i + 1).padStart(2, '0')
  const r = await fetch(`/fw_lv${n}.json`, { cache: 'no-store' })
  if (!r.ok) throw new Error('HTTP ' + r.status)
  const lv = await r.json()
  if (!Array.isArray(lv.map) || lv.map.length < 2) throw new Error('關卡格式不對')
  return lv
}

const SOLID = new Set(['#', 'L', 'W', 'G'])

export function parse(lv) {
  const g = lv.map.map((row) => row.padEnd(COLS, '#').slice(0, COLS).split(''))
  while (g.length < ROWS) g.push(Array(COLS).fill('#'))
  const out = { grid: g, gems: [], doors: {}, plates: [], levers: [], spawn: {} }
  for (let r = 0; r < ROWS; r++) for (let c = 0; c < COLS; c++) {
    const ch = g[r][c]
    if (ch === 'f' || ch === 'w') { out.spawn[ch] = { c, r }; g[r][c] = '.' }
    else if (ch === 'r' || ch === 'b') { out.gems.push({ c, r, k: ch === 'r' ? 'fire' : 'water', got: false }); g[r][c] = '.' }
    else if (ch === 'F' || ch === 'B') { out.doors[ch === 'F' ? 'fire' : 'water'] = { c, r }; g[r][c] = '.' }
    else if (ch === '1' || ch === '2') { out.plates.push({ c, r, id: +ch }); g[r][c] = '.' }
    else if (ch === '3') { out.levers.push({ c, r, id: 3 }); g[r][c] = '.' }
  }
  return out
}

function hero(kind, sp) {
  return { kind, x: sp.c * T + (T - CW) / 2, y: (sp.r + 1) * T - CH, vx: 0, vy: 0, ground: false, w: CW, h: CH, alive: true, face: 1, atDoor: false, gems: 0 }
}

export function newState(i, lv) {
  const p = parse(lv)
  return {
    li: i, lv, ...p, fire: hero('fire', p.spawn.f), water: hero('water', p.spawn.w),
    plate: { 1: false, 2: false }, lever: { 3: false }, t: 0, dead: null, clear: false, events: [],
  }
}

const GATE = { x: (s) => s.plate[1], y: (s) => s.plate[2], z: (s) => s.lever[3] }
export function solidAt(s, c, r) {
  if (c < 0 || c >= COLS || r < 0 || r >= ROWS) return true
  const ch = s.grid[r][c]
  if (SOLID.has(ch)) return true
  if (GATE[ch]) return !GATE[ch](s)
  return false
}
function hits(s, h) {
  const c0 = Math.floor(h.x / T), c1 = Math.floor((h.x + h.w - 0.01) / T)
  const r0 = Math.floor(h.y / T), r1 = Math.floor((h.y + h.h - 0.01) / T)
  for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) if (solidAt(s, c, r)) return { c, r }
  return null
}

function move(s, h, inp, dt) {
  h.vx = ((inp.r ? 1 : 0) - (inp.l ? 1 : 0)) * SPEED
  if (h.vx) h.face = Math.sign(h.vx)
  if (inp.j && h.ground) { h.vy = -JUMP; h.ground = false; s.events.push({ e: 'jump', who: h.kind }) }
  h.vy = Math.min(MAXV, h.vy + G * dt)
  // 橫向
  h.x += h.vx * dt
  let hit = hits(s, h)
  if (hit) {
    if (h.vx > 0) h.x = hit.c * T - h.w
    else if (h.vx < 0) h.x = (hit.c + 1) * T
    h.blocked = true
  } else h.blocked = false
  // 直向
  h.y += h.vy * dt
  h.ground = false
  hit = hits(s, h)
  if (hit) {
    if (h.vy > 0) { h.y = hit.r * T - h.h; h.ground = true } else h.y = (hit.r + 1) * T
    h.vy = 0
  }
  // 閘門關上時剛好卡在裡面：推到旁邊最近的空位（以前是一直往上推，會飛出地圖消失）
  if (hits(s, h)) unstick(s, h)
}

function unstick(s, h) {
  const x0 = h.x, y0 = h.y, opts = []
  for (let k = 1; k <= 3; k++) {
    const left = (Math.floor(x0 / T) - k + 1) * T - h.w - 0.01, right = (Math.floor((x0 + h.w) / T) + k) * T + 0.01
    opts.push([left, y0], [right, y0], [x0, y0 - k * T])
  }
  opts.sort((a, b) => Math.abs(a[0] - x0) + Math.abs(a[1] - y0) - Math.abs(b[0] - x0) - Math.abs(b[1] - y0))
  for (const [x, y] of opts) { h.x = x; h.y = y; if (!hits(s, h)) { h.vx = 0; return } }
  h.x = x0; h.y = y0
}

function feetTiles(s, h) {
  if (!h.ground) return []
  const r = Math.floor((h.y + h.h + 1) / T)
  const cs = new Set([Math.floor((h.x + 1) / T), Math.floor((h.x + h.w - 1) / T)])
  return [...cs].map((c) => ({ c, r, ch: s.grid[r]?.[c] }))
}
const centerTile = (h) => ({ c: Math.floor((h.x + h.w / 2) / T), r: Math.floor((h.y + h.h - 1) / T) })

export function step(s, inF, inW, dt) {
  if (s.dead || s.clear) return
  s.t += dt
  s.events = []
  // 細分成小步，不會穿牆
  const n = Math.ceil(dt / (1 / 120))
  for (let k = 0; k < n && !s.dead; k++) {
    const d = dt / n
    move(s, s.fire, inF, d)
    move(s, s.water, inW, d)
    for (const h of [s.fire, s.water]) {
      for (const f of feetTiles(s, h)) {
        if (f.ch === 'G' || (f.ch === 'L' && h.kind === 'water') || (f.ch === 'W' && h.kind === 'fire')) {
          h.alive = false; s.dead = { who: h.kind, what: f.ch }; break
        }
      }
      if (h.y > ROWS * T) { h.alive = false; s.dead = { who: h.kind, what: 'fall' } }
    }
  }
  if (s.dead) { s.events.push({ e: 'dead', ...s.dead }); return }
  // 踏板、拉桿
  const was = { ...s.plate }
  s.plate = { 1: false, 2: false }
  for (const h of [s.fire, s.water]) {
    const ct = centerTile(h)
    for (const p of s.plates) if (h.ground && ct.r === p.r && Math.abs(ct.c - p.c) <= 0 && Math.abs(h.x + h.w / 2 - (p.c * T + T / 2)) < 9) s.plate[p.id] = true
    for (const l of s.levers) if (!s.lever[l.id] && ct.r === l.r && ct.c === l.c) { s.lever[l.id] = true; s.events.push({ e: 'lever', who: h.kind }) }
  }
  for (const id of [1, 2]) if (s.plate[id] && !was[id]) s.events.push({ e: 'plate', id })
  // 寶石
  for (const g of s.gems) {
    if (g.got) continue
    const h = s[g.k]
    const cx = g.c * T + T / 2, cy = g.r * T + T / 2
    if (Math.abs(h.x + h.w / 2 - cx) < 11 && Math.abs(h.y + h.h / 2 - cy) < 13) { g.got = true; h.gems++; s.events.push({ e: 'gem', who: g.k }) }
  }
  // 門
  for (const k of ['fire', 'water']) {
    const h = s[k], d = s.doors[k], ct = centerTile(h)
    const at = h.ground && ct.c === d.c && ct.r === d.r
    if (at && !h.atDoor) s.events.push({ e: 'door', who: k })
    h.atDoor = at
  }
  if (s.fire.atDoor && s.water.atDoor) { s.clear = true; s.events.push({ e: 'clear' }) }
}

// ======================= 蔚的腦袋（另一個角色） =======================
// 不用寫死路線：先用同一套物理「試跳」，算出每個能站的位置之間怎麼走／怎麼跳得到，
// 再看情況決定：去拉拉桿 → 幫你踩踏板 → 拿自己的寶石 → 去門口；過不去就叫你幫忙。
// 只在閘門開關改變時重算一次（有快取），平常每幀只做查表，很省電。

const FR = 1 / 30
const gateKey = (g) => `${+!!g[1]}${+!!g[2]}${+!!g[3]}`
function fake(s, g) { return { grid: s.grid, plate: { 1: !!g[1], 2: !!g[2] }, lever: { 3: !!g[3] }, events: [] } }
function deadly(ch, kind) { return ch === 'G' || (ch === 'L' && kind === 'water') || (ch === 'W' && kind === 'fire') }

function isNode(fs, kind, c, r) {
  if (solidAt(fs, c, r)) return false
  if (!solidAt(fs, c, r + 1)) return false
  return !deadly(fs.grid[r + 1]?.[c], kind)
}

// 從 (c,r) 站正中間，照 macro 按鍵模擬，回傳落地的位置（死掉回傳 null）
export function trial(fs, kind, c, r, dir, jump, hold, delay = 0) {
  const h = hero(kind, { c, r })
  h.vy = 0; h.ground = true
  let f = 0
  for (; f < 90; f++) {
    const on = f >= delay && f < delay + hold
    const inp = { l: dir < 0 && on, r: dir > 0 && on, j: jump && f === 0 }
    for (let k = 0; k < 4; k++) {
      move(fs, h, inp, FR / 4)
      for (const t of feetTiles(fs, h)) if (deadly(t.ch, kind)) return null
      if (h.y > ROWS * T) return null
    }
    if (f >= Math.max(delay + hold, 1) && h.ground) break
  }
  if (!h.ground) return null
  const ct = centerTile(h)
  // 落在邊邊：腳下那格要能站，不然會在置中時掉下去
  if (!isNode(fs, kind, ct.c, ct.r)) return null
  return { c: ct.c, r: ct.r, frames: f + 1 }
}

const graphs = new WeakMap()
export function graph(s, kind, g) {
  const ck = s.lv || s.grid                       // 同一關重來不用重算
  let cache = graphs.get(ck)
  if (!cache) { cache = {}; graphs.set(ck, cache) }
  const key = kind + gateKey(g)
  if (cache[key]) return cache[key]
  const fs = fake(s, g)
  const nodes = new Map()
  for (let r = 1; r < ROWS - 1; r++) for (let c = 1; c < COLS - 1; c++) if (isNode(fs, kind, c, r)) nodes.set(c + ',' + r, [])
  for (const [k, edges] of nodes) {
    const [c, r] = k.split(',').map(Number)
    const best = new Map()
    for (const dir of [-1, 1]) for (const jump of [false, true]) for (const delay of jump ? [0, 5, 9] : [0]) for (const hold of jump ? [0, 2, 4, 6, 8, 10, 12, 14, 16, 18, 20, 24] : [3, 5, 7, 9, 12]) {
      if (!jump && hold === 0) continue
      if (delay && !hold) continue
      const res = trial(fs, kind, c, r, dir, jump, hold, delay)
      if (!res) continue
      const to = res.c + ',' + res.r
      if (to === k || !nodes.has(to)) continue
      const cost = res.frames + (jump ? 4 : 0)
      if (!best.has(to) || best.get(to).cost > cost) best.set(to, { to, dir, jump, hold, delay, cost })
    }
    if (!best.size) continue
    edges.push(...best.values())
  }
  cache[key] = nodes
  return nodes
}

// 最短路（Dijkstra，節點很少，直接用陣列）
function route(nodes, from, to) {
  if (!nodes.has(from)) return null
  const dist = new Map([[from, 0]]), prev = new Map(), todo = [from]
  while (todo.length) {
    let bi = 0
    for (let i = 1; i < todo.length; i++) if (dist.get(todo[i]) < dist.get(todo[bi])) bi = i
    const u = todo.splice(bi, 1)[0]
    if (u === to) break
    for (const e of nodes.get(u) || []) {
      const d = dist.get(u) + e.cost
      if (!dist.has(e.to) || d < dist.get(e.to)) { dist.set(e.to, d); prev.set(e.to, { u, e }); todo.push(e.to) }
    }
  }
  if (to == null) return dist
  if (!dist.has(to)) return null
  const path = []
  for (let v = to; v !== from; v = prev.get(v).u) path.unshift(prev.get(v).e)
  return { cost: dist.get(to), path }
}
const reachSet = (nodes, from) => route(nodes, from, null) || new Map()

const nodeKey = (h) => { const ct = centerTile(h); return ct.c + ',' + ct.r }
function standingPlate(s, h) {
  if (!h.ground) return 0
  const ct = centerTile(h)
  return s.plates.find((p) => p.c === ct.c && p.r === ct.r)?.id || 0
}
const OPENS = { 1: 'x', 2: 'y', 3: 'z' }
function gatesWith(s, ...on) {
  const g = { 1: false, 2: false, 3: !!s.lever[3] }
  for (const i of on) if (i) g[i] = true
  return g
}
function doorOK(s, kind, g, from) {
  const nodes = graph(s, kind, g)
  const d = s.doors[kind]
  return reachSet(nodes, from || nodeKey(s[kind])).has(d.c + ',' + d.r)
}
const hasGate = (s, id) => s.grid.some((row) => row.includes(OPENS[id]))

// 每幀呼叫：回傳 { l, r, j }，mem 會記著現在在做什麼；mem.say 有東西就是她想講的話
export function brain(s, who, mem) {
  const me = s[who], paKind = who === 'fire' ? 'water' : 'fire', pa = s[paKind]
  const inp = { l: false, r: false, j: false }
  mem.t = (mem.t || 0) + FR
  // 正在執行一段跳躍／走路
  if (mem.mac) {
    const m = mem.mac
    const f = m.f++
    const dl = m.delay || 0
    if (f < Math.max(dl + m.hold, 1) || !me.ground) {
      if (f >= dl && f < dl + m.hold) { if (m.dir < 0) inp.l = true; else inp.r = true }
      if (m.jump && f === 0) inp.j = true
      if (f > 100) mem.mac = null
      return inp
    }
    mem.mac = null
  }
  if (!me.ground) return inp
  const here = nodeKey(me)
  const paPlate = standingPlate(s, pa), myPlate = standingPlate(s, me)
  const gP = gatesWith(s, paPlate)                 // 只算對方踩的
  const gNone = gatesWith(s)
  const meNodes = graph(s, who, gP)
  const myReach = reachSet(meNodes, here)
  const paHere = pa.ground ? nodeKey(pa) : (mem.paLast || nodeKey(pa))
  if (pa.ground) mem.paLast = paHere
  // 對方（通常是真人）站著不動多久了：真人常常會站在踏板上「等她先走」，不能兩個一直互等
  const paPos = Math.round(pa.x) + ',' + Math.round(pa.y)
  if (paPos === mem.paPos) mem.paStill = (mem.paStill || 0) + FR; else { mem.paStill = 0; mem.paPos = paPos }
  const paWaiting = mem.paStill > 1.5
  // 同一句不要一直講，但對方一直沒反應的話，隔 10 秒再提醒一次
  const say = (k, text) => { if (mem.saidKey !== k || mem.t - (mem.saidAt || 0) > 10) { mem.saidKey = k; mem.saidAt = mem.t; mem.say = text } }
  let goal = null, why = ''

  const myDoor = s.doors[who].c + ',' + s.doors[who].r
  // 「離門多遠」：全部閘門都開的理想地圖上，從每一格到門的距離
  const toDoor = (kind) => {
    const c = mem.td || (mem.td = {})
    if (c[kind] && c[kind].lv === s.lv) return c[kind].d
    const all = graph(s, kind, { 1: true, 2: true, 3: true })
    const rev = new Map()
    for (const [u, es] of all) for (const e of es) { if (!rev.has(e.to)) rev.set(e.to, []); rev.get(e.to).push({ to: u, cost: e.cost }) }
    const d = route(rev, s.doors[kind].c + ',' + s.doors[kind].r, null) || new Map()
    c[kind] = { lv: s.lv, d }
    return d
  }
  // 在這組閘門下，最接近門的那一格（回傳距離）
  const bestOf = (kind, g, from) => {
    const R = reachSet(graph(s, kind, g), from), d = toDoor(kind)
    let b = 1e9, at = null
    for (const k of R.keys()) if (d.has(k) && d.get(k) < b) { b = d.get(k); at = k }
    return { b, at, R }
  }
  const mineNow = bestOf(who, gP, here)
  const mineAlone = paPlate ? bestOf(who, gNone, here) : mineNow
  let helpedByPa = paPlate && mineNow.b < mineAlone.b
  // 兩個都站在同一號踏板上：火先走，水留著踩（不然兩個一起走開，門又關了）
  // （對方站著不動在等的話，就由她先走）
  if (helpedByPa && myPlate === paPlate && who === 'water' && !paWaiting) { mem.mac = null; return inp }
  const paNow = bestOf(paKind, gNone, paHere)
  // 正在幫對方踩：對方走到新的地方（或到門口）就放開
  if (mem.hold) {
    const h = mem.hold
    if (paNow.b < h.before || paNow.b === 0 || mem.t - h.t0 > 25) mem.hold = null
    else if (helpedByPa && (who === 'fire' || paWaiting)) mem.hold = null
  }
  // 已經決定要去幫對方踩踏板：路上就算情況變了也先走到（不然會在兩個目標之間來回跑）
  if (mem.helpTo && !mem.hold) {
    const h = mem.helpTo
    if (paNow.b < h.before || paNow.b === 0 || mem.t - h.t0 > 20 || !myReach.has(h.k)) mem.helpTo = null
    else {
      goal = h.k; why = 'hold'; mem.holdId = h.id
      if (here === h.k) { mem.hold = { k: h.k, id: h.id, before: paNow.b, t0: mem.t }; mem.helpTo = null }
    }
  }
  // 1) 拉桿：能讓誰更接近門就去拉
  if (!goal && !helpedByPa) for (const l of s.levers) {
    if (s.lever[l.id] || !hasGate(s, l.id)) continue
    const k = l.c + ',' + l.r
    if (!myReach.has(k)) continue
    if (bestOf(who, gatesWith(s, paPlate, l.id), here).b < mineNow.b || bestOf(paKind, gatesWith(s, l.id), paHere).b < paNow.b) { goal = k; why = 'lever'; break }
  }
  // 2) 幫對方踩踏板
  if (!goal && !helpedByPa) {
    if (mem.hold) { goal = mem.hold.k; why = 'hold' }
    else if (paNow.b > 0) {
      for (const p of s.plates) {
        // 對方已經踩著同一號：只有在對方自己「離開踏板就過不去」的時候，她才去踩另一邊的同號踏板（接力關）
        const k = p.c + ',' + p.r
        if (p.id === paPlate && (k === paHere || bestOf(paKind, gNone, paHere).b <= bestOf(paKind, gatesWith(s, p.id), paHere).b)) continue
        if (!myReach.has(k)) continue
        const better = bestOf(paKind, gatesWith(s, p.id), paHere)
        if (better.b < paNow.b) {
          goal = k; why = 'hold'; mem.holdId = p.id
          if (here === k) mem.hold = { k, id: p.id, before: paNow.b, t0: mem.t }
          else mem.helpTo = { k, id: p.id, before: paNow.b, t0: mem.t }
          break
        }
      }
    }
  }
  // 3) 自己的寶石 → 門
  if (!goal && myReach.has(myDoor)) {
    let bestG = null, bestD = 1e9
    const dist = route(meNodes, here, null)
    for (const g of s.gems) {
      if (g.got || g.k !== who) continue
      // 寶石在空中：找它正下方能站的格子
      let r = g.r
      while (r < ROWS - 1 && !meNodes.has(g.c + ',' + r)) r++
      const k = g.c + ',' + r
      if (r - g.r > 2 || !dist?.has(k)) continue
      if (!reachSet(meNodes, k).has(myDoor)) continue
      if (dist.get(k) < bestD) { bestD = dist.get(k); bestG = { k, jump: r !== g.r } }
    }
    if (bestG) { goal = bestG.k; why = bestG.jump ? 'gemjump' : 'gem' } else { goal = myDoor; why = 'door' }
  }
  // 4) 還到不了門：先走到最前面，過不去就叫對方幫忙
  if (!goal) {
    goal = mineNow.at || here; why = helpedByPa ? 'go' : 'near'
    if (!helpedByPa && goal === here) {
      for (const id of [1, 2]) {
        if (!hasGate(s, id)) continue
        // 只叫對方去踩他「走得到」的踏板
        const paR = reachSet(graph(s, paKind, gatesWith(s, paPlate)), paHere)
        if (!s.plates.some((p) => p.id === id && paR.has(p.c + ',' + p.r))) continue
        if (bestOf(who, gatesWith(s, id), here).b < mineNow.b) { say('need' + id + here, id === 1 ? '幫我踩一下踏板①！' : '幫我踩一下踏板②！'); break }
      }
      if (!mem.say && !s.lever[3] && hasGate(s, 3) && bestOf(who, gatesWith(s, 3), here).b < mineNow.b) say('needL', '拉桿我拿不到，交給你了！')
    }
  }
  if (why === 'hold' && here === goal) say('hold' + mem.holdId, '我踩著了，你快過去。')
  if (why === 'lever') say('lever', '我去拉拉桿。')
  mem.why = why; mem.goal = goal
  // 置中（站在格子正中間才開始下一段，結果才跟算的一樣）
  const [gc] = here.split(',').map(Number)
  const cx = gc * T + (T - me.w) / 2
  const dx = cx - me.x
  if (here === goal) {
    if (why === 'gemjump' && Math.abs(dx) < 1.5) { me.x = cx; mem.mac = { dir: 1, jump: true, hold: 0, f: 0 }; return brain(s, who, mem) }
    if (Math.abs(dx) >= 1.5) { if (dx > 0) inp.r = true; else inp.l = true; if (Math.abs(dx) < 3 && (mem.tk = !mem.tk)) inp.l = inp.r = false }
    else me.x = cx
    return inp
  }
  const rt = route(meNodes, here, goal)
  if (!rt || !rt.path.length) return inp
  if (Math.abs(dx) >= 1.5) {
    if (dx > 0) inp.r = true; else inp.l = true
    if (Math.abs(dx) < 3 && (mem.tk = !mem.tk)) inp.l = inp.r = false
    return inp
  }
  me.x = cx
  const e = rt.path[0]
  mem.mac = { dir: e.dir, jump: e.jump, hold: e.hold, delay: e.delay, f: 0 }
  return brain(s, who, mem)
}
