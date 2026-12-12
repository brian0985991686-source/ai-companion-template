// 🕹️ 即時小遊戲共用工具（冰火雙人、合作迷宮、貪吃蛇、打磚塊、乒乓、方塊消除、接水果、跳一跳、打地鼠）
// 省電規則：
//   * 最多 30 幀（有些遊戲更低），畫布解析度最多 2 倍，不會把手機燒燙
//   * 切到別的 App／鎖螢幕／關掉遊戲 → 迴圈完全停止（不是降速），回來要點一下才繼續
//   * 遊戲裡不叫 AI，只有過關／結束時她講一句

const done = new Set()
export function useCss(id, text) {
  if (done.has(id)) return
  done.add(id)
  const s = document.createElement('style'); s.textContent = text; document.head.appendChild(s)
}

useCss('arcade', `
.ac-box{position:relative;margin:0 auto;touch-action:none}
.ac-box canvas{display:block;width:100%;height:100%;border-radius:14px;background:#0d1626;touch-action:none}
.ac-ov{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;border-radius:14px;
  background:rgba(8,14,26,.72);color:#fff;text-align:center;padding:14px;font-size:15px;line-height:1.5;z-index:2}
.ac-ov.hidden{display:none}
.ac-ov b{font-size:20px}
.ac-pad{display:flex;justify-content:space-between;align-items:flex-end;gap:8px;margin-top:8px;touch-action:none;-webkit-user-select:none;user-select:none}
.ac-pad .grp{display:flex;gap:8px}
.ac-pad button{width:68px;height:60px;border-radius:16px;border:1px solid var(--border);background:var(--surface-2);color:var(--text);font-size:24px;touch-action:none}
.ac-pad button.on{background:var(--tint);color:var(--on-tint, #fff)}
.ac-pad button.big{width:84px}
.ac-hud{display:flex;justify-content:space-between;gap:8px;font-size:13.5px;color:var(--text-2);margin:0 2px 6px;flex-wrap:wrap}
.ac-hud b{color:var(--text)}
.ac-seg{display:flex;gap:6px;justify-content:center;flex-wrap:wrap;margin:4px 0 8px}
.ac-seg button{min-height:36px;padding:0 12px;border-radius:999px;border:1px solid var(--border);background:var(--surface-2);color:var(--text);font-size:14px}
.ac-seg button.on{background:var(--tint);border-color:transparent;color:var(--on-tint, #fff);font-weight:700}
/* 🎮 遊戲機十字鍵（貪吃蛇、迷宮）：一整塊圓盤，手指按在哪一邊就是哪個方向，滑過去也會轉 */
.ac-dpadrow{display:flex;justify-content:center;align-items:center;gap:18px;margin-top:10px;touch-action:none;-webkit-user-select:none;user-select:none}
.ac-dpad{position:relative;width:min(50vw,200px);aspect-ratio:1;border-radius:50%;touch-action:none;
  background:radial-gradient(circle at 50% 40%,#3a4356,#232a38 70%);box-shadow:0 6px 14px rgba(0,0,0,.35),inset 0 2px 0 rgba(255,255,255,.08)}
.ac-dpad .arm{position:absolute;background:linear-gradient(#4b5469,#353d4f);border-radius:10px;box-shadow:inset 0 2px 0 rgba(255,255,255,.12),0 2px 0 #1a1f2a;display:flex;align-items:center;justify-content:center;color:rgba(255,255,255,.75);font-size:18px;pointer-events:none;transition:background .06s}
.ac-dpad .arm.u{left:34%;right:34%;top:7%;height:33%;border-radius:10px 10px 2px 2px}
.ac-dpad .arm.d{left:34%;right:34%;bottom:7%;height:33%;border-radius:2px 2px 10px 10px}
.ac-dpad .arm.l{top:34%;bottom:34%;left:7%;width:33%;border-radius:10px 2px 2px 10px}
.ac-dpad .arm.r{top:34%;bottom:34%;right:7%;width:33%;border-radius:2px 10px 10px 2px}
.ac-dpad .hub{position:absolute;left:33%;top:33%;width:34%;height:34%;background:#353d4f;pointer-events:none}
.ac-dpad .hub::after{content:"";position:absolute;left:38%;top:38%;width:24%;height:24%;border-radius:50%;background:#262c39;box-shadow:inset 0 1px 2px rgba(0,0,0,.6)}
.ac-dpad .arm.on{background:var(--tint,#4da3ff);color:#fff}
/* 🕹️ 虛擬搖桿：左邊拖、右邊按鈕 */
.ac-stickrow{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-top:10px;padding:0 4px;touch-action:none;-webkit-user-select:none;user-select:none}
.ac-stickrow.solo{justify-content:center}
.ac-zone{position:relative;width:min(46vw,180px);aspect-ratio:1;touch-action:none;flex:0 0 auto}
.ac-base{position:absolute;left:50%;top:50%;width:78%;height:78%;margin:-39% 0 0 -39%;border-radius:50%;
  background:radial-gradient(circle at 50% 45%,rgba(255,255,255,.10),rgba(255,255,255,.03) 70%);border:2px solid rgba(255,255,255,.16);box-shadow:inset 0 0 18px rgba(0,0,0,.35);pointer-events:none}
.ac-base i{position:absolute;color:rgba(255,255,255,.28);font-style:normal;font-size:12px;line-height:1}
.ac-base i.u{left:50%;top:6%;transform:translateX(-50%)}.ac-base i.d{left:50%;bottom:6%;transform:translateX(-50%)}
.ac-base i.l{top:50%;left:6%;transform:translateY(-50%)}.ac-base i.r{top:50%;right:6%;transform:translateY(-50%)}
.ac-base i.on{color:var(--tint,#4da3ff)}
.ac-knob{position:absolute;left:50%;top:50%;width:44%;height:44%;margin:-22% 0 0 -22%;border-radius:50%;pointer-events:none;
  background:radial-gradient(circle at 40% 35%,#6b7690,#3a4356 70%);box-shadow:0 4px 10px rgba(0,0,0,.45),inset 0 2px 0 rgba(255,255,255,.18)}
.ac-zone.on .ac-knob{background:radial-gradient(circle at 40% 35%,#8cc8ff,var(--tint,#4da3ff) 75%)}
.ac-btns{display:flex;gap:10px;align-items:center;flex-wrap:wrap;justify-content:flex-end}
.ac-btns button{width:76px;height:76px;border-radius:50%;border:1px solid var(--border);background:var(--surface-2);color:var(--text);font-size:22px;touch-action:none;font-weight:700}
.ac-btns button.big{width:92px;height:92px;font-size:20px}
.ac-btns button.on{background:var(--tint);color:var(--on-tint,#fff)}
/* ♟️ 棋類：她剛剛下的那一步（起點虛線框、終點黃框閃三下） */
@keyframes mvPulse{0%,100%{box-shadow:inset 0 0 0 3px #ffd400}50%{box-shadow:inset 0 0 0 3px #ffd400,0 0 12px 4px rgba(255,212,0,.85)}}
@keyframes mvPick{0%,100%{transform:translateY(0)}50%{transform:translateY(-4px) scale(1.08)}}
.mv-to{box-shadow:inset 0 0 0 3px #ffd400 !important;animation:mvPulse .7s ease-in-out 3;z-index:1}
.mv-from{box-shadow:inset 0 0 0 2px rgba(255,212,0,.9) !important;outline:2px dashed rgba(255,212,0,.9);outline-offset:-6px}
.mv-pick > *{animation:mvPick .45s ease-in-out infinite}
.mv-pick{box-shadow:inset 0 0 0 3px #ffd400 !important}
.mv-flip{box-shadow:inset 0 0 0 2px rgba(255,212,0,.45) !important}
.ac-mvtip{text-align:center;font-size:13px;color:#ffd400;min-height:18px;margin-top:4px}
`)

