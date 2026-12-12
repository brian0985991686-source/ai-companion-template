// 🔨 打地鼠：30 秒，地鼠冒出來就點；蔚也在搶著打（她有反應時間，難度不同快慢不同）。🐋 是蔚的寵物，打到扣分！
// 規則全部在手機上跑，結束時她講一句（1 次 AI）。省電：只在地鼠出現／消失時才更新畫面，沒有一直畫。
import { useCss, makeSeg, pick, rnd } from '/arcade.js'

useCss('wk', `
.wk-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;width:min(90vw,330px);margin:10px auto 0}
.wk-grid button{aspect-ratio:1;border-radius:50%;border:0;background:radial-gradient(circle at 50% 70%,#4a3424 55%,#6b4b33 56%);font-size:clamp(34px,12vw,54px);padding:0;position:relative;overflow:hidden}
.wk-grid button span{display:block;transform:translateY(80%);transition:transform .12s ease-out}
.wk-grid button.up span{transform:translateY(0)}
.wk-grid button.hitY::after,.wk-grid button.hitH::after{position:absolute;top:4px;right:6px;font-size:16px}
.wk-grid button.hitY::after{content:"你";color:#4da3ff;font-weight:800}
.wk-grid button.hitH::after{content:"蔚";color:#ff8fc0;font-weight:800}
`)
const LV = { easy: [0.95, 0.6], mid: [0.7, 0.75], hard: [0.5, 0.88] }    // 她的反應秒數、打中的機率

export default function start(ctx) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  let lv = 'mid'
  makeSeg(ui, [['easy', '慢吞吞的蔚'], ['mid', '普通'], ['hard', '手很快的蔚']], lv, (v) => { lv = v })
  const hud = document.createElement('div'); hud.className = 'ac-hud'; ui.appendChild(hud)
  const grid = document.createElement('div'); grid.className = 'wk-grid'; ui.appendChild(grid)
  const btns = document.createElement('div'); btns.className = 'gm-btns'; ui.appendChild(btns)
  const holes = []
  for (let i = 0; i < 9; i++) {
    const b = document.createElement('button'); b.type = 'button'; b.innerHTML = '<span></span>'
    b.addEventListener('pointerdown', (e) => { e.preventDefault(); hit(i, 'you') })
    grid.appendChild(b); holes.push({ el: b, what: '', t: 0, gen: 0 })
  }
  let sc, left, timers = [], playing = false
  const later = (fn, ms) => { const t = setTimeout(fn, ms); timers.push(t); return t }
  function hudText() { hud.innerHTML = `<span>你 <b>${sc.you}</b></span><span>⏱ <b>${Math.ceil(left)}</b></span><span>蔚 <b>${sc.her}</b></span>` }
  function pop() {
    if (!playing) return
    const free = holes.map((h, i) => (h.what ? -1 : i)).filter((i) => i >= 0)
    if (free.length) {
      const i = free[rnd(free.length)], h = holes[i]
      h.what = Math.random() < 0.15 ? '🐋' : Math.random() < 0.12 ? '⭐' : '🐹'
      h.gen++
      const g = h.gen
      h.el.firstChild.textContent = h.what; h.el.classList.add('up'); h.el.classList.remove('hitY', 'hitH')
      const stay = 700 + Math.random() * 500 - (30 - left) * 10
      later(() => { if (h.gen === g && h.what) down(h) }, stay)
      // 蔚去打（不打自己的鯨魚，偶爾會手滑）
      const [react, acc] = LV[lv]
      if (h.what !== '🐋' || Math.random() < 0.08) later(() => { if (h.gen === g && h.what && Math.random() < acc) hit(i, 'her') }, react * 1000 * (0.7 + Math.random() * 0.6))
    }
    later(pop, Math.max(280, 650 - (30 - left) * 12))
  }
  function down(h) { h.what = ''; h.el.classList.remove('up') }
  function hit(i, who) {
    const h = holes[i]
    if (!playing || !h.what) return
    const pts = h.what === '🐋' ? -3 : h.what === '⭐' ? 3 : 1
    sc[who] += pts
    if (h.what === '🐋') ctx.react(who === 'you' ? '他打到妳的寵物鯨魚' : '妳不小心打到自己的鯨魚', '', [who === 'you' ? pick(['不准打我的鯨魚！', '欸！那是我的！']) : '……手滑了啦。'])
    h.el.classList.add(who === 'you' ? 'hitY' : 'hitH')
    h.gen++; h.what = ''; h.el.firstChild.textContent = pts > 0 ? '💥' : '💦'
    later(() => h.el.classList.remove('up'), 160)
    hudText()
  }
  function go() {
    timers.forEach(clearTimeout); timers = []
    sc = { you: 0, her: 0 }; left = 30; playing = true; btns.innerHTML = ''
    holes.forEach(down); hudText(); ctx.started()
    const t0 = Date.now()
    const tick = () => { left = 30 - (Date.now() - t0) / 1000; hudText(); if (left <= 0) end(); else later(tick, 250) }
    tick(); pop()
  }
  function end() {
    playing = false; timers.forEach(clearTimeout); timers = []; left = 0; holes.forEach(down); hudText()
    const res = sc.you > sc.her ? 'win' : sc.you < sc.her ? 'lose' : 'draw'
    ctx.finish(res, `打地鼠 ${ctx.owner}${sc.you}：妳${sc.her}`)
    startBtn('再一次')
  }
  function startBtn(t) {
    btns.innerHTML = ''
    const a = document.createElement('button'); a.type = 'button'; a.className = 'gm-btn pri'; a.textContent = t
    a.addEventListener('click', () => { ctx.again(); go() }); btns.appendChild(a)
  }
  // 切到別的 App：直接結束這局（不在背景跑）
  const onVis = () => { if (document.hidden && playing) { playing = false; timers.forEach(clearTimeout); timers = []; holes.forEach(down); startBtn('重新開始') } }
  document.addEventListener('visibilitychange', onVis)
  sc = { you: 0, her: 0 }; left = 30; hudText(); startBtn('開始（30 秒）')
  ctx.status = () => playing && `剩${Math.ceil(left)}秒，他${sc.you}分、妳${sc.her}分`
  ctx.say('要跟我比打地鼠', '', ['我手很快喔。', '鯨魚不准打！'])
  return () => { playing = false; timers.forEach(clearTimeout); document.removeEventListener('visibilitychange', onVis) }
}
