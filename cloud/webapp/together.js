// 💝 我們一起的東西（together.py）：☰ 裡的 📅 紀念日、✅ 一起的待辦、🎁 禮物商店、🎵 一起聽歌、🌙 晚安語音
import { W, esc, makeSheet, openSheet, api, addButton, toast, switchRow, ago } from '/panels.js'

const css = document.createElement('style')
css.textContent = `
.tg-coin{display:inline-flex;align-items:center;gap:4px;padding:4px 10px;border-radius:999px;background:rgba(255,200,80,.16);border:1px solid rgba(255,200,80,.35);color:#ffe2a0;font-size:13px}
.tg-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
.tg-gift{display:flex;flex-direction:column;align-items:center;gap:2px;padding:10px 4px;border-radius:14px;border:1px solid rgba(255,255,255,.10);background:rgba(255,255,255,.06);color:inherit;font-size:13px}
.tg-gift .i{font-size:28px}
.tg-gift small{color:#ffe2a0}
.tg-gift:disabled{opacity:.45}
.tg-form{display:grid;grid-template-columns:auto 1fr;gap:8px;align-items:center}
.tg-form label{font-size:13px;color:#8ea7c7}
.tg-chk{width:26px;height:26px;border-radius:50%;border:2px solid rgba(255,255,255,.35);background:none;color:#fff;flex:none;font-size:14px;line-height:1}
.tg-chk.on{background:#5fd39a;border-color:#5fd39a}
.pn-li.done .n{opacity:.5;text-decoration:line-through}
.tg-due{font-size:12px;color:#8ea7c7}
.tg-due.late{color:#ff8fa0}
.tg-due.soon{color:#ffd27a}
.tg-days{font-size:20px;font-weight:700;color:#fff;min-width:64px;text-align:right}
.tg-song .her{margin-top:6px;color:#ffd6ea;line-height:1.5}
.tg-gn{position:fixed;left:50%;transform:translateX(-50%);bottom:calc(env(safe-area-inset-bottom) + 150px);z-index:55;padding:10px 16px;border-radius:999px;border:1px solid rgba(190,170,255,.5);background:rgba(40,30,80,.92);color:#fff;font-size:15px;box-shadow:0 6px 24px rgba(0,0,0,.35)}
.tg-gn.hidden{display:none}
`
document.head.appendChild(css)

let data = null
async function load() {
  data = await api('/api/together')
  return data
}
const coinTag = () => `<span class="tg-coin">🪙 ${esc(data?.coins ?? 0)}</span>`
function busy(b, t = '…') { b.disabled = true; b.dataset.t = b.textContent; b.textContent = t }
function done(b) { b.disabled = false; if (b.dataset.t) b.textContent = b.dataset.t }
function say(line) {
  if (!line) return
  if (W.speak) W.speak(line)
  else toast(line)
}
const todayStr = () => new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 10)   // 台灣日期
const md = (s) => { const [, m, d] = String(s || '').split('-'); return m ? `${+m}/${+d}` : '' }

