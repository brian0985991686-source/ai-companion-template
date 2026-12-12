// 共用小工具：📍 我的位置、📔 日記本、🎨 主題、📊 用量、💾 備份 的面板都用這個做。
// 樣式沿用 keepsake.js 的 .ks-sheet（ui.js 會自動加背景遮罩、點外面關掉）。
export const W = window.whale
const bar = document.querySelector('#topbar .top-actions')

export const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))

const css = document.createElement('style')
css.textContent = `
.pn-sheet{position:fixed;left:10px;right:10px;top:calc(env(safe-area-inset-top) + 64px);bottom:calc(env(safe-area-inset-bottom) + 90px);z-index:56;padding:14px;border-radius:18px;color:#dbe8ff;display:flex;flex-direction:column;background:rgba(14,22,38,.94);border:1px solid rgba(255,255,255,.10)}
.pn-sheet.hidden{display:none}
.pn-sheet .ks-head{display:flex;align-items:center;justify-content:space-between;gap:8px}
.pn-sheet .ks-head b{font-size:17px;color:#fff}
.pn-sheet .ks-head small{color:#8ea7c7;font-size:12px}
.pn-sheet .ks-body{flex:1;overflow:auto;margin-top:10px;-webkit-overflow-scrolling:touch;user-select:text;-webkit-user-select:text}
.pn-sheet .ks-close{background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.18);color:#fff;border-radius:999px;width:32px;height:32px;flex:none}
.pn-sheet .ks-card{padding:12px;margin-bottom:10px;border-radius:14px;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.08)}
.pn-sheet .ks-btn{padding:9px 12px;border-radius:12px;border:1px solid rgba(120,180,255,.35);background:rgba(60,120,220,.35);color:#fff;font-size:14px}
.pn-sheet .ks-btn.ghost{background:rgba(255,255,255,.08);border-color:rgba(255,255,255,.18)}
.pn-sheet .ks-btn.danger{background:rgba(220,60,80,.30);border-color:rgba(255,120,140,.45)}
.pn-sheet .ks-btn:disabled{opacity:.5}
.pn-sheet .ks-hint{color:#8ea7c7;font-size:12px;line-height:1.5}
.pn-sheet .ks-big{font-size:24px;font-weight:700;color:#fff}
.pn-sheet .ks-row{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.pn-sheet .ks-sp{flex:1}
.pn-sheet .pn-sw{display:flex;align-items:center;gap:10px;width:100%;background:none;border:none;color:inherit;padding:0;text-align:left}
.pn-sheet .pn-sw .t{flex:1}
.pn-sheet .pn-sw .t b{color:#fff;font-size:15px}
.pn-sheet .pn-in{min-width:0;padding:8px;border-radius:10px;border:1px solid rgba(255,255,255,.18);background:rgba(0,0,0,.25);color:#fff;font-size:15px}
.pn-sheet .pn-li{display:flex;align-items:center;gap:8px;padding:8px 2px;border-bottom:1px solid rgba(255,255,255,.06);font-size:14px}
.pn-sheet .pn-li .n{flex:1;min-width:0}
.pn-sheet .pn-x{background:none;border:none;color:#7f9bc0;font-size:15px;padding:2px 8px}
.pn-sheet .pn-meter{height:8px;border-radius:4px;background:rgba(255,255,255,.12);overflow:hidden;margin-top:4px}
.pn-sheet .pn-meter i{display:block;height:100%;background:linear-gradient(90deg,#5fb0ff,#ff8fc0)}
.pn-sheet .pn-meter i.hot{background:linear-gradient(90deg,#ffb648,#ff5b6e)}
.pn-sheet details.ks-card summary{cursor:pointer;color:#fff}
`
document.head.appendChild(css)

const sheets = []
export function makeSheet(title) {
  const el = document.createElement('div')
  el.className = 'ks-sheet pn-sheet hidden'
  el.setAttribute('role', 'dialog')
  el.setAttribute('aria-label', title)
  el.innerHTML = `<div class="ks-head"><div><b>${esc(title)}</b><br><small class="ks-sub"></small></div>
    <button class="ks-close" type="button" aria-label="關閉">✕</button></div><div class="ks-body"></div>`
  document.body.appendChild(el)
  el.querySelector('.ks-close').addEventListener('click', () => el.classList.add('hidden'))
  sheets.push(el)
  return { el, sub: el.querySelector('.ks-sub'), body: el.querySelector('.ks-body') }
}

export function openSheet(s) {
  document.querySelectorAll('.ks-sheet, .wx-sheet, .lf-sheet, .nw-sheet').forEach((x) => { if (x !== s.el) x.classList.add('hidden') })
  const was = !s.el.classList.contains('hidden')
  s.el.classList.toggle('hidden', was)
  return !was
}

export async function api(path, opt = {}) {
  const r = await fetch(path, { credentials: 'same-origin', ...opt, headers: W.apiHeaders(opt.body && !(opt.body instanceof FormData) ? { 'Content-Type': 'application/json' } : {}) })
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(j.error || ('HTTP ' + r.status))
  return j
}

export function addButton(icon, title, fn) {
  const b = document.createElement('button')
  b.className = 'icon-btn'
  b.type = 'button'
  b.tabIndex = -1
  b.textContent = icon
  b.title = title
  b.setAttribute('aria-label', title)
  b.addEventListener('click', fn)
  bar?.appendChild(b)
  return b
}

export function toast(t) {
  if (W.ui?.toast) W.ui.toast(t)
  else W.showSubtitle?.(t, 2500)
}

export function switchRow(icon, title, sub, get, set) {
  const b = document.createElement('button')
  b.type = 'button'
  b.className = 'pn-sw'
  b.setAttribute('role', 'switch')
  b.innerHTML = `<span style="font-size:20px">${icon}</span><span class="t"><b>${esc(title)}</b><br><small class="ks-hint">${esc(sub)}</small></span><span class="switch"></span>`
  const sync = () => {
    const on = !!get()
    b.querySelector('.switch').classList.toggle('on', on)
    b.setAttribute('aria-checked', String(on))
  }
  sync()
  b.addEventListener('click', async () => { await set(!get()); sync() })
  b.sync = sync
  return b
}

export function ago(ts) {
  const s = Math.max(0, Date.now() / 1000 - ts)
  if (s < 90) return '剛剛'
  if (s < 3600) return Math.round(s / 60) + ' 分鐘前'
  if (s < 86400) return Math.round(s / 3600) + ' 小時前'
  return Math.round(s / 86400) + ' 天前'
}