// 棋類共用：她「想一下 → 拿起棋子（閃）→ 放下」，下完那一步一直標著，直到你下一步
export const MV = { think: 650, pick: 650 }
export const wait = (ms) => new Promise((r) => setTimeout(r, ms))
export function markMove(cells, from, to, extra = []) {
  for (const c of cells) c?.classList.remove('mv-from', 'mv-to', 'mv-pick', 'mv-flip')
  if (from != null && from >= 0) cells[from]?.classList.add('mv-from')
  if (to != null && to >= 0) { const c = cells[to]; if (c) { c.classList.remove('mv-to'); void c.offsetWidth; c.classList.add('mv-to') } }
  for (const i of extra) cells[i]?.classList.add('mv-flip')
}
export function markPick(cells, i) {
  for (const c of cells) c?.classList.remove('mv-from', 'mv-to', 'mv-pick', 'mv-flip')
  cells[i]?.classList.add('mv-pick')
}
export function clearMarks(cells) { for (const c of cells) c?.classList.remove('mv-from', 'mv-to', 'mv-pick', 'mv-flip') }

// 🕹️ 虛擬搖桿（全部方向操控都用這個）：左邊一塊圓形區域，手指按下去的地方就是搖桿中心，往哪拖就往哪走。
// 回傳的東西跟以前的 makePad 一樣用：keys.left / right / up / down 是 true/false，keys.x / keys.y 是 -1～1 的推多遠。
// 右邊可以放動作鍵：buttons = { a: ['跳', 'big'], b: ['⟳'] }。
// opt.axes：'x'＝只看左右（乒乓、冰火）、'4'＝四方向擇一（貪吃蛇、迷宮）、'xy'＝都看。
// opt.onDir(d)：方向一改變就叫（'up'|'down'|'left'|'right'）；opt.onPress(k)：按下動作鍵或方向時叫。
export function makeStick(parent, opt = {}) {
  const axes = opt.axes || 'xy'
  const keys = { left: false, right: false, up: false, down: false, x: 0, y: 0 }
  const row = document.createElement('div'); row.className = 'ac-stickrow'
  const zone = document.createElement('div'); zone.className = 'ac-zone'
  const base = document.createElement('div'); base.className = 'ac-base'
  base.innerHTML = axes === 'x' ? '<i class="l">◀</i><i class="r">▶</i>' : '<i class="u">▲</i><i class="d">▼</i><i class="l">◀</i><i class="r">▶</i>'
  const knob = document.createElement('div'); knob.className = 'ac-knob'
  zone.append(base, knob)
  row.appendChild(zone)
  const btn = {}
  const bspec = opt.buttons || {}
  if (Object.keys(bspec).length) {
    const box = document.createElement('div'); box.className = 'ac-btns'
    for (const [k, [label, cls]] of Object.entries(bspec)) {
      const b = document.createElement('button'); b.type = 'button'; b.textContent = label; b.setAttribute('aria-label', label)
      if (cls) b.className = cls
      keys[k] = false
      const on = (e) => { e.preventDefault(); if (!keys[k]) opt.onPress?.(k); keys[k] = true; b.classList.add('on') }
      const off = (e) => { e.preventDefault(); keys[k] = false; b.classList.remove('on') }
      b.addEventListener('pointerdown', (e) => { b.setPointerCapture?.(e.pointerId); on(e) })
      b.addEventListener('pointerup', off); b.addEventListener('pointercancel', off); b.addEventListener('lostpointercapture', off)
      b.addEventListener('contextmenu', (e) => e.preventDefault())
      btn[k] = b; box.appendChild(b)
    }
    row.appendChild(box)
  } else row.classList.add('solo')
  parent.appendChild(row)

  const DEAD = 0.32
  let pid = null, cx = 0, cy = 0, dir4 = null
  const arrows = { up: base.querySelector('.u'), down: base.querySelector('.d'), left: base.querySelector('.l'), right: base.querySelector('.r') }
  function apply(nx, ny) {
    keys.x = nx; keys.y = ny
    const m = Math.hypot(nx, ny)
    let d = null
    if (axes === 'x') { keys.left = nx < -DEAD; keys.right = nx > DEAD; keys.up = keys.down = false; d = keys.left ? 'left' : keys.right ? 'right' : null }
    else if (axes === '4') {
      d = m < DEAD ? null : Math.abs(nx) > Math.abs(ny) ? (nx > 0 ? 'right' : 'left') : (ny > 0 ? 'down' : 'up')
      keys.left = d === 'left'; keys.right = d === 'right'; keys.up = d === 'up'; keys.down = d === 'down'
    } else {
      keys.left = nx < -DEAD; keys.right = nx > DEAD; keys.up = ny < -0.5; keys.down = ny > 0.5
      d = m < DEAD ? null : Math.abs(nx) > Math.abs(ny) ? (nx > 0 ? 'right' : 'left') : (ny > 0 ? 'down' : 'up')
    }
    for (const k in arrows) arrows[k]?.classList.toggle('on', !!keys[k])
    if (d !== dir4) {
      dir4 = d
      if (d) { try { navigator.vibrate?.(6) } catch {} opt.onDir?.(d); opt.onPress?.(d) }
    }
  }
  function knobAt(px, py) { knob.style.transform = `translate(${px}px,${py}px)` }
  function track(e) {
    const r = zone.getBoundingClientRect(), R = r.width * 0.3
    let dx = e.clientX - cx, dy = e.clientY - cy
    if (axes === 'x') dy = 0
    const m = Math.hypot(dx, dy)
    if (m > R) { dx *= R / m; dy *= R / m }
    knobAt(dx + (cx - (r.left + r.width / 2)), dy + (cy - (r.top + r.height / 2)))
    apply(dx / R, dy / R)
  }
  zone.addEventListener('pointerdown', (e) => {
    e.preventDefault(); pid = e.pointerId; zone.setPointerCapture?.(e.pointerId); zone.classList.add('on')
    // 搖桿中心＝手指按下的地方（但不超出圓太多），按偏了也沒關係
    const r = zone.getBoundingClientRect(), mx = r.width * 0.18
    cx = Math.min(Math.max(e.clientX, r.left + r.width / 2 - mx), r.left + r.width / 2 + mx)
    cy = Math.min(Math.max(e.clientY, r.top + r.height / 2 - mx), r.top + r.height / 2 + mx)
    base.style.transform = `translate(${cx - (r.left + r.width / 2)}px,${cy - (r.top + r.height / 2)}px)`
    track(e)
  })
  zone.addEventListener('pointermove', (e) => { if (e.pointerId === pid) track(e) })
  const up = (e) => { if (e.pointerId !== pid) return; pid = null; zone.classList.remove('on'); knobAt(0, 0); base.style.transform = ''; apply(0, 0) }
  zone.addEventListener('pointerup', up); zone.addEventListener('pointercancel', up)
  zone.addEventListener('contextmenu', (e) => e.preventDefault())

  // 電腦鍵盤：方向鍵／WASD 當搖桿推到底，空白鍵＝a、J＝a、K＝b
  const held = new Set()
  const MAP = { ArrowLeft: 'left', KeyA: 'left', ArrowRight: 'right', KeyD: 'right', ArrowUp: 'up', KeyW: 'up', ArrowDown: 'down', KeyS: 'down' }
  const BMAP = { Space: 'a', KeyJ: 'a', KeyK: 'b', KeyX: 'b' }
  const fromKeys = () => {
    let x = (held.has('right') ? 1 : 0) - (held.has('left') ? 1 : 0), y = (held.has('down') ? 1 : 0) - (held.has('up') ? 1 : 0)
    if (axes === 'x') y = 0
    if (axes === '4' && x && y) { const last = [...held].pop(); if (last === 'left' || last === 'right') y = 0; else x = 0 }
    apply(x, y)
  }
  const kd = (e) => {
    const d = MAP[e.code], b = BMAP[e.code]
    if (d) { e.preventDefault(); if (e.repeat) return; held.delete(d); held.add(d); dir4 = null; fromKeys() }
    else if (b && b in bspec) { e.preventDefault(); if (!keys[b]) opt.onPress?.(b); keys[b] = true; btn[b]?.classList.add('on') }
  }
  const ku = (e) => {
    const d = MAP[e.code], b = BMAP[e.code]
    if (d) { held.delete(d); fromKeys() }
    else if (b && b in bspec) { keys[b] = false; btn[b]?.classList.remove('on') }
  }
  window.addEventListener('keydown', kd); window.addEventListener('keyup', ku)
  keys.reset = () => { held.clear(); pid = null; zone.classList.remove('on'); knobAt(0, 0); base.style.transform = ''; dir4 = null; apply(0, 0); for (const k in bspec) { keys[k] = false; btn[k]?.classList.remove('on') } }
  keys.destroy = () => { window.removeEventListener('keydown', kd); window.removeEventListener('keyup', ku) }
  keys.el = row
  Object.defineProperty(keys, 'held', { get: () => dir4 })
  return keys
}

