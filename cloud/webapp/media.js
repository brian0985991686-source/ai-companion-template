// 手機版：📷 傳照片給她看、😀 貼圖（傳給她、看她的貼圖庫、➕ 從手機加新貼圖）
// 由 app.js 最後載入；按鈕放在打字列（按 ⌨️ 打開）的輸入框左邊。
const W = window.whale
const input = document.getElementById('text-input')

const css = document.createElement('style')
css.textContent = `
.wm-btn{flex:0 0 auto;width:38px;height:38px;border-radius:50%;border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.1);color:#fff;font-size:18px;padding:0;margin-right:6px}
.wm-sheet{position:fixed;left:10px;right:10px;bottom:calc(env(safe-area-inset-bottom) + 70px);z-index:56;padding:12px;border-radius:18px;background:rgba(14,26,48,.96);border:1px solid rgba(255,255,255,.12);color:#dbe8ff;box-shadow:0 12px 34px rgba(0,0,0,.45)}
.wm-sheet.hidden{display:none}
.wm-head{display:flex;align-items:center;justify-content:space-between;font-size:14px;color:#9db7d6;margin-bottom:8px}
.wm-head button{background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.18);color:#fff;border-radius:999px;padding:6px 12px;font-size:14px}
.wm-grid{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;max-height:44vh;overflow:auto;padding:2px}
.wm-grid button{position:relative;aspect-ratio:1;border-radius:12px;border:1px solid rgba(255,255,255,.12);background:rgba(255,255,255,.06);padding:4px}
.wm-grid img{width:100%;height:100%;object-fit:contain;pointer-events:none}
.wm-hint{font-size:12px;color:#8ea7c7;margin-top:8px;line-height:1.5}
.wm-prev{display:block;max-width:100%;max-height:38vh;margin:0 auto 10px;border-radius:12px}
.wm-sheet input[type=text]{width:100%;box-sizing:border-box;padding:10px 12px;border-radius:12px;border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.08);color:#fff;font-size:16px}
.wm-row{display:flex;gap:8px;margin-top:10px}
.wm-row button{flex:1;padding:10px 8px;border-radius:12px;border:1px solid rgba(120,180,255,.35);background:rgba(60,120,220,.35);color:#fff;font-size:15px}
.wm-row button.ghost{background:rgba(255,255,255,.08);border-color:rgba(255,255,255,.18)}
`
document.head.appendChild(css)

function el(tag, attrs = {}, kids = []) {
  const e = document.createElement(tag)
  Object.assign(e, attrs)
  for (const k of kids) e.appendChild(k)
  return e
}

function filePicker(multiple, onFiles) {
  const f = el('input', { type: 'file', accept: 'image/*', multiple })
  f.style.display = 'none'
  f.addEventListener('change', () => { if (f.files?.length) onFiles([...f.files]); f.value = '' })
  document.body.appendChild(f)
  return f
}

// 縮圖：照片 → JPEG（最長邊 1280）；貼圖 → PNG（最長邊 512，保留透明）；小 GIF 原樣（保留動畫）
function readAsDataURL(file) {
  return new Promise((ok, bad) => {
    const r = new FileReader()
    r.onload = () => ok(r.result)
    r.onerror = bad
    r.readAsDataURL(file)
  })
}
async function resize(file, side, asPng) {
  if (asPng && file.type === 'image/gif' && file.size < 3 * 1024 * 1024) return readAsDataURL(file)
  const url = URL.createObjectURL(file)
  try {
    const img = await new Promise((ok, bad) => {
      const i = new Image()
      i.onload = () => ok(i)
      i.onerror = () => bad(new Error('這張圖打不開'))
      i.src = url
    })
    const k = Math.min(1, side / Math.max(img.naturalWidth, img.naturalHeight))
    const c = document.createElement('canvas')
    c.width = Math.max(1, Math.round(img.naturalWidth * k))
    c.height = Math.max(1, Math.round(img.naturalHeight * k))
    c.getContext('2d').drawImage(img, 0, 0, c.width, c.height)
    return asPng ? c.toDataURL('image/png') : c.toDataURL('image/jpeg', 0.85)
  } finally {
    URL.revokeObjectURL(url)
  }
}

const sheets = []
function sheet() {
  const s = el('div', { className: 'wm-sheet hidden' })
  document.body.appendChild(s)
  sheets.push(s)
  return s
}
function open(s) { sheets.forEach((x) => x !== s && x.classList.add('hidden')); s.classList.remove('hidden') }
function close(s) { s.classList.add('hidden') }

