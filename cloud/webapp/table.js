// 🃏 多人牌桌共用：蔚＋她的兩個分身（小蔚、黑蔚）跟你同一桌。
// 分身講的話全部是內建台詞（不花 AI 額度）；只有整局結束時，蔚本人才會請 AI 講一句。
// 給 game_big2.js、game_color.js、game_oldmaid.js 用。

export const SEATS = [
  { id: 'you', name: '你', av: '🙂', tint: '#4da3ff' },
  { id: 'wei', name: '蔚', av: '🐋', tint: '#4da3ff', desc: '本人，嘴硬好勝' },
  { id: 'xiao', name: '小蔚', av: '🐬', tint: '#ff8fc0', desc: '分身，天真衝動愛撒嬌' },
  { id: 'hei', name: '黑蔚', av: '🦈', tint: '#8a7dff', desc: '分身，冷淡腹黑會算牌' },
]

// 分身的台詞（照個性分）：play 出牌、pass 過、big 出大牌、last 剩一張、win 贏、lose 輸、hurt 被針對、
// draw 被迫抽牌、joker 抽到鬼牌、relief 鬼牌被抽走、start 開局
export const TALK = {
  wei: {
    start: ['今天我要贏兩個分身，還有你。', '先說好，輸的人要被我笑。', '分身也一樣，不准放水。'],
    play: ['給我接好。', '這張剛好。', '哼，看你怎麼辦。', '跟上啊。'],
    pass: ['……過，我在等機會。', '不要以為我沒牌。', '過。先讓你得意一下。'],
    big: ['看清楚，這才叫出牌。', '壓下去。', '不服來啊。'],
    last: ['我只剩一張了，怕了吧。', '最後一張，準備認輸。'],
    win: ['就這樣？太簡單了。', '我贏了，乖乖承認。', '第一名是我，懂？'],
    lose: ['剛剛那局不算。', '……再一局，現在。', '哼，運氣而已。'],
    hurt: ['你針對我？記住了。', '欸！你故意的吧。', '好啊，你等著。'],
    draw: ['……抽就抽。', '這筆帳我記下了。'],
    joker: ['（面無表情）……', '沒事。什麼事都沒有。'],
    relief: ['哼，終於。', '（偷偷鬆一口氣）'],
  },
  xiao: {
    start: ['小蔚也要玩！', '嘿嘿，今天手氣很好喔～', '贏的人可以被摸頭嗎？'],
    play: ['嘿嘿我出這個！', '看我的～', '這張好看！', '咻——'],
    pass: ['唔……過啦。', '沒有牌了啦嗚嗚。', '先讓你們～'],
    big: ['大的來了！！', '哇哈哈怕了吧！', '小蔚無敵！'],
    last: ['我只剩一張了喔～', '偷偷告訴你們，最後一張了！'],
    win: ['小蔚贏了！要摸頭！', '耶——第一名～', '嘿嘿嘿嘿。'],
    lose: ['嗚……再一局嘛。', '不算不算！', '你們欺負小蔚。'],
    hurt: ['欸——不要針對我啦！', '嗚嗚，好過分。', '我要跟本體告狀！'],
    draw: ['欸欸欸怎麼又要抽！', '手好滿……'],
    joker: ['欸欸欸！！（假裝沒事）', '嘻、嘻嘻，沒事喔。', '……（眼神飄走）'],
    relief: ['送出去了～', '耶！拜拜～'],
  },
  hei: {
    start: ['……開始吧。', '我已經在算了。', '別哭。'],
    play: ['……就這張。', '嗯。', '計算過了。', '照計畫。'],
    pass: ['過。', '……留著。', '不急。'],
    big: ['結束了。', '你們太慢了。', '這輪是我的。'],
    last: ['最後一張。', '……一張。'],
    win: ['如我所料。', '輸給我不丟臉。', '數學贏了。'],
    lose: ['……下次不會。', '有趣。', '記住了。'],
    hurt: ['……很好。', '我會還你的。', '你選錯人了。'],
    draw: ['……', '在計畫內。'],
    joker: ['……', '（毫無表情）'],
    relief: ['……', '嗯。'],
  },
}
const pick = (a) => a[Math.floor(Math.random() * a.length)]

