// 🎨 主題：☰ → 設定 →「主題」。深淺色（跟手機／淺色／深色／照時間自動）、配色、夜間變暗、房間背景（含自己的照片）。
// 都存在這支手機（localStorage）。index.html 最上面有一小段先套用，打開網頁不會閃一下。
import { esc, makeSheet, openSheet, addButton, toast, switchRow } from '/panels.js'

const K = { mode: 'whale_theme_mode', accent: 'whale_theme_accent', dim: 'whale_theme_dim' }
const MODES = [['system', '跟手機'], ['light', '淺色'], ['dark', '深色'], ['auto', '照時間（晚上深色）']]
const ACCENTS = [['sea', '海藍', '#4da3ff'], ['sakura', '櫻花', '#ff6fa8'], ['mint', '薄荷', '#22c39a'], ['lilac', '薰衣草', '#9a7bff'], ['sunset', '夕陽', '#ff8a3d']]
const S = makeSheet('主題・房間背景')

function twHour() {
  const n = new Date()
  return new Date(n.getTime() + (n.getTimezoneOffset() + 480) * 60000).getHours()
}
const isNight = () => { const h = twHour(); return h >= 19 || h < 6 }

export function apply() {
  const root = document.documentElement
  const mode = localStorage.getItem(K.mode) || 'system'
  const m = mode === 'auto' ? (isNight() ? 'dark' : 'light') : mode
  if (m === 'light' || m === 'dark') root.dataset.mode = m
  else delete root.dataset.mode
  const a = localStorage.getItem(K.accent) || 'sea'
  if (a !== 'sea') root.dataset.accent = a
  else delete root.dataset.accent
  const dim = localStorage.getItem(K.dim) !== '0' && isNight()     // 預設開：晚上 7 點到早上 6 點
  root.classList.toggle('dim', dim)
  const meta = document.querySelector('meta[name="theme-color"]:not([media])') || (() => {
    const x = document.createElement('meta'); x.name = 'theme-color'; document.head.appendChild(x); return x
  })()
  meta.content = m === 'light' ? '#eaf2fb' : m === 'dark' ? '#0b1424' : (matchMedia('(prefers-color-scheme: light)').matches ? '#eaf2fb' : '#0b1424')
}
apply()
setInterval(() => { if (!document.hidden) apply() }, 5 * 60 * 1000)
document.addEventListener('visibilitychange', () => { if (!document.hidden) apply() })

// 自己的照片：縮到長邊 1600、JPEG，存在這支手機
function shrink(file) {
  return new Promise((ok, bad) => {
    const url = URL.createObjectURL(file)
    const img = new Image()
    img.onload = () => {
      const k = Math.min(1, 1600 / Math.max(img.width, img.height))
      const c = document.createElement('canvas')
      c.width = Math.round(img.width * k)
      c.height = Math.round(img.height * k)
      c.getContext('2d').drawImage(img, 0, 0, c.width, c.height)
      URL.revokeObjectURL(url)
      let q = 0.82, out = c.toDataURL('image/jpeg', q)
      while (out.length > 1_500_000 && q > 0.4) { q -= 0.12; out = c.toDataURL('image/jpeg', q) }
      ok(out)
    }
    img.onerror = () => { URL.revokeObjectURL(url); bad(new Error('讀不了這張圖')) }
    img.src = url
  })
}

function group(title, items, cur, onPick, cols = 3) {
  const c = document.createElement('div')
  c.className = 'ks-card'
  c.innerHTML = `<b style="color:#fff">${esc(title)}</b>`
  const g = document.createElement('div')
  g.className = 'th-grid'
  g.style.gridTemplateColumns = `repeat(${cols}, 1fr)`
  for (const it of items) {
    const b = document.createElement('button')
    b.type = 'button'
    b.className = 'th-opt'
    b.setAttribute('aria-pressed', String(it.key === cur))
    b.innerHTML = it.html
    b.addEventListener('click', () => onPick(it.key))
    g.appendChild(b)
  }
  c.appendChild(g)
  return c
}

function render() {
  const b = S.body
  b.innerHTML = ''
  const mode = localStorage.getItem(K.mode) || 'system'
  b.appendChild(group('深淺色', MODES.map(([k, n]) => ({ key: k, html: esc(n) })), mode, (k) => {
    localStorage.setItem(K.mode, k); apply(); render()
  }, 2))
  const acc = localStorage.getItem(K.accent) || 'sea'
  b.appendChild(group('配色', ACCENTS.map(([k, n, c]) => ({ key: k, html: `<span class="th-dot" style="background:${c}"></span><br>${esc(n)}` })), acc, (k) => {
    localStorage.setItem(K.accent, k); apply(); render()
  }, 5))
  const c = document.createElement('div')
  c.className = 'ks-card'
  c.appendChild(switchRow('🌙', '夜間自動變暗', '晚上 7 點到早上 6 點，房間和她暗一點，不刺眼', () => localStorage.getItem(K.dim) !== '0', (v) => {
    localStorage.setItem(K.dim, v ? '1' : '0'); apply()
  }))
  b.appendChild(c)

  const bg = window.whale?.ui?.bg
  if (bg) {
    const cur = bg.mode()
    const items = [{ key: 'auto', html: '<span class="th-sw" style="background:linear-gradient(90deg,#9cc8ff,#ffb36b,#1c2a55)"></span>自動（照時間）' }]
    for (const x of bg.list()) {
      if (x.key === 'custom') continue
      const look = x.css ? x.css.replace(/"/g, "'") : `url('${x.url}')`
      items.push({ key: x.key, html: `<span class="th-sw" style="background:${look};background-size:cover;background-position:center 70%"></span>${esc(x.name)}` })
    }
    const mine = bg.custom()
    items.push({ key: 'custom', html: `<span class="th-sw" style="${mine ? `background-image:url('${mine}')` : 'background:rgba(255,255,255,.1)'};display:grid;place-items:center">${mine ? '' : '＋'}</span>我的照片` })
    const file = document.createElement('input')
    file.type = 'file'
    file.accept = 'image/*'
    file.hidden = true
    file.addEventListener('change', async () => {
      const f = file.files?.[0]
      if (!f) return
      try {
        bg.setCustom(await shrink(f))
        toast('房間換成你的照片了')
      } catch (e) { toast(e.message.includes('quota') || e.name === 'QuotaExceededError' ? '照片太大存不下，換一張小一點的' : e.message) }
      render()
    })
    const card = group('她的房間', items, cur, (k) => {
      if (k === 'custom' && (!mine || cur === 'custom')) { file.click(); return }
      bg.set(k); toast(k === 'auto' ? '房間跟著時間換' : '房間換好了'); render()
    })
    const hint = document.createElement('div')
    hint.className = 'ks-hint'
    hint.style.marginTop = '8px'
    hint.textContent = '選「我的照片」再點一次可以換別張。照片只存在這支手機。'
    card.append(hint, file)
    b.appendChild(card)
  }
}

addButton('🌈', '主題', () => { if (openSheet(S)) render() })
