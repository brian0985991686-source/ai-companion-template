// 🃏 21點：她當莊家。你跟她各有籌碼（存在這支手機），每局下注 10／20／50。
// 莊家規則：17 點以上停。黑傑克（兩張就 21）賠 1.5 倍。可以要牌、停牌、加倍。
const css = `
.bj-chips{display:flex;justify-content:space-between;font-size:14px;color:var(--text-2);margin:0 4px 6px}
.bj-chips b{color:var(--text)}
.bj-side{margin:6px 0 10px}
.bj-side .who{font-size:13px;color:var(--text-3);margin:0 4px 4px}
.bj-hand{display:flex;gap:6px;flex-wrap:wrap;min-height:84px;padding:0 4px}
.bj-card{width:56px;height:80px;border-radius:9px;background:#fff;color:#111;display:flex;flex-direction:column;justify-content:space-between;
  padding:5px 6px;font-weight:800;font-size:17px;box-shadow:0 2px 6px rgba(0,0,0,.3);animation:gm-pop .3s ease}
.bj-card.red{color:#d8253f}
.bj-card .s{align-self:flex-end;font-size:22px}
.bj-card.back{background:repeating-linear-gradient(45deg,#2f6fd0 0 6px,#4da3ff 6px 12px);border:3px solid #fff}
.bj-card.back *{visibility:hidden}
.bj-total{font-size:14px;color:var(--text-2);margin-left:6px}
.bj-bet button[aria-pressed="true"]{outline:2px solid var(--tint)}
`
const SUITS = ['♠', '♥', '♦', '♣']
const RANKS = ['A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K']
const KEY = 'bj_chips'
function deck() {
  const d = []
  for (let k = 0; k < 2; k++) for (const s of SUITS) for (const r of RANKS) d.push({ r, s })
  for (let i = d.length - 1; i > 0; i--) { const j = Math.random() * (i + 1) | 0;[d[i], d[j]] = [d[j], d[i]] }
  return d
}
function total(h) {
  let t = 0, a = 0
  for (const c of h) {
    if (c.r === 'A') { a++; t += 11 } else t += ['J', 'Q', 'K'].includes(c.r) ? 10 : +c.r
  }
  while (t > 21 && a) { t -= 10; a-- }
  return t
}
const isBJ = (h) => h.length === 2 && total(h) === 21

