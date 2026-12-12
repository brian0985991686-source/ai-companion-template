// 🏓 乒乓：你在下面、蔚在上面，先拿 7 分贏。三種難度（她的反應速度和誤差不同）。
// 板子只會左右動：按住 ◀ ▶（或手指在球桌上左右拖）。球每來回一次就快一點，越打越快。
// 「💥 推」：球快碰到你的板子時按，板子往前推一下，這球會加速打回去（有冷卻）。她在普通／認真難度也會推。
// 她的板子是規則算的，不叫 AI；得分時講內建台詞或照比分講一句，結束時講一句。
// 60 幀＋球拖影，看起來比較順；切走一樣會整個停。
import { useCss, makeCanvas, makeOverlay, makeLoop, makeSeg, makeStick, roomBelow, clamp, pick } from '/arcade.js'

useCss('pg', `.pg-tip{font-size:12px;color:var(--text-3);text-align:center;margin-top:4px}
.pg-pad{margin-top:8px}
.pg-pad button.smash{width:96px;height:96px;font-size:18px;font-weight:700;background:linear-gradient(#ff8a5c,#ff5d73);color:#fff;border:0}
.pg-pad button.smash.cd{opacity:.45}`)
const W = 300, H = 420, PW = 62, PH = 9, R = 6, WIN = 7
const YOU_Y = H - 34, HER_Y = 26
const LV = {
  easy: { sp: 190, err: 38, base: 200, smash: 0 },
  mid: { sp: 250, err: 22, base: 230, smash: 0.12 },
  hard: { sp: 320, err: 11, base: 260, smash: 0.3 },
}
const MAXSP = 760            // 球最快
const RAMP = 1.045           // 每次擊球加速
const SMASH = 1.4            // 推球加速
const PUSH_T = 0.24, PUSH_CD = 0.9

