// ✌️ 剪刀石頭布：三戰兩勝。她會偷偷記你常出什麼（你連出同一個，她會猜到）。
const css = `
.rp-vs{display:flex;align-items:center;justify-content:center;gap:22px;margin:10px 0;font-size:64px;min-height:84px}
.rp-vs small{font-size:15px;color:var(--text-3)}
.rp-vs .shake{animation:rp-shake .18s ease-in-out 3}
@keyframes rp-shake{50%{transform:translateY(-14px) rotate(-8deg)}}
.rp-pick{display:flex;gap:12px;justify-content:center;margin-top:12px}
.rp-pick button{width:88px;height:88px;border-radius:22px;border:1px solid var(--border);background:var(--surface-2);font-size:44px}
.rp-pick button:active{transform:scale(.94)}
`
const H = ['✊', '✌️', '🖐️']           // 石頭 剪刀 布
const NAME = ['石頭', '剪刀', '布']
const beats = (a, b) => (a === 0 && b === 1) || (a === 1 && b === 2) || (a === 2 && b === 0)

export default function start(ctx) {
  const st = document.createElement('style'); st.textContent = css; ctx.root.appendChild(st)
  const ui = document.createElement('div')
  ui.innerHTML = `<div class="gm-score" id="rp-s"></div><div class="rp-vs"><span id="rp-y">❔</span><small>VS</small><span id="rp-h">❔</span></div>
    <div class="gm-big" id="rp-m">出拳吧</div><div class="rp-pick" id="rp-p"></div><div class="gm-btns" id="rp-a"></div>`
  ctx.root.appendChild(ui)
  const $ = (id) => ui.querySelector('#' + id)
  let you = 0, her = 0, busy = false, hist = [], rounds = 0
  const sc = () => { $('rp-s').textContent = `三戰兩勝・你 ${you}：她 ${her}` }
  H.forEach((h, i) => {
    const b = document.createElement('button'); b.type = 'button'; b.textContent = h; b.setAttribute('aria-label', NAME[i])
    b.addEventListener('click', () => throwIt(i)); $('rp-p').appendChild(b)
  })
  function herPick() {
    // 你最近兩次出一樣 → 她出剋你的；否則隨機
    const n = hist.length
    if (n >= 2 && hist[n - 1] === hist[n - 2] && Math.random() < 0.7) return (hist[n - 1] + 2) % 3
    return Math.floor(Math.random() * 3)
  }
  function throwIt(i) {
    if (busy || you >= 2 || her >= 2) return
    busy = true; ctx.started()
    const y = $('rp-y'), h = $('rp-h')
    y.textContent = '✊'; h.textContent = '✊'
    y.classList.add('shake'); h.classList.add('shake')
    $('rp-m').textContent = '剪刀…石頭…布！'
    setTimeout(() => {
      if (!ctx.alive()) return
      y.classList.remove('shake'); h.classList.remove('shake')
      const k = herPick()
      hist.push(i); rounds++
      y.textContent = H[i]; h.textContent = H[k]
      busy = false
      if (i === k) { $('rp-m').textContent = '平手，再一次'; ctx.line(ctx.pick(['再來。', '學我喔？', '心有靈犀？才怪。'])); return }
      if (beats(i, k)) { you++; $('rp-m').textContent = '你贏這一拳' } else { her++; $('rp-m').textContent = '她贏這一拳' }
      sc()
      if (you >= 2 || her >= 2) {
        const res = you > her ? 'win' : 'lose'
        $('rp-m').textContent = res === 'win' ? '你贏了！' : '她贏了！'
        ctx.finish(res, `三戰兩勝 ${ctx.owner}${you}：妳${her}`, res === 'win' ? `剪刀石頭布三戰兩勝輸給${ctx.owner}` : `剪刀石頭布三戰兩勝贏了${ctx.owner}`)
        const a = document.createElement('button'); a.type = 'button'; a.className = 'gm-btn pri'; a.textContent = '再來'
        a.addEventListener('click', reset); $('rp-a').appendChild(a)
      } else if (beats(i, k)) ctx.react('他贏了這一拳', `${ctx.owner}${you}：妳${her}`, ['哼。', '剛剛手滑。', '下一拳你完了。'])
      else ctx.react('妳贏了這一拳', `${ctx.owner}${you}：妳${her}`, ['太好猜了吧。', '我就知道你會出' + NAME[i] + '。', '嘿嘿。'])
    }, 620)
  }
  function reset() {
    ctx.again(); you = 0; her = 0; rounds = 0
    $('rp-a').innerHTML = ''; $('rp-y').textContent = '❔'; $('rp-h').textContent = '❔'; $('rp-m').textContent = '出拳吧'; sc()
  }
  reset()
  ctx.say('要玩剪刀石頭布三戰兩勝', '', 'start')
}