// 舊的十字鍵名字留著：現在也是搖桿
export function makeDpad(parent, onDir) {
  return makeStick(parent, { axes: '4', onDir })
}

// 畫布：邏輯座標 W×H，照螢幕寬（和可用高度）縮放
export function makeCanvas(parent, W, H, opt = {}) {
  const box = document.createElement('div')
  box.className = 'ac-box'
  const cv = document.createElement('canvas')
  box.appendChild(cv)
  parent.appendChild(box)
  const g = cv.getContext('2d')
  const dpr = Math.min(2, window.devicePixelRatio || 1)
  function fit() {
    const pw = parent.clientWidth || 340
    const room = opt.maxH ? opt.maxH() : (window.innerHeight * 0.55)
    const w = Math.max(200, Math.min(pw, room * W / H, opt.maxW || 520))
    box.style.width = w + 'px'
    box.style.height = (w * H / W) + 'px'
    cv.width = Math.round(w * dpr)
    cv.height = Math.round(w * H / W * dpr)
    g.setTransform(cv.width / W, 0, 0, cv.height / H, 0, 0)
    opt.onFit?.()
  }
  fit()
  window.addEventListener('resize', fit)
  // 點畫布的位置換成邏輯座標
  const at = (e) => {
    const r = cv.getBoundingClientRect()
    return { x: (e.clientX - r.left) / r.width * W, y: (e.clientY - r.top) / r.height * H }
  }
  return { box, cv, g, W, H, fit, at, destroy() { window.removeEventListener('resize', fit) } }
}