export default function start(ctx) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  let lv = 'mid'
  try { lv = localStorage.getItem('pong_lv') || 'mid' } catch {}
  makeSeg(ui, [['easy', '簡單'], ['mid', '普通'], ['hard', '認真的蔚']], lv, (v) => { lv = v; try { localStorage.setItem('pong_lv', v) } catch {} })
  const hud = document.createElement('div'); hud.className = 'ac-hud'; ui.appendChild(hud)
  const cv = makeCanvas(ui, W, H, { maxH: roomBelow(ui, 150) })
  const ov = makeOverlay(cv.box)
  const keys = makeStick(ui, { axes: 'x', buttons: { a: ['💥 推', 'smash'] }, onPress: (k) => { if (k === 'a') push() } })
  keys.el.classList.add('pg-pad')
  const smashBtn = keys.el.querySelector('.smash')
  const tip = document.createElement('div'); tip.className = 'pg-tip'; tip.textContent = '左邊搖桿左右推（推越多越快），也可以在球桌上拖；球快到時按「推」殺球'; ui.appendChild(tip)

  let you, her, ball, sc, over, serveT, err = 0, errT = 0, rally = 0, hits = 0, trail = [], flash = 0, shake = 0
  // 手指拖：照拖動的距離移動（不會一碰就瞬移）
  let drag = null
  cv.cv.addEventListener('pointerdown', (e) => { drag = { id: e.pointerId, x: cv.at(e).x, px: you.x }; cv.cv.setPointerCapture?.(e.pointerId) })
  cv.cv.addEventListener('pointermove', (e) => { if (drag && e.pointerId === drag.id) you.tx = clamp(drag.px + (cv.at(e).x - drag.x) * 1.3, PW / 2, W - PW / 2) })
  const endDrag = (e) => { if (drag && e.pointerId === drag.id) drag = null }
  cv.cv.addEventListener('pointerup', endDrag); cv.cv.addEventListener('pointercancel', endDrag)

  function push() {
    if (over || !you || you.cd > 0) return
    you.push = PUSH_T; you.cd = PUSH_CD
  }
  function serve(toYou) {
    // 越後面發球越快一點（照比分加總）
    const sp = LV[lv].base * (1 + (sc.you + sc.her) * 0.03)
    const a = (Math.random() - 0.5) * 0.9
    ball = { x: W / 2, y: H / 2, vx: Math.sin(a) * sp, vy: (toYou ? 1 : -1) * Math.cos(a) * sp, hot: false }
    serveT = 0.9; rally = 0; trail = []
  }
  function hudText() {
    const sp = ball ? Math.round(Math.hypot(ball.vx, ball.vy) / LV[lv].base * 100) : 100
    hud.innerHTML = `<span>你 <b>${sc.you}</b></span><span>球速 <b>${sp}%</b>・先拿 ${WIN} 分</span><span>蔚 <b>${sc.her}</b></span>`
  }
  function hit(b, p, dirUp) {
    const off = clamp((b.x - p.x) / (PW / 2 + R), -1, 1)
    let sp = Math.hypot(b.vx, b.vy) * RAMP
    const smashed = p.push > 0
    if (smashed) sp *= SMASH
    sp = Math.min(sp, MAXSP)
    const ang = off * 1.0
    b.vx = sp * Math.sin(ang); b.vy = (dirUp ? -1 : 1) * sp * Math.cos(ang)
    b.hot = smashed
    rally++; hits++
    if (smashed) { flash = 0.25; shake = 0.18; p.push = 0; try { navigator.vibrate?.(20) } catch {} }
    hudText()
    return smashed
  }
  function update(dt) {
    if (over) return
    const L = LV[lv]
    // 你：按鍵或拖
    // 搖桿推越多走越快
    const sx = Math.abs(keys.x) > 0.12 ? keys.x : 0
    if (sx) { you.x = clamp(you.x + sx * 400 * dt, PW / 2, W - PW / 2); you.tx = you.x }
    else you.x += clamp(you.tx - you.x, -900 * dt, 900 * dt)
    you.push = Math.max(0, you.push - dt); you.cd = Math.max(0, you.cd - dt)
    her.push = Math.max(0, her.push - dt)
    smashBtn?.classList.toggle('cd', you.cd > 0)
    flash = Math.max(0, flash - dt); shake = Math.max(0, shake - dt)
    // 她：預判球會到哪；球越快她也動越快一點（不然很快就變成一直漏接）
    errT -= dt; if (errT <= 0) { errT = 0.5; err = (Math.random() - 0.5) * 2 * L.err }
    let aim = W / 2
    if (ball.vy < 0) {
      let x = ball.x + ball.vx * ((HER_Y + PH - ball.y) / ball.vy)
      let guard = 0
      while ((x < 0 || x > W) && guard++ < 8) x = x < 0 ? -x : 2 * W - x
      aim = x + err
      // 球快到又在正面：照難度有機會推
      if (L.smash && ball.y < HER_Y + 60 && Math.abs(ball.x - her.x) < PW / 2 && !her.tried) { her.tried = true; if (Math.random() < L.smash) her.push = PUSH_T }
    } else her.tried = false
    const bsp = Math.hypot(ball.vx, ball.vy)
    const herSp = L.sp * (1 + Math.max(0, bsp - L.base) / 900)
    her.x += clamp(clamp(aim, PW / 2, W - PW / 2) - her.x, -herSp * dt, herSp * dt)
    if (serveT > 0) { serveT -= dt; return }
    // 球：切小步算，快的時候也不會穿過板子
    const n = Math.max(2, Math.ceil(bsp * dt / 4))
    for (let k = 0; k < n; k++) {
      ball.x += ball.vx * dt / n; ball.y += ball.vy * dt / n
      if (ball.x < R) { ball.x = R; ball.vx = Math.abs(ball.vx) }
      if (ball.x > W - R) { ball.x = W - R; ball.vx = -Math.abs(ball.vx) }
      const yTop = YOU_Y - (you.push > 0 ? 8 : 0)
      if (ball.vy > 0 && ball.y + R >= yTop && ball.y < yTop + PH + 4 && Math.abs(ball.x - you.x) < PW / 2 + R) {
        ball.y = yTop - R
        if (hit(ball, you, true) && Math.random() < 0.5) ctx.react('他用力推球殺過來', `現在比分 ${ctx.owner}${sc.you}：妳${sc.her}，球很快`, ['哇！好快！', '欸你偷用力！', '……好球。'])
      }
      const hY = HER_Y + (her.push > 0 ? 8 : 0)
      if (ball.vy < 0 && ball.y - R <= hY + PH && ball.y > hY - 4 && Math.abs(ball.x - her.x) < PW / 2 + R) {
        ball.y = hY + PH + R
        if (hit(ball, her, false)) ctx.line(pick(['吃我這球！', '殺球！', '接好喔～']))
      }
    }
    trail.push([ball.x, ball.y]); if (trail.length > 7) trail.shift()
    if (ball.y < -12) { sc.you++; point('you') }
    else if (ball.y > H + 12) { sc.her++; point('her') }
  }
  function point(who) {
    hudText()
    if (sc.you >= WIN || sc.her >= WIN) return end()
    const fact = `${ctx.owner}${sc.you}分、妳${sc.her}分，剛剛那球來回了${rally}拍`
    if (who === 'you') ctx.react('他得了一分', fact, [pick(rally > 6 ? ['……打那麼久我手痠了。', '好啦這球算你的。'] : ['剛剛那球不算。', '哼。', '手滑。'])])
    else if (Math.random() < 0.6) ctx.react('妳得了一分', fact, ['太慢了吧。', '嘿，接不到吧。', '這球漂亮吧。'])
    serve(who === 'you')
  }
  function draw() {
    const g = cv.g
    g.save()
    if (shake > 0) g.translate((Math.random() - 0.5) * 4, (Math.random() - 0.5) * 4)
    g.fillStyle = '#0f2a1f'; g.fillRect(-4, -4, W + 8, H + 8)
    if (flash > 0) { g.fillStyle = `rgba(255,140,90,${flash * 0.6})`; g.fillRect(0, 0, W, H) }
    g.strokeStyle = 'rgba(255,255,255,.25)'; g.lineWidth = 2; g.strokeRect(4, 4, W - 8, H - 8)
    g.setLineDash([6, 6]); g.beginPath(); g.moveTo(4, H / 2); g.lineTo(W - 4, H / 2); g.stroke(); g.setLineDash([])
    g.fillStyle = 'rgba(255,255,255,.12)'; g.font = 'bold 60px sans-serif'; g.textAlign = 'center'
    g.fillText(sc.her, W / 2, H / 2 - 40); g.fillText(sc.you, W / 2, H / 2 + 90)
    // 板子（推的時候往前凸、變亮）
    const hY = HER_Y + (her.push > 0 ? 8 : 0), yY = YOU_Y - (you.push > 0 ? 8 : 0)
    g.fillStyle = her.push > 0 ? '#ffd0e6' : '#ff8fc0'; rr(g, her.x - PW / 2, hY, PW, PH)
    g.fillStyle = you.push > 0 ? '#bfe2ff' : '#4da3ff'; rr(g, you.x - PW / 2, yY, PW, PH)
    // 拖影
    trail.forEach(([x, y], i) => { g.fillStyle = ball.hot ? `rgba(255,140,90,${i / trail.length * 0.5})` : `rgba(255,255,255,${i / trail.length * 0.3})`; g.beginPath(); g.arc(x, y, R * (0.5 + i / trail.length * 0.5), 0, 7); g.fill() })
    g.fillStyle = ball.hot ? '#ffb07a' : '#fff'; g.beginPath(); g.arc(ball.x, ball.y, R, 0, 7); g.fill()
    if (serveT > 0 && !over) { g.fillStyle = 'rgba(255,255,255,.7)'; g.font = '14px sans-serif'; g.fillText('準備…', W / 2, H / 2 + 24) }
    g.restore()
  }
  function rr(g, x, y, w, h) { g.beginPath(); if (g.roundRect) g.roundRect(x, y, w, h, 4); else g.rect(x, y, w, h); g.fill() }
  const loop = makeLoop({ fps: 60, update, draw, onAutoPause: () => ov.show('<b>暫停中</b>', [['繼續', go]]) })
  function go() { ov.hide(); loop.start() }
  function end() {
    over = true; loop.pause()
    const res = sc.you > sc.her ? 'win' : 'lose'
    ctx.finish(res, `乒乓（${{ easy: '簡單', mid: '普通', hard: '認真' }[lv]}）最後比分 ${ctx.owner}${sc.you}：妳${sc.her}，總共擊球${hits}次`)
    ov.show(`<b>${res === 'win' ? '你贏了！' : '她贏了！'}</b><span>${sc.you}：${sc.her}</span>`, [['再一局', () => { ctx.again(); reset(); go() }]])
  }
  function reset() {
    you = { x: W / 2, tx: W / 2, push: 0, cd: 0 }; her = { x: W / 2, push: 0, tried: false }
    sc = { you: 0, her: 0 }; over = false; hits = 0; keys.reset(); serve(Math.random() < 0.5); hudText()
  }

  reset(); draw()
  ov.show('<b>乒乓</b><span>你在下面（藍），她在上面（粉紅）。<br>板子只左右動，球會越打越快。<br>球快到時按「💥 推」殺球！先拿 7 分贏。</span>', [['開始', () => { ctx.started(); go() }]])
  ctx.status = () => `比分 ${ctx.owner}${sc.you}：妳${sc.her}，這球已經來回${rally}拍`
  ctx.say('要跟我打乒乓', '', 'start')
  return () => { loop.destroy(); keys.destroy(); cv.destroy() }
}
