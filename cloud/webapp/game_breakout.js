// 🧱 合作打磚塊：底下兩塊板子，你顧左邊（藍）、蔚顧右邊（粉紅）。球掉下去扣共用的命。
// 蔚的板子是規則算的（預測球落點，會有一點誤差，偶爾漏接），不叫 AI。每過一關／結束她講一句。
import { useCss, makeCanvas, makeOverlay, makeLoop, makeStick, roomBelow, clamp, pick, best } from '/arcade.js'

useCss('bo', `.bo-tip{font-size:12px;color:var(--text-3);text-align:center;margin-top:6px}`)

const W = 300, H = 400, PW = 64, PH = 8, PY = H - 24, R = 5
const COLORS = ['#ff6b6b', '#ffa94d', '#ffd43b', '#69db7c', '#4dabf7', '#b197fc']

export default function start(ctx) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  const hud = document.createElement('div'); hud.className = 'ac-hud'; ui.appendChild(hud)
  const cv = makeCanvas(ui, W, H, { maxH: roomBelow(ui, 200) })
  const ov = makeOverlay(cv.box)
  const tip = document.createElement('div'); tip.className = 'bo-tip'; tip.textContent = '用搖桿或手指在畫面上左右滑，移動你的藍色板子（左半邊）'; ui.appendChild(tip)

  let lvl, lives, score, bricks, balls, you, her, over, herErr = 0, herT = 0, held = true
  // 你的板子：手指在哪就跟到哪（只在左半邊）
  const target = { x: W * 0.25 }
  const mv = (e) => { target.x = cv.at(e).x; if (held && loop.running) launch() }
  cv.cv.addEventListener('pointerdown', mv)
  // 搖桿也可以（推越多走越快），手指在畫面上拖照舊
  const stick = makeStick(ui, { axes: 'x', onDir: () => { if (held && loop.running) launch() } })
  cv.cv.addEventListener('pointermove', (e) => { if (e.buttons || e.pointerType !== 'mouse') target.x = cv.at(e).x })

  function newLevel() {
    bricks = []
    const rows = Math.min(7, 3 + lvl)
    for (let r = 0; r < rows; r++) for (let c = 0; c < 8; c++) {
      if (lvl > 2 && (r + c + lvl) % 7 === 0) continue
      bricks.push({ x: 6 + c * 36, y: 40 + r * 16, w: 32, h: 12, hp: lvl > 3 && r < 2 ? 2 : 1, col: COLORS[r % COLORS.length] })
    }
    resetBall()
  }
  function resetBall() {
    balls = [{ x: W / 2, y: PY - 20, vx: 0, vy: 0 }]
    held = true
  }
  function launch() {
    if (!held) return
    held = false
    const sp = 190 + lvl * 15
    balls[0].vx = (Math.random() < 0.5 ? -1 : 1) * sp * 0.5
    balls[0].vy = -sp * 0.86
  }
  function hudText() {
    hud.innerHTML = `<span>第 <b>${lvl}</b> 關</span><span>分數 <b>${score}</b></span><span>${'❤️'.repeat(Math.max(0, lives))}</span>`
  }

  function paddleHit(b, p) {
    if (b.vy > 0 && b.y + R >= PY && b.y + R <= PY + PH + 6 && b.x >= p.x - PW / 2 - R && b.x <= p.x + PW / 2 + R) {
      const off = (b.x - p.x) / (PW / 2)
      const sp = Math.hypot(b.vx, b.vy) * 1.01
      const ang = off * 1.05
      b.vx = sp * Math.sin(ang); b.vy = -sp * Math.cos(ang)
      b.y = PY - R
      return true
    }
    return false
  }

  function update(dt) {
    if (over) return
    if (Math.abs(stick.x) > 0.12) target.x = you.x + stick.x * 60
    you.x += clamp(clamp(target.x, PW / 2, W / 2 + 10) - you.x, -520 * dt, 520 * dt)
    // 蔚：球往下時預測落點；有誤差，偶爾慢半拍
    herT -= dt
    const b0 = balls[0]
    let aim = W * 0.75
    if (b0 && !held && b0.vy > 0) {
      let x = b0.x + b0.vx * ((PY - b0.y) / b0.vy)
      while (x < 0 || x > W) x = x < 0 ? -x : 2 * W - x       // 牆壁反彈
      if (herT <= 0) { herErr = (Math.random() - 0.5) * (18 + lvl * 4); herT = 0.6 }
      aim = x + herErr
    }
    her.x += clamp(clamp(aim, W / 2 - 10, W - PW / 2) - her.x, -230 * dt, 230 * dt)
    if (held) { balls[0].x = you.x; balls[0].y = PY - R - 1; return }
    for (const b of balls) {
      const steps = 3
      for (let k = 0; k < steps; k++) {
        b.x += b.vx * dt / steps; b.y += b.vy * dt / steps
        if (b.x < R) { b.x = R; b.vx = Math.abs(b.vx) }
        if (b.x > W - R) { b.x = W - R; b.vx = -Math.abs(b.vx) }
        if (b.y < R + 20) { b.y = R + 20; b.vy = Math.abs(b.vy) }
        if (paddleHit(b, you) || paddleHit(b, her)) continue
        for (const br of bricks) {
          if (br.hp <= 0) continue
          if (b.x + R > br.x && b.x - R < br.x + br.w && b.y + R > br.y && b.y - R < br.y + br.h) {
            br.hp--
            const ox = Math.min(b.x + R - br.x, br.x + br.w - (b.x - R)), oy = Math.min(b.y + R - br.y, br.y + br.h - (b.y - R))
            if (ox < oy) b.vx = -b.vx; else b.vy = -b.vy
            if (br.hp <= 0) { score += 10; hudText() }
            break
          }
        }
      }
    }
    bricks = bricks.filter((br) => br.hp > 0)
    const fell = balls.filter((b) => b.y > H + 10)
    if (fell.length) {
      const b = fell[0]
      lives--; hudText()
      ctx.react(b.x > W / 2 ? '妳顧的右邊漏接了，扣一條命' : '他顧的左邊漏接了，扣一條命', `剩${lives}條命`, [b.x > W / 2 ? pick(['……我的錯，好啦。', '剛剛那顆太快了！', '不准笑。']) : pick(['你那邊啦！', '要接啊笨蛋。', '我還以為你會接到。'])], { prio: true })
      if (lives <= 0) return lose()
      resetBall()
    }
    if (!bricks.length) win()
  }
  function draw() {
    const g = cv.g
    g.fillStyle = '#0d1626'; g.fillRect(0, 0, W, H)
    g.fillStyle = 'rgba(255,255,255,.05)'; g.fillRect(W / 2 - 0.5, PY - 40, 1, 60)
    for (const br of bricks) {
      g.fillStyle = br.col; g.globalAlpha = br.hp > 1 ? 1 : 0.85
      g.fillRect(br.x, br.y, br.w, br.h)
      if (br.hp > 1) { g.fillStyle = 'rgba(255,255,255,.5)'; g.fillRect(br.x + 2, br.y + 2, br.w - 4, 2) }
    }
    g.globalAlpha = 1
    g.fillStyle = '#4da3ff'; g.fillRect(you.x - PW / 2, PY, PW, PH)
    g.fillStyle = '#ff8fc0'; g.fillRect(her.x - PW / 2, PY, PW, PH)
    g.fillStyle = '#fff'; g.font = '9px sans-serif'; g.textAlign = 'center'
    g.fillText('你', you.x, PY + PH + 10); g.fillText('蔚', her.x, PY + PH + 10)
    for (const b of balls) { g.beginPath(); g.arc(b.x, b.y, R, 0, 7); g.fill() }
    if (held) { g.fillStyle = 'rgba(255,255,255,.8)'; g.font = '13px sans-serif'; g.fillText('點一下發球', W / 2, H / 2 + 40) }
  }
  const loop = makeLoop({ fps: 30, update, draw, onAutoPause: () => ov.show('<b>暫停中</b>', [['繼續', go]]) })
  function go() { ov.hide(); loop.start() }

  function win() {
    loop.pause(); over = true
    ctx.finish('end', `合作打磚塊第${lvl}關清空了，${score}分`, `跟${ctx.owner}合作把打磚塊第${lvl}關清空`, ['我右邊顧得很好吧。', '一起打果然比較快。', '下一關！'])
    ov.show(`<b>🎉 第 ${lvl} 關清空！</b><span>${score} 分</span>`, [['下一關', () => { ctx.again(); lvl++; lives = Math.min(5, lives + 1); over = false; newLevel(); hudText(); go() }]])
  }
  function lose() {
    loop.pause(); over = true
    const b = best('breakout', score)
    ctx.finish('end', `合作打磚塊到第${lvl}關，${score}分`, `跟${ctx.owner}玩合作打磚塊，命用完了`, ['再一次，這次我會接好。', '……下次你多接一點。'])
    ov.show(`<b>命用完了</b><span>${score} 分・最高 ${b}</span>`, [['再一次', () => { ctx.again(); reset(); go() }]])
  }
  function reset() { lvl = 1; lives = 3; score = 0; over = false; you = { x: W * 0.25 }; her = { x: W * 0.75 }; newLevel(); hudText() }

  reset(); draw()
  ov.show('<b>合作打磚塊</b><span>你顧左邊（藍），蔚顧右邊（粉紅）。<br>手指左右滑移動板子，點一下發球。</span>', [['開始', () => { ctx.started(); go() }]])
  ctx.status = () => `第${lvl}關，磚塊剩${bricks.length}塊，剩${lives}條命，${score}分`
  ctx.say('要跟我合作打磚塊', '妳顧右邊、他顧左邊', ['右邊交給我，你顧好你那邊。', '漏接的人要被笑喔。'])
  return () => { loop.destroy(); cv.destroy(); stick.destroy() }
}
