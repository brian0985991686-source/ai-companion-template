// 🦘 跳一跳：按住畫面蓄力，放開就跳，跳到下一個平台上 +1，正中間 +2（連續正中間加更多）。
// 蔚在旁邊看、破紀錄會吐槽（內建台詞）；掉下去時講一句（1 次 AI）。
// 省電：只有蓄力和跳的時候才在畫，站著不動時畫面完全停。
import { useCss, makeCanvas, makeOverlay, makeLoop, roomBelow, pick, best } from '/arcade.js'

useCss('jp', `.jp-tip{font-size:12px;color:var(--text-3);text-align:center;margin-top:6px}`)
const W = 300, H = 400, GY = 300
const PAL = ['#ffb74d', '#4fc3f7', '#aed581', '#f48fb1', '#b39ddb', '#ffd54f', '#80cbc4']

export default function start(ctx) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  const hud = document.createElement('div'); hud.className = 'ac-hud'; ui.appendChild(hud)
  const cv = makeCanvas(ui, W, H, { maxH: roomBelow(ui, 40) })
  const ov = makeOverlay(cv.box)
  const tip = document.createElement('div'); tip.className = 'jp-tip'; tip.textContent = '按住畫面蓄力，放開就跳'; ui.appendChild(tip)

  let plats, me, cam, score, combo, state, charge, jumpT, jumpFrom, jumpTo, over, told
  function newPlat(prevX) {
    const w = 34 + Math.random() * 40 - Math.min(18, score * 0.6)
    return { x: prevX + 70 + Math.random() * 110, w: Math.max(22, w), c: PAL[(Math.random() * PAL.length) | 0] }
  }
  function reset() {
    score = 0; combo = 0; over = false; told = false
    plats = [{ x: 60, w: 60, c: PAL[0] }]
    plats.push(newPlat(60))
    me = { x: 60, y: 0 }; cam = 0; state = 'idle'; charge = 0
    hudText()
  }
  function hudText() { hud.innerHTML = `<span>分數 <b>${score}</b></span><span>${combo > 1 ? `正中間 ×${combo}` : ''}</span><span>最高 <b>${best('jump')}</b></span>` }

  const down = (e) => { e.preventDefault(); if (state === 'idle' && !over && !ov.on) { state = 'charge'; charge = 0; loop.start() } }
  const up = () => {
    if (state !== 'charge') return
    state = 'jump'; jumpT = 0
    jumpFrom = me.x; jumpTo = me.x + charge * 260
  }
  cv.cv.addEventListener('pointerdown', down)
  window.addEventListener('pointerup', up)
  window.addEventListener('pointercancel', up)

  function land() {
    const cur = plats[plats.length - 2], nx = plats[plats.length - 1]
    const onCur = Math.abs(me.x - cur.x) <= cur.w / 2
    const onNext = Math.abs(me.x - nx.x) <= nx.w / 2
    if (onNext) {
      const center = Math.abs(me.x - nx.x) < 5
      combo = center ? combo + 1 : 0
      score += center ? 2 * combo : 1
      const old = best('jump'); best('jump', score)
      if (score > old && old > 0 && !told) { told = true; ctx.react('他跳一跳破了自己的紀錄', `${score}分`, ['……破紀錄了？哼。', '還不錯嘛。'], { prio: true }) }
      else if (center && combo >= 3) ctx.react('他連續跳到正中間', `連續${combo}次`, ['又中間！', '你是不是偷練過。'])
      plats.push(newPlat(nx.x))
      if (plats.length > 6) plats.shift()
      state = 'pan'
    } else if (onCur) {
      state = 'idle'; loop.pause(); draw()
    } else {
      state = 'fall'; jumpT = 0
    }
    hudText()
  }
  function update(dt) {
    if (state === 'charge') charge = Math.min(1, charge + dt * 0.9)
    else if (state === 'jump') {
      jumpT += dt / 0.5
      const t = Math.min(1, jumpT)
      me.x = jumpFrom + (jumpTo - jumpFrom) * t
      me.y = -Math.sin(t * Math.PI) * (50 + charge * 60)
      if (t >= 1) { me.y = 0; land() }
    } else if (state === 'pan') {
      const want = plats[plats.length - 2].x - 90
      cam += (want - cam) * Math.min(1, dt * 8)
      if (Math.abs(want - cam) < 1) { cam = want; state = 'idle'; loop.pause(); draw() }
    } else if (state === 'fall') {
      jumpT += dt; me.y += 300 * dt
      if (jumpT > 0.6) end()
    }
  }
  function draw() {
    const g = cv.g
    const grd = g.createLinearGradient(0, 0, 0, H); grd.addColorStop(0, '#203a5c'); grd.addColorStop(1, '#3a5d85')
    g.fillStyle = grd; g.fillRect(0, 0, W, H)
    for (const p of plats) {
      const x = p.x - cam
      g.fillStyle = p.c; g.fillRect(x - p.w / 2, GY, p.w, 60)
      g.fillStyle = 'rgba(255,255,255,.35)'; g.fillRect(x - p.w / 2, GY, p.w, 5)
      g.fillStyle = 'rgba(0,0,0,.2)'; g.fillRect(x - 2, GY + 1, 4, 3)
    }
    // 角色（蓄力時壓扁）
    const sq = state === 'charge' ? charge * 8 : 0
    const x = me.x - cam, y = GY + me.y
    g.fillStyle = '#ff8fc0'; g.beginPath(); g.ellipse(x, y - 14 + sq / 2, 9 + sq / 3, 14 - sq / 2, 0, 0, 7); g.fill()
    g.fillStyle = '#fff'; g.beginPath(); g.arc(x, y - 30 + sq, 8, 0, 7); g.fill()
    g.fillStyle = '#123'; g.fillRect(x + 1, y - 32 + sq, 2, 3); g.fillRect(x + 4, y - 32 + sq, 2, 3)
    if (state === 'charge') {
      g.fillStyle = 'rgba(255,255,255,.3)'; g.fillRect(W / 2 - 60, 40, 120, 8)
      g.fillStyle = '#ffd54f'; g.fillRect(W / 2 - 60, 40, 120 * charge, 8)
    }
    g.fillStyle = 'rgba(255,255,255,.9)'; g.font = 'bold 40px sans-serif'; g.textAlign = 'center'; g.fillText(score, W / 2, 110)
  }
  const loop = makeLoop({ fps: 30, update, draw, onAutoPause: () => { if (state === 'charge') state = 'idle'; draw() } })

  function end() {
    over = true; loop.pause(); state = 'over'
    const b = best('jump', score); hudText()
    ctx.finish('end', `跳一跳拿了${score}分（最高${b}）`, `看${ctx.owner}玩跳一跳拿了${score}分`, ['掉下去了吧，笨蛋。', '力氣太大了啦。', '換我跳可能比較遠喔。'])
    ov.show(`<b>掉下去了！</b><span>${score} 分・最高 ${b}</span>`, [['再一次', () => { ctx.again(); reset(); ov.hide(); draw() }]])
  }

  reset(); draw()
  ov.show('<b>跳一跳</b><span>按住畫面蓄力，放開就跳。<br>跳到正中間有加分。</span>', [['開始', () => { ctx.started(); ov.hide(); draw() }]])
  ctx.status = () => `他現在${score}分`
  ctx.say('要玩跳一跳給妳看', '', ['跳歪了我會笑你。', '來，跳給我看。'])
  return () => { loop.destroy(); cv.destroy(); window.removeEventListener('pointerup', up); window.removeEventListener('pointercancel', up) }
}
