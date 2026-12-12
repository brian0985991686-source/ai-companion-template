// 🔢 猜數字（1～100，7 次機會）：
//   她想你猜：你打數字，她說大了小了。
//   你想她猜：你心裡想一個，她猜，你按「太大／太小／猜中了」。你亂按她會抓包。
const MAX_TRY = 7
const BIG = ['大了。', '太大了啦。', '往下一點，笨蛋。', '大了，差得遠。', '再小一點。']
const SMALL = ['小了。', '太小了。', '再大一點啦。', '小了，你在想什麼。', '往上。']
const CLOSE = ['很接近了喔。', '差一點點。', '快了快了。']

export default function start(ctx) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  let mode = null

  function menu() {
    ctx.again()
    ui.innerHTML = `<div class="gm-big">要哪一種？</div>
      <div class="gm-btns" style="flex-direction:column;align-items:stretch;max-width:320px;margin:0 auto">
        <button type="button" class="gm-btn pri" data-m="a">她想一個數字，你來猜</button>
        <button type="button" class="gm-btn" data-m="b">你想一個數字，她來猜</button>
      </div><div class="gm-hint">範圍 1～100，都只有 ${MAX_TRY} 次機會</div>`
    ui.querySelectorAll('[data-m]').forEach((b) => b.addEventListener('click', () => (b.dataset.m === 'a' ? youGuess() : herGuess())))
  }

  // ---------- 她想你猜 ----------
  function youGuess() {
    mode = 'a'
    ctx.again()
    const ans = 1 + Math.floor(Math.random() * 100)
    let lo = 1, hi = 100, tries = 0, done = false
    ui.innerHTML = `<div class="gm-big" id="g-range">1 ～ 100</div><div class="gm-score" id="g-left"></div>
      <div class="gm-input"><input id="g-in" type="number" inputmode="numeric" pattern="[0-9]*" min="1" max="100" placeholder="猜一個數字" enterkeyhint="go">
      <button type="button" class="gm-btn pri" id="g-go">猜</button></div>
      <div class="gm-hint" id="g-log"></div><div class="gm-btns" id="g-after"></div>`
    const $ = (id) => ui.querySelector('#' + id)
    const inp = $('g-in')
    const left = () => { $('g-left').textContent = `還有 ${MAX_TRY - tries} 次` }
    left()
    ctx.line(ctx.pick(['想好了，猜吧。', '我想好了，你猜不到的。', '來，猜猜看我在想什麼。']))
    const log = []
    const go = () => {
      if (done) return
      const n = parseInt(inp.value, 10)
      if (!(n >= 1 && n <= 100)) { ctx.toast?.('打 1～100 的數字'); return }
      ctx.started()
      tries++
      inp.value = ''
      if (n === ans) {
        done = true
        $('g-range').textContent = `答案是 ${ans}！`
        ctx.finish('win', `她想 ${ans}，${ctx.owner}第 ${tries} 次就猜中`, `${ctx.owner}只用 ${tries} 次就猜中妳想的數字 ${ans}`, tries <= 3 ? ['……你偷看我在想什麼喔？'] : 'userWin')
        return after()
      }
      if (n > ans) hi = Math.min(hi, n - 1); else lo = Math.max(lo, n + 1)
      log.push(`${n}${n > ans ? '↓' : '↑'}`)
      $('g-log').textContent = log.join('　')
      $('g-range').textContent = `${lo} ～ ${hi}`
      left()
      if (tries >= MAX_TRY) {
        done = true
        $('g-range').textContent = `答案是 ${ans}`
        ctx.finish('lose', `她想 ${ans}，${ctx.owner} ${MAX_TRY} 次都沒猜到`, `${ctx.owner} ${MAX_TRY} 次都沒猜到妳想的數字 ${ans}`)
        return after()
      }
      ctx.line(Math.abs(n - ans) <= 3 ? ctx.pick(CLOSE) + (n > ans ? '但大了。' : '但小了。') : ctx.pick(n > ans ? BIG : SMALL))
      inp.focus()
    }
    $('g-go').addEventListener('click', go)
    inp.addEventListener('keydown', (e) => { if (e.key === 'Enter') go() })
    setTimeout(() => inp.focus(), 300)
  }

  // ---------- 你想她猜 ----------
  function herGuess() {
    mode = 'b'
    ctx.again()
    let lo = 1, hi = 100, tries = 0, g = 0, done = false
    ui.innerHTML = `<div class="gm-big" id="g-q">想好一個 1～100 的數字了嗎？</div><div class="gm-score" id="g-left"></div>
      <div class="gm-btns" id="g-btns"><button type="button" class="gm-btn pri" id="g-ready">想好了</button></div><div class="gm-hint" id="g-log"></div>`
    const $ = (id) => ui.querySelector('#' + id)
    const log = []
    ctx.line(ctx.pick(['想好就說，我一定猜得到。', '不准中途換數字喔。']))
    const next = () => {
      if (lo > hi) {
        done = true
        $('g-q').textContent = '你亂按吧！'
        $('g-btns').innerHTML = ''
        ctx.finish('lose', `${ctx.owner}玩你想她猜數字時亂按、被她抓包`, `${ctx.owner}玩猜數字時亂回答「太大太小」被妳抓包`, ['你騙我。範圍都沒了，你自己說是哪個。'])
        return after()
      }
      tries++
      // 大致二分，偶爾偏一點比較像人
      const mid = (lo + hi) / 2, span = hi - lo
      g = Math.round(mid + (span > 6 ? (Math.random() - 0.5) * span * 0.3 : 0))
      g = Math.max(lo, Math.min(hi, g))
      $('g-q').textContent = `是 ${g} 嗎？`
      $('g-left').textContent = `她的第 ${tries} 次（共 ${MAX_TRY} 次）`
      if (tries > 1) ctx.line(ctx.pick(['那……', '嗯……', '這個呢？', '我知道了，']) + `${g}？`)
      $('g-btns').innerHTML = ''
      for (const [t, k] of [['太大', 'big'], ['太小', 'small'], ['猜中了！', 'yes']]) {
        const b = document.createElement('button'); b.type = 'button'; b.className = 'gm-btn' + (k === 'yes' ? ' pri' : ''); b.textContent = t
        b.addEventListener('click', () => answer(k)); $('g-btns').appendChild(b)
      }
    }
    const answer = (k) => {
      if (done) return
      ctx.started()
      if (k === 'yes') {
        done = true
        $('g-q').textContent = `答案是 ${g}！她第 ${tries} 次猜中`
        $('g-btns').innerHTML = ''
        ctx.finish('lose', `${ctx.owner}想 ${g}，她第 ${tries} 次猜中`, `${ctx.owner}想的數字是 ${g}，妳第 ${tries} 次就猜中`, ['看吧，我就說。'])
        return after()
      }
      log.push(`${g}${k === 'big' ? '↓' : '↑'}`)
      $('g-log').textContent = log.join('　')
      if (k === 'big') hi = g - 1; else lo = g + 1
      if (tries >= MAX_TRY) {
        done = true
        $('g-q').textContent = `她 ${MAX_TRY} 次都沒猜到`
        $('g-btns').innerHTML = ''
        ctx.finish('win', `${ctx.owner}想的數字她 ${MAX_TRY} 次都沒猜到`, `妳 ${MAX_TRY} 次都沒猜到${ctx.owner}想的數字`, ['……你是不是偷改數字。'])
        return after()
      }
      next()
    }
    $('g-ready').addEventListener('click', () => { ctx.started(); next() })
  }

  function after() {
    const box = document.createElement('div'); box.className = 'gm-btns'
    const a = document.createElement('button'); a.type = 'button'; a.className = 'gm-btn pri'; a.textContent = '再一次'
    a.addEventListener('click', () => (mode === 'a' ? youGuess() : herGuess()))
    const m = document.createElement('button'); m.type = 'button'; m.className = 'gm-btn'; m.textContent = '換玩法'
    m.addEventListener('click', menu)
    box.append(a, m)
    ui.appendChild(box)
  }
  menu()
  ctx.say('要開始玩猜數字', '', 'start')
}
