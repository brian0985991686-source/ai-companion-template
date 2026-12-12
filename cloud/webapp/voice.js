// 🎙️ 她的聲線：☰ → 設定 → 她的聲線。換聲音、選語氣、每個都能試聽。
// 選擇存在這台手機（localStorage whale_voice / whale_voice_style），app.js 的 apiHeaders 會每次帶給伺服器。
// 英文聲線：字幕和聊天紀錄都還是中文，只有念出來的聲音是英文。
const W = window.whale
const bar = document.querySelector('#topbar .top-actions')
const KEY = 'whale_voice', SKEY = 'whale_voice_style'
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))

const css = document.createElement('style')
css.textContent = `
.vc-sheet{position:fixed;left:10px;right:10px;top:calc(env(safe-area-inset-top) + 64px);bottom:calc(env(safe-area-inset-bottom) + 90px);z-index:55;padding:14px;border-radius:18px;color:#dbe8ff;display:flex;flex-direction:column}
.vc-sheet.hidden{display:none}
.vc-head{display:flex;align-items:center;justify-content:space-between;gap:8px}
.vc-head b{font-size:17px;color:#fff}
.vc-head small{color:#8ea7c7;font-size:12px}
.vc-close{background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.18);color:#fff;border-radius:999px;width:32px;height:32px;flex:none}
.vc-body{flex:1;overflow:auto;margin-top:10px;-webkit-overflow-scrolling:touch}
.vc-g{font-size:12px;color:#8ea7c7;margin:12px 2px 6px}
.vc-item{display:flex;align-items:center;gap:10px;padding:10px 12px;margin-bottom:6px;border-radius:14px;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.08)}
.vc-item.on{border-color:rgba(255,158,200,.7);background:rgba(255,158,200,.14)}
.vc-pick{flex:1;min-width:0;text-align:left;background:none;border:none;color:inherit;padding:0;font:inherit}
.vc-pick b{display:block;color:#fff;font-size:15px}
.vc-pick small{color:#8ea7c7;font-size:12px}
.vc-play{flex:none;width:40px;height:40px;border-radius:999px;border:1px solid rgba(120,180,255,.35);background:rgba(60,120,220,.35);color:#fff;font-size:16px}
.vc-play:disabled{opacity:.5}
.vc-styles{display:flex;flex-wrap:wrap;gap:6px}
.vc-styles button{padding:7px 12px;border-radius:999px;border:1px solid rgba(255,255,255,.18);background:rgba(255,255,255,.08);color:#fff;font-size:13px}
.vc-styles button[aria-pressed="true"]{border-color:rgba(255,158,200,.8);background:rgba(255,158,200,.22)}
.vc-hint{color:#8ea7c7;font-size:12px;line-height:1.5;margin:4px 2px}
`
document.head.appendChild(css)

const el = document.createElement('div')
el.className = 'vc-sheet glass hidden'
el.setAttribute('role', 'dialog')
el.setAttribute('aria-label', '她的聲線')
el.innerHTML = `<div class="vc-head"><div><b>她的聲線</b><br><small class="vc-sub"></small></div>
  <button class="vc-close" type="button" aria-label="關閉">✕</button></div><div class="vc-body"></div>`
document.body.appendChild(el)
const body = el.querySelector('.vc-body')
const sub = el.querySelector('.vc-sub')
el.querySelector('.vc-close').addEventListener('click', () => el.classList.add('hidden'))

let data = null
const cur = () => localStorage.getItem(KEY) || data?.default || ''
const curStyle = () => localStorage.getItem(SKEY) || 'normal'

async function load() {
  const r = await fetch('/api/voices', { credentials: 'same-origin', headers: W.apiHeaders() })
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(j.error || 'HTTP ' + r.status)
  return j
}