export default function start(ctx) {
  const st = document.createElement('style'); st.textContent = css; ctx.root.appendChild(st)
  const ui = document.createElement('div')
  ui.innerHTML = `<div class="bj-chips"><span>你的籌碼 <b id="bj-you"></b></span><span>她的籌碼 <b id="bj-her"></b></span></div>
    <div class="bj-side"><div class="who">蔚（莊家）<span class="bj-total" id="bj-ht"></span></div><div class="bj-hand" id="bj-her-h"></div></div>
    <div class="bj-side"><div class="who">你 <span class="bj-total" id="bj-yt"></span></div><div class="bj-hand" id="bj-you-h"></div></div>
    <div class="gm-big" id="bj-msg"></div>
    <div class="gm-btns" id="bj-btns"></div>`
  ctx.root.appendChild(ui)
  const $ = (id) => ui.querySelector('#' + id)
  let chips = (() => { try { return JSON.parse(localStorage.getItem(KEY)) || null } catch { return null } })() || { you: 200, her: 200 }
  if (chips.you <= 0 || chips.her <= 0) chips = { you: 200, her: 200 }
  const save = () => localStorage.setItem(KEY, JSON.stringify(chips))
  let d = deck(), you = [], her = [], bet = 20, phase = 'bet', hands = 0, wins = 0, losses = 0
  const draw1 = () => { if (d.length < 15) d = deck(); return d.pop() }

  const cardEl = (c, hidden) => {
    const e = document.createElement('div')
    e.className = 'bj-card' + (hidden ? ' back' : '') + (c.s === '♥' || c.s === '♦' ? ' red' : '')
    e.innerHTML = `<span>${c.r}</span><span class="s">${c.s}</span>`
    return e
  }
  function render() {
    $('bj-you').textContent = chips.you
    $('bj-her').textContent = chips.her
    const hide = phase === 'play'
    const hh = $('bj-her-h'); hh.innerHTML = ''
    her.forEach((c, i) => hh.appendChild(cardEl(c, hide && i === 1)))
    const yh = $('bj-you-h'); yh.innerHTML = ''
    you.forEach((c) => yh.appendChild(cardEl(c)))
    $('bj-yt').textContent = you.length ? `${total(you)} 點` : ''
    $('bj-ht').textContent = her.length ? (hide ? `${total([her[0]])} 點 + ?` : `${total(her)} 點`) : ''
    const btns = $('bj-btns'); btns.innerHTML = ''
    const mk = (t, fn, pri, dis) => {
      const b = document.createElement('button'); b.type = 'button'; b.className = 'gm-btn' + (pri ? ' pri' : ''); b.textContent = t
      if (dis) b.disabled = true
      b.addEventListener('click', fn); btns.appendChild(b); return b
    }
    if (phase === 'bet' || phase === 'done') {
      const row = document.createElement('div'); row.className = 'gm-btns bj-bet'; row.style.width = '100%'; row.style.marginTop = '0'
      for (const v of [10, 20, 50]) {
        const b = document.createElement('button'); b.type = 'button'; b.className = 'gm-btn'; b.textContent = `下注 ${v}`
        b.setAttribute('aria-pressed', String(bet === v))
        b.disabled = v > chips.you
        b.addEventListener('click', () => { bet = v; render() })
        row.appendChild(b)
      }
      btns.appendChild(row)
      mk(phase === 'done' ? '下一局' : '發牌', deal, true, bet > chips.you)
      if (chips.you < 10 || chips.her < 10) {
        mk('籌碼重來（各 200）', () => { chips = { you: 200, her: 200 }; save(); bet = 20; render(); ctx.line('重來就重來，結果還不是一樣。') }, false)
      }
    } else if (phase === 'play') {
      mk('要牌', hit, true)
      mk('停牌', stand)
      mk(`加倍（${bet * 2}）`, double, false, you.length !== 2 || bet * 2 > chips.you)
    }
  }
  function deal() {
    if (bet > chips.you) return
    ctx.again(); ctx.started()
    you = [draw1(), draw1()]; her = [draw1(), draw1()]
    phase = 'play'; $('bj-msg').textContent = ''
    render()
    if (isBJ(you) || isBJ(her)) return setTimeout(settle, 500)
    if (total([her[0]]) >= 10 && Math.random() < 0.3) ctx.react('妳當莊家，明牌拿到大牌', '', ['我這張不錯喔。', '你要小心了。', '嘿。'])
  }
  function hit() {
    you.push(draw1()); render()
    const t = total(you)
    if (t > 21) return settle()
    if (t === 21) return stand()
  }
  function double() {
    if (you.length !== 2 || bet * 2 > chips.you) return
    bet *= 2
    you.push(draw1())
    ctx.react('他加倍下注', '', ['加倍？膽子很大嘛。', '好啊，我陪你賭。'])
    if (total(you) > 21) return settle()
    stand()
  }
  function stand() {
    phase = 'dealer'; render()
    const step = () => {
      if (!ctx.alive()) return
      if (total(her) < 17) { her.push(draw1()); phase = 'dealer'; render(); setTimeout(step, 600) } else settle()
    }
    setTimeout(step, 500)
  }
  function settle() {
    phase = 'done'
    const y = total(you), h = total(her)
    let res, gain = 0, msg, ev, fb
    if (y > 21) { res = 'lose'; gain = -bet; msg = `爆了（${y} 點）`; ev = `${ctx.owner}要牌要到爆掉（${y} 點）`; fb = ['爆了吧，貪心。', '笨蛋，叫你停你不停。'] }
    else if (isBJ(you) && !isBJ(her)) { res = 'win'; gain = Math.round(bet * 1.5); msg = '黑傑克！'; ev = `${ctx.owner}拿到黑傑克`; fb = ['……黑傑克？運氣好而已。'] }
    else if (isBJ(her) && !isBJ(you)) { res = 'lose'; gain = -bet; msg = '她黑傑克'; ev = '妳拿到黑傑克'; fb = ['黑傑克，拜託，跪下。'] }
    else if (h > 21) { res = 'win'; gain = bet; msg = `她爆了（${h} 點）`; ev = `妳當莊家要牌要到爆掉（${h} 點）`; fb = ['……我手滑。', '不准笑。'] }
    else if (y > h) { res = 'win'; gain = bet; msg = `你贏（${y} 比 ${h}）`; ev = `${ctx.owner} ${y} 點贏妳 ${h} 點` }
    else if (y < h) { res = 'lose'; gain = -bet; msg = `她贏（${h} 比 ${y}）`; ev = `妳 ${h} 點贏${ctx.owner} ${y} 點` }
    else { res = 'draw'; msg = `平手（${y} 點）`; ev = `兩個都是 ${y} 點平手` }
    chips.you += gain; chips.her -= gain; save()
    hands++; if (res === 'win') wins++; if (res === 'lose') losses++
    if (bet > 20 && bet > chips.you) bet = Math.max(10, Math.min(20, chips.you))
    $('bj-msg').textContent = msg + (gain ? `　${gain > 0 ? '+' : ''}${gain}` : '')
    render()
    const detail = `這一輪玩了 ${hands} 局，${ctx.owner}贏 ${wins} 局、輸 ${losses} 局，籌碼 ${ctx.owner}${chips.you}：妳${chips.her}`
    // 每局都記戰績；但不是每局都請 AI 講（第一局、大輸贏、爆掉才請，其他用內建台詞）
    const big = hands === 1 || Math.abs(gain) >= 50 || y > 21 || h > 21 || isBJ(you) || isBJ(her)
    if (big) ctx.finish(res, detail, ev, fb)
    else {
      ctx.react(res === 'win' ? '他贏了這一手' : res === 'lose' ? '妳贏了這一手' : '這一手平手', '', [ctx.pick(res === 'win' ? ctx.LINES.userWin : res === 'lose' ? ctx.LINES.herWin : ctx.LINES.draw)])
      ctx.record(res, detail)
    }
    if (chips.her <= 0) ctx.say(`妳的籌碼被${ctx.owner}贏光了`, detail, ['……全輸光了。這不算，重來。'])
    else if (chips.you <= 0) ctx.say(`${ctx.owner}的籌碼被妳贏光了`, detail, ['破產了吧，笨蛋。要我借你嗎？'])
  }
  render()
  ctx.status = () => `籌碼 他${chips.you}、妳${chips.her}`
  ctx.say('開始玩 21 點，妳當莊家', `籌碼 ${ctx.owner}${chips.you}：妳${chips.her}`, 'start')
}
