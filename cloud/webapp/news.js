// 📰 她分享的新聞：今天讀完傳給你的幾則（感想＋重點＋連結），也可以叫她現在再找一則
// 資料在雲端 news.py，Discord 也收得到。由 extras.js 最後一行載入。只用 window.whale 的 apiHeaders / showSubtitle。
const W = window.whale
const bar = document.querySelector('#topbar .top-actions')

const css = document.createElement('style')
css.textContent = `
.nw-sheet{position:fixed;left:10px;right:10px;top:calc(env(safe-area-inset-top) + 64px);bottom:calc(env(safe-area-inset-bottom) + 90px);z-index:55;padding:14px;border-radius:18px;color:#dbe8ff;display:flex;flex-direction:column}
.nw-sheet.hidden{display:none}
.nw-head{display:flex;align-items:baseline;justify-content:space-between;gap:8px}
.nw-head b{font-size:17px;color:#fff}
.nw-head small{color:#8ea7c7;font-size:12px}
.nw-list{flex:1;overflow:auto;margin-top:10px}
.nw-card{display:block;text-decoration:none;color:inherit;padding:10px;margin-bottom:8px;border-radius:14px;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.08)}
.nw-card q{display:block;quotes:none;color:#ffd6ea;font-size:15px;line-height:1.45}
.nw-card .t{margin-top:6px;font-size:14px;color:#fff;line-height:1.4}
.nw-card .g{margin-top:4px;font-size:12px;color:#9db7d6;line-height:1.45}
.nw-card .m{margin-top:4px;font-size:11px;color:#6f8bb0}
.nw-sec{font-size:12px;color:#8ea7c7;margin:12px 2px 6px}
.nw-btn{margin-top:10px;padding:10px;border-radius:12px;border:1px solid rgba(120,180,255,.35);background:rgba(60,120,220,.35);color:#fff;font-size:15px}
.nw-close{background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.18);color:#fff;border-radius:999px;width:32px;height:32px}
`
document.head.appendChild(css)

const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))
const safeUrl = (u) => (/^https?:\/\//i.test(u || '') ? u : '#')

const el = document.createElement('div')
el.className = 'nw-sheet glass hidden'
el.innerHTML = `<div class="nw-head"><div><b>她分享的新聞</b><br><small id="nw-sub"></small></div>
  <button class="nw-close" type="button" aria-label="關閉">✕</button></div>
  <div class="nw-list" id="nw-list"><div class="wx-hint">讀取中…</div></div>
  <button class="nw-btn" type="button" id="nw-more">📰 叫她現在找一則給我</button>`
document.body.appendChild(el)
el.querySelector('.nw-close').addEventListener('click', () => el.classList.add('hidden'))
const $ = (id) => el.querySelector('#' + id)

async function api(opt = {}) {
  const r = await fetch('/api/news', { credentials: 'same-origin', headers: W.apiHeaders({ 'Content-Type': 'application/json' }), ...opt })
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(j.error || ('HTTP ' + r.status))
  return j
}

const card = (x, withDate) => `
  <a class="nw-card" href="${esc(safeUrl(x.link))}" target="_blank" rel="noopener noreferrer">
    <q>${esc(x.say)}</q>
    <div class="t">📰 ${esc(x.title)}</div>
    ${x.gist ? `<div class="g">她讀到的重點：${esc(x.gist)}</div>` : ''}
    <div class="m">${withDate ? esc((x.date || '').slice(5)) + ' ' : ''}${esc(x.at || '')}・${esc(x.source || '')}</div>
  </a>`

function render(s) {
  const sent = s.today.length
  $('nw-sub').textContent = `今天 ${sent}/${s.slots.length} 則` + (s.next_at ? `・下一則大約 ${s.next_at}` : '')
  let h = ''
  h += sent ? [...s.today].reverse().map((x) => card(x, false)).join('') : '<div class="wx-hint">今天還沒傳。她會在不同時段讀完再傳給你（0～8 點不吵你）。</div>'
  if (s.older?.length) h += '<div class="nw-sec">之前分享的</div>' + s.older.map((x) => card(x, true)).join('')
  if (s.topics?.length) h += `<div class="wx-hint">她會滑的來源：${s.topics.map(esc).join('、')}（改 news_topics.json）</div>`
  $('nw-list').innerHTML = h
}

async function open() {
  document.querySelectorAll('.wx-sheet, .lf-sheet').forEach((x) => x.classList.add('hidden'))
  if (!el.classList.contains('hidden')) { el.classList.add('hidden'); return }
  el.classList.remove('hidden')
  $('nw-list').innerHTML = '<div class="wx-hint">讀取中…</div>'
  try { render(await api()) } catch (e) { $('nw-list').innerHTML = `<div class="wx-hint">讀不到：${esc(e.message)}</div>` }
}

$('nw-more').addEventListener('click', async () => {
  const b = $('nw-more')
  b.disabled = true
  b.textContent = '她在滑新聞、讀內文…（30～90 秒）'
  try {
    const r = await api({ method: 'POST', body: JSON.stringify({ op: 'more' }) })
    if (r.reply) W.showSubtitle?.(r.reply)
    render(await api())
  } catch (e) {
    W.showSubtitle?.('找不到：' + e.message)
  } finally {
    b.disabled = false
    b.textContent = '📰 叫她現在找一則給我'
  }
})

const btn = document.createElement('button')
btn.className = 'icon-btn'
btn.textContent = '📰'
btn.title = '她分享的新聞'
btn.setAttribute('aria-label', '她分享的新聞')
btn.addEventListener('click', open)
bar?.insertBefore(btn, bar.firstChild)
