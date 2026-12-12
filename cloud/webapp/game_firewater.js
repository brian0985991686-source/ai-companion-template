// 🔥💧 冰火雙人（合作闖關）：你操控一個，蔚操控另一個。
// 火走岩漿、水走水池、綠色毒液誰都不能碰；踏板要有人站著閘門才開、拉桿碰一下就一直開。
// 蔚的動作全部是手機上算的（fw_levels.js 的 brain），不叫 AI；只有過關時她講一句。
// 省電：30 幀、牆壁只畫一次、切走就停。
import { useCss, makeCanvas, makeOverlay, makeLoop, makeStick, makeSeg, roomBelow } from '/arcade.js'
import { LEVELS, T, COLS, ROWS, newState, loadLevel, step, brain, graph } from '/fw_levels.js'

useCss('fw', `
.fw-bar{display:flex;gap:6px;justify-content:center;flex-wrap:wrap;margin:6px 0 0}
.fw-bar button{min-height:34px;padding:0 12px;border-radius:999px;border:1px solid var(--border);background:var(--surface-2);color:var(--text);font-size:13.5px}
.fw-lv{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:5px;width:min(100%,320px)}
.fw-cont{min-height:30px;padding:0 14px;border-radius:999px;border:0;background:var(--tint,#4da3ff);color:#fff;font-size:13px;flex:0 0 auto}
.fw-lv button{height:34px;border-radius:9px;padding:0 2px;border:0;background:#fff;color:#123;font-weight:800;font-size:14px;line-height:1.1}
.ac-ov:has(.fw-lv){justify-content:flex-start;overflow-y:auto;gap:6px;padding:10px}
.fw-lv button[disabled]{opacity:.35}
.fw-lv small{display:block;font-size:9px;font-weight:400;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
`)

const W = COLS * T, H = ROWS * T
const NAME = { fire: '火', water: '水' }
const COL = { fire: '#ff6a3d', water: '#3da5ff' }
const DIE = {
  you: ['笨蛋，那個不能踩啦。', '……你是故意的吧。', '小心一點啦，重來。', '我就說了吧。'],
  her: ['剛、剛剛是意外。', '不准笑。', '……當作沒看到。', '腳滑了，重來。'],
}
const CLEAR = ['我們配合得還不錯嘛。', '過了！我就說跟著我就對了。', '哼，下一關也一樣簡單。', '你剛剛有幫到忙，一點點。']