// ======================= 📅 紀念日 =======================
const SA = makeSheet('紀念日倒數')
function renderAnniv() {
  const b = SA.body
  const list = data.anniv || []
  SA.sub.textContent = '認識幾天、生日、考試倒數'
  b.innerHTML = ''
  const c = document.createElement('div')
  c.className = 'ks-card'
  if (!list.length) c.innerHTML = '<div class="ks-hint">還沒有紀念日。下面加一個，例如「認識蔚」選「從那天算第幾天」。</div>'
  for (const a of list) {
    const row = document.createElement('div')
    row.className = 'pn-li'
    const nx = a.kind === 'since'
      ? `下一個：${esc(a.next_what || '')}（${md(a.next)}，還有 ${a.days_left} 天）`
      : (a.next ? `${md(a.next)}${a.next_what ? '・' + esc(a.next_what) : ''}` : '')
    row.innerHTML = `<span style="font-size:22px">${esc(a.emoji)}</span>
      <div class="n"><b style="color:#fff">${esc(a.name)}</b><br><small class="ks-hint">${{ since: '紀念日', yearly: '每年', once: '倒數' }[a.kind]}・${esc(a.date)}　${nx}</small></div>
      <div class="tg-days">${esc(a.label)}</div><button class="pn-x" aria-label="刪掉">✕</button>`
    row.querySelector('.pn-x').addEventListener('click', async () => {
      if (!confirmLite(row)) return
      data.anniv = (await api('/api/together/anniv', { method: 'POST', body: JSON.stringify({ op: 'del', id: a.id }) })).anniv
      renderAnniv()
    })
    c.appendChild(row)
  }
  b.appendChild(c)

  const f = document.createElement('div')
  f.className = 'ks-card'
  f.innerHTML = `<b style="color:#fff">＋ 加一個</b>
    <div class="tg-form" style="margin-top:8px">
      <label>名字</label><input class="pn-in" maxlength="20" placeholder="例如：認識蔚、我的生日、期末考">
      <label>日期</label><input class="pn-in" type="date">
      <label>種類</label><select class="pn-in">
        <option value="since">💞 從那天算第幾天（認識、交往）</option>
        <option value="yearly">🎂 每年（生日）</option>
        <option value="once">📝 倒數（考試、活動）</option></select>
    </div>
    <div class="ks-row" style="margin-top:10px"><span class="ks-sp"></span><button class="ks-btn">加進去</button></div>
    <div class="ks-hint" style="margin-top:6px">當天早上她會主動傳一句；「倒數」（考試、活動）前兩天和前一天早上 9 點後，手機會從上面跳通知（要有設 Bark）；7 天內快到的，聊天時她也會記得。紀念日每滿 100 天、每滿一年都會算。</div>`
  const [nm, dt, kd] = f.querySelectorAll('input, select')
  dt.value = todayStr()
  f.querySelector('.ks-btn').addEventListener('click', async (e) => {
    const btn = e.currentTarget
    if (!nm.value.trim()) return toast('寫個名字')
    busy(btn)
    try {
      data.anniv = (await api('/api/together/anniv', { method: 'POST', body: JSON.stringify({ name: nm.value, date: dt.value, kind: kd.value }) })).anniv
      renderAnniv()
    } catch (err) { toast(err.message) } finally { done(btn) }
  })
  b.appendChild(f)
}

// 刪東西：點一下變「再按一次刪」，2.5 秒內再點才刪
function confirmLite(row) {
  const x = row.querySelector('.pn-x')
  if (x.dataset.armed) return true
  x.dataset.armed = '1'
  x.textContent = '刪?'
  setTimeout(() => { delete x.dataset.armed; x.textContent = '✕' }, 2500)
  return false
}

