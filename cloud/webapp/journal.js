// 📓 日記本：☰ →「日記本」。每天聊了什麼（重點）、她那天的日記、那天的對話，可以一天一天往回翻。
import { esc, makeSheet, openSheet, api, addButton, toast } from '/panels.js'

const S = makeSheet('日記本')
let cur = null
let data = null

const WEEK = '日一二三四五六'
function label(day) {
  const d = new Date(day + 'T12:00:00+08:00')
  return `${d.getMonth() + 1} 月 ${d.getDate()} 日（${WEEK[d.getDay()]}）`
}
function shift(day, n) {
  const d = new Date(day + 'T12:00:00+08:00')
  d.setDate(d.getDate() + n)
  return d.toISOString().slice(0, 10)
}

async function load(day, make = false) {
  S.body.innerHTML = `<div class="ks-hint">${make ? '她在整理這一天，大概 10 秒…' : '讀取中…'}</div>`
  try {
    data = make
      ? await api('/api/journal', { method: 'POST', body: JSON.stringify({ day, force: true }) })
      : await api('/api/journal' + (day ? '?day=' + day : ''))
  } catch (e) {
    if (make) toast(e.message)
    if (!data || make) { try { data = await api('/api/journal?day=' + day) } catch (e2) { S.body.innerHTML = `<div class="ks-card ks-hint">${esc(e2.message)}</div>`; return } }
  }
  cur = data.day
  render()
}

function render() {
  const b = S.body
  const d = data
  S.sub.textContent = d.day === d.today ? '今天' : label(d.day)
  b.innerHTML = ''
  // 換日期
  const nav = document.createElement('div')
  nav.className = 'ks-row'
  nav.style.marginBottom = '10px'
  const prev = document.createElement('button')
  prev.className = 'ks-btn ghost'
  prev.textContent = '‹ 前一天'
  prev.addEventListener('click', () => load(shift(cur, -1)))
  const sel = document.createElement('select')
  sel.className = 'pn-in'
  sel.style.flex = '1'
  const days = [...new Set([d.today, ...(d.days || []), d.day])].sort().reverse()
  for (const x of days) {
    const o = document.createElement('option')
    o.value = x
    o.textContent = (x === d.today ? '今天・' : '') + label(x)
    if (x === d.day) o.selected = true
    sel.appendChild(o)
  }
  sel.addEventListener('change', () => load(sel.value))
  const next = document.createElement('button')
  next.className = 'ks-btn ghost'
  next.textContent = '後一天 ›'
  next.disabled = d.day >= d.today
  next.addEventListener('click', () => load(shift(cur, 1)))
  nav.append(prev, sel, next)
  b.appendChild(nav)

  // 📝 重點
  const c1 = document.createElement('div')
  c1.className = 'ks-card'
  const n = d.notes
  if (n) {
    c1.innerHTML = `<b style="color:#fff">📝 這天聊了什麼</b>${n.mood ? `<small class="ks-hint">・你的心情：${esc(n.mood)}</small>` : ''}
      <ul style="margin:8px 0 0;padding-left:20px;line-height:1.6">${n.items.map((x) => `<li>${esc(x)}</li>`).join('')}</ul>
      ${n.line ? `<div style="margin-top:8px;color:#ffd6ea">蔚：「${esc(n.line)}」</div>` : ''}`
  } else {
    c1.innerHTML = `<b style="color:#fff">📝 這天聊了什麼</b><div class="ks-hint" style="margin-top:6px">${d.can_make
      ? (d.day === d.today ? '今天晚上 11:40 她會自動整理。想先看可以按下面。' : '這天還沒整理。')
      : '這天聊得太少（或聊天紀錄已經超過 14 天被清掉了）。'}</div>`
  }
  if (d.can_make) {
    const mk = document.createElement('button')
    mk.className = 'ks-btn ghost'
    mk.style.marginTop = '8px'
    mk.textContent = n ? '重新整理' : '現在整理'
    mk.addEventListener('click', () => load(cur, true))
    c1.appendChild(mk)
  }
  b.appendChild(c1)

  // 📖 她的日記
  if (d.diary) {
    const c2 = document.createElement('div')
    c2.className = 'ks-card'
    c2.innerHTML = `<b style="color:#fff">📖 她的日記</b><div style="margin-top:6px;line-height:1.6;white-space:pre-wrap">${esc(d.diary)}</div>`
    b.appendChild(c2)
  }

  // 💬 對話
  if (d.chat?.length) {
    const c3 = document.createElement('details')
    c3.className = 'ks-card'
    c3.innerHTML = `<summary>💬 這天的對話（${d.chat.length} 句）</summary>` +
      d.chat.map((m) => `<div style="margin:6px 0;font-size:14px;line-height:1.45"><small class="ks-hint">${esc(m.hm)} ${m.role === 'user' ? '你' : '蔚'}</small><br>${esc(m.text)}</div>`).join('')
    b.appendChild(c3)
  }
  if (!n && !d.diary && !d.chat?.length) {
    const e = document.createElement('div')
    e.className = 'ks-hint'
    e.textContent = '這天沒有留下東西。'
    b.appendChild(e)
  }
}

addButton('📓', '日記本', () => { if (openSheet(S)) load(cur && data ? cur : '') })
