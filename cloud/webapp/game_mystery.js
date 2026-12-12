// 🕵️ 劇本殺：她現場編一個小案子，蔚、小蔚、黑蔚三個都是嫌疑人（其中一個是兇手，連蔚自己都可能是）。
// 你是偵探：搜證 4 次（翻線索卡，不花 AI）、問話 4 次（被問的人用自己的個性回答，兇手會說謊）、
// 最後三個人公開辯論一次，然後你指認兇手、揭曉真相。
// AI：出案子 1 次（約 3000）＋問話每次約 1500＋辯論 1 次（約 2000）＋開局／結束各一句，一局大約 1.3～1.6 萬 token。
// 沒有 AI 額度時用內建的案子、問話改內建台詞。
import { useCss, pick, shuffle, makeSeg } from '/arcade.js'

useCss('ms', `
.ms-card{border:1px solid var(--border);background:var(--surface-2);border-radius:14px;padding:10px 12px;margin:6px 0;font-size:14px;line-height:1.6}
.ms-card h4{margin:0 0 4px;font-size:15px}
.ms-sus{display:grid;grid-template-columns:repeat(3,1fr);gap:6px}
.ms-sus .s{border:1px solid var(--border);background:var(--surface-2);border-radius:12px;padding:6px;font-size:12px;line-height:1.45;text-align:center}
.ms-sus .s b{display:block;font-size:14px}
.ms-sus .s.sel{outline:3px solid var(--tint)}
.ms-sus .s small{color:var(--text-2);display:block;text-align:left;margin-top:4px}
.ms-cnt{display:flex;justify-content:space-around;font-size:13.5px;color:var(--text-2);margin:6px 0}
.ms-cnt b{color:var(--text)}
.ms-places{display:flex;gap:6px;justify-content:center;flex-wrap:wrap}
.ms-clues{font-size:13.5px;line-height:1.6}
.ms-clues li{margin:2px 0}
.ms-log{font-size:13.5px;line-height:1.6;max-height:26vh;overflow:auto}
.ms-log p{margin:3px 0}
.ms-truth{border:2px solid var(--tint)}
`)

const SUS = { wei: { name: '蔚', av: '🐋' }, xiao: { name: '小蔚', av: '🐬' }, hei: { name: '黑蔚', av: '🦈' } }
const THEMES = [['', '隨機'], ['海底', '🌊 海底'], ['學校', '🏫 學校'], ['遊樂園', '🎡 遊樂園'], ['豪宅晚宴', '🏰 豪宅']]
const SEARCH = 4
const ASK = 4

// 內建案子（AI 出不來時用）
const BUILTIN = {
  title: '消失的生日蛋糕', victim: '海底餐廳老闆章魚大叔準備的生日蛋糕，派對前被人偷吃了一半',
  intro: '海底餐廳今晚要幫大家最喜歡的老闆慶生。蠟燭都插好了，燈一關一開，冰箱裡的草莓蛋糕卻被挖掉一大塊。案發時餐廳裡只有三個人：蔚、小蔚、黑蔚。',
  suspects: [
    { id: 'wei', role: '負責佈置的客人', story: '我一直在大廳掛彩帶，根本沒進廚房。', motive: '她說過「蛋糕旁邊應該配一碗白飯」被拒絕' },
    { id: 'xiao', role: '偷偷來幫忙的小幫手', story: '我在廁所補妝，出來燈就關了！', motive: '她超愛草莓，整晚都盯著蛋糕看' },
    { id: 'hei', role: '負責記帳的會計', story: '我在倉庫點貨，燈關的時候我在算數。', motive: '老闆欠她加班費' },
  ],
  places: [
    { name: '廚房', clues: ['冰箱把手上有一點粉紅色的亮片', '流理台上有一支用過的小湯匙，沾著奶油'] },
    { name: '大廳', clues: ['彩帶只掛了一半，梯子倒在旁邊', '地上有一串濕濕的、往廁所方向的腳印'] },
    { name: '倉庫', clues: ['帳本停在同一頁，最後一個數字沒寫完', '倉庫的電燈開關被人動過，旁邊有鯨魚尾巴的水痕'] },
  ],
  culprit: 'xiao',
  truth: '是小蔚。她假裝去廁所補妝，其實溜進廚房偷吃草莓蛋糕，冰箱把手上的粉紅亮片是她的指甲油，往廁所的濕腳印是她吃完跑回去。蔚掛彩帶掛到一半是因為跑去倉庫關燈想嚇大家，黑蔚帳本沒寫完是因為燈被蔚關了。',
}
const FB_ANS = {
  wei: ['我說了我沒進廚房，你懷疑我？', '……你問這個幹嘛。', '哼，我才不會做這種事。'],
  xiao: ['欸——不是我啦！', '小蔚什麼都不知道～', '嗚，你兇我。'],
  hei: ['……跟我無關。', '問點有用的。', '我有不在場證明。'],
}