// ======================= ✅ 一起的待辦 =======================
const ST = makeSheet('一起的待辦')
let showDone = false
function dueInfo(t) {
  if (!t.due) return ['', '']
  const n = Math.round((new Date(t.due + 'T12:00:00+08:00') - new Date(todayStr() + 'T12:00:00+08:00')) / 86400e3)
  if (t.done) return [`截止 ${md(t.due)}`, '']
  if (n < 0) return [`過期 ${-n} 天（${md(t.due)}）`, 'late']
  if (n === 0) return ['今天截止', 'late']
  return [`還剩 ${n} 天（${md(t.due)}）`, n <= 2 ? 'soon' : '']
}
function renderTodo() {
  const b = ST.body
  const all = data.todos || []
  const open = all.filter((t) => !t.done).sort((a, c) => (a.due || '9999') .localeCompare(c.due || '9999'))
  const fin = all.filter((t) => t.done).sort((a, c) => (c.done_at || 0) - (a.done_at || 0))
  ST.sub.innerHTML = `做完一件：好感度 +1.5、${coinTag()} +5`
  b.innerHTML = ''

  const f = document.createElement('div')
  f.className = 'ks-card'
  f.innerHTML = `<div class="tg-form">
      <label>任務</label><input class="pn-in" maxlength="60" placeholder="例如：交物理報告">
      <label>開始</label><input class="pn-in" type="date">
      <label>截止</label><input class="pn-in" type="date">
    </div>
    <div class="ks-row" style="margin-top:10px"><small class="ks-hint">截止可以不填。截止當天早上她會提醒你。</small><span class="ks-sp"></span><button class="ks-btn">＋ 加進去</button></div>`
  const [tx, st, du] = f.querySelectorAll('input')
  st.value = todayStr()
  st.addEventListener('change', () => { du.min = st.value })
  du.min = st.value
  const add = async (e) => {
    const btn = f.querySelector('.ks-btn')
    if (!tx.value.trim()) return toast('寫一下要做什麼')
    busy(btn)
    try {
      const j = await api('/api/together/todo', { method: 'POST', body: JSON.stringify({ op: 'add', text: tx.value, start: st.value, due: du.value }) })
      data.todos = j.todos
      renderTodo()
      ST.body.querySelector('input')?.focus()
    } catch (err) { toast(err.message) } finally { done(btn) }
  }
  f.querySelector('.ks-btn').addEventListener('click', add)
  tx.addEventListener('keydown', (e) => { if (e.key === 'Enter') add() })
  b.appendChild(f)

  const c = document.createElement('div')
  c.className = 'ks-card'
  if (!open.length) c.innerHTML = '<div class="ks-hint">全部做完了！上面再加一件吧。</div>'
  for (const t of [...open, ...(showDone ? fin : [])]) c.appendChild(todoRow(t))
  if (fin.length) {
    const tg = document.createElement('button')
    tg.className = 'ks-btn ghost'
    tg.style.marginTop = '8px'
    tg.textContent = showDone ? '收起做完的' : `看做完的（${fin.length}）`
    tg.addEventListener('click', () => { showDone = !showDone; renderTodo() })
    c.appendChild(tg)
  }
  b.appendChild(c)
}
function todoRow(t) {
  const row = document.createElement('div')
  row.className = 'pn-li' + (t.done ? ' done' : '')
  const [dtx, cls] = dueInfo(t)
  row.innerHTML = `<button class="tg-chk${t.done ? ' on' : ''}" aria-label="${t.done ? '改回沒做完' : '做完了'}">${t.done ? '✓' : ''}</button>
    <div class="n">${esc(t.text)}<br><span class="tg-due ${cls}">${md(t.start)} 開始${dtx ? '・' + esc(dtx) : ''}</span></div>
    <button class="pn-x" aria-label="刪掉">✕</button>`
  row.querySelector('.tg-chk').addEventListener('click', async (e) => {
    const btn = e.currentTarget
    btn.disabled = true
    try {
      const j = await api('/api/together/todo', { method: 'POST', body: JSON.stringify({ op: t.done ? 'undo' : 'done', id: t.id }) })
      data.todos = j.todos
      data.coins = j.coins
      renderTodo()
      if (j.line) {
        say(j.line)
        toast(`🪙 +${j.coins_gained ?? 5}${j.aff?.added ? `　💞 +${j.aff.added}（好感 ${j.aff.affection}）` : ''}`)
        try { navigator.vibrate?.(40) } catch {}
      }
    } catch (err) { toast(err.message); btn.disabled = false }
  })
  row.querySelector('.pn-x').addEventListener('click', async () => {
    if (!confirmLite(row)) return
    data.todos = (await api('/api/together/todo', { method: 'POST', body: JSON.stringify({ op: 'del', id: t.id }) })).todos
    renderTodo()
  })
  return row
}

