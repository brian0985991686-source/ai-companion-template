// 🍓 接水果：60 秒。合作＝兩個籃子的分數加起來衝紀錄；比賽＝看誰接得多。💣 扣分、⭐ 加很多。
// 蔚的籃子去接「離她近、你接不到」的水果（規則算的），不叫 AI。結束時她講一句。
import { useCss, makeCanvas, makeOverlay, makeLoop, makeSeg, makeStick, roomBelow, clamp, pick, rnd, best } from '/arcade.js'

useCss('fr', `.fr-tip{font-size:12px;color:var(--text-3);text-align:center;margin-top:6px}`)

const W = 300, H = 400, BW = 46, BY = H - 30
const FRUIT = [['🍓', 1], ['🍎', 1], ['🍊', 1], ['🍇', 1], ['🍌', 1], ['🍉', 2], ['⭐', 5], ['💣', -3]]

// emoji 先畫成小圖，之後每幀貼圖（比每幀畫字省很多）
const sprites = {}
function sprite(e) {
  if (sprites[e]) return sprites[e]
  const c = document.createElement('canvas'); c.width = c.height = 48
  const g = c.getContext('2d'); g.font = '38px sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(e, 24, 27)
  return (sprites[e] = c)
}

export default function start(ctx) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  let mode = 'coop'
  makeSeg(ui, [['coop', '🤝 合作衝分'], ['vs', '⚔️ 跟她比']], mode, (v) => { mode = v; if (!loop.running) { reset(); draw() } })
  const hud = document.createElement('div'); hud.className = 'ac-hud'; ui.appendChild(hud)
  const cv = makeCanvas(ui, W, H, { maxH: roomBelow(ui, 200) })
  const ov = makeOverlay(cv.box)
  const tip = document.createElement('div'); tip.className = 'fr-tip'; tip.textContent = '用搖桿或手指左右滑移動你的籃子'; ui.appendChild(tip)

  let you, her, items, t, spawnT, sc, over
  const target = { x: W * 0.3 }
  const stick = makeStick(ui, { axes: 'x' })   // 搖桿（推越多走越快），手指在畫面上拖照舊
  cv.cv.addEventListener('pointerdown', (e) => { target.x = cv.at(e).x })
  cv.cv.addEventListener('pointermove', (e) => { if (e.buttons || e.pointerType !== 'mouse') target.x = cv.at(e).x })

  function reset() {
    you = { x: W * 0.3 }; her = { x: W * 0.7 }; items = []; t = 60; spawnT = 0; sc = { you: 0, her: 0 }; over = false; hudText()
  }
  function hudText() {
    const tt = Math.ceil(t)
    hud.innerHTML = mode === 'coop'
      ? `<span>⏱ <b>${tt}</b></span><span>一起 <b>${sc.you + sc.her}</b> 分</span><span>你 ${sc.you}・蔚 ${sc.her}</span>`
      : `<span>⏱ <b>${tt}</b></span><span>你 <b>${sc.you}</b></span><span>蔚 <b>${sc.her}</b></span>`
  }

  function update(dt) {
    if (over) return
    t -= dt
    if (t <= 0) return end()
    spawnT -= dt
    const rate = 0.55 - (60 - t) * 0.004
    if (spawnT <= 0) {
      spawnT = rate
      const r = Math.random()
      const f = r < 0.12 ? FRUIT[7] : r < 0.16 ? FRUIT[6] : FRUIT[rnd(6)]
      items.push({ x: 16 + Math.random() * (W - 32), y: -12, v: 90 + Math.random() * 60 + (60 - t) * 1.5, e: f[0], p: f[1] })
    }
    if (Math.abs(stick.x) > 0.12) target.x = you.x + stick.x * 60
    you.x += clamp(clamp(target.x, BW / 2, W - BW / 2) - you.x, -600 * dt, 600 * dt)
    // 蔚：挑她來得及接、而且你比較遠的；避開炸彈
    let aim = her.x, bestT = 1e9
    for (const it of items) {
      if (it.p < 0) continue
      const tt = (BY - it.y) / it.v
      if (tt < 0) continue
      const reach = Math.abs(it.x - her.x) / 210
      const yours = Math.abs(it.x - you.x) / 600
      if (reach > tt + 0.05) continue
      if (mode === 'coop' && yours < tt && Math.abs(it.x - you.x) < Math.abs(it.x - her.x)) continue
      const v = tt - it.p * 0.15
      if (v < bestT) { bestT = v; aim = it.x }
    }
    for (const it of items) if (it.p < 0 && Math.abs(it.x - aim) < BW * 0.7 && (BY - it.y) / it.v < 0.6) aim += aim > it.x ? 30 : -30
    her.x += clamp(clamp(aim, BW / 2, W - BW / 2) - her.x, -210 * dt, 210 * dt)
    for (const it of items) {
      it.y += it.v * dt
      if (it.y >= BY - 6 && it.y <= BY + 10 && !it.done) {
        for (const [who, b] of [['you', you], ['her', her]]) {
          if (Math.abs(it.x - b.x) < BW / 2 + 6) {
            it.done = true; sc[who] = Math.max(0, sc[who] + it.p)
            if (it.p < 0 && who === 'her') ctx.react('妳的籃子接到炸彈被扣分', '', ['啊！炸彈！', '……沒看到啦。'])
            if (it.p >= 5 && who === 'you') ctx.react('他接到星星加了很多分', '', ['星星被你搶走了！', '運氣真好。'])
            break
          }
        }
      }
    }
    items = items.filter((it) => !it.done && it.y < H + 20)
    hudText()
  }
  function draw() {
    const g = cv.g
    const grd = g.createLinearGradient(0, 0, 0, H); grd.addColorStop(0, '#13304a'); grd.addColorStop(1, '#1d4b38')
    g.fillStyle = grd; g.fillRect(0, 0, W, H)
    for (const it of items) g.drawImage(sprite(it.e), it.x - 14, it.y - 14, 28, 28)
    for (const [b, col, nm] of [[you, '#4da3ff', '你'], [her, '#ff8fc0', '蔚']]) {
      g.fillStyle = col
      g.beginPath(); g.moveTo(b.x - BW / 2, BY); g.lineTo(b.x + BW / 2, BY); g.lineTo(b.x + BW / 2 - 6, BY + 16); g.lineTo(b.x - BW / 2 + 6, BY + 16); g.closePath(); g.fill()
      g.fillStyle = '#fff'; g.font = 'bold 10px sans-serif'; g.textAlign = 'center'; g.fillText(nm, b.x, BY + 12)
    }
  }
  const loop = makeLoop({ fps: 30, update, draw, onAutoPause: () => ov.show('<b>暫停中</b>', [['繼續', go]]) })
  function go() { ov.hide(); loop.start() }

  function end() {
    over = true; loop.pause(); hudText()
    if (mode === 'coop') {
      const tot = sc.you + sc.her, b = best('fruit_coop', tot)
      ctx.finish('end', `合作接水果一起 ${tot} 分（${ctx.owner}${sc.you}、妳${sc.her}）`, `跟${ctx.owner}合作接水果拿了${tot}分`, ['我接得比你多喔。', '一起衝分也不錯嘛。'])
      ov.show(`<b>一起 ${tot} 分！</b><span>你 ${sc.you}・蔚 ${sc.her}<br>最高紀錄 ${b}</span>`, [['再一次', again]])
    } else {
      const res = sc.you > sc.her ? 'win' : sc.you < sc.her ? 'lose' : 'draw'
      ctx.finish(res, `接水果 ${ctx.owner}${sc.you}：妳${sc.her}`)
      ov.show(`<b>${res === 'win' ? '你贏了！' : res === 'lose' ? '她贏了！' : '平手'}</b><span>你 ${sc.you}・蔚 ${sc.her}</span>`, [['再一次', again]])
    }
  }
  function again() { ctx.again(); reset(); go() }

  reset(); draw()
  ov.show('<b>接水果</b><span>60 秒，左右滑移動籃子。<br>⭐ +5　🍉 +2　💣 −3</span>', [['開始', () => { ctx.started(); go() }]])
  ctx.status = () => `剩${Math.ceil(t)}秒，${mode === 'coop' ? '合作' : '比賽'}，他${sc.you}分、妳${sc.her}分`
  ctx.say('要跟我玩接水果', '', ['我會接得比你多。', '炸彈不要接喔，笨蛋。'])
  return () => { loop.destroy(); cv.destroy(); stick.destroy() }
}