export default function start(ctx) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  ctx.status = () => false
  let theme = '', cs = null, found = [], qa = [], searched = {}, nSearch = 0, nAsk = 0, target = 'wei', gen = 0, usingAi = true

  function intro() {
    gen++
    ui.innerHTML = `<div class="gm-big">🕵️ 劇本殺</div>
      <div class="ms-card">她會現場編一個小案子。蔚、小蔚、黑蔚都是嫌疑人，<b>兇手就在她們三個裡面</b>（蔚自己也可能是）。<br>
      你可以搜證 ${SEARCH} 次、問話 ${ASK} 次，最後聽她們吵一輪再指認兇手。</div>
      <div class="gm-hint">主題</div><div class="seg"></div><div class="gm-btns"><button type="button" class="gm-btn pri">開始</button></div>`
    makeSeg(ui.querySelector('.seg'), THEMES, theme, (v) => { theme = v })
    ui.querySelector('.gm-btn.pri').addEventListener('click', makeCase)
  }

  async function makeCase() {
    const my = gen
    ui.innerHTML = '<div class="gm-big">她在編案子<span class="gm-think">…</span></div><div class="gm-hint">大概 10～20 秒</div>'
    ctx.line(pick(['等我一下，我在想一個很難的。', '這次你一定猜不到。', '嘿嘿，準備好被騙。']))
    let c = null
    try {
      c = await ctx.ai('mystery_new', { session: ctx.session(), theme }, 60000)
      ctx.setLeft(c.left)
    } catch { c = null }
    if (my !== gen) return
    usingAi = !!c
    cs = c || JSON.parse(JSON.stringify(BUILTIN))
    found = []; qa = []; searched = {}; nSearch = 0; nAsk = 0
    ctx.started()
    board()
    if (!c) ctx.toast?.('她現在想不出新案子（額度或網路），先玩內建的這一個')
  }

  function susCards(sel) {
    return `<div class="ms-sus">${cs.suspects.map((s) => `<div class="s${sel === s.id ? ' sel' : ''}" data-id="${s.id}">${SUS[s.id].av}<b>${SUS[s.id].name}</b>${ctx.esc(s.role)}
      <small>說法：${ctx.esc(s.story)}</small><small>動機：${ctx.esc(s.motive)}</small></div>`).join('')}</div>`
  }

  function board() {
    ui.innerHTML = `<div class="ms-card"><h4>📁 ${ctx.esc(cs.title)}</h4>${ctx.esc(cs.intro)}<br><b>事件：</b>${ctx.esc(cs.victim)}</div>
      ${susCards(target)}
      <div class="ms-cnt"><span>🔍 搜證剩 <b>${SEARCH - nSearch}</b></span><span>💬 問話剩 <b>${ASK - nAsk}</b></span></div>
      <div class="ms-card"><h4>🔍 去哪裡搜證</h4><div class="ms-places"></div>
        <ul class="ms-clues">${found.map((x) => `<li>${ctx.esc(x)}</li>`).join('') || '<li style="list-style:none;color:var(--text-3)">還沒有線索</li>'}</ul></div>
      <div class="ms-card"><h4>💬 問話（先點上面要問誰）</h4>
        <div class="ms-log">${qa.map((x) => `<p>你問${SUS[x.to].name}：${ctx.esc(x.q)}<br>${SUS[x.to].av} ${ctx.esc(x.a)}</p>`).join('')}</div>
        <div class="gm-input"><input maxlength="60" placeholder="問${SUS[target].name}…" ${nAsk >= ASK ? 'disabled' : ''}><button type="button" class="gm-btn" data-ask ${nAsk >= ASK ? 'disabled' : ''}>問</button></div>
        <div class="wf-quick ms-quick" style="display:flex;flex-wrap:wrap;gap:6px;justify-content:center;margin-top:6px"></div></div>
      <div class="gm-btns"><button type="button" class="gm-btn pri" data-done>我想好了，開始指認</button></div>`
    const pl = ui.querySelector('.ms-places')
    cs.places.forEach((p, i) => {
      const n = searched[i] || 0
      const b = document.createElement('button'); b.type = 'button'; b.className = 'gm-btn'
      b.textContent = `${p.name}${n >= p.clues.length ? '（搜完了）' : ''}`
      b.disabled = nSearch >= SEARCH || n >= p.clues.length
      b.addEventListener('click', () => {
        found.push(`【${p.name}】${p.clues[n]}`); searched[i] = n + 1; nSearch++
        ctx.line(pick(['找到什麼了？', '嗯……這個有點意思。', '別亂翻，那是證物。', '你有在認真看嗎？']))
        board()
      })
      pl.appendChild(b)
    })
    ui.querySelectorAll('.ms-sus .s').forEach((el) => el.addEventListener('click', () => { target = el.dataset.id; board() }))
    const inp = ui.querySelector('.gm-input input')
    const q = ui.querySelector('.ms-quick')
    const sugg = ['案發的時候你在哪？', '你跟這件事有什麼關係？', '你有看到誰怪怪的嗎？']
    if (found.length) sugg.push(`這條線索你怎麼解釋：${found[found.length - 1].replace(/^【.+?】/, '').slice(0, 16)}`)
    for (const t of sugg) {
      const b = document.createElement('button'); b.type = 'button'; b.className = 'gm-hbtn'; b.style.fontSize = '12.5px'
      b.textContent = t.length > 16 ? t.slice(0, 16) + '…' : t
      b.addEventListener('click', () => { inp.value = t; inp.focus() })
      q.appendChild(b)
    }
    const go = () => ask(inp.value.trim())
    ui.querySelector('[data-ask]').addEventListener('click', go)
    inp.addEventListener('keydown', (e) => { if (e.key === 'Enter') go() })
    ui.querySelector('[data-done]').addEventListener('click', debate)
    ui.querySelector('.ms-log').scrollTop = 1e6
  }

  async function ask(question) {
    if (!question || nAsk >= ASK) return
    const my = gen
    const to = target
    nAsk++
    ui.querySelector('[data-ask]').disabled = true
    ui.querySelector('.gm-input input').disabled = true
    ui.querySelector('.ms-log').insertAdjacentHTML('beforeend', `<p>你問${SUS[to].name}：${ctx.esc(question)}<br>${SUS[to].av} <span class="gm-think">…</span></p>`)
    let a = null
    try {
      const r = await ctx.ai('mystery_ask', { session: ctx.session(), case: cs, target: to, q: question, found, qa }, 30000)
      ctx.setLeft(r.left); a = r.say
    } catch { a = null }
    if (my !== gen) return
    qa.push({ to, q: question, a: a || pick(FB_ANS[to]) })
    board()
  }

  async function debate() {
    const my = gen
    ui.innerHTML = `${susCards()}<div class="ms-card"><h4>🗣️ 最後辯論</h4><div class="ms-log"><p class="gm-hint">她們在吵<span class="gm-think">…</span></p></div></div><div class="gm-btns"></div>`
    let talk = null
    try {
      const r = await ctx.ai('mystery_talk', { session: ctx.session(), case: cs, found }, 40000)
      ctx.setLeft(r.left); talk = r.talk
    } catch { talk = null }
    if (my !== gen) return
    if (!talk) talk = [
      { id: 'wei', say: '我說過了，不是我。你要是指認我，我會很生氣。' },
      { id: 'xiao', say: '小蔚是無辜的～你看我的眼睛！' },
      { id: 'hei', say: '線索已經很清楚了，你自己想。' },
    ]
    const log = ui.querySelector('.ms-log')
    log.innerHTML = ''
    for (const t of talk) {
      log.insertAdjacentHTML('beforeend', `<p>${SUS[t.id].av} <b>${SUS[t.id].name}</b>：${ctx.esc(t.say)}</p>`)
      await new Promise((ok) => setTimeout(ok, 1300))
      if (my !== gen) return
    }
    const btns = ui.querySelector('.gm-btns')
    btns.insertAdjacentHTML('beforebegin', '<div class="gm-hint">兇手是誰？點一個</div>')
    for (const s of cs.suspects) {
      const b = document.createElement('button'); b.type = 'button'; b.className = 'gm-btn pri'
      b.textContent = `${SUS[s.id].av} ${SUS[s.id].name}`
      b.addEventListener('click', () => reveal(s.id))
      btns.appendChild(b)
    }
  }

  function reveal(pickId) {
    const ok = pickId === cs.culprit
    const c = SUS[cs.culprit]
    ui.innerHTML = `<div class="gm-big">${ok ? '🎉 抓到了！' : '❌ 抓錯了'}</div>
      <div class="ms-card ms-truth"><h4>真相：兇手是 ${c.av} ${c.name}</h4>${ctx.esc(cs.truth)}</div>
      <div class="ms-card ms-clues"><h4>你找到的線索</h4><ul>${found.map((x) => `<li>${ctx.esc(x)}</li>`).join('') || '<li>（一條都沒搜）</li>'}</ul></div>
      <div class="gm-btns"></div>`
    const owner = ctx.owner
    const weiDid = cs.culprit === 'wei'
    ctx.finish(ok ? 'win' : 'lose',
      `劇本殺「${cs.title}」，兇手是${c.name}，${owner}${ok ? '抓對了' : '指認了' + SUS[pickId].name + '，抓錯'}`,
      `劇本殺「${cs.title}」揭曉：兇手是${weiDid ? '妳自己' : c.name}，${owner}${ok ? '抓對了' : '抓錯人，指認了' + (pickId === 'wei' ? '妳' : SUS[pickId].name)}`,
      ok ? (weiDid ? ['……被你發現了。', '哼，算你厲害。'] : ['不錯嘛，偵探先生。', '看吧，就說不是我。']) :
        (weiDid ? ['嘿嘿，被我騙了吧。', '我演得很好對吧。'] : pickId === 'wei' ? ['你竟然懷疑我？', '冤枉啊，笨蛋。'] : ['差一點點。', '下次再仔細一點。']))
    const a = document.createElement('button'); a.type = 'button'; a.className = 'gm-btn pri'; a.textContent = '再一案'
    a.addEventListener('click', () => { ctx.again(); intro() })
    ui.querySelector('.gm-btns').appendChild(a)
  }

  intro()
  ctx.say('要玩劇本殺，妳和小蔚、黑蔚都是嫌疑人，他當偵探', '', ['先說，兇手不一定不是我。', '好啊，看你抓不抓得到。'])
  return () => { gen++ }
}
