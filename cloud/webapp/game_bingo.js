// 🅱️ 賓果：你和蔚各有一張 5×5（1～25 亂排），輪流喊一個數字，兩張都圈起來；先連成 3 條線（橫、直、斜）的贏。
// 她挑「對自己最有利」的數字喊（規則算的），快贏時會講內建台詞；結束時講一句（1 次 AI）。
import { useCss, shuffle, pick } from '/arcade.js'

useCss('bg', `
.bg-wrap{display:flex;flex-direction:column;align-items:center;gap:8px}
.bg-card{display:grid;grid-template-columns:repeat(5,1fr);gap:4px;width:min(90vw,330px,44vh)}
.bg-card button{aspect-ratio:1;border-radius:10px;border:1px solid var(--border);background:var(--surface-2);color:var(--text);font-size:clamp(15px,5vw,22px);font-weight:800;padding:0}
.bg-card button.x{background:var(--tint);color:#fff;border-color:transparent}
.bg-card button.ln{background:#f5a623;color:#fff}
.bg-her{display:grid;grid-template-columns:repeat(5,12px);gap:2px}
.bg-her i{width:12px;height:12px;border-radius:3px;background:var(--surface-3)}
.bg-her i.x{background:var(--pink)}
.bg-top{display:flex;align-items:center;gap:10px;font-size:13px;color:var(--text-2)}
`)
const LINES = []
for (let i = 0; i < 5; i++) { LINES.push([0, 1, 2, 3, 4].map((k) => i * 5 + k)); LINES.push([0, 1, 2, 3, 4].map((k) => k * 5 + i)) }
LINES.push([0, 6, 12, 18, 24], [4, 8, 12, 16, 20])
const NEED = 3

export default function start(ctx) {
  const ui = document.createElement('div'); ui.className = 'bg-wrap'
  ctx.root.appendChild(ui)
  const top = document.createElement('div'); top.className = 'bg-top'; ui.appendChild(top)
  const hud = document.createElement('div'); hud.className = 'ac-hud'; hud.style.width = '100%'; ui.appendChild(hud)
  const card = document.createElement('div'); card.className = 'bg-card'; ui.appendChild(card)
  const btns = document.createElement('div'); btns.className = 'gm-btns'; ui.appendChild(btns)

  let you, her, called, turn, over, warned
  const lines = (c) => LINES.filter((l) => l.every((i) => called.has(c[i])))
  function reset() {
    you = shuffle([...Array(25)].map((_, i) => i + 1)); her = shuffle([...Array(25)].map((_, i) => i + 1))
    called = new Set(); turn = 'you'; over = false; warned = false; btns.innerHTML = ''
    render()
  }
  function render() {
    const yl = lines(you), hl = lines(her)
    const onLine = new Set(yl.flat())
    card.innerHTML = ''
    you.forEach((n, i) => {
      const b = document.createElement('button'); b.type = 'button'; b.textContent = n
      b.className = called.has(n) ? (onLine.has(i) ? 'ln' : 'x') : ''
      b.addEventListener('click', () => userCall(n))
      card.appendChild(b)
    })
    top.innerHTML = `<span>蔚的卡（只看得到圈了哪裡）</span><div class="bg-her">${her.map((n) => `<i class="${called.has(n) ? 'x' : ''}"></i>`).join('')}</div>`
    hud.innerHTML = `<span>你 <b>${yl.length}</b>/${NEED} 條</span><span>${over ? '結束' : turn === 'you' ? '點一個數字喊' : '她在挑…'}</span><span>蔚 <b>${hl.length}</b>/${NEED} 條</span>`
  }
  function userCall(n) {
    if (over || turn !== 'you' || called.has(n)) return
    ctx.started()
    called.add(n)
    if (check()) return
    turn = 'her'; render()
    setTimeout(herCall, 700)
  }
  function herCall() {
    if (!ctx.alive() || over) return
    // 每個沒喊過的數字：幫她多少（離連線近）－幫你多少（她看不到你的卡，只能猜：不管）
    let bestN = 0, bv = -1
    for (let n = 1; n <= 25; n++) {
      if (called.has(n)) continue
      const i = her.indexOf(n)
      let v = 0
      for (const l of LINES) if (l.includes(i)) { const got = l.filter((k) => called.has(her[k])).length; v += [1, 2, 4, 9, 30][got] }
      v += Math.random() * 2
      if (v > bv) { bv = v; bestN = n }
    }
    called.add(bestN)
    ctx.line(`我喊 ${bestN}。`)
    if (check()) return
    const hl = lines(her).length
    if (hl === NEED - 1 && !warned) { warned = true; setTimeout(() => ctx.alive() && !over && ctx.react('妳的賓果只差一條線了', '', ['我只差一條了喔～', '嘿，聽牌了。'], { prio: true }), 900) }
    turn = 'you'; render()
  }
  function check() {
    const yl = lines(you).length, hl = lines(her).length
    if (yl >= NEED || hl >= NEED) {
      over = true; render()
      const res = yl >= NEED && hl >= NEED ? 'draw' : yl >= NEED ? 'win' : 'lose'
      ctx.finish(res, `賓果喊了${called.size}個數字，${ctx.owner}${yl}條：妳${hl}條`)
      const a = document.createElement('button'); a.type = 'button'; a.className = 'gm-btn pri'; a.textContent = '再一局'
      a.addEventListener('click', () => { ctx.again(); reset() }); btns.appendChild(a)
      return true
    }
    return false
  }
  reset()
  ctx.status = () => `他連了${lines(you).length}條、妳${lines(her).length}條，要先到${NEED}條`
  ctx.say('要跟我玩賓果', '先連三條線的贏', ['你先喊。', '我的卡不給你看。'])
}