// 蓋在畫布上的訊息（開始、暫停、過關）
export function makeOverlay(box) {
  const ov = document.createElement('div')
  ov.className = 'ac-ov hidden'
  box.appendChild(ov)
  return {
    el: ov,
    show(html, btns = []) {
      ov.innerHTML = html
      if (btns.length) {
        const row = document.createElement('div'); row.className = 'gm-btns'
        for (const [t, fn, pri] of btns) {
          const b = document.createElement('button'); b.type = 'button'; b.className = 'gm-btn' + (pri !== false ? ' pri' : ''); b.textContent = t
          b.addEventListener('click', (e) => { e.stopPropagation(); fn() })
          row.appendChild(b)
        }
        ov.appendChild(row)
      }
      ov.classList.remove('hidden')
    },
    hide() { ov.classList.add('hidden') },
    get on() { return !ov.classList.contains('hidden') },
  }
}

// 遊戲迴圈：固定上限幀數，畫面看不到就整個停
export function makeLoop({ fps = 30, update, draw, onAutoPause }) {
  let raf = 0, last = 0, acc = 0, running = false, dead = false
  const frame = 1000 / fps
  function tick(t) {
    if (!running) return
    raf = requestAnimationFrame(tick)
    if (!last) { last = t; return }
    const el = t - last
    if (el < frame - 2) return                     // 還沒到下一幀：跳過（省電）
    last = t
    acc = Math.min(el, 100) / 1000                 // 卡頓時一次最多算 0.1 秒
    update(acc)
    draw()
  }
  const onVis = () => { if (document.hidden && running) { api.pause(); onAutoPause?.() } }
  document.addEventListener('visibilitychange', onVis)
  const api = {
    start() { if (dead || running) return; running = true; last = 0; raf = requestAnimationFrame(tick) },
    pause() { running = false; cancelAnimationFrame(raf) },
    get running() { return running },
    destroy() { dead = true; api.pause(); document.removeEventListener('visibilitychange', onVis) },
  }
  return api
}