function render() {
  const id = cur()
  const v = data.voices.find((x) => x.id === id) || data.voices[0]
  sub.textContent = v ? `現在：${v.label}` : ''
  body.innerHTML = ''

  const sh = document.createElement('div')
  sh.className = 'vc-g'
  sh.textContent = '語氣'
  body.appendChild(sh)
  const st = document.createElement('div')
  st.className = 'vc-styles'
  for (const s of data.styles) {
    const b = document.createElement('button')
    b.type = 'button'
    b.textContent = s.label
    b.setAttribute('aria-pressed', String(s.id === curStyle()))
    b.addEventListener('click', () => {
      if (s.id === 'normal') localStorage.removeItem(SKEY)
      else localStorage.setItem(SKEY, s.id)
      render()
      preview(cur(), null)
    })
    st.appendChild(b)
  }
  body.appendChild(st)

  let group = ''
  for (const x of data.voices) {
    if (x.group !== group) {
      group = x.group
      const g = document.createElement('div')
      g.className = 'vc-g'
      g.textContent = group
      body.appendChild(g)
      if (x.lang === 'en') {
        const h = document.createElement('div')
        h.className = 'vc-hint'
        h.textContent = '她會用英文念出來，但字幕和聊天紀錄還是中文。每句多一次很短的翻譯（同一句只翻一次），翻不出來就用預設中文聲音。'
        body.appendChild(h)
      }
    }
    const row = document.createElement('div')
    row.className = 'vc-item' + (x.id === id ? ' on' : '')
    row.innerHTML = `<button type="button" class="vc-pick" aria-pressed="${x.id === id}"><b>${esc(x.label)}${x.id === id ? ' ✓' : ''}</b><small>${esc(x.desc || '')}</small></button>
      <button type="button" class="vc-play" aria-label="試聽 ${esc(x.label)}">▶</button>`
    row.querySelector('.vc-pick').addEventListener('click', () => {
      if (x.id === data.default) localStorage.removeItem(KEY)
      else localStorage.setItem(KEY, x.id)
      render()
      W.showSubtitle?.(x.lang === 'en' ? '好，之後我用英文跟你說話，字幕還是中文喔。' : '好，之後就用這個聲音跟你說話。', 3500)
      preview(x.id, null)
    })
    const play = row.querySelector('.vc-play')
    play.addEventListener('click', () => preview(x.id, play))
    body.appendChild(row)
  }
  const foot = document.createElement('p')
  foot.className = 'vc-hint'
  foot.textContent = '只改這台手機；Discord 那邊照舊用原本的聲音。試聽用固定的句子，不花 AI。'
  body.appendChild(foot)
}

let busy = false
async function preview(voice, btn) {
  if (busy) return
  busy = true
  W.unlockAudio?.()                 // iOS：要在按下去的當下解鎖聲音
  if (btn) { btn.disabled = true; btn.textContent = '…' }
  try {
    const r = await fetch('/api/voices/preview', {
      method: 'POST',
      credentials: 'same-origin',
      headers: W.apiHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ voice, style: curStyle() }),
    })
    const j = await r.json().catch(() => ({}))
    if (!r.ok || !j.audio_base64) throw new Error(j.error || '念不出來')
    await W.previewAudio(j.audio_base64, j.subtitle)
  } catch (e) {
    W.showSubtitle?.(`試聽失敗：${e.message}`, 3000)
  } finally {
    busy = false
    if (btn) { btn.disabled = false; btn.textContent = '▶' }
  }
}

async function open() {
  document.querySelectorAll('.wx-sheet, .lf-sheet, .nw-sheet, .ks-sheet').forEach((x) => x.classList.add('hidden'))
  if (!el.classList.contains('hidden')) { el.classList.add('hidden'); return }
  el.classList.remove('hidden')
  if (!data) {
    body.innerHTML = '<div class="vc-hint">讀取中…</div>'
    try { data = await load() } catch (e) { body.innerHTML = `<div class="vc-hint">讀不到聲線清單：${esc(e.message)}</div>`; return }
  }
  render()
}

const b = document.createElement('button')
b.className = 'icon-btn'
b.textContent = '🎙️'
b.title = '聲線'
b.setAttribute('aria-label', '聲線')
b.addEventListener('click', open)
bar?.appendChild(b)
