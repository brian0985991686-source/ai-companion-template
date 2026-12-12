// 📞 跟她講電話（免按鍵、連續對話）：☰ → 跟她講電話。
//  ・打開後不用按住：你開口它就開始錄，你停下來約 1 秒就送出（/api/stt 辨識 → 跟平常一樣聊天）。
//  ・她回話時麥克風先暫停（避免錄到她自己的聲音），她講完再自動繼續聽你說。
//  ・她一定用語音回（就算 🔊 關著），嘴巴會跟著動。
//  ・畫面上方有一條「通話中」的小條，按「掛斷」或切到別的 App 就結束；3 分鐘沒人講話也會自己掛。
//  ・錄音只拿去辨識成字，不會存在伺服器（跟按住說話一樣）。
import { W, addButton, toast } from '/panels.js'

const SPEAK_LEVEL = 0.045     // 音量超過這個算「開始講話」（0～1）
const SILENCE_MS = 1100       // 講完安靜多久算一句結束
const MIN_MS = 600            // 太短的（咳嗽、碰到手機）不送
const MAX_MS = 30000          // 一句最長 30 秒
const IDLE_HANGUP_MS = 3 * 60 * 1000

const css = document.createElement('style')
css.textContent = `
.call-bar{position:fixed;left:50%;transform:translateX(-50%);top:calc(env(safe-area-inset-top) + 10px);z-index:70;display:flex;align-items:center;gap:10px;padding:8px 10px 8px 14px;border-radius:999px;background:rgba(20,160,110,.92);color:#fff;font-size:14px;box-shadow:0 6px 20px rgba(0,0,0,.3)}
.call-bar.hidden{display:none}
.call-bar .dot{width:10px;height:10px;border-radius:50%;background:#fff;opacity:.5}
.call-bar.rec .dot{opacity:1;animation:cbp 1s ease-in-out infinite alternate;background:#ff5577}
.call-bar.wait .dot{background:#ffd34d;opacity:1}
@keyframes cbp{to{transform:scale(1.5)}}
.call-bar button{border:none;border-radius:999px;padding:6px 12px;background:#e5484d;color:#fff;font-size:14px}
.call-bar .lv{width:46px;height:6px;border-radius:3px;background:rgba(255,255,255,.3);overflow:hidden}
.call-bar .lv i{display:block;height:100%;width:0;background:#fff}
`
document.head.appendChild(css)

const bar = document.createElement('div')
bar.className = 'call-bar hidden'
bar.setAttribute('role', 'status')
bar.innerHTML = '<span class="dot" aria-hidden="true"></span><span class="t">通話中</span><span class="lv" aria-hidden="true"><i></i></span><button type="button">掛斷</button>'
document.body.appendChild(bar)
const elT = bar.querySelector('.t')
const elLv = bar.querySelector('.lv i')
bar.querySelector('button').addEventListener('click', () => hangup('掛斷了'))

let on = false
let stream = null
let ctx = null
let an = null
let buf = null
let rec = null
let chunks = []
let state = 'idle'        // listen（等你開口）／rec（錄音中）／wait（她在想、在講）
let recAt = 0
let quietAt = 0
let lastVoiceAt = 0
let raf = 0

function setState(s, text) {
  state = s
  bar.classList.toggle('rec', s === 'rec')
  bar.classList.toggle('wait', s === 'wait')
  elT.textContent = text
}

function level() {
  an.getFloatTimeDomainData(buf)
  let sum = 0
  for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i]
  return Math.min(1, Math.sqrt(sum / buf.length) * 4)
}

function pickMime() {
  for (const t of ['audio/mp4', 'audio/webm;codecs=opus', 'audio/webm', 'audio/ogg']) {
    if (window.MediaRecorder && MediaRecorder.isTypeSupported?.(t)) return t
  }
  return ''
}

function startRec() {
  const mime = pickMime()
  chunks = []
  rec = mime ? new MediaRecorder(stream, { mimeType: mime }) : new MediaRecorder(stream)
  rec.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data) }
  rec.onstop = () => send(new Blob(chunks, { type: rec.mimeType || 'audio/mp4' }), Date.now() - recAt)
  recAt = Date.now()
  quietAt = 0
  rec.start()
  setState('rec', '正在聽你說…')
}