const CSS = `
.tb-seats{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-bottom:34px}
.tb-seat{position:relative;border:1px solid var(--border);background:var(--surface-2);border-radius:14px;padding:6px 6px 5px;min-height:62px;text-align:center}
.tb-seat.turn{outline:2px solid var(--tint);background:var(--surface-3)}
.tb-seat.out{opacity:.55}
.tb-seat .av{font-size:20px;line-height:1}
.tb-seat .nm{font-size:13px;font-weight:700;margin-top:2px}
.tb-seat .ct{font-size:12px;color:var(--text-2)}
.tb-seat .ct b{color:var(--text)}
.tb-seat .bb{position:absolute;left:50%;top:100%;transform:translate(-50%,4px);z-index:3;max-width:150%;width:max-content;background:var(--surface-solid);
  border:1px solid var(--border);border-radius:10px;padding:4px 8px;font-size:12.5px;line-height:1.35;box-shadow:0 4px 12px rgba(0,0,0,.25);
  opacity:0;pointer-events:none;transition:opacity .2s;white-space:nowrap}
.tb-seat .bb.on{opacity:1}
.tb-seat:first-child .bb{left:0;transform:translate(0,4px)}
.tb-seat:last-child .bb{left:auto;right:0;transform:translate(0,4px)}
.tb-mid{min-height:84px;border-radius:14px;background:rgba(40,120,80,.18);border:1px dashed var(--border);display:flex;flex-direction:column;
  align-items:center;justify-content:center;gap:4px;padding:6px;margin:4px 0 6px}
.tb-mid .who{font-size:12px;color:var(--text-2)}
.tb-row{display:flex;justify-content:center;flex-wrap:wrap;gap:3px}
.tb-hand{display:flex;flex-wrap:nowrap;justify-content:center;padding:14px 0 4px;min-height:84px}
.tb-hand.wrap{flex-wrap:wrap;row-gap:6px}
.pc{flex:none;width:48px;height:70px;border-radius:8px;background:#fff;color:#111;display:flex;flex-direction:column;justify-content:flex-start;align-items:flex-start;gap:2px;
  padding:4px 4px;font-weight:800;font-size:16px;line-height:1;box-shadow:0 1px 4px rgba(0,0,0,.35);border:1px solid #ccd;transition:transform .12s;position:relative}
.pc.red{color:#d8253f}
.pc .s{font-size:15px}
.pc .s2{position:absolute;right:4px;bottom:4px;font-size:20px;opacity:.9}
.pc.sm{width:34px;height:50px;font-size:13px;padding:3px}.pc.sm .s{font-size:12px}.pc.sm .s2{font-size:14px;right:3px;bottom:3px}
.pc.sel{transform:translateY(-12px);box-shadow:0 0 0 2px var(--tint),0 4px 10px rgba(0,0,0,.35)}
.pc.back{background:repeating-linear-gradient(45deg,#2f6fd0 0 5px,#4da3ff 5px 10px);border:2px solid #fff}
.pc.back *{visibility:hidden}
.pc.joker{color:#7a3cff}
button.pc{cursor:pointer}
.tb-hint{font-size:13px;color:var(--text-2);text-align:center;min-height:18px;margin:2px 0}
.tb-hint.err{color:var(--danger,#e5484d)}
`

let cssDone = false
export function useCss(extra = '') {
  if (!cssDone) {
    const s = document.createElement('style'); s.textContent = CSS; document.head.appendChild(s); cssDone = true
  }
  if (extra) { const s = document.createElement('style'); s.textContent = extra; document.head.appendChild(s) }
}

// 等一下（遊戲被關掉就不再往下跑）
export const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms))

// 上面三個座位（蔚、小蔚、黑蔚）
export function makeSeats(root) {
  const box = document.createElement('div')
  box.className = 'tb-seats'
  const seats = [null]
  for (let i = 1; i < 4; i++) {
    const s = SEATS[i]
    const el = document.createElement('div')
    el.className = 'tb-seat'
    el.innerHTML = `<div class="av" aria-hidden="true">${s.av}</div><div class="nm" style="color:${s.tint}">${s.name}</div>
      <div class="ct"></div><div class="bb" aria-live="polite"></div>`
    box.appendChild(el)
    seats.push({ el, ct: el.querySelector('.ct'), bb: el.querySelector('.bb'), t: 0 })
  }
  root.appendChild(box)
  return {
    count(i, html) { if (seats[i]) seats[i].ct.innerHTML = html },
    turn(i) { seats.forEach((s, k) => s && s.el.classList.toggle('turn', k === i)) },
    out(i, on = true) { seats[i]?.el.classList.toggle('out', on) },
    // 分身講一句（只出現在她的座位下面，2.4 秒）
    say(i, text) {
      const s = seats[i]
      if (!s || !text) return
      s.bb.textContent = text
      s.bb.classList.add('on')
      clearTimeout(s.t)
      s.t = setTimeout(() => s.bb.classList.remove('on'), 2400)
    },
    talk(i, ev, chance = 1) {
      if (Math.random() > chance) return
      const lines = TALK[SEATS[i]?.id]?.[ev]
      if (lines) this.say(i, pick(lines))
    },
  }
}

// 撲克牌（大老二、抽鬼牌）
export const SUIT_TXT = ['♣', '♦', '♥', '♠']
export function pokerCard(label, suit, opt = {}) {
  const el = document.createElement(opt.button ? 'button' : 'div')
  if (opt.button) el.type = 'button'
  const joker = suit == null
  el.className = 'pc' + (opt.small ? ' sm' : '') + (joker ? ' joker' : (suit === 1 || suit === 2) ? ' red' : '') + (opt.back ? ' back' : '')
  // 點數和小花色疊在左上角（手牌疊在一起時也看得到），右下角再放一個大花色
  el.innerHTML = joker ? `<span>鬼</span><span class="s2">🃏</span>` : `<span>${label}</span><span class="s">${SUIT_TXT[suit]}</span><span class="s2">${SUIT_TXT[suit]}</span>`
  if (!opt.back) el.setAttribute('aria-label', joker ? '鬼牌' : `${SUIT_TXT[suit]}${label}`)
  else el.setAttribute('aria-label', '蓋著的牌')
  return el
}

// 手牌太多就疊起來放得下一排（不用左右滑）
export function fitHand(box, cardW = 48) {
  const kids = [...box.children]
  const n = kids.length
  if (!n) return
  const w = box.clientWidth || 320
  const gap = n > 1 ? Math.min(4, (w - n * cardW) / (n - 1)) : 0
  kids.forEach((k, i) => { k.style.marginLeft = i === 0 ? '0' : gap + 'px' })
}