export default function start(ctx) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  let prog = 0, role = 'fire'
  try { prog = +localStorage.getItem('fw_prog') || 0; role = localStorage.getItem('fw_role') || 'fire' } catch {}
  const hud = document.createElement('div'); hud.className = 'ac-hud'; ui.appendChild(hud)
  const seg = makeSeg(ui, [['fire', '你當🔥 她當💧'], ['water', '你當💧 她當🔥']], role, (v) => {
    role = v; try { localStorage.setItem('fw_role', v) } catch {}
    keys.reset()
    // 換角色：這關重來（不然她會接著用另一個角色的記憶，走到一半卡住）
    if (s && !s.clear) { const was = loop.running; restart(); if (was) go(); else draw() }
  })
  const cv = makeCanvas(ui, W, H, { maxH: roomBelow(ui, 150) })
  const ov = makeOverlay(cv.box)
  const keys = makeStick(ui, { axes: 'xy', buttons: { a: ['跳', 'big'] } })   // 搖桿往上推也會跳
  const bar = document.createElement('div'); bar.className = 'fw-bar'
  bar.innerHTML = '<button type="button" data-a="restart">↺ 重來這關</button><button type="button" data-a="levels">☰ 選關</button>'
  ui.appendChild(bar)
  bar.addEventListener('click', (e) => {
    const a = e.target.closest('[data-a]')?.dataset.a
    if (a === 'restart' && s) { restart(); go() }
    if (a === 'levels') { loop.pause(); levels() }
  })

  let s, mem, bg, sayAt = 0, deadT = 0
  // 趁看關卡說明的時候，先把蔚要用的路線圖算好（一次算一張，不卡畫面）
  function prewarm(st) {
    const jobs = []
    for (const kind of ['fire', 'water']) for (let k = 0; k < 8; k++) jobs.push([kind, { 1: !!(k & 1), 2: !!(k & 2), 3: !!(k & 4) }])
    const run = () => { if (s !== st || !jobs.length || !ctx.alive()) return; const [kind, g] = jobs.shift(); graph(st, kind, g); setTimeout(run, 40) }
    setTimeout(run, 60)
  }
  const her = () => (role === 'fire' ? 'water' : 'fire')

  // 牆壁一關只畫一次
  function paintBg() {
    bg = document.createElement('canvas'); bg.width = W * 2; bg.height = H * 2
    const g = bg.getContext('2d'); g.scale(2, 2)
    const grd = g.createLinearGradient(0, 0, 0, H); grd.addColorStop(0, '#1b2a3f'); grd.addColorStop(1, '#0e1726')
    g.fillStyle = grd; g.fillRect(0, 0, W, H)
    for (let r = 0; r < ROWS; r++) for (let c = 0; c < COLS; c++) {
      if (s.grid[r][c] !== '#') continue
      g.fillStyle = '#5a5246'; g.fillRect(c * T, r * T, T, T)
      g.fillStyle = '#6e6556'; g.fillRect(c * T, r * T, T, 3)
      g.fillStyle = 'rgba(0,0,0,.18)'; g.fillRect(c * T + (r % 2 ? 0 : 8), r * T + 8, 1, 8)
    }
    // 門
    for (const k of ['fire', 'water']) {
      const d = s.doors[k]
      g.fillStyle = k === 'fire' ? '#5c1c10' : '#0f3157'
      g.fillRect(d.c * T + 1, (d.r - 1) * T + 2, T - 2, T * 2 - 2)
      g.strokeStyle = COL[k]; g.lineWidth = 2; g.strokeRect(d.c * T + 2, (d.r - 1) * T + 3, T - 4, T * 2 - 4)
      g.fillStyle = COL[k]; g.font = 'bold 10px sans-serif'; g.textAlign = 'center'
      g.fillText(k === 'fire' ? '火' : '水', d.c * T + T / 2, (d.r - 1) * T + 14)
    }
  }

  // 換關：先下載那一關（不存快取），舊的那關就丟掉。重來同一關不用再下載。
  let loading = 0
  async function load(i) {
    const my = ++loading
    loop.pause()
    ov.show('<b>下載關卡中…</b>')
    let lv
    try { lv = await loadLevel(i) } catch (e) {
      if (my !== loading || !ctx.alive()) return false
      ov.show('<b>關卡下載失敗</b><span>確認網路之後再試一次</span>', [['再試一次', () => load(i).then((ok) => ok && intro())]])
      return false
    }
    if (my !== loading || !ctx.alive()) return false
    s = null; bg = null                              // 先放掉上一關
    setup(newState(i, lv))
    return true
  }
  function restart() { setup(newState(s.li, s.lv)) }
  function setup(st) {
    s = st
    mem = {}
    deadT = 0
    paintBg()
    prewarm(s)
    ov.hide()
    keys.reset()
    hudText()
  }
  function hudText() {
    const g = s.gems.filter((x) => x.got).length
    hud.innerHTML = `<span>第 <b>${s.li + 1}</b> 關・${s.lv.name}</span><span>💎 <b>${g}</b>/${s.gems.length}</span><span>⏱ <b>${Math.floor(s.t)}</b> 秒</span>`
  }

  const GATE_COL = { x: '#f2c94c', y: '#bb6bd9', z: '#6fcf97' }
  const GATE_ID = { x: 1, y: 2, z: 3 }
  function draw() {
    const g = cv.g
    g.drawImage(bg, 0, 0, W, H)
    const tt = s.t
    for (let r = 0; r < ROWS; r++) for (let c = 0; c < COLS; c++) {
      const ch = s.grid[r][c]
      if (ch === 'L' || ch === 'W' || ch === 'G') {
        g.fillStyle = '#5a5246'; g.fillRect(c * T, r * T + 6, T, T - 6)
        g.fillStyle = ch === 'L' ? '#ff5a1f' : ch === 'W' ? '#2f8cff' : '#41d16a'
        const w = Math.sin(tt * 4 + c) * 1.5
        g.fillRect(c * T, r * T + 2 + w, T, 6 - w)
      } else if (GATE_COL[ch]) {
        const open = GATE_ID[ch] === 3 ? s.lever[3] : s.plate[GATE_ID[ch]]
        g.fillStyle = GATE_COL[ch]
        if (open) { g.globalAlpha = 0.18; g.fillRect(c * T + 2, r * T + 2, T - 4, T - 4); g.globalAlpha = 1 }
        else { g.fillRect(c * T + 1, r * T, T - 2, T); g.fillStyle = 'rgba(0,0,0,.25)'; g.fillRect(c * T + 6, r * T, 4, T) }
      }
    }
    for (const p of s.plates) {
      const on = s.plate[p.id]
      g.fillStyle = p.id === 1 ? GATE_COL.x : GATE_COL.y
      g.fillRect(p.c * T + 2, (p.r + 1) * T - (on ? 2 : 4), T - 4, on ? 2 : 4)
    }
    for (const l of s.levers) {
      const on = s.lever[l.id]
      g.strokeStyle = '#ddd'; g.lineWidth = 2
      g.beginPath(); g.moveTo(l.c * T + 8, (l.r + 1) * T); g.lineTo(l.c * T + (on ? 14 : 2), l.r * T + 4); g.stroke()
      g.fillStyle = GATE_COL.z; g.beginPath(); g.arc(l.c * T + (on ? 14 : 2), l.r * T + 4, 3, 0, 7); g.fill()
    }
    for (const gm of s.gems) {
      if (gm.got) continue
      const x = gm.c * T + 8, y = gm.r * T + 8 + Math.sin(tt * 3 + gm.c) * 1.5
      g.fillStyle = COL[gm.k]
      g.beginPath(); g.moveTo(x, y - 6); g.lineTo(x + 5, y); g.lineTo(x, y + 6); g.lineTo(x - 5, y); g.closePath(); g.fill()
      g.fillStyle = 'rgba(255,255,255,.6)'; g.fillRect(x - 1, y - 3, 2, 2)
    }
    for (const k of ['fire', 'water']) {
      const h = s[k]
      if (!h.alive) continue
      const x = h.x, y = h.y
      g.fillStyle = COL[k]
      g.beginPath(); g.roundRect ? g.roundRect(x, y + 4, h.w, h.h - 4, 3) : g.rect(x, y + 4, h.w, h.h - 4); g.fill()
      // 頭：火是火焰、水是水滴
      g.beginPath()
      if (k === 'fire') { g.moveTo(x, y + 6); g.quadraticCurveTo(x + h.w / 2, y - 6 + Math.sin(tt * 12) * 1.5, x + h.w, y + 6) }
      else { g.moveTo(x + h.w / 2, y - 4); g.quadraticCurveTo(x + h.w + 1, y + 6, x + h.w / 2, y + 7); g.quadraticCurveTo(x - 1, y + 6, x + h.w / 2, y - 4) }
      g.fill()
      g.fillStyle = '#fff'
      const ex = h.face > 0 ? 2 : 0
      g.fillRect(x + 2 + ex, y + 6, 2, 3); g.fillRect(x + 6 + ex, y + 6, 2, 3)
      // 誰是蔚
      if (k === her()) {
        g.fillStyle = 'rgba(255,255,255,.85)'; g.font = '8px sans-serif'; g.textAlign = 'center'
        g.fillText('蔚' + (mem.why === 'hold' ? '・踩著' : ''), x + h.w / 2, y - 7)
      }
      if (h.atDoor) { g.strokeStyle = '#fff'; g.lineWidth = 1; g.strokeRect(x - 2, y - 2, h.w + 4, h.h + 4) }
    }
  }

  let hudTick = 0
  function update() {
    if (s.dead) {
      deadT += 1 / 30
      if (deadT > 1.3) { restart(); go() }
      return
    }
    if (s.clear) return
    const mine = { l: !!keys.left, r: !!keys.right, j: !!keys.a || !!keys.up }
    const hers = brain(s, her(), mem)
    if (mem.say) {
      if (s.t - sayAt > 2.5) { ctx.line(mem.say); sayAt = s.t }
      mem.say = null
    }
    step(s, role === 'fire' ? mine : hers, role === 'fire' ? hers : mine, 1 / 30)
    for (const e of s.events) {
      if (e.e === 'gem') hudText()
      if (e.e === 'dead') {
        const you = e.who === role
        const what = { L: '岩漿', W: '水池', G: '毒液', fall: '洞' }[e.what] || ''
        ov.show(`<b>${you ? '你' : '蔚'}掉進${what}了</b><span>馬上重來…</span>`)
        ctx.react(you ? `${ctx.owner}操控的角色掉進${what}，這關要重來` : `妳操控的角色不小心掉進${what}，這關要重來`, '', [ctx.pick(you ? DIE.you : DIE.her)], { prio: true })
      }
      if (e.e === 'clear') cleared()
      if (e.e === 'lever' && e.who === role) ctx.react('他拉了拉桿幫你們開門', '', ['拉得好。'])
    }
    if (++hudTick % 15 === 0) hudText()
  }

  const loop = makeLoop({
    fps: 30, update, draw,
    onAutoPause: () => ov.show('<b>暫停中</b>', [['繼續', go]]),
  })
  function go() { ov.hide(); loop.start() }

  function cleared() {
    const g = s.gems.filter((x) => x.got).length
    const n = s.li + 1
    prog = Math.max(prog, n)
    try { localStorage.setItem('fw_prog', String(prog)) } catch {}
    const last = n >= LEVELS.length
    setTimeout(() => {
      loop.pause()
      ov.show(`<b>🎉 第 ${n} 關過了！</b><span>寶石 ${g}/${s.gems.length}・${Math.floor(s.t)} 秒</span>${last ? `<span>全部 ${LEVELS.length} 關都過了！</span>` : ''}`,
        last ? [['選關', levels], ['再玩這關', () => { ctx.again(); restart(); go() }, false]]
          : [['下一關', () => { ctx.again(); load(n).then((ok) => ok && intro()) }], ['選關', levels, false]])
    }, 400)
    ctx.finish('end', `冰火雙人第${n}關「${s.lv.name}」一起過了，寶石${g}/${s.gems.length}，${Math.floor(s.t)}秒`,
      last ? `跟${ctx.owner}合作把冰火雙人${LEVELS.length}關全部破完了` : `跟${ctx.owner}合作過了冰火雙人第${n}關`, CLEAR)
  }

  function levels() {
    const box = document.createElement('div')
    const html = `<b>選一關</b><span style="font-size:13px">${role === 'fire' ? '你是🔥火（走岩漿），蔚是💧水' : '你是💧水（走水池），蔚是🔥火'}</span>`
    ov.show(html)
    box.className = 'fw-lv'
    LEVELS.forEach((lv, i) => {
      const b = document.createElement('button'); b.type = 'button'
      b.innerHTML = `${i + 1}<small>${lv.name}</small>`
      b.disabled = i > prog
      b.addEventListener('click', (e) => { e.stopPropagation(); ctx.again(); load(i).then((ok) => ok && intro()) })
      box.appendChild(b)
    })
    ov.el.appendChild(box)
    if (s && !s.clear && !s.dead) {
      const c = document.createElement('button'); c.type = 'button'; c.className = 'fw-cont'; c.textContent = '繼續這關'
      c.addEventListener('click', (e) => { e.stopPropagation(); go() })
      ov.el.appendChild(c)
    }
  }
  function intro() {
    ov.show(`<b>第 ${s.li + 1} 關・${s.lv.name}</b><span>${s.lv.tip}</span>`, [['開始', () => { ctx.started(); go() }]])
    draw()
  }

  load(Math.min(prog, LEVELS.length - 1)).then((ok) => { if (ok) intro() })
  ctx.status = () => s && `冰火雙人第${s.li + 1}關「${s.lv.name}」，已經${Math.floor(s.t)}秒，寶石拿了${s.gems.filter((x) => x.got).length}/${s.gems.length}，他當${NAME[role]}、妳當${NAME[her()]}`
  ctx.say('要跟我合作玩冰火雙人', '你操控一個角色，妳操控另一個', ['這次你可別拖我後腿。', '跟緊我，不要亂跳。', '我當另一個，你負責不要掉下去。'])

  return () => { loop.destroy(); keys.destroy(); cv.destroy() }
}