// 觸控按鈕（按住＝一直按著）＋電腦鍵盤
// spec: { left:['◀'], right:['▶'], up:['▲'], a:['跳', 'big'] }；回傳 keys.left 之類是 true/false
export function makePad(parent, spec, opt = {}) {
  const keys = {}
  const pad = document.createElement('div'); pad.className = 'ac-pad'
  const L = document.createElement('div'); L.className = 'grp'
  const R = document.createElement('div'); R.className = 'grp'
  const btn = {}
  for (const [k, [label, cls, side]] of Object.entries(spec)) {
    const b = document.createElement('button'); b.type = 'button'; b.textContent = label
    if (cls) b.className = cls
    b.setAttribute('aria-label', label)
    const on = (e) => { e.preventDefault(); keys[k] = true; b.classList.add('on'); opt.onPress?.(k) }
    const off = (e) => { e.preventDefault(); keys[k] = false; b.classList.remove('on') }
    b.addEventListener('pointerdown', (e) => { b.setPointerCapture?.(e.pointerId); on(e) })
    b.addEventListener('pointerup', off)
    b.addEventListener('pointercancel', off)
    b.addEventListener('lostpointercapture', off)
    b.addEventListener('contextmenu', (e) => e.preventDefault())
    btn[k] = b
    ;((side ? side === 'R' : (k === 'a' || k === 'b')) ? R : L).appendChild(b)
  }
  pad.append(L, R)
  parent.appendChild(pad)
  const MAP = { ArrowLeft: 'left', KeyA: 'left', ArrowRight: 'right', KeyD: 'right', ArrowUp: 'up', KeyW: 'up', ArrowDown: 'down', KeyS: 'down', Space: 'a', KeyJ: 'a', KeyK: 'b' }
  const kd = (e) => { const k = MAP[e.code]; if (k && k in spec) { if (!keys[k]) opt.onPress?.(k); keys[k] = true; btn[k]?.classList.add('on'); e.preventDefault() } }
  const ku = (e) => { const k = MAP[e.code]; if (k && k in spec) { keys[k] = false; btn[k]?.classList.remove('on') } }
  window.addEventListener('keydown', kd)
  window.addEventListener('keyup', ku)
  keys.reset = () => { for (const k in spec) { keys[k] = false; btn[k]?.classList.remove('on') } }
  keys.destroy = () => { window.removeEventListener('keydown', kd); window.removeEventListener('keyup', ku) }
  keys.el = pad
  return keys
}

