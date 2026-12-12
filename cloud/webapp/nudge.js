// 💬 她主動傳的話（主動聊天、自拍、新聞、已讀不回時的碎念）：網頁開著就跳出來給你看。
// 跳出來的時候畫面在前景 → 告訴伺服器「已讀」，之後很久不回她會知道你是已讀不回。由 app.js 載入。
const W = window.whale
const KEY = 'whale_nudge_n'
let busy = false

const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms))

async function poll() {
  if (busy || document.hidden || !W) return
  if (document.body.classList.contains('gm-open')) return   // 🔋 玩遊戲時不打擾，關掉遊戲再看
  if (W.isSending?.() || W.isTalking?.()) return   // 正在跟她講話／她的回話還沒讓你看完，等一下再看
  busy = true
  try {
    const after = localStorage.getItem(KEY) ?? '-1'
    const r = await fetch(`/api/nudge?after=${encodeURIComponent(after)}`, {
      credentials: 'same-origin', headers: W.apiHeaders(),
    })
    if (!r.ok) return
    const data = await r.json()
    const items = data.items || []
    if (!items.length) {
      if (typeof data.last === 'number' && data.last >= 0) localStorage.setItem(KEY, String(data.last))
      return
    }
    for (const it of items) {
      if (document.hidden) break                      // 切走了：剩下的等你回來再跳
      for (let i = 0; i < 30 && (W.isSending?.() || W.isTalking?.()); i++) await sleep(1000)   // 等她回完你的話
      W.showSubtitle?.(it.text, 9000)
      W.holdFor?.(it.text)                            // 這句也讓你看完，摸她的反應排在後面
      if (it.sticker) W.showSticker?.(it.sticker)
      try { navigator.vibrate?.(80) } catch {}
      localStorage.setItem(KEY, String(it.n))
      fetch('/api/nudge/seen', { method: 'POST', credentials: 'same-origin', headers: W.apiHeaders() }).catch(() => {})
      await sleep(6000)
    }
  } catch (e) {
    console.warn('[nudge]', e)
  } finally {
    busy = false
  }
}

document.addEventListener('visibilitychange', () => { if (!document.hidden) setTimeout(poll, 1200) })
setInterval(poll, 90000)
window.addEventListener('whale:games', (e) => { if (!e.detail?.open) setTimeout(poll, 800) })
setTimeout(poll, 3000)
