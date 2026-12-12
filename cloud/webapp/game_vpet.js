// 🐾 一起養寵物：你跟蔚一起養一隻海裡的小動物（存在雲端，三邊共用，時間會一直走）。
// 蛋 → 寶寶 → 小時候 → 長大。會餓、會無聊、會髒、會想睡，放太久會生病（不會死，帶去看醫生就好）。
// 你不在的時候蔚也會照顧牠（每 4 小時最多一次），打開會看到她做了什麼。
// 規則都在雲端 vpet.py（不花 AI）；她看你照顧牠時講話走一般的遊戲額度（每次打開算一局），用完換內建台詞。
// 省電：沒有動畫迴圈，只有按按鈕時更新；每 60 秒跟雲端同步一次（切走就停）。
import { useCss, pick } from '/arcade.js'

useCss('vp', `
.vp-stage{position:relative;height:min(30vh,210px);border-radius:18px;background:linear-gradient(#bfe6ff,#e9f7ff 60%,#f6e6c8 60%);display:flex;align-items:center;justify-content:center;overflow:hidden;margin-bottom:8px}
.vp-pet{line-height:1;transition:transform .2s;cursor:pointer;user-select:none;-webkit-user-select:none}
.vp-pet.bop{animation:vp-bop .45s ease}
@keyframes vp-bop{0%{transform:scale(1)}40%{transform:scale(1.18) translateY(-8px)}100%{transform:scale(1)}}
.vp-fx{position:absolute;top:12px;right:16px;font-size:26px}
.vp-name{position:absolute;left:12px;top:10px;font-size:14px;color:#123;font-weight:800;background:rgba(255,255,255,.7);border-radius:999px;padding:2px 10px}
.vp-bars{display:grid;grid-template-columns:auto 1fr auto;gap:4px 8px;align-items:center;font-size:13px;margin:4px 2px}
.vp-bars i{display:block;height:9px;border-radius:9px;background:var(--surface-3);overflow:hidden}
.vp-bars i span{display:block;height:100%;border-radius:9px;background:var(--tint)}
.vp-bars i span.low{background:var(--danger,#e5484d)}
.vp-acts{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin-top:8px}
.vp-acts button{min-height:52px;border-radius:14px;border:1px solid var(--border);background:var(--surface-2);color:var(--text);font-size:13px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:1px}
.vp-acts button b{font-size:20px;line-height:1}
.vp-acts button[disabled]{opacity:.4}
.vp-log{font-size:12.5px;color:var(--text-2);line-height:1.7;margin-top:8px}
.vp-xp{font-size:12px;color:var(--text-3);text-align:center}
`)

const SIZE = { egg: 64, baby: 58, kid: 78, adult: 100 }
const FX = { sick: '🤒', sleep: '💤', hungry: '🍽️', dirty: '🫧', bored: '💭', tired: '🥱', happy: '' }
const FEEL = { sick: '生病了', sleep: '睡著了', hungry: '肚子餓', dirty: '髒兮兮', bored: '好無聊', tired: '想睡覺', happy: '心情很好' }
const ago = (t) => { const m = Math.floor((Date.now() / 1000 - t) / 60); return m < 1 ? '剛剛' : m < 60 ? `${m} 分鐘前` : m < 1440 ? `${Math.floor(m / 60)} 小時前` : `${Math.floor(m / 1440)} 天前` }
const W = window.whale