// ---------------- 📷 照片 ----------------
const photoSheet = sheet()
let photoData = null
const photoPrev = el('img', { className: 'wm-prev', alt: '要傳的照片' })
const photoText = el('input', { type: 'text', placeholder: '想跟她說什麼？（可以空白）' })
const photoSend = el('button', { textContent: '傳給她' })
const photoCancel = el('button', { className: 'ghost', textContent: '取消' })
photoSheet.append(
  el('div', { className: 'wm-head' }, [el('span', { textContent: '📷 傳照片給蔚' })]),
  photoPrev, photoText,
  el('div', { className: 'wm-row' }, [photoCancel, photoSend]),
)
photoCancel.addEventListener('click', () => { photoData = null; close(photoSheet) })
photoSend.addEventListener('click', async () => {
  if (!photoData || W.isSending?.()) return
  const text = photoText.value.trim() || input?.value.trim() || ''
  const img = photoData
  photoData = null
  photoText.value = ''
  if (input) input.value = ''
  close(photoSheet)
  await W.sendChat(text, { image: img })
})
const photoPick = filePicker(false, async ([file]) => {
  try {
    photoData = await resize(file, 1280, false)
    photoPrev.src = photoData
    photoText.value = input?.value.trim() || ''
    open(photoSheet)
  } catch (e) {
    W.showSubtitle(e?.message || '這張圖打不開', 3500)
  }
})

// ---------------- 😀 貼圖 ----------------
const stSheet = sheet()
const grid = el('div', { className: 'wm-grid' })
const addBtn = el('button', { textContent: '➕ 加新貼圖' })
const closeBtn = el('button', { textContent: '✕' })
const hint = el('div', { className: 'wm-hint' })
stSheet.append(
  el('div', { className: 'wm-head' }, [el('span', { textContent: '😀 點一張傳給她' }), el('span', {}, [addBtn, document.createTextNode(' '), closeBtn])]),
  grid, hint,
)
closeBtn.addEventListener('click', () => close(stSheet))

async function api(url, opt = {}) {
  const r = await fetch(url, { credentials: 'same-origin', ...opt, headers: W.apiHeaders(opt.headers || {}) })
  const d = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(d.error || `HTTP ${r.status}`)
  return d
}

let canUpload = true
async function loadStickers() {
  grid.innerHTML = ''
  hint.textContent = '讀取中…'
  let d
  try {
    d = await api('/api/stickers')
  } catch (e) {
    hint.textContent = '讀不到貼圖：' + e.message
    return
  }
  canUpload = d.can_upload !== false
  addBtn.style.display = canUpload ? '' : 'none'
  const items = d.stickers || []
  for (const st of items) {
    const b = el('button', { title: st.caption || '' }, [el('img', { src: st.url, alt: st.caption || '貼圖', loading: 'lazy' })])
    b.addEventListener('click', async () => {
      if (b.dataset.longpress) { delete b.dataset.longpress; return }
      if (W.isSending?.()) return
      close(stSheet)
      const text = input?.value.trim() || ''
      if (input) input.value = ''
      await W.sendChat(text, { sticker_id: st.id })
    })
    if (st.mine) {
      let t = 0
      b.addEventListener('pointerdown', () => {
        t = setTimeout(async () => {
          b.dataset.longpress = '1'
          if (!confirm(`刪掉這張貼圖？\n${st.caption || ''}`)) return
          try { await api('/api/stickers/' + encodeURIComponent(st.id), { method: 'DELETE' }); b.remove() } catch (e) { alert(e.message) }
        }, 700)
      })
      ;['pointerup', 'pointercancel', 'pointerleave'].forEach((ev) => b.addEventListener(ev, () => clearTimeout(t)))
    }
    grid.appendChild(b)
  }
  hint.textContent = items.length
    ? `共 ${items.length} 張。打字列有字的話會一起傳。手機加的貼圖可以長按刪掉。`
    : '還沒有貼圖。按「➕ 加新貼圖」從相簿挑，或在電腦跑「整理貼圖.bat」再把 memes 傳上 GitHub。'
}

const stickerPick = filePicker(true, async (files) => {
  open(stSheet)
  let ok = 0
  for (let i = 0; i < files.length; i++) {
    hint.textContent = `上傳中 ${i + 1}/${files.length}…（她會自己看圖寫說明）`
    try {
      const image = await resize(files[i], 512, true)
      const name = files.length === 1 ? (prompt('這張貼圖叫什麼？（可以空白，讓她自己看）', '') || '') : ''
      await api('/api/stickers', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ image, name }),
      })
      ok++
    } catch (e) {
      W.showSubtitle(`有一張沒加成：${e.message}`, 4000)
    }
  }
  await loadStickers()
  if (ok) W.showSubtitle(`收到 ${ok} 張新貼圖了，我會拿來用的。`, 3500)
})
addBtn.addEventListener('click', () => stickerPick.click())

// ---------------- 按鈕 ----------------
if (input) {
  const bPhoto = el('button', { className: 'wm-btn', textContent: '📷', title: '傳照片' })
  const bSticker = el('button', { className: 'wm-btn', textContent: '😀', title: '貼圖' })
  bPhoto.setAttribute('aria-label', '傳照片')
  bSticker.setAttribute('aria-label', '貼圖')
  bPhoto.addEventListener('click', () => photoPick.click())
  bSticker.addEventListener('click', () => {
    if (!stSheet.classList.contains('hidden')) return close(stSheet)
    open(stSheet)
    loadStickers()
  })
  const host = input.parentNode           // 輸入框的直接上層（通常就是打字列）
  host.insertBefore(bSticker, input)
  host.insertBefore(bPhoto, bSticker)
}
