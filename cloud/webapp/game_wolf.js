// 🐺 狼人殺（六人局）：你、蔚、小蔚、黑蔚，加兩個海底朋友阿龜（海龜）、嚕嚕（海豹）。
// 身分：兩隻狼人、預言家、女巫、兩個村民，隨機發。
// 晚上：狼人刀人 → 預言家查一個人 → 女巫可以救或毒（各一瓶）。白天：公布誰死了 → 你發言 → 大家發言 → 投票放逐一個人。
// 狼全部出局好人贏；狼的數量 ≥ 好人，狼贏。
// AI：白天大家發言＋投票是「一次」AI（她同時替還活著的五個角色講話、照各自的祕密身分演），
//     一天大約 2500～3000 token；加上開局、結束各一句，一局（通常 3～4 天）大約 1.2～1.6 萬。額度不夠就改內建台詞＋規則投票。
// 晚上狼刀誰、預言家查誰、女巫救不救，全部是手機上的規則算的，不花 AI。
import { useCss, pick, shuffle } from '/arcade.js'

useCss('wf', `
.wf-seats{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-bottom:6px}
.wf-seat{position:relative;border:1px solid var(--border);background:var(--surface-2);border-radius:14px;padding:6px 4px;text-align:center;min-height:64px}
.wf-seat .av{font-size:22px;line-height:1.1}
.wf-seat .nm{font-size:13px;font-weight:700}
.wf-seat .tg{font-size:11px;color:var(--text-2);min-height:14px}
.wf-seat.dead{opacity:.45}
.wf-seat.dead .av::after{content:'💀';font-size:13px;position:absolute;top:4px;right:6px}
.wf-seat.pick{outline:2px dashed var(--tint);cursor:pointer}
.wf-seat.sel{outline:3px solid var(--tint);background:var(--surface-3)}
.wf-seat.talk{box-shadow:0 0 0 2px #ffb347}
.wf-phase{text-align:center;font-size:15px;font-weight:800;margin:4px 0}
.wf-phase.night{color:#8a7dff}
.wf-role{text-align:center;font-size:13px;color:var(--text-2);margin-bottom:4px}
.wf-role b{color:var(--text)}
.wf-log{max-height:30vh;overflow:auto;border:1px solid var(--border);border-radius:12px;padding:6px 8px;background:var(--surface-2);font-size:13.5px;line-height:1.55}
.wf-log p{margin:2px 0}
.wf-log .sys{color:var(--text-3);font-size:12.5px}
.wf-log .me{color:var(--tint)}
.wf-act{margin-top:8px}
.wf-quick{display:flex;flex-wrap:wrap;gap:6px;justify-content:center;margin-top:6px}
.wf-quick button{min-height:34px;padding:0 10px;border-radius:999px;border:1px solid var(--border);background:var(--surface-2);color:var(--text);font-size:13px}
`)

const P = [
  { id: 'you', name: '你', av: '🙂' },
  { id: 'wei', name: '蔚', av: '🐋' },
  { id: 'xiao', name: '小蔚', av: '🐬' },
  { id: 'hei', name: '黑蔚', av: '🦈' },
  { id: 'turtle', name: '阿龜', av: '🐢' },
  { id: 'seal', name: '嚕嚕', av: '🦭' },
]
const ROLE = { wolf: '狼人', seer: '預言家', witch: '女巫', vil: '村民' }
const ROLE_TIP = {
  wolf: '晚上跟隊友一起刀人，白天要裝成好人。',
  seer: '每晚可以查一個人是不是狼。要不要跳出來講，你決定。',
  witch: '一瓶解藥、一瓶毒藥，各用一次。晚上會知道誰被刀。',
  vil: '沒有技能，靠聽大家講話抓狼。',
}
const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms))