// 滑動手勢（貪吃蛇、2048、方塊消除）：cb('left'|'right'|'up'|'down'|'tap')
export function onSwipe(el, cb, min = 24) {
  let sx = 0, sy = 0, id = null
  const down = (e) => { id = e.pointerId; sx = e.clientX; sy = e.clientY }
  const up = (e) => {
    if (e.pointerId !== id) return
    id = null
    const dx = e.clientX - sx, dy = e.clientY - sy
    if (Math.max(Math.abs(dx), Math.abs(dy)) < min) return cb('tap', e)
    cb(Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? 'right' : 'left') : (dy > 0 ? 'down' : 'up'), e)
  }
  el.addEventListener('pointerdown', down)
  el.addEventListener('pointerup', up)
  return () => { el.removeEventListener('pointerdown', down); el.removeEventListener('pointerup', up) }
}

// 分段選擇（模式、難度）
export function makeSeg(parent, items, cur, cb) {
  const box = document.createElement('div'); box.className = 'ac-seg'
  const set = (v) => { cur = v; [...box.children].forEach((b) => b.classList.toggle('on', b.dataset.v === String(v))) }
  for (const [v, t] of items) {
    const b = document.createElement('button'); b.type = 'button'; b.textContent = t; b.dataset.v = v
    b.addEventListener('click', () => { set(v); cb(v) })
    box.appendChild(b)
  }
  set(cur)
  parent.appendChild(box)
  return { el: box, set }
}

export const rnd = (n) => Math.floor(Math.random() * n)
export const pick = (a) => a[rnd(a.length)]
export const clamp = (v, a, b) => (v < a ? a : v > b ? b : v)
export function shuffle(a) { for (let i = a.length - 1; i > 0; i--) { const j = rnd(i + 1);[a[i], a[j]] = [a[j], a[i]] } return a }
// 可用高度：遊戲框下緣到畫面底，扣掉按鈕列
export const roomBelow = (el, reserve = 90) => () => Math.max(220, window.innerHeight - el.getBoundingClientRect().top - reserve)
// 本機存最佳紀錄
export function best(key, v) {
  let b = 0
  try { b = +localStorage.getItem('gm_best_' + key) || 0 } catch {}
  if (v != null && v > b) { b = v; try { localStorage.setItem('gm_best_' + key, String(v)) } catch {} }
  return b
}
