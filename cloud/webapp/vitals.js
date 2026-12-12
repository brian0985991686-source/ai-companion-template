// 🩺 頂部狀態列：她的心情、肚子 🍙、生理期 ☾、生病 🤒，還有你現在／下一堂課 📚。由 app.js 載入。
// 資料跟 iPhone 小工具同一個（/api/widget），2 分鐘更新一次，畫面在背景時不更新（省電）。
const W = window.whale
const bar = document.createElement('div')
bar.id = 'vitals'
bar.setAttribute('role', 'status')
document.getElementById('app')?.appendChild(bar)

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
let last = null

function chip(icon, text, tip, cls = '') {
  return `<button type="button" class="vt-chip ${cls}" data-tip="${esc(tip)}"><span aria-hidden="true">${icon}</span>${esc(text)}</button>`
}

function render(d) {
  const out = []
  if (d.class_now) out.push(chip('📚', `${d.class_now.what} →${d.class_now.end}`, `你現在在上：${d.class_now.what}${d.class_now.where ? '（' + d.class_now.where + '）' : ''}，${d.class_now.end} 下課`, 'vt-class'))
  else if (d.class_next) out.push(chip('📚', `${d.class_next.hm} ${d.class_next.what}`, `下一堂：${d.class_next.hm} ${d.class_next.what}${d.class_next.where ? '（' + d.class_next.where + '）' : ''}，還有 ${d.class_next.in_min} 分鐘`, 'vt-class'))
  out.push(chip(d.emoji || '🙂', d.mood || '在線', `她的心情：${d.mood || '普通'}${d.doing ? '，現在在' + d.doing : ''}`))
  if (d.place) out.push(chip('📍', d.place, `她現在在${d.place}${d.doing ? '，' + d.doing : ''}`))
  if (d.hunger) {
    const v = d.hunger.value
    const lastAte = d.hunger.last ? `，上一次吃：${d.hunger.last.what}` : ''
    out.push(`<button type="button" class="vt-chip" data-tip="${esc(`肚子：${d.hunger.label}（${v}/100）${lastAte}`)}"><span aria-hidden="true">${d.hunger.emoji}</span><i class="vt-meter"><b style="width:${Math.max(4, v)}%;background:${v < 15 ? 'var(--danger)' : v < 35 ? 'var(--warn)' : 'var(--ok)'}"></b></i></button>`)
  }
  if (d.period) out.push(chip('<i class="pdot"></i>', d.period.soon ? '生理期快來了' : `生理期 D${d.period.day}`, d.period.soon ? '她的生理期快來了，可能比較容易煩' : `她生理期第 ${d.period.day} 天，身體不太舒服，對她溫柔一點`, 'vt-warm'))
  if (d.sick) out.push(chip('🤒', d.sick.name, `她現在${d.sick.name}（嚴重度 ${d.sick.severity}），可以到 ☰ 身體 照顧她`, 'vt-warm'))
  bar.innerHTML = out.join('')
}

async function poll() {
  if (document.hidden || !W) return
  try {
    const r = await fetch('/api/widget', { credentials: 'same-origin', headers: W.apiHeaders?.() || {} })
    if (!r.ok) return
    last = await r.json()
    render(last)
  } catch {}
}

bar.addEventListener('click', (e) => {
  const b = e.target.closest('.vt-chip')
  if (b) W?.showSubtitle?.(b.dataset.tip, 5000)
})
document.addEventListener('visibilitychange', () => { if (!document.hidden) poll() })
setInterval(poll, 120000)
setTimeout(poll, 2500)