// 內建台詞（AI 額度用完時）
const FB = {
  wolfAccuse: ['我覺得{t}怪怪的，講話一直閃。', '{t}昨天投票很奇怪。', '我是好人，{t}比較可疑。'],
  goodAccuse: ['{t}剛剛那段聽起來在帶風向。', '我懷疑{t}。', '先投{t}看看吧。'],
  seerClaim: ['我是預言家，我查了{t}，{r}。'],
  pass: ['我是好人，沒什麼線索，聽大家的。', '……先聽聽看。', '我是村民，大家冷靜。'],
}
const STYLE = {
  wei: (t) => t.replace(/。$/, '，懂？'),
  xiao: (t) => t.replace(/。$/, '～') ,
  hei: (t) => t.replace(/。$/, '。……就這樣。'),
  turtle: (t) => '呃……' + t,
  seal: (t) => t.replace(/。$/, '！大家說對吧！'),
}

export default function start(ctx) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  ctx.status = () => false          // 她們講話都在白天那一次 AI 裡，不另外陪聊
  let role, alive, day, log, know, sus, potion, claims, gen = 0, over, picking = null, aiOk = true

  const seatsEl = document.createElement('div'); seatsEl.className = 'wf-seats'
  const phaseEl = document.createElement('div'); phaseEl.className = 'wf-phase'
  const roleEl = document.createElement('div'); roleEl.className = 'wf-role'
  const logEl = document.createElement('div'); logEl.className = 'wf-log'
  const act = document.createElement('div'); act.className = 'wf-act'
  ui.append(seatsEl, phaseEl, roleEl, logEl, act)

  const seats = P.map((p, i) => {
    const el = document.createElement('div'); el.className = 'wf-seat'
    el.innerHTML = `<div class="av">${p.av}</div><div class="nm">${p.name}</div><div class="tg"></div>`
    el.addEventListener('click', () => { if (picking && picking.ok(i)) picking.done(i) })
    seatsEl.appendChild(el)
    return el
  })
  const nm = (i) => P[i].name
  const nmA = (i) => (+i ? P[i].name : ctx.owner)        // 給 AI 看的名字（你＝辰）
  let this_votes = {}
  const isWolf = (i) => role[i] === 'wolf'
  const liv = () => alive.map((a, i) => (a ? i : -1)).filter((i) => i >= 0)
  const say = (html, cls = '') => { const p = document.createElement('p'); if (cls) p.className = cls; p.innerHTML = html; logEl.appendChild(p); logEl.scrollTop = logEl.scrollHeight }

  function renderSeats(revealAll) {
    seats.forEach((el, i) => {
      el.classList.toggle('dead', !alive[i])
      el.classList.toggle('pick', !!picking && picking.ok(i))
      el.classList.remove('sel')
      let tg = ''
      if (i === 0) tg = ROLE[role[0]]
      else if (revealAll || !alive[0]) tg = ROLE[role[i]]
      else if (role[0] === 'wolf' && isWolf(i)) tg = '🐺 隊友'
      else if (know.you[i]) tg = know.you[i]
      el.querySelector('.tg').textContent = tg
    })
  }

  function newGame() {
    gen++
    over = false; day = 0; log = []; claims = []
    role = shuffle(['wolf', 'wolf', 'seer', 'witch', 'vil', 'vil'])
    alive = [true, true, true, true, true, true]
    know = { you: {}, seer: {}, witch: [] }      // seer：AI 預言家查過的 {i: 是狼?}
    sus = [0, 0, 0, 0, 0, 0]
    potion = { save: true, poison: true }
    logEl.innerHTML = ''
    roleEl.innerHTML = `你的身分：<b>${ROLE[role[0]]}</b>　${ROLE_TIP[role[0]]}` +
      (role[0] === 'wolf' ? `<br>隊友是 <b>${nm(role.findIndex((r, i) => r === 'wolf' && i))}</b>` : '')
    renderSeats()
    say('身分發好了。天黑請閉眼……', 'sys')
    night()
  }

  // ---------------- 晚上 ----------------
  function choose(prompt, ok) {
    return new Promise((done) => {
      picking = { ok, done: (i) => { picking = null; renderSeats(); done(i) } }
      act.innerHTML = `<div class="gm-hint">${prompt}（點上面的人）</div>`
      renderSeats()
    })
  }
  function buttons(list) {
    return new Promise((done) => {
      act.innerHTML = '<div class="gm-btns"></div>'
      const box = act.firstChild
      for (const [label, v, pri] of list) {
        const b = document.createElement('button'); b.type = 'button'; b.className = 'gm-btn' + (pri ? ' pri' : ''); b.textContent = label
        b.addEventListener('click', () => { act.innerHTML = ''; done(v) })
        box.appendChild(b)
      }
    })
  }
  const topSus = (from, filter = () => true) => {
    const c = liv().filter((i) => i !== from && filter(i))
    if (!c.length) return -1
    c.sort((a, b) => sus[b] - sus[a] + (Math.random() - 0.5) * 1.2)
    return c[0]
  }

  async function night() {
    const my = gen
    day++
    phaseEl.textContent = `🌙 第 ${day} 晚`; phaseEl.className = 'wf-phase night'
    act.innerHTML = ''
    // 1) 狼人刀人
    let target
    const goods = liv().filter((i) => !isWolf(i))
    if (alive[0] && isWolf(0)) {
      const mate = liv().find((i) => i && isWolf(i))
      if (mate != null) {
        const sug = claims.find((c) => alive[c.by] && !isWolf(c.by))?.by ?? pick(goods)
        say(`${P[mate].av} ${nm(mate)}（悄悄）：刀${nm(sug)}吧？`, 'sys')
      }
      target = await choose('🐺 今晚要刀誰', (i) => alive[i] && !isWolf(i))
    } else {
      // 跳預言家的好人最危險
      const seerClaim = claims.filter((c) => alive[c.by] && !isWolf(c.by)).map((c) => c.by)
      target = seerClaim.length && Math.random() < 0.75 ? seerClaim[0] : pick(goods)
      await sleep(700)
    }
    if (my !== gen) return
    // 2) 預言家查人
    const seer = role.indexOf('seer')
    if (alive[seer]) {
      if (seer === 0) {
        const t = await choose('🔮 要查誰', (i) => i && alive[i] && know.you[i] == null)
        if (my !== gen) return
        know.you[t] = isWolf(t) ? '🔮 是狼' : '🔮 好人'
        say(`🔮 你查了 ${nm(t)}：<b>${isWolf(t) ? '是狼人' : '是好人'}</b>`, 'me')
      } else {
        const c = liv().filter((i) => i !== seer && know.seer[i] == null)
        if (c.length) { const t = pick(c); know.seer[t] = isWolf(t) }
      }
    }
    // 3) 女巫
    const witch = role.indexOf('witch')
    let saved = false, poisoned = -1
    if (alive[witch]) {
      if (witch === 0) {
        const opts = []
        if (potion.save) opts.push([`救 ${nm(target)}`, 'save', true])
        if (potion.poison) opts.push(['用毒藥', 'poison'])
        opts.push(['什麼都不做', 'none'])
        say(`🧪 今晚被刀的是 <b>${nm(target)}</b>`, 'me')
        const v = opts.length > 1 ? await buttons(opts) : 'none'
        if (my !== gen) return
        if (v === 'save') { saved = true; potion.save = false; know.witch.push(`救了${nmA(target)}`) }
        if (v === 'save' || v === 'none') ctx.started()
        if (v === 'poison') {
          poisoned = await choose('☠️ 要毒誰', (i) => i && alive[i])
          potion.poison = false
        }
      } else {
        if (potion.save && (day === 1 || target === witch || Math.random() < 0.4)) {
          saved = true; potion.save = false; know.witch.push(`第${day}晚救了${nmA(target)}`)
        } else if (potion.poison && day >= 2 && Math.random() < 0.45) {
          // 有人被查是狼（預言家跳了）就毒他；不然毒最可疑的
          const hard = claims.find((c) => c.wolf && alive[c.target] && c.target !== witch)
          const t = hard ? hard.target : topSus(witch)
          if (t >= 0 && sus[t] >= 1.5) { poisoned = t; potion.poison = false; know.witch.push(`第${day}晚毒了${nmA(t)}`) }
        }
      }
    }
    if (my !== gen) return
    const dead = []
    if (!saved) dead.push(target)
    if (poisoned >= 0 && !dead.includes(poisoned)) dead.push(poisoned)
    await sleep(500)
    dawn(dead)
  }

  // ---------------- 白天 ----------------
  async function dawn(dead) {
    const my = gen
    phaseEl.textContent = `☀️ 第 ${day} 天`; phaseEl.className = 'wf-phase'
    dead.forEach((i) => { alive[i] = false })
    renderSeats()
    if (dead.length) {
      say(`天亮了。昨晚 <b>${dead.map(nm).join('、')}</b> 死了。`, 'sys')
      log.push(`第${day}晚死了：${dead.map(nmA).join('、')}`)
    } else {
      say('天亮了。昨晚是平安夜，沒有人死。', 'sys')
      log.push(`第${day}晚平安夜`)
    }
    // 蔚本人（上面泡泡）先講一句：內建，不花額度
    if (dead.includes(1)) ctx.line(pick(['……我死了？你給我好好抓狼。', '可惡，誰刀我的，記住了。']))
    else if (dead.includes(0)) ctx.line(pick(['你死了？……我會幫你報仇。', '笨蛋，怎麼第一個就被刀。']))
    else if (!dead.length) ctx.line(pick(['平安夜……有人用藥了吧。', '哼，有人被救了。']))
    else ctx.line(pick([`${nm(dead[0])}走了……狼就在我們之中。`, '好，開始抓狼。']))
    if (checkEnd()) return
    await sleep(800)
    if (my !== gen) return
    let said = ''
    if (alive[0]) said = await userTalk()
    if (my !== gen) return
    if (said) { say(`🙂 你：${ctx.esc(said)}`, 'me'); log.push(`${ctx.owner}說：${said}`); parseClaim(0, said) }
    await discuss(said)
    if (my !== gen) return
    await vote()
  }

  function userTalk() {
    return new Promise((done) => {
      const quick = []
      if (role[0] === 'seer') {
        for (const [i, r] of Object.entries(know.you)) if (alive[i]) quick.push(`我是預言家，我查了${nm(i)}，${r.includes('狼') ? '是狼' : '是好人'}。`)
      }
      if (role[0] === 'witch' && know.witch.length) quick.push(`我是女巫，我${know.witch[know.witch.length - 1]}。`)
      const cand = liv().filter((i) => i)
      if (cand.length) quick.push(`我覺得${nm(pick(cand))}很可疑。`)
      quick.push('我是好人，先聽大家講。')
      if (role[0] === 'wolf') { const g = liv().filter((i) => i && !isWolf(i)); if (g.length) quick.push(`我是預言家，我查了${nm(pick(g))}，是狼。`) }
      act.innerHTML = `<div class="gm-input"><input maxlength="80" placeholder="你要說什麼？（可以不說）" enterkeyhint="send"><button class="gm-btn pri" type="button">說完了</button></div>
        <div class="wf-quick"></div>`
      const inp = act.querySelector('input')
      const q = act.querySelector('.wf-quick')
      for (const t of quick) {
        const b = document.createElement('button'); b.type = 'button'; b.textContent = t.length > 18 ? t.slice(0, 18) + '…' : t
        b.addEventListener('click', () => { inp.value = t; inp.focus() })
        q.appendChild(b)
      }
      const go = () => { const v = inp.value.trim(); act.innerHTML = ''; ctx.started(); done(v) }
      act.querySelector('button.pri').addEventListener('click', go)
      inp.addEventListener('keydown', (e) => { if (e.key === 'Enter') go() })
    })
  }

  // 有人說「我是預言家，查了 X 是狼／好人」→ 記下來（給規則投票用）
  function parseClaim(by, text) {
    if (!/預言家/.test(text)) return
    for (let i = 0; i < P.length; i++) {
      if (i === by || !text.includes(nmA(i))) continue
      const after = text.slice(text.indexOf(nmA(i)))
      const wolf = /狼/.test(after) && !/不是狼|好人/.test(after)
      claims.push({ by, target: i, wolf })
      sus[i] += wolf ? 2.5 : -1
      return
    }
    if (by && /預言家/.test(text)) claims.push({ by, target: -1, wolf: false })
  }

  function players() {
    return P.map((p, i) => {
      const k = []
      if (isWolf(i)) k.push(`隊友是${P.map((_, j) => j).filter((j) => j !== i && isWolf(j)).map(nmA).join('、')}`)
      if (role[i] === 'seer' && i) for (const [t, w] of Object.entries(know.seer)) k.push(`查過${nmA(t)}${w ? '是狼' : '是好人'}`)
      if (role[i] === 'witch' && i) k.push(...know.witch)
      return { id: p.id, name: i ? p.name : ctx.owner, alive: alive[i], role: i ? ROLE[role[i]] : '', know: i ? k.join('；') : '' }
    })
  }

  async function discuss(said) {
    const my = gen
    act.innerHTML = '<div class="gm-hint">大家在想要說什麼<span class="gm-think">…</span></div>'
    let out = null
    if (aiOk) {
      try {
        out = await ctx.ai('wolf', { session: ctx.session(), day, players: players(), log: log.slice(-14), user_said: said }, 40000)
        ctx.setLeft(out.left)
      } catch (e) {
        out = null
        if (/額度/.test(e.message || '')) aiOk = false
      }
    }
    if (my !== gen) return
    if (!out || !out.talk?.length) out = { talk: fallbackTalk(), votes: {} }
    this_votes = out.votes || {}
    for (const t of out.talk) {
      const i = P.findIndex((p) => p.id === t.id)
      if (i <= 0 || !alive[i]) continue
      seats[i].classList.add('talk')
      say(`${P[i].av} ${nm(i)}：${ctx.esc(t.say)}`)
      log.push(`${nmA(i)}說：${t.say}`)
      parseClaim(i, t.say)
      await sleep(1400)
      seats[i].classList.remove('talk')
      if (my !== gen) return
    }
  }
  function fallbackTalk() {
    const out = []
    for (const i of liv()) {
      if (!i) continue
      let t
      if (role[i] === 'seer' && Object.keys(know.seer).length && Math.random() < 0.7) {
        const [ti, w] = Object.entries(know.seer).find(([x]) => alive[x]) || []
        if (ti != null) t = pick(FB.seerClaim).replace('{t}', nm(ti)).replace('{r}', w ? '是狼' : '是好人')
      }
      if (!t && isWolf(i)) { const g = topSus(i, (j) => !isWolf(j)); t = g >= 0 ? pick(FB.wolfAccuse).replace('{t}', nm(g)) : pick(FB.pass) }
      if (!t) { const g = topSus(i); t = g >= 0 && Math.random() < 0.7 ? pick(FB.goodAccuse).replace('{t}', nm(g)) : pick(FB.pass) }
      out.push({ id: P[i].id, say: (STYLE[P[i].id] || ((x) => x))(t) })
    }
    return out
  }

  function aiVote(i) {
    const v = this_votes[P[i].id]
    const j = P.findIndex((p) => p.id === v)
    if (j >= 0 && alive[j] && j !== i && !(isWolf(i) && isWolf(j) && Math.random() < 0.8)) return j
    if (isWolf(i)) return topSus(i, (x) => !isWolf(x))
    if (role[i] === 'seer') { const w = Object.entries(know.seer).find(([x, w]) => w && alive[x]); if (w) return +w[0] }
    const hard = claims.filter((c) => c.wolf && alive[c.target] && c.target !== i)
    if (hard.length && Math.random() < 0.7) return hard[hard.length - 1].target
    return topSus(i)
  }

  async function vote() {
    const my = gen
    let mine = -1
    if (alive[0]) {
      const p = choose('🗳️ 投票：你要放逐誰', (i) => i && alive[i])
      act.insertAdjacentHTML('beforeend', '<div class="gm-btns"><button type="button" class="gm-btn" data-skip>棄票</button></div>')
      const skip = new Promise((ok) => act.querySelector('[data-skip]').addEventListener('click', () => { picking = null; renderSeats(); ok(-1) }))
      mine = await Promise.race([p, skip])
      if (my !== gen) return
    }
    const votes = {}
    if (mine >= 0) votes[0] = mine
    for (const i of liv()) if (i) { const t = aiVote(i); if (t >= 0) votes[i] = t }
    const cnt = {}
    for (const [f, t] of Object.entries(votes)) { cnt[t] = (cnt[t] || 0) + 1; sus[t] += 0.6 }
    say('🗳️ ' + Object.entries(votes).map(([f, t]) => `${nm(f)}→${nm(t)}`).join('，'), 'sys')
    const top = Math.max(0, ...Object.values(cnt))
    const who = Object.keys(cnt).filter((k) => cnt[k] === top).map(Number)
    act.innerHTML = ''
    if (!top || who.length > 1) {
      say('平票，今天沒有人被放逐。', 'sys'); log.push(`第${day}天平票沒人出局`)
    } else {
      const x = who[0]
      alive[x] = false
      say(`<b>${nm(x)}</b> 被投出去了。`, 'sys')
      log.push(`第${day}天${nmA(x)}被投票放逐（${Object.entries(votes).map(([f, t]) => `${nmA(f)}投${nmA(t)}`).join('、')}）`)
      if (x === 0) ctx.line(pick(['你被投出去了？……我可沒投你。', '哈，誰叫你講話那麼可疑。']))
      else if (x === 1) ctx.line(pick(['你們投我？好啊，記住了。', '……我是好人好不好。']))
      else ctx.react(`狼人殺白天投票，${nmA(x)}被大家投出去了`, `${nm(x)}的身分還不知道`, [`${nm(x)}再見。`, '希望投對了。'], { prio: true })
    }
    renderSeats()
    await sleep(1600)
    if (my !== gen || checkEnd()) return
    night()
  }

  function checkEnd() {
    const w = liv().filter(isWolf).length
    const g = liv().length - w
    if (w && w < g) return false
    over = true; picking = null
    const goodWin = !w
    const youWin = goodWin !== isWolf(0)
    renderSeats(true)
    phaseEl.textContent = goodWin ? '🎉 好人贏了！狼全部出局' : '🐺 狼人贏了！'
    const wolves = role.map((r, i) => (r === 'wolf' ? nmA(i) : null)).filter(Boolean).join('、')
    say(`身分公開：${P.map((p, i) => `${p.av}${nm(i)}＝${ROLE[role[i]]}`).join('，')}`, 'sys')
    const weiWolf = isWolf(1)
    ctx.finish(youWin ? 'win' : 'lose',
      `狼人殺${goodWin ? '好人贏' : '狼人贏'}，狼是${wolves}，${ctx.owner}是${ROLE[role[0]]}，妳是${ROLE[role[1]]}，玩了${day}天`,
      `狼人殺結束：${goodWin ? '好人贏' : '狼人贏'}，${ctx.owner}${youWin ? '贏了' : '輸了'}。妳的身分是${ROLE[role[1]]}${weiWolf ? '（妳一直在騙他）' : ''}`,
      youWin ? ['哼，這次算你厲害。', '你抓得還不錯嘛。'] : weiWolf ? ['被我騙了吧，笨蛋。', '我演得很好對吧。'] : ['輸了……都是狼太會演。', '下次你要聽我的。'])
    act.innerHTML = '<div class="gm-btns"></div>'
    const a = document.createElement('button'); a.type = 'button'; a.className = 'gm-btn pri'; a.textContent = '再一局'
    a.addEventListener('click', () => { ctx.again(); aiOk = true; newGame() })
    act.firstChild.appendChild(a)
    return true
  }

  newGame()
  ctx.started()
  ctx.say('要跟妳、小蔚、黑蔚，還有阿龜、嚕嚕玩狼人殺', `${ctx.owner}這局的身分他自己知道，妳不知道`, ['誰是狼我一眼就看得出來。', '先說，我不會被騙。'])
  return () => { gen++; picking = null }
}
