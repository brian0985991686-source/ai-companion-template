// 💭 你想她猜：你心裡想一樣東西（動物、食物、東西、人物、地方…），她一題一題問是非題，最多 20 題。
// 每一題都是雲端 AI 用她的語氣問的。她猜中＝她贏；20 題都沒中＝你贏。
const MAX = 20
const ANS = [['是', '是'], ['不是', '不是'], ['有一點', '有一點'], ['不知道', '不知道']]

export default async function start(ctx, ld) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  let qa = [], cur = null, done = false, busy = false

  function intro() {
    ctx.again()
    qa = []; cur = null; done = false
    ui.innerHTML = `<div class="gm-big">心裡想好一樣東西</div>
      <div class="gm-hint" style="font-size:14px;line-height:1.6">動物、食物、東西、人物、地方都可以。<br>不用打出來，她會用是非題一題一題問，最多 ${MAX} 題。</div>
      <div class="gm-btns"><button type="button" class="gm-btn pri" id="t-go">想好了，問吧</button></div>`
    ui.querySelector('#t-go').addEventListener('click', () => { ctx.started(); ask() })
  }

  function view(thinking) {
    const n = qa.length + 1
    ui.innerHTML = `<div class="gm-score">第 ${Math.min(n, MAX)} / ${MAX} 題</div>
      <div class="gm-big" style="font-size:19px;line-height:1.5">${thinking ? '<span class="gm-think">…</span>' : ctx.esc(cur.q)}</div>
      <div class="gm-btns" id="t-btns"></div>
      <div class="gm-hint" id="t-log" style="text-align:left;line-height:1.7;max-height:30vh;overflow:auto"></div>`
    ui.querySelector('#t-log').innerHTML = qa.map((x, i) => `${i + 1}. ${ctx.esc(x.q)} → <b>${ctx.esc(x.a)}</b>`).reverse().join('<br>')
  }

  async function ask(giveUp) {
    if (busy || done) return
    busy = true
    view(true)
    let j = null
    try { j = await ctx.ai('twenty', { qa, give_up: !!giveUp }, 30000) } catch (e) { j = null }
    busy = false
    if (!ctx.alive()) return
    if (!j) {
      ui.querySelector('.gm-big').textContent = '她卡住了（網路或 AI 額度）'
      const b = document.createElement('button'); b.type = 'button'; b.className = 'gm-btn pri'; b.textContent = '再試一次'
      b.addEventListener('click', () => ask(giveUp)); ui.querySelector('#t-btns').appendChild(b)
      return
    }
    cur = j
    view(false)
    ctx.line(j.say && !j.q.includes(j.say) ? `${j.say}${/[。！？!?…]$/.test(j.say) ? '' : '，'}${j.q}` : j.q)
    const box = ui.querySelector('#t-btns')
    const mk = (t, fn, pri) => { const b = document.createElement('button'); b.type = 'button'; b.className = 'gm-btn' + (pri ? ' pri' : ''); b.textContent = t; b.addEventListener('click', fn); box.appendChild(b) }
    if (j.kind === 'guess') {
      mk('猜對了！', () => end(true), true)
      mk('不對', () => { qa.push({ q: j.q, a: '不是' }); next() })
    } else {
      for (const [t, v] of ANS) mk(t, () => { qa.push({ q: j.q, a: v }); next() }, v === '是')
    }
  }

  function next() {
    if (qa.length >= MAX) return askReveal()
    ask(qa.length === MAX - 1)
  }

  function askReveal() {
    done = true
    ui.innerHTML = `<div class="gm-big">${MAX} 題用完了，她沒猜到！</div>
      <div class="gm-input"><input id="t-ans" type="text" placeholder="告訴她答案是什麼（可以不打）" enterkeyhint="done"><button type="button" class="gm-btn pri" id="t-ok">好</button></div>`
    const fin = () => {
      const a = ui.querySelector('#t-ans').value.trim().slice(0, 20)
      ctx.finish('win', a ? `${ctx.owner}想的是「${a}」，她 ${MAX} 題沒猜到` : `她 ${MAX} 題都沒猜到`,
        a ? `妳問了 ${MAX} 題還是沒猜到${ctx.owner}想的東西，答案是「${a}」` : `妳問了 ${MAX} 題還是沒猜到${ctx.owner}想的東西`)
      again()
    }
    ui.querySelector('#t-ok').addEventListener('click', fin)
    ui.querySelector('#t-ans').addEventListener('keydown', (e) => { if (e.key === 'Enter') fin() })
  }

  function end(ok) {
    done = true
    const g = cur.guess || cur.q
    ui.innerHTML = `<div class="gm-big">她第 ${qa.length + 1} 題猜中了：「${ctx.esc(g)}」</div>`
    ctx.finish('lose', `${ctx.owner}想的是「${g}」，她第 ${qa.length + 1} 題猜中`, `妳第 ${qa.length + 1} 題就猜中${ctx.owner}想的是「${g}」`, ['看吧，你在想什麼我都知道。'])
    again()
  }

  function again() {
    const b = document.createElement('div'); b.className = 'gm-btns'
    b.innerHTML = '<button type="button" class="gm-btn pri">再玩一次</button>'
    b.querySelector('button').addEventListener('click', intro)
    ui.appendChild(b)
  }

  intro()
  ctx.line(ctx.pick(['你想，我猜。我一定猜得到。', '想好一個，不准中途換。', '來，讓我看看你腦袋裡裝什麼。']))
}
