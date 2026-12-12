// 🗺️ 她的一天：今天在哪個國家、24 格行程、換行程傳來的自拍（資料在雲端 life.py，Discord 也看得到）
// 由 extras.js 最後一行載入。只用 window.whale 的 apiHeaders / showSubtitle，不碰 Live2D。
const W = window.whale
const bar = document.querySelector('#topbar .top-actions')

const css = document.createElement('style')
css.textContent = `
.lf-sheet{position:fixed;left:10px;right:10px;top:calc(env(safe-area-inset-top) + 64px);bottom:calc(env(safe-area-inset-bottom) + 90px);z-index:55;padding:14px;border-radius:18px;color:#dbe8ff;display:flex;flex-direction:column}
.lf-sheet.hidden{display:none}
.lf-head{display:flex;align-items:baseline;justify-content:space-between;gap:8px}
.lf-head b{font-size:17px;color:#fff}
.lf-head small{color:#8ea7c7;font-size:12px}
.lf-list{flex:1;overflow:auto;margin-top:10px}
.lf-row{display:flex;gap:10px;padding:8px 6px;border-bottom:1px solid rgba(255,255,255,.07);align-items:flex-start}
.lf-row.now{background:rgba(74,163,255,.16);border-radius:12px}
.lf-row.sleep{opacity:.55}
.lf-time{width:64px;flex:none;font-size:13px;color:#9db7d6;line-height:1.35}
.lf-time i{display:block;font-style:normal;font-size:11px;color:#6f8bb0}
.lf-main{flex:1;min-width:0;font-size:15px;line-height:1.4}
.lf-main q{display:block;quotes:none;color:#ffd6ea;font-size:14px;margin-top:2px}
.lf-main img{display:block;width:100%;max-width:200px;max-height:260px;object-fit:cover;border-radius:12px;margin-top:6px}
.lf-cells{display:grid;grid-template-columns:repeat(24,1fr);gap:2px;margin-top:10px}
.lf-cells span{height:10px;border-radius:3px;background:rgba(255,255,255,.12)}
.lf-cells span.s{background:rgba(120,140,200,.25)}
.lf-cells span.on{background:#ff7eb6}
.lf-cells span.p{background:#4aa3ff}
.lf-btn{margin-top:10px;padding:10px;border-radius:12px;border:1px solid rgba(120,180,255,.35);background:rgba(60,120,220,.35);color:#fff;font-size:15px}
.lf-close{background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.18);color:#fff;border-radius:999px;width:32px;height:32px}
`
document.head.appendChild(css)

const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))
const pad = (n) => String(n).padStart(2, '0')

const el = document.createElement('div')
el.className = 'lf-sheet glass hidden'
el.innerHTML = `<div class="lf-head"><div><b id="lf-where">她的一天</b><br><small id="lf-sub"></small></div>
  <button class="lf-close" type="button" aria-label="關閉">✕</button></div>
  <div class="lf-cells" id="lf-cells"></div>
  <div class="lf-list" id="lf-list"><div class="wx-hint">讀取中…</div></div>
  <button class="lf-btn" type="button" id="lf-selfie">📷 叫她現在拍一張</button>`
document.body.appendChild(el)
el.querySelector('.lf-close').addEventListener('click', () => el.classList.add('hidden'))
const $ = (id) => el.querySelector('#' + id)

async function api(opt = {}) {
  const r = await fetch('/api/life', { credentials: 'same-origin', headers: W.apiHeaders({ 'Content-Type': 'application/json' }), ...opt })
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(j.error || ('HTTP ' + r.status))
  return j
}

function render(s) {
  $('lf-where').textContent = s.home ? '今天在家' : `${s.country}・${s.city}`
  $('lf-sub').textContent = (s.home ? '' : `旅行第 ${s.day_no}/${s.days} 天・當地 ${s.local_now}・`) +
    `台灣 ${s.tw_now}・自拍 ${s.selfies}/${s.selfie_max}`
  const cells = $('lf-cells')
  cells.innerHTML = ''
  for (const b of s.blocks) {
    for (let i = 0; i < b.hours; i++) {
      const c = document.createElement('span')
      c.className = b.now ? 'on' : (b.sleep ? 's' : (b.pic ? 'p' : ''))
      c.title = `${pad(b.start + i)}:00 ${b.what}`
      cells.appendChild(c)
    }
  }
  $('lf-list').innerHTML = s.blocks.map((b) => `
    <div class="lf-row${b.now ? ' now' : ''}${b.sleep ? ' sleep' : ''}">
      <div class="lf-time">${pad(b.start)}–${pad(b.start + b.hours)}<i>當地 ${esc(b.local || '')}</i></div>
      <div class="lf-main">${b.now ? '▶ ' : ''}${esc(b.what)}
        ${b.line ? `<q>${esc(b.line)}</q>` : ''}
        ${b.pic && /^data:image\//.test(b.pic) ? `<img src="${b.pic}" alt="${esc(b.what)}" loading="lazy">` : ''}
      </div>
    </div>`).join('')
  const now = $('lf-list').querySelector('.now')
  if (now) now.scrollIntoView({ block: 'center' })
}

async function open() {
  document.querySelectorAll('.wx-sheet, .nw-sheet').forEach((x) => x.classList.add('hidden'))
  if (!el.classList.contains('hidden')) { el.classList.add('hidden'); return }
  el.classList.remove('hidden')
  $('lf-list').innerHTML = '<div class="wx-hint">讀取中…（第一次排行程要等 10～30 秒）</div>'
  try { render(await api()) } catch (e) { $('lf-list').innerHTML = `<div class="wx-hint">讀不到：${esc(e.message)}</div>` }
}

$('lf-selfie').addEventListener('click', async () => {
  const b = $('lf-selfie')
  b.disabled = true
  b.textContent = '她在拍…（20～60 秒）'
  try {
    const r = await api({ method: 'POST', body: JSON.stringify({ op: 'selfie' }) })
    if (r.reply) W.showSubtitle?.(r.reply)
    render(await api())
  } catch (e) {
    W.showSubtitle?.('拍不了：' + e.message)
  } finally {
    b.disabled = false
    b.textContent = '📷 叫她現在拍一張'
  }
})

const btn = document.createElement('button')
btn.className = 'icon-btn'
btn.textContent = '🗺️'
btn.title = '她的一天'
btn.setAttribute('aria-label', '她的一天')
btn.addEventListener('click', open)
bar?.insertBefore(btn, bar.firstChild)