export default async function start(ctx, ld) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  let pet = null, busy = false, acted = [], lastPet = 0, syncT = 0, said = false

  async function api(body) {
    const r = await fetch('/api/vpet', {
      method: body ? 'POST' : 'GET', credentials: 'same-origin',
      headers: W.apiHeaders(body ? { 'Content-Type': 'application/json' } : {}),
      body: body ? JSON.stringify(body) : undefined,
    })
    const j = await r.json().catch(() => ({}))
    if (!r.ok) throw new Error(j.error || 'HTTP ' + r.status)
    return j
  }

  function render() {
    if (!pet || pet.none) {
      ui.innerHTML = `<div class="vp-stage"><div class="vp-pet" style="font-size:70px">🥚</div></div>
        <div class="gm-big">海邊撿到一顆蛋</div><div class="gm-hint">要跟她一起養嗎？孵出來是什麼要看運氣。</div>
        <div class="gm-btns"><button type="button" class="gm-btn pri">一起養！</button></div>`
      ui.querySelector('.gm-btn').addEventListener('click', () => act('adopt'))
      return
    }
    const egg = pet.stage === 'egg'
    const icon = egg ? '🥚' : pet.icon
    const name = pet.name || (egg ? '一顆蛋' : `還沒取名的${pet.kname}`)
    const bar = (k, label) => `<span>${label}</span><i><span class="${pet[k] < 30 ? 'low' : ''}" style="width:${pet[k]}%"></span></i><span>${pet[k]}</span>`
    const nx = pet.next_xp ? `成長 ${pet.xp} / ${pet.next_xp}` : '已經長大了'
    ui.innerHTML = `<div class="vp-stage"><span class="vp-name">${ctx.esc(name)}・${pet.stage_name}</span>
        <div class="vp-pet" style="font-size:${SIZE[pet.stage] || 70}px;${pet.sleeping ? 'transform:rotate(-12deg);opacity:.85' : ''}">${icon}</div>
        <span class="vp-fx">${egg ? '' : FX[pet.mood]}</span></div>
      ${egg ? `<div class="gm-hint">點蛋或按「孵蛋」幫牠取暖，${Math.max(0, 3 - pet.xp)} 次就會孵出來</div>` : `<div class="vp-xp">${FEEL[pet.mood]}・${nx}・你照顧 ${pet.care?.you || 0} 次、蔚照顧 ${pet.care?.wei || 0} 次</div>
      <div class="vp-bars">${bar('full', '🍽️ 飽足')}${bar('happy', '💗 開心')}${bar('clean', '🫧 乾淨')}${bar('energy', '⚡ 精神')}</div>`}
      <div class="vp-acts"></div>
      <div class="vp-log">${(pet.log || []).slice(0, 5).map((x) => `${x.who === 'wei' ? '🐋 蔚' : '🙂 你'}${ctx.esc(x.text)}・${ago(x.t)}`).join('<br>')}</div>`
    const acts = ui.querySelector('.vp-acts')
    const list = egg ? [['warm', '🔥', '孵蛋'], ['name', '✏️', '取名']] : [
      ['feed:fish', '🐟', '小魚乾'], ['feed:rice', '🍚', '白米飯'], ['feed:cake', '🍰', '小蛋糕'], ['play', '🎾', '陪牠玩'],
      ['clean', '🛁', '洗澡'], pet.sleeping ? ['wake', '⏰', '叫醒'] : ['sleep', '💤', '哄睡'],
      pet.sick ? ['heal', '💊', '看醫生'] : ['pet', '🤚', '摸摸'], ['name', '✏️', '取名'],
    ]
    for (const [a, ic, t] of list) {
      const b = document.createElement('button'); b.type = 'button'; b.innerHTML = `<b>${ic}</b>${t}`
      b.disabled = busy
      b.addEventListener('click', () => {
        if (a === 'name') {
          const n = prompt('幫牠取個名字（8 個字以內）', pet.name || '')
          if (n && n.trim()) act('name', n.trim())
        } else { const [x, y] = a.split(':'); act(x, y || '') }
      })
      acts.appendChild(b)
    }
    ui.querySelector('.vp-pet').addEventListener('click', () => {
      if (Date.now() - lastPet < 1500) return
      lastPet = Date.now()
      act(egg ? 'warm' : 'pet')
    })
  }

  const LINES = {
    feed: ['慢慢吃，不要噎到。', '白米飯最好吃了對吧。', '你看牠吃得好開心。'],
    play: ['好啦好啦，我也要玩。', '不要玩太瘋。'],
    clean: ['香香的。', '洗乾淨才可以抱。'],
    sleep: ['噓，牠要睡了。', '晚安，小傢伙。'],
    pet: ['牠喜歡你摸牠……哼，跟我一樣。', '摸夠了沒，換我。'],
    heal: ['還好沒事……嚇死我了。', '以後要記得來照顧牠。'],
    warm: ['蛋動了一下！', '快孵出來吧。'],
  }

  async function act(a, arg = '') {
    if (busy) return
    busy = true
    let r
    try { r = await api({ action: a, arg }) } catch (e) { busy = false; ctx.toast?.(e.message || '連不上'); return }
    busy = false
    if (!ctx.alive()) return
    const before = pet
    pet = r.pet || pet
    render()
    ui.querySelector('.vp-pet')?.classList.add('bop')
    if (!r.pet || /先|不能|吃不下|累了|在睡覺|沒生病|不知道/.test(r.msg || '')) { if (r.msg) ctx.line(r.msg); return }
    ctx.started()
    acted.push(r.msg)
    const nm = pet.name || pet.kname || '寵物'
    if (a === 'adopt') ctx.react('他跟妳一起領養了一顆蛋，要一起把牠孵出來養大', '', ['我們的蛋……要好好孵喔。'], { prio: true })
    else if (/孵出來/.test(r.msg)) ctx.react(`你們一起孵的蛋孵出來了，是一隻${pet.kname}`, '幫牠想名字或撒嬌', [`是${pet.kname}！好可愛……`], { prio: true })
    else if (r.pet?.evolved) ctx.react(`你們一起養的${pet.kname}「${nm}」成長了：${pet.stage_name}`, '', ['牠長大了耶……', '你看，都是我們養的。'], { prio: true })
    else if (a === 'name') ctx.react(`他幫你們的寵物取名叫「${arg}」`, '', [`${arg}？……還不錯。`])
    else ctx.react(`他${r.msg}（照顧你們一起養的${pet.kname}「${nm}」）`, `牠現在${FEEL[pet.mood]}`, LINES[a] || LINES.pet)
    void before
  }

  try {
    pet = await api()
  } catch (e) {
    ui.innerHTML = `<div class="gm-big">連不上寵物屋</div><div class="gm-hint">${ctx.esc(e.message)}（確認 vpet.py 有推上去）</div>`
    return () => {}
  }
  render()
  ctx.status = () => pet && !pet.none && pet.stage !== 'egg' ? `你們一起養的${pet.kname}「${pet.name || '還沒取名'}」現在${FEEL[pet.mood]}` : false
  const news = pet?.news || []
  if (pet?.none) ctx.line('……那顆蛋，你要撿嗎？')
  else if (news.length) { said = true; ctx.say(`他打開了你們一起養的寵物。他不在的時候：${news.join('、')}`, '可以邀功、唸他都不來', ['你不在的時候都是我在顧。']) }
  else if (pet.mood !== 'happy' && pet.stage !== 'egg') ctx.line(pick([`${pet.name || '牠'}${FEEL[pet.mood]}，你快點。`, '你終於來了，牠在等你。']))
  else ctx.line(pick(['來看牠啦？', '牠今天很乖喔。']))
  syncT = setInterval(async () => {
    if (document.hidden || busy) return
    try { const p = await api(); if (ctx.alive() && p) { pet = p; render() } } catch {}
  }, 60000)
  void said
  return () => {
    clearInterval(syncT)
    if (acted.length) ctx.record('end', `照顧寵物：${[...new Set(acted)].slice(0, 4).join('、')}`.slice(0, 100))
  }
}