// ======================= 🎁 禮物商店 =======================
const SG = makeSheet('小禮物商店')
function renderShop() {
  const b = SG.body
  SG.sub.innerHTML = `${coinTag()}　今天從遊戲拿了 ${esc(data.coins_today)}／${esc(data.coin_max)}`
  b.innerHTML = ''
  const h = document.createElement('div')
  h.className = 'ks-hint'
  h.style.marginBottom = '8px'
  h.textContent = '玩小遊戲拿金幣：贏 +10、平手 +4、輸或玩完 +2；做完一起的待辦 +5。買了直接送她，好感度會升。'
  b.appendChild(h)
  const grid = document.createElement('div')
  grid.className = 'tg-grid'
  for (const g of data.shop || []) {
    const btn = document.createElement('button')
    btn.className = 'tg-gift'
    btn.disabled = (data.coins || 0) < g.price
    btn.innerHTML = `<span class="i">${esc(g.icon)}</span><span>${esc(g.name)}</span><small>🪙 ${g.price}</small>${g.owned ? `<span class="ks-hint">送過 ${g.owned} 次</span>` : ''}`
    btn.addEventListener('click', async () => {
      if (btn.dataset.armed !== '1') {
        grid.querySelectorAll('.tg-gift').forEach((x) => { if (x !== btn) { x.dataset.armed = ''; x.style.outline = '' } })
        btn.dataset.armed = '1'
        btn.style.outline = '2px solid #ffd27a'
        toast(`再按一次送她${g.name}（🪙 ${g.price}）`)
        return
      }
      btn.disabled = true
      try {
        const j = await api('/api/together/buy', { method: 'POST', body: JSON.stringify({ id: g.id }) })
        data.coins = j.coins
        g.owned += 1
        data.gifts = [...(data.gifts || []), { ...j.gift, at: Date.now() / 1000 }]
        renderShop()
        say(j.line)
        if (j.aff?.added) toast(`💞 好感 +${j.aff.added}（${j.aff.affection}）`)
      } catch (err) { toast(err.message); btn.disabled = false }
    })
    grid.appendChild(btn)
  }
  b.appendChild(grid)
  const gl = data.gifts || []
  if (gl.length) {
    const c = document.createElement('div')
    c.className = 'ks-card'
    c.style.marginTop = '10px'
    c.innerHTML = `<b style="color:#fff">🎀 她收到的禮物</b><div style="margin-top:6px;font-size:22px;line-height:1.6">${gl.slice().reverse().map((x) => `<span title="${esc(x.name)}・${esc(ago(x.at))}">${esc(x.icon)}</span>`).join(' ')}</div>`
    b.appendChild(c)
  }
}

// ======================= 🎵 一起聽歌 =======================
const SM = makeSheet('一起聽歌')
function ytId(u) {
  const m = String(u || '').match(/(?:youtu\.be\/|v=|\/shorts\/|\/embed\/)([\w-]{11})/)
  return m ? m[1] : ''
}
function renderMusic() {
  const b = SM.body
  SM.sub.textContent = '分享一首歌，她聽完給你評論'
  b.innerHTML = ''
  const f = document.createElement('div')
  f.className = 'ks-card'
  f.innerHTML = `<div class="tg-form">
      <label>歌</label><input class="pn-in" maxlength="300" placeholder="歌名／歌手，或貼 YouTube、Spotify 連結">
      <label>想說</label><input class="pn-in" maxlength="80" placeholder="（可以不寫）例如：最近一直在循環這首">
    </div>
    <div class="ks-row" style="margin-top:10px"><span class="ks-sp"></span><button class="ks-btn">🎧 分享給她</button></div>`
  const [song, note] = f.querySelectorAll('input')
  f.querySelector('.ks-btn').addEventListener('click', async (e) => {
    const btn = e.currentTarget
    if (!song.value.trim()) return toast('寫歌名或貼連結')
    busy(btn, '她在聽…')
    try {
      const j = await api('/api/together/music', { method: 'POST', body: JSON.stringify({ song: song.value, note: note.value }) })
      data.music = [...(data.music || []), j.item]
      renderMusic()
      say(j.item.her)
    } catch (err) { toast(err.message) } finally { done(btn) }
  })
  b.appendChild(f)
  const list = (data.music || []).slice().reverse()
  if (!list.length) {
    const e = document.createElement('div')
    e.className = 'ks-hint'
    e.textContent = '我們的歌單還是空的。'
    b.appendChild(e)
  }
  for (const s of list) {
    const c = document.createElement('div')
    c.className = 'ks-card tg-song'
    const id = ytId(s.url)
    c.innerHTML = `<div class="ks-row"><b style="color:#fff;flex:1;min-width:0">🎵 ${esc(s.title)}</b><small class="ks-hint">${esc(ago(s.at))}</small><button class="pn-x" aria-label="刪掉">✕</button></div>
      ${s.note ? `<div class="ks-hint">你：${esc(s.note)}</div>` : ''}
      <div class="her">蔚：「${esc(s.her)}」</div>
      ${s.url ? `<div class="ks-row" style="margin-top:8px">${id ? '<button class="ks-btn ghost tg-play">▶ 在這裡聽</button>' : ''}<a class="ks-btn ghost" href="${esc(s.url)}" target="_blank" rel="noopener" style="text-decoration:none">打開連結</a></div>` : ''}`
    c.querySelector('.pn-x').addEventListener('click', async () => {
      if (!confirmLite(c)) return
      await api('/api/together/music', { method: 'POST', body: JSON.stringify({ op: 'del', id: s.id }) })
      data.music = data.music.filter((x) => x.id !== s.id)
      renderMusic()
    })
    c.querySelector('.tg-play')?.addEventListener('click', (e) => {
      const fr = document.createElement('iframe')
      fr.src = `https://www.youtube-nocookie.com/embed/${id}?autoplay=1&playsinline=1`
      fr.allow = 'autoplay; encrypted-media'
      fr.style.cssText = 'width:100%;aspect-ratio:16/9;border:0;border-radius:12px;margin-top:8px'
      e.currentTarget.replaceWith(fr)
    })
    b.appendChild(c)
  }
}