async function send(blob, ms) {
  if (!on) return
  if (ms < MIN_MS || blob.size < 800) { setState('listen', '通話中・換你說'); return }
  setState('wait', '她在想…')
  try {
    const fd = new FormData()
    fd.append('audio', blob, (blob.type || '').includes('webm') ? 'voice.webm' : 'voice.mp4')
    const r = await fetch('/api/stt', { method: 'POST', headers: W.apiHeaders(), body: fd, credentials: 'same-origin' })
    const j = await r.json().catch(() => ({}))
    const text = (j.text || '').trim()
    if (!r.ok || !text) { setState('listen', r.ok ? '沒聽清楚，再說一次' : (j.error || '辨識失敗')); return }
    lastVoiceAt = Date.now()
    await W.sendChat(text, { voiceBlob: blob, voiceSecs: Math.max(1, Math.round(ms / 1000)), callMode: true })
    // 等她講完（字幕＋語音），再回來聽
    const t0 = Date.now()
    while (on && (W.isSending?.() || W.isAudioPlaying?.()) && Date.now() - t0 < 60000) await new Promise((ok) => setTimeout(ok, 200))
    await new Promise((ok) => setTimeout(ok, 350))
  } catch (e) {
    console.warn('[call]', e)
  }
  if (on) setState('listen', '通話中・換你說')
}

function loop() {
  if (!on) return
  raf = requestAnimationFrame(loop)
  const lv = level()
  elLv.style.width = Math.round(lv * 100) + '%'
  const now = Date.now()
  if (state === 'listen') {
    if (W.isSending?.() || W.isAudioPlaying?.()) return
    if (lv > SPEAK_LEVEL) { lastVoiceAt = now; startRec() }
    else if (now - lastVoiceAt > IDLE_HANGUP_MS) hangup('太久沒講話，先掛斷囉')
  } else if (state === 'rec') {
    if (lv > SPEAK_LEVEL * 0.7) { quietAt = 0; lastVoiceAt = now }
    else if (!quietAt) quietAt = now
    if ((quietAt && now - quietAt > SILENCE_MS) || now - recAt > MAX_MS) {
      setState('wait', '送出…')
      try { rec.stop() } catch {}
    }
  }
}

async function start() {
  if (on) return
  if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) { toast('這個瀏覽器不能錄音，請用 Safari 或 Chrome'); return }
  try {
    W.unlockAudio?.()
    stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
    const AC = window.AudioContext || window.webkitAudioContext
    ctx = new AC()
    if (ctx.state === 'suspended') await ctx.resume().catch(() => {})
    an = ctx.createAnalyser()
    an.fftSize = 1024
    buf = new Float32Array(an.fftSize)
    ctx.createMediaStreamSource(stream).connect(an)
  } catch (e) {
    console.warn('[call] 麥克風', e)
    toast('開不了麥克風：請允許麥克風權限（要 https）')
    cleanup()
    return
  }
  on = true
  lastVoiceAt = Date.now()
  bar.classList.remove('hidden')
  setState('listen', '通話中・換你說')
  toast('📞 接通了，直接說話就好')
  loop()
}

function cleanup() {
  cancelAnimationFrame(raf)
  try { if (rec && rec.state !== 'inactive') { rec.onstop = null; rec.stop() } } catch {}
  try { stream?.getTracks().forEach((t) => t.stop()) } catch {}
  try { ctx?.close() } catch {}
  stream = ctx = an = rec = null
}

function hangup(msg) {
  if (!on) return
  on = false
  cleanup()
  bar.classList.add('hidden')
  state = 'idle'
  if (msg) toast('📞 ' + msg)
}

document.addEventListener('visibilitychange', () => { if (document.hidden) hangup('切到別的地方，先掛斷了') })

addButton('📞', '語音通話', () => (on ? hangup('掛斷了') : start()))
W.call = { start, hangup, isOn: () => on }