// ======================= 🌙 晚安語音 =======================
const SN = makeSheet('晚安語音')
const pill = document.createElement('button')
pill.type = 'button'
pill.className = 'tg-gn hidden'
pill.textContent = '🌙 她錄了晚安語音給你 ▶'
document.body.appendChild(pill)

async function playVoice(text) {
  const r = await api('/api/tts', { method: 'POST', body: JSON.stringify({ text }) })
  if (!r.audio_base64) throw new Error('語音生成失敗')
  W.showSubtitle?.(text, 9000)
  if (W.playVoice) return W.playVoice(r.audio_base64, text)
  const a = new Audio('data:audio/mpeg;base64,' + r.audio_base64)
  await a.play()
}
pill.addEventListener('click', async () => {
  const gn = data?.goodnight?.last
  pill.classList.add('hidden')
  if (!gn) return
  try {
    await playVoice(gn.text)
    api('/api/together/goodnight', { method: 'POST', body: JSON.stringify({ op: 'played' }) }).catch(() => {})
  } catch (e) { toast(e.message); pill.classList.remove('hidden') }
})

function renderGn() {
  const b = SN.body
  const g = data.goodnight || {}
  SN.sub.textContent = g.on ? '開著：到你的睡覺時間，她會錄一段給你' : '關著'
  b.innerHTML = ''
  const c = document.createElement('div')
  c.className = 'ks-card'
  const sw = switchRow('🌙', '睡前晚安語音', '睡覺時間到，她用聲音跟你說晚安（Discord 私訊也會收到 mp3）',
    () => data.goodnight.on,
    async (v) => {
      try {
        data.goodnight = await api('/api/together/goodnight', { method: 'POST', body: JSON.stringify({ op: 'toggle', on: v }) })
        toast(v ? '晚安語音開了' : '晚安語音關了')
        renderGn()
      } catch (e) { toast(e.message) }
    })
  c.appendChild(sw)
  b.appendChild(c)
  const c2 = document.createElement('div')
  c2.className = 'ks-card'
  const last = g.last
  c2.innerHTML = `<b style="color:#fff">最近一段</b>
    <div style="margin-top:6px;line-height:1.6;color:#ffd6ea">${last ? '「' + esc(last.text) + '」' : '<span class="ks-hint">還沒有</span>'}</div>
    ${last ? `<small class="ks-hint">${esc(ago(last.at))}</small>` : ''}
    <div class="ks-row" style="margin-top:10px">${last ? '<button class="ks-btn ghost tg-re">▶ 再聽一次</button>' : ''}<span class="ks-sp"></span><button class="ks-btn tg-now">🎙️ 現在錄一段</button></div>
    <div class="ks-hint" style="margin-top:6px">睡覺時間跟 🌅 早安晚安同一套（照你的日程算，或 Discord 打 !作息 睡覺 0:30 改）。</div>`
  c2.querySelector('.tg-re')?.addEventListener('click', async (e) => {
    const btn = e.currentTarget
    busy(btn)
    try { await playVoice(last.text) } catch (err) { toast(err.message) } finally { done(btn) }
  })
  c2.querySelector('.tg-now').addEventListener('click', async (e) => {
    const btn = e.currentTarget
    busy(btn, '她在錄…')
    try {
      data.goodnight = await api('/api/together/goodnight', { method: 'POST', body: JSON.stringify({ op: 'now' }) })
      renderGn()
      await playVoice(data.goodnight.last.text)
    } catch (err) { toast(err.message) } finally { done(btn) }
  })
  b.appendChild(c2)
}

// 網頁開著：有還沒聽的晚安語音就跳一顆按鈕
async function pollGn() {
  if (document.hidden) return
  try {
    const g = await api('/api/together/goodnight')
    data = data || {}
    data.goodnight = g
    pill.classList.toggle('hidden', !(g.on && g.pending))
  } catch {}
}
document.addEventListener('visibilitychange', () => { if (!document.hidden) setTimeout(pollGn, 1500) })
setInterval(pollGn, 5 * 60 * 1000)
setTimeout(pollGn, 4000)

// ======================= 🔮 每日抽籤 =======================
const SF = makeSheet('每日抽籤運勢')
function renderFortune() {
  const b = SF.body
  const f = data.fortune
  SF.sub.innerHTML = `一天一支籤，抽完 ${coinTag()} +3`
  b.innerHTML = ''
  const c = document.createElement('div')
  c.className = 'ks-card'
  c.style.textAlign = 'center'
  if (!f) {
    c.innerHTML = `<div style="font-size:54px;margin:10px 0">🔮</div>
      <div class="ks-hint">今天還沒抽。讓她幫你抽一支？</div>
      <button class="ks-btn" style="margin-top:12px;font-size:16px;padding:12px 26px">🎋 抽籤</button>`
    c.querySelector('.ks-btn').addEventListener('click', async (e) => {
      const btn = e.currentTarget
      busy(btn, '她在搖籤筒…')
      try {
        const j = await api('/api/together/fortune', { method: 'POST', body: '{}' })
        data.fortune = j.fortune
        data.coins = j.coins
        renderFortune()
        say(j.fortune.her)
        if (j.new) toast('🪙 +3')
      } catch (err) { toast(err.message); done(btn) }
    })
  } else {
    const good = ['大吉', '中吉'].includes(f.level)
    c.innerHTML = `<div class="ks-hint">${esc(md(f.day))} 的籤</div>
      <div style="font-size:46px;font-weight:800;margin:6px 0;color:${good ? '#ffd27a' : f.level === '凶' ? '#9fb4d8' : '#fff'}">${esc(f.level)}</div>
      <div class="ks-hint" style="font-size:13px">${esc(f.why)}</div>
      <div class="ks-row" style="justify-content:center;margin-top:12px;gap:14px;font-size:14px">
        <span>🎨 幸運色：<b style="color:#fff">${esc(f.color)}</b></span><span>🍀 幸運物：<b style="color:#fff">${esc(f.item)}</b></span></div>
      <div style="margin-top:6px;font-size:14px">✨ 今天適合：<b style="color:#fff">${esc(f.tip)}</b></div>
      <div style="margin-top:12px;color:#ffd6ea;line-height:1.6">蔚：「${esc(f.her)}」</div>
      <div class="ks-hint" style="margin-top:10px">明天再來抽新的。</div>`
  }
  b.appendChild(c)
}

// ======================= 按鈕（☰ 裡的格子） =======================
async function openWith(S, render) {
  if (!openSheet(S)) return
  S.body.innerHTML = '<div class="ks-hint">讀取中…</div>'
  try { await load(); render() } catch (e) { S.body.innerHTML = `<div class="ks-card ks-hint">${esc(e.message)}</div>` }
}
addButton('📅', '紀念日', () => openWith(SA, renderAnniv))
addButton('✅', '一起的待辦', () => openWith(ST, renderTodo))
addButton('🎁', '禮物商店', () => openWith(SG, renderShop))
addButton('🎵', '一起聽歌', () => openWith(SM, renderMusic))
addButton('🌙', '晚安語音', () => openWith(SN, renderGn))
addButton('🔮', '每日運勢', () => openWith(SF, renderFortune))
