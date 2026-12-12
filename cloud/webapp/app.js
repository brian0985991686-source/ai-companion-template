import { createStage } from '/stage/engine.js'
import { createViewport } from '/stage/viewport.js'
import { createLayerStack } from '/stage/layers.js'
import { createPoseBus } from '/stage/pose-bus.js'
import { createPoses } from '/stage/poses.js'
import { createLife } from '/stage/life.js'
import { createGaze } from '/stage/gaze.js'
import { createMouth } from '/stage/mouth.js'
import { createIdleFaces } from '/stage/idle-faces.js'
import { createIdleMotions } from '/stage/idle-motions.js'
import { createReactions } from '/stage/reactions.js'
import { createRegionStore } from '/stage/regions/store.js'
import { seedRegions, faceRegions, foreheadRegion } from '/stage/regions/zones.js'
import { createRegionInput } from '/stage/regions/input.js'
import { PHRASES, pickPhrase } from '/stage/phrases.js'
import { parseIntents } from '/stage/agent/intent.js'

window.__whaleBoot?.ok()   // 🛟 所有檔案都載到了（index.html 的防白屏就不會跳出來）

// 模型位置：persona/character.json 的 live2d.model_url（伺服器送出這個檔時會自動換掉 __MODEL_URL__）
const MODEL_URL = '__MODEL_URL__'
const EXPR_URL = '/models/expressions.json'
// 可選：把桌面版 Resources/phrases.json（角色台詞）放到 webapp/phrases.json，網頁版就用同一套台詞
const PHRASES_URL = '/phrases.json'

// 繁簡對照：讓 AI 寫繁體或簡體都能對應到模型資源與配方鍵名
const T2S_MAP = {
  傲嬌: '傲娇', 生氣: '生气', 撒嬌: '撒娇', 驚訝: '惊讶', 嫌棄: '嫌弃', 慌亂: '慌乱', 心動: '心动',
  委屈: '委屈', 好奇: '好奇', 睏倦: '困倦', 困倦: '困倦', 害羞: '害羞', 得意: '得意',
  捂嘴偷笑: '捂嘴偷笑', 半平舉: '半平举', 高舉: '高举', 揮手打招呼: '挥手打招呼', 雜魚晃手: '杂鱼晃手', 護胸防禦: '护胸防御',
  扭腰: '扭腰', 托腮: '托腮', 摸下巴: '摸下巴', 捧胸: '捧胸', 側平舉: '侧平举', 打招呼: '打招呼', 垂手: '垂手', 捂嘴: '捂嘴',
  豎手指: '竖手指', 舉手: '举手', 默認手: '默认手', 狗尾草: '狗尾草',
  臉紅: '脸红', 愛心眼: '爱心眼', 屑屑眼: '屑屑眼', 圈圈眼: '圈圈眼', 流冷汗: '流冷汗',
  流淚: '流泪', 兔牙: '兔牙', 黑臉: '黑脸', 黑框眼鏡: '黑框眼镜', 單片眼鏡: '单片眼镜', 前傾: '前倾', 脫鞋: '脱鞋',
  長: '长', 短: '短', 開: '开', 關: '关', 切換: '切换', 全部: '全部',
  頭: '头', 胸: '胸', 腰: '腰', 裙擺: '裙摆', 腿: '腿', 腳: '脚', 尾巴: '尾巴', 胯: '胯',
  左: '左', 右: '右', 上: '上', 下: '下', 正前: '正前',
}
const norm = (s) => {
  const t = String(s || '').trim()
  return T2S_MAP[t] || t
}

// 動詞也要繁轉簡：intent.js 的詞表只認簡體（情绪、动作…），
// 之前快捷鍵寫【情緒|…】【動作|…】【換裙|…】全被當成「未知指令」丟掉，所以按了沒反應。
const VERB_T2S = {
  情緒: '情绪', 動作: '动作', 手勢: '手势', 姿勢: '姿势', 換裙: '换裙', 轉身: '转身', 說: '说',
  表情: '表情', 看: '看', 手: '手', 尾巴: '尾巴', 停: '停',
}
function normalizeBlocks(text) {
  return String(text || '').replace(/(【|\[\[)\s*([^|】\]]+?)\s*(?=\||】|\]\])/g, (m, open, verb) => open + (VERB_T2S[verb] || verb))
}

// ---------------- ⚙ 設定（存在這台手機，extras.js 的設定面板會改它） ----------------
const SETTINGS_KEY = 'whale_settings'
const settings = Object.assign(
  { idleMotion: true, idleLines: true, shake: true, shakeLevel: 22 },
  (() => { try { return JSON.parse(localStorage.getItem(SETTINGS_KEY) || '{}') } catch { return {} } })(),
)
function saveSettings(patch = {}) {
  Object.assign(settings, patch)
  localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings))
  try { stageCtrl?.idleMotions?.setEnabled(!!settings.idleMotion) } catch {}
}

// ---------------- 🖥️ 桌面模式（電腦版按 ☰ 打開的「全部功能」視窗） ----------------
// 網址帶 ?desk=1 就記在這個視窗（關掉就忘）；手機不會進到這個模式。
// 桌面模式不載入網頁上的 Live2D（她已經在你的桌面上），她的表情和嘴巴轉給桌面上的她（desk.js）。
const DESK = (() => {
  try {
    const q = new URLSearchParams(location.search)
    if (q.get('desk') === '1') sessionStorage.setItem('whale_desk', '1')
    if (q.get('embed') === '1') sessionStorage.setItem('whale_embed', '1')   // 嵌在電腦聊天視窗裡
    return sessionStorage.getItem('whale_desk') === '1'
  } catch { return false }
})()
if (DESK) document.documentElement.classList.add('desk')
try { if (DESK && sessionStorage.getItem('whale_embed') === '1' && window.parent !== window) document.documentElement.classList.add('embed') } catch {}
function createDeskStage() {
  const relay = (body) => { try { window.whaleDesk?.relay?.(body) } catch {} }
  const say = (t) => { const s = String(t || '').trim(); if (s) relay({ text: s.slice(0, 300) }) }
  return {
    mouth: { speakText: say, speak() {}, talk() {}, setMood() {}, apply() {}, state: () => null },
    idleMotions: { setEnabled() {}, trigger() { return false } },
    applyIntentBlocks: (blocks) => { if (blocks?.length) relay({ raw: normalizeBlocks(blocks.join('')).slice(0, 600) }) },
    onShake() {},
  }
}

// ---------------- DOM ----------------
const elStage = document.getElementById('stage')
const elDot = document.getElementById('status-dot')
const elStatus = document.getElementById('status-text')
const elSubBox = document.getElementById('subtitle-box')
const elSubText = document.getElementById('subtitle-text')
const elBtnMic = document.getElementById('btn-mic')
const elMicLabel = document.getElementById('mic-label')
const elBtnTapTalk = document.getElementById('btn-tap-talk')
const elBtnKeyboard = document.getElementById('btn-keyboard')
const elTextBar = document.getElementById('text-input-bar')
const elTextInput = document.getElementById('text-input')
const elBtnSend = document.getElementById('btn-send')
const elBtnTts = document.getElementById('btn-tts-toggle')
const elBtnActions = document.getElementById('btn-actions')
const elQuickPanel = document.getElementById('quick-panel')
const elBtnHistory = document.getElementById('btn-history')
const elHistoryDrawer = document.getElementById('history-drawer')
const elHistoryBackdrop = document.getElementById('history-backdrop')
const elBtnCloseHistory = document.getElementById('btn-close-history')
const elHistoryList = document.getElementById('history-list')
const elAuthModal = document.getElementById('auth-modal')
const elAuthInput = document.getElementById('auth-input')
const elAuthError = document.getElementById('auth-error')
const elAuthSubmit = document.getElementById('auth-submit')

let authToken = localStorage.getItem('whale_token') || new URLSearchParams(location.search).get('token') || ''
if (authToken) localStorage.setItem('whale_token', authToken)
let isAuthorized = false

function apiHeaders(extra = {}) {
  const h = { ...extra }
  if (authToken) h['Authorization'] = `Bearer ${authToken}`
  // 🎙️ 她的聲線（☰ → 設定 → 她的聲線）：存在這台手機，每次都告訴伺服器用哪個聲音念
  const v = localStorage.getItem('whale_voice'), vs = localStorage.getItem('whale_voice_style')
  if (v) h['X-Voice'] = v
  if (vs) h['X-Voice-Style'] = vs
  return h
}

function setStatus(text, mode = 'ready') {
  elStatus.textContent = text
  elDot.className = 'dot' + (mode === 'busy' ? ' busy' : mode === 'rec' ? ' rec' : '')
}

// ---------------- iOS 音訊解鎖 + 即時嘴型分析 ----------------
let audioCtx = null
let analyser = null
let activeSource = null
let ttsEnabled = true
let isAudioPlaying = false
let subtitleTimer = 0

// ---------------- 說話排隊：她回你的話講完、讓你看完，摸她的反應才接著出來 ----------------
// holdUntil：字幕至少要停留到這個時間（照字數算閱讀時間）；holdAudio：回話的聲音還在播
let holdUntil = 0
let holdAudio = false
let ttsLoading = false
function readMs(text) {
  const n = String(text || '').length
  return Math.min(12000, Math.max(3000, 1200 + n * 200))   // 大約一秒 5 個字
}
function holdFor(text, ms) {
  holdUntil = Math.max(holdUntil, Date.now() + (ms ?? readMs(text)))
}
// sending 在下面宣告（function 裡才讀，不會有先後問題）
function isHeld() {
  return sending || holdAudio || ttsLoading || Date.now() < holdUntil
}

function unlockAudio() {
  try {
    if (!audioCtx) {
      const AC = window.AudioContext || window.webkitAudioContext
      if (!AC) return
      audioCtx = new AC()
      analyser = audioCtx.createAnalyser()
      analyser.fftSize = 512
      analyser.connect(audioCtx.destination)
    }
    if (audioCtx.state === 'suspended') {
      audioCtx.resume().catch(() => {})
    }
  } catch (e) {
    console.warn('[audio] unlock failed', e)
  }
}

function stopCurrentAudio() {
  if (activeSource) {
    try { activeSource.stop() } catch {}
    activeSource = null
  }
  isAudioPlaying = false
  holdAudio = false
}

async function playBase64Mp3(b64, fallbackText, mouth) {
  if (fallbackText) holdFor(fallbackText)         // 沒聲音也要讓字幕停夠久，排隊的反應才不會蓋掉
  if (!b64 || !ttsEnabled) {
    if (fallbackText && mouth) mouth.speakText(fallbackText)
    return
  }
  unlockAudio()
  if (!audioCtx || !analyser) {
    if (fallbackText && mouth) mouth.speakText(fallbackText)
    return
  }
  try {
    stopCurrentAudio()
    const bin = atob(b64)
    const bytes = new Uint8Array(bin.length)
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i)
    const buffer = await audioCtx.decodeAudioData(bytes.buffer.slice(0))
    const src = audioCtx.createBufferSource()
    src.buffer = buffer
    src.connect(analyser)
    activeSource = src
    audioStartAt = performance.now()
    audioHeard = false
    isAudioPlaying = true
    holdAudio = true
    setStatus('說話中…', 'busy')
    src.onended = () => {
      if (activeSource === src) {
        activeSource = null
        isAudioPlaying = false
        holdAudio = false
        holdFor('', 1500)                          // 講完再留 1.5 秒給你看完字幕
        mouth?.speak(0)
        setStatus('在線中', 'ready')
      }
    }
    src.start(0)
    if (DESK && fallbackText) mouth?.speakText?.(fallbackText)   // 🖥️ 桌面上的她跟著這句動嘴
  } catch (e) {
    console.warn('[audio] decode/play failed', e)
    isAudioPlaying = false
    holdAudio = false
    if (fallbackText && mouth) mouth.speakText(fallbackText)
    setStatus('在線中', 'ready')
  }
}

// 👄 講話動嘴：播語音時每幀讀音量餵給嘴巴；有些手機的分析器讀不到音量（一直是 0），就改用「假裝講話」讓嘴照樣開合
let audioStartAt = 0
let audioHeard = false
function feedMouth(mouth) {
  if (!isAudioPlaying || !mouth) return
  const lv = sampleAudioLevel()
  if (lv > 0.02) audioHeard = true
  if (audioHeard || performance.now() - audioStartAt < 500) mouth.speak(lv)
  else mouth.talk(250)
}
const timeDomainBuf = new Uint8Array(512)
function sampleAudioLevel() {
  if (!isAudioPlaying || !analyser) return 0
  analyser.getByteTimeDomainData(timeDomainBuf)
  let sum = 0
  for (let i = 0; i < timeDomainBuf.length; i++) {
    const v = (timeDomainBuf[i] - 128) / 128
    sum += v * v
  }
  const rms = Math.sqrt(sum / timeDomainBuf.length)
  return Math.min(1, rms * 3.8)
}

// ---------------- 字幕顯示 ----------------
function showSubtitle(text, durationMs = 7500) {
  clearTimeout(subtitleTimer)
  if (!text) {
    elSubBox.classList.add('hidden')
    return
  }
  elSubText.textContent = text
  elSubBox.classList.remove('hidden')
  if (durationMs > 0) {
    const hide = () => {
      // 還在講話、或還沒到閱讀時間（長的回話）：先別收，等一下再看
      const wait = holdUntil - Date.now()
      if (isAudioPlaying || wait > 0) { subtitleTimer = setTimeout(hide, Math.max(wait, 500)); return }
      elSubBox.classList.add('hidden')
    }
    subtitleTimer = setTimeout(hide, durationMs)
  }
}

// 桌面版的台詞表（可選）：webapp/phrases.json 存在就蓋掉內建台詞
async function loadPhraseOverride() {
  try {
    const r = await fetch(PHRASES_URL, { cache: 'no-cache' })
    if (!r.ok) return
    const data = await r.json()
    const table = data.table || data
    for (const [k, v] of Object.entries(table)) {
      if (Array.isArray(v) && v.length) PHRASES[k] = v
    }
  } catch {}
}

// 搖晃手機時的台詞（phrases.json 裡有 shake 就用那邊的）
if (!PHRASES.shake) {
  PHRASES.shake = ['哇啊——別、別晃了啦！', '頭好暈…你在搖什麼啦！', '要、要吐泡泡了…', '再搖我就生氣了喔！', '地、地震了嗎？！']
}

// ---------------- 初始化 Live2D 舞台 ----------------
let stageCtrl = null

// ---------------- 🔋 省電（畫質不變）：只在需要的時候畫 60 幀 ----------------
// 之前沒有限制，畫面每秒畫 60～120 次（高刷新率手機更多），就算她只是站著呼吸也一樣，手機會燙。
// 現在：平常 30 幀（呼吸、眨眼看起來一樣），你摸她、她講話、做動作、你在錄音時自動回到 60 幀；
// 側拉選單、聊天紀錄、記憶星圖蓋住她，或切到別的 App／鎖螢幕時，完全停止繪圖。
// ⚙ 設定裡可以打開「一直用 60 幀」。
let powerBoost = () => {}
function createPowerSaver(stage) {
  const fl = stage.frameLoop
  if (!fl || typeof fl.start !== 'function') return { boost() {} }
  // 🔋 第二輪省電：
  //   * 打開小遊戲（body.gm-open）也完全停止繪圖——遊戲畫面蓋住她，畫了也看不到。
  //   * 30 秒沒有任何互動就降到 24 幀（呼吸、眨眼看起來一樣），一碰她馬上回 60。
  //   * 檢查頻率從每秒 4 次改成每秒 1 次，開關選單、遊戲時另外馬上檢查。
  const IDLE_FPS = 30
  const DEEP_FPS = 24
  const ACTIVE_FPS = 60
  let boostUntil = 0
  let lastPoke = performance.now()
  let cur = ACTIVE_FPS
  let halted = false
  let ready = false
  const covered = () => document.hidden || document.body.classList.contains('gm-open') ||
    !!document.querySelector('.side-drawer.open, #history-drawer:not(.hidden), .wx-overlay:not(.hidden), #drawnImage')
  const want = () => {
    if (settings.smooth || isAudioPlaying || isRecording || sending || performance.now() < boostUntil) return ACTIVE_FPS
    return performance.now() - lastPoke > 30000 ? DEEP_FPS : IDLE_FPS
  }
  const tick = () => {
    if (!ready) return
    const c = covered()
    if (c && !halted) { fl.halt(); halted = true }
    else if (!c && halted) { fl.wake(); halted = false; lastPoke = performance.now() }
    if (halted) return
    const f = want()
    if (f !== cur) { fl.setFps(f); cur = f }
  }
  fl.start({ fps: ACTIVE_FPS }).then(() => {
    ready = true
    tick()
    setInterval(tick, 1000)
    document.addEventListener('visibilitychange', tick)
    for (const ev of ['whale:games', 'whale:drawer']) window.addEventListener(ev, () => setTimeout(tick, 30))
  }).catch((e) => console.warn('[power] 省電沒開成，照舊全速', e))
  const boost = (ms = 4000) => { lastPoke = performance.now(); boostUntil = Math.max(boostUntil, lastPoke + ms); tick() }
  powerBoost = boost
  return { boost }
}

async function initStage() {
  setStatus('載入 Live2D 模型中…', 'busy')
  const [exprData, stage] = await Promise.all([
    fetch(EXPR_URL).then((r) => r.json()).catch(() => ({ expressions: [] })),
    // 解析度上限 1.5：iPhone 的 3 倍螢幕全開會拖慢幀率，看起來就是「遲鈍」
    createStage({ container: elStage, modelUrl: MODEL_URL, backgroundAlpha: 0, resolution: Math.min(window.devicePixelRatio || 1, 1.5) }),
    loadPhraseOverride(),
  ])
  setStatus('初始化互動熱區…', 'busy')
  const expressions = exprData.expressions || []
  const viewport = createViewport({ model: stage.model, app: stage.app, margin: 0.96 })
  viewport.observe(elStage)
  // 手機直式螢幕稍微放大並略往上移，讓角色上半身與臉部更清楚
  const fitMobile = () => {
    const portrait = window.innerHeight > window.innerWidth
    viewport.set(portrait ? { zoom: 1.18, offsetY: 0.1 } : { zoom: 1.0, offsetY: 0.04 })
  }
  fitMobile()
  window.addEventListener('resize', fitMobile)

  const layers = createLayerStack({
    param: stage.param,
    part: stage.part,
    isPhysicsInput: (id) => id === 'LeanInput' || id.startsWith('Clothes') || id.startsWith('Movement'),
  })
  const poseBus = createPoseBus({ param: stage.param })
  const poses = createPoses({ layers })
  const life = createLife({ param: stage.param })
  const gaze = createGaze({ param: stage.param, bus: poseBus })
  const mouth = createMouth({ param: stage.param })
  const idleFaces = createIdleFaces({ param: stage.param })
  const idleMotions = createIdleMotions({
    bus: poseBus,
    param: stage.param,
    life,
    idleFaces,
    // 待機動作偶爾附帶一句小台詞（跟桌面版一樣）；她在講話或你在打字時不插嘴
    onLine: (text, ms) => {
      if (!settings.idleLines) return
      if (isAudioPlaying || isHeld() || isRecording) return
      showSubtitle(text, ms)
      powerBoost(Math.min(ms || 3000, 6000))
      mouth.speakText(text)
    },
    // 動作開始：先切到它要的手勢族（举手／竖手指／狗尾草），再上表情和嘴型。
    // 之前沒接 onStart，揮手的手臂偏移被套在「默認手」上，結果變成手叉腰、另一手垂著。
    onStart: (name, r) => {
      powerBoost((r.ms || 2600) + 800)        // 動作期間用 60 幀，動起來才順
      if (r.pose) poses.set(r.pose, 300)
      for (const ex of r.exprs || []) {
        const def = expressions.find((e) => e.name === ex)
        if (def) layers.addExpression(def.name, def.params, { source: 'motion', fade: 0.25 })
      }
      if (r.mouth) mouth.setMood(r.mouth, r.ms || 2600)
    },
    // 動作結束：手收回默認手、撤掉動作帶的表情
    onFinish: (name, r) => {
      if (r?.pose) poses.release(320)
      layers.removeSource('motion')
    },
    onHold: (id, val) => (val == null ? layers.release(id) : layers.hold(id, val)),
    onArms: (off) => (off ? poses.tune(off, 140) : poses.clearTune(220)),
    armBase: () => poses.armBase(),
    // 預設 0.8 倍速、8～18 秒才換一次，在手機上看起來太呆；調快一點
    options: { playback: 1.0, minGap: 5, maxGap: 11, startDelay: 2 },
  })

  // 姿態總線（pose-bus）的規則：每幀開頭要 clear()，所有頭／身體角度要在物理之前加完再 flush。
  // 之前從來沒 clear，增量一幀一幀累加，幾秒內頭和身體角度就被推到 ±30 的極限：
  // 頭往後仰、歪向一邊、打招呼的姿勢也跟著扭掉。
  stage.onBeforePhysics(() => {
    const dtMs = stage.app.ticker.deltaMS || 16.67
    poseBus.clear()
    layers.applyPhysics()
    poses.apply(dtMs)
    gaze.apply(dtMs)          // stage/ 模組的 apply() 收的是毫秒
    idleMotions.apply(dtMs)
    poseBus.flush()
  })

  stage.onBeforeUpdate(() => {
    const dtMs = stage.app.ticker.deltaMS || 16.67
    feedMouth(mouth)          // 👄 講話時嘴巴跟著聲音動
    layers.apply()
    poseBus.flush()           // 物理會回頭重算角度，物理後再寫一次同一份合成姿態
    life.apply(dtMs)
    mouth.apply(dtMs)
    idleFaces.apply(dtMs)
  })

  // 省電：平常 30 幀、互動／說話時 60 幀；側拉、聊天紀錄、星圖蓋住她或切到別的 App 時完全停
  const power = createPowerSaver(stage)
  elStage.addEventListener('pointerdown', () => power.boost(4000), { passive: true })
  elStage.addEventListener('pointermove', () => power.boost(2500), { passive: true })

  // 熱區要用 cdi3.json 的部件名稱（头、胸衣、短裙…）和「模型畫布」尺寸來算。
  // 之前傳的是網頁 canvas、又沒給部件名稱，結果一個熱區都沒有，點哪裡都沒反應。
  const cdi = await fetch(MODEL_URL.replace(/\.model3\.json$/, '.cdi3.json')).then((r) => r.json()).catch(() => ({}))
  const displayNames = new Map()
  for (const p of cdi.Parts || []) {
    const i = stage.part.index(p.Id)
    if (i >= 0) displayNames.set(i, p.Name)
  }
  const im = stage.model.internalModel
  const geo = { core: stage.core, internalModel: im, displayNames, canvas: { width: im.originalWidth, height: im.originalHeight } }
  const store = createRegionStore([])
  for (const r of [...seedRegions(geo), ...faceRegions(geo), ...foreheadRegion(geo)]) store.add(r)
  console.log('[regions]', store.all.map((r) => r.name).join(' '))
  // 桌面版個人化的反應表（可選）：webapp/reactions.json 存在就用那份
  let reactionTable
  try {
    const rr = await fetch('/reactions.json', { cache: 'no-cache' })
    if (rr.ok) { const d = await rr.json(); reactionTable = d.reactions || d.table || d }
  } catch {}
  const reactions = createReactions({
    layers,
    expressionDefs: expressions,
    ttlMs: 5000,
    ...(reactionTable && typeof reactionTable === 'object' ? { reactions: reactionTable } : {}),
  })

  const regionToPhraseKey = {
    头: 'head', 额头: 'head', 左脸: 'pinch', 右脸: 'pinch',
    胸: 'chest', 腰: 'waistTap', 裙摆: 'skirt', 腿: 'legs',
    脚: 'foot', 左手: 'hand', 右手: 'hand', 胯: 'crotch', 尾巴: 'tail',
  }
  let lastPhrase = ''
  const pick = (key) => {
    const line = pickPhrase(key, lastPhrase)
    if (line) lastPhrase = line
    return line
  }
  // 👆 摸她：每一下都馬上有反應、馬上出現在聊天紀錄，也每一下都記進共享紀錄（Discord 看得到）。
  // 連續摸的時候用內建台詞秒回（不排隊等 AI）；安靜一陣子後的第一下才請 AI 講一句「具體」的話，
  // 字先出來，聲音隨後補上，不會等很久。
  const PART_TW = {
    头: '頭', 额头: '額頭', 左脸: '臉頰', 右脸: '臉頰', 胸: '胸口', 腰: '腰', 裙摆: '裙擺', 腿: '腿',
    脚: '腳', 左手: '左手', 右手: '右手', 尾巴: '尾巴', 胯: '大腿根', 长裙: '長裙',
  }
  const AI_TOUCH_GAP = 20000            // 兩次 AI 回話至少隔 20 秒；中間的每一下都用內建台詞
  let lastAiTouch = 0
  let touchBusy = false
  const addHistory = (said, line) => {
    for (const [role, text] of [['user', said], ['assistant', line]]) {
      if (!text) continue
      const div = document.createElement('div')
      div.className = `msg ${role}`
      div.textContent = text
      elHistoryList.appendChild(div)
    }
    elHistoryList.scrollTop = elHistoryList.scrollHeight
  }
  const postTouch = (body) => fetch('/api/touch', {
    method: 'POST',
    credentials: 'same-origin',
    headers: apiHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(body),
  }).then((r) => (r.ok ? r.json() : null)).catch(() => null)
  // ---- 反應排隊 ----
  // 她正在回你的話（等 AI、講話中、或字幕還沒停夠讓你看完）時，摸她的反應先排隊，講完才接著出來。
  // 排隊最多留 1 句（連摸 10 下只播最新那一下，不會講一分鐘）；被跳過的那幾下照樣寫進聊天紀錄，
  // 而且每一下在摸的當下就已經記進伺服器（postTouch），一筆都不會少。
  const MAX_PENDING = 1
  const pending = []
  let pumpTimer = 0
  let playingAi = false                       // AI 那句正在等回覆：先顯示「……」，期間的內建台詞照樣秒回
  const schedulePump = () => {
    clearTimeout(pumpTimer)
    if (pending.length) pumpTimer = setTimeout(pump, 250)
  }
  const pump = () => {
    if (!pending.length) return
    if (isHeld() || isRecording) return schedulePump()
    playItem(pending.shift())
    schedulePump()
  }
  const asResult = (v) => (typeof v === 'string' ? { line: v, ai: false } : v || { line: '', ai: false })
  const dropItem = (it) => {                  // 不播，但聊天紀錄照樣補上
    if (it.said === undefined) return
    Promise.resolve(it.line).then((r) => addHistory(it.said, asResult(r).line))
  }
  const trim = () => {                        // 超過上限：先丟內建台詞，AI 那句（比較有內容）留著
    while (pending.length > MAX_PENDING) {
      let i = pending.findIndex((x) => !x.ai)
      if (i < 0) i = 0
      dropItem(pending.splice(i, 1)[0])
    }
  }
  const queueItem = (it) => {
    if (!isHeld() && !isRecording && !pending.length) return playItem(it)
    pending.push(it)
    trim()
    schedulePump()
  }
  // it = { said, ai, line: 字串 或 {line, ai} 或 Promise<{line, ai}> }
  const playItem = async (it) => {
    let r = it.line
    if (r && typeof r.then === 'function') {
      playingAi = true
      if (!isHeld()) showSubtitle('……', 0)
      try { r = await r } finally { playingAi = false }
    }
    r = asResult(r)
    const line = r.line || ''
    if (!line) { if (elSubText.textContent === '……' && !isHeld()) showSubtitle('', 0); return }
    if (isHeld() || isRecording) {            // 等 AI 的時候你剛好又傳了話：讓她先回你，這句排回最前面
      pending.unshift({ said: it.said, line: r, ai: r.ai })
      trim()
      return schedulePump()
    }
    lastPhrase = line
    if (it.said !== undefined) addHistory(it.said, line)
    if (r.ai) {
      showSubtitle(line, 5000)
      holdFor(line)                           // AI 講的是一整句話，也讓你看完再播下一個
      if (!ttsEnabled) { mouth.speakText(line); return }
      ttsLoading = true                       // 字先出來，聲音再補
      try {
        const t = await Promise.race([
          fetch('/api/tts', {
            method: 'POST',
            headers: apiHeaders({ 'Content-Type': 'application/json' }),
            body: JSON.stringify({ text: line }),
          }).then((x) => (x.ok ? x.json() : null)),
          new Promise((ok) => setTimeout(() => ok(null), 8000)),
        ])
        ttsLoading = false
        if (t?.audio_base64 && !sending) await playBase64Mp3(t.audio_base64, line, mouth)
        else if (!sending) mouth.speakText(line)
      } catch { mouth.speakText(line) } finally { ttsLoading = false }
    } else {
      showSubtitle(line, 3600)                // 內建台詞：跟以前一樣秒回，不擋下一下
      if (!isAudioPlaying) mouth.speakText(line)
    }
  }

  const touchTalk = (part, kind, key) => {
    const said = `（在手機上${kind === 'pet' ? '摸了摸' : '碰了一下'}妳的${PART_TW[part] || part}）`
    const useAi = isAuthorized && !touchBusy && !playingAi && Date.now() - lastAiTouch > AI_TOUCH_GAP
    if (!useAi) {
      const canned = pick(key)
      if (isAuthorized) postTouch({ part, kind, quick: true, line: canned || '' })   // 只記錄，不叫 AI，很快
      if (canned) queueItem({ said, line: canned })
      else addHistory(said, '')
      return
    }
    lastAiTouch = Date.now()
    touchBusy = true
    const hint = pickPhrase(key, lastPhrase) || ''
    // 摸的當下就送出去（伺服器馬上記下來）；講不講、什麼時候講由排隊決定
    const linePromise = (async () => {
      try {
        const data = await Promise.race([
          postTouch({ part, kind, hint, want_tts: false }),
          new Promise((ok) => setTimeout(() => ok(null), 7000)),
        ])
        if (data?.line) return { line: data.line, ai: true }
        const line = hint || pick(key) || ''  // AI 太慢或失敗：用內建台詞，也照樣記下來
        if (line) postTouch({ part, kind, quick: true, line })
        return { line, ai: false }
      } finally { touchBusy = false }
    })()
    const item = { said, line: linePromise, ai: true }
    linePromise.then((r) => { item.line = r })   // 已經回來了就直接講，不再閃一下「……」
    queueItem(item)
  }
  const regionInput = createRegionInput({
    store,
    viewport,
    canvas: stage.canvas,
    // 手機手指不精準，不做「透明像素穿透」判定，點在熱區範圍內就算
    isOpaque: () => null,
    isNear: () => true,
    onEvent: (ev) => {
      if (ev.type === 'tap' || (ev.type === 'pet' && ev.step === 1)) {
        const reg = ev.region
        if (!reg) return
        unlockAudio()
        idleMotions.pause(1800)
        const kind = ev.type === 'tap' ? 'tap' : 'pet'
        // 臉／額頭在反應表裡沒有自己的條目，借用「头」的（額頭＝點頭，臉＝摸頭）
        if (!reactions.apply(reg, kind) && /脸|额头/.test(reg.name)) {
          reactions.apply({ name: '头' }, reg.name === '额头' ? kind : 'pet')
        }
        if (reg.name === '左手') poses.toggleHand('left')
        if (reg.name === '右手') poses.toggleHand('right')
        life.flap('B', 0.8)

        const key = ev.type === 'pet' && reg.name === '尾巴'
          ? 'tailPet'
          : ev.type === 'pet' && reg.name === '腰'
          ? 'tickle'
          : ev.type === 'pet' && /手/.test(reg.name) && PHRASES.handPet
          ? 'handPet'
          : ev.type === 'tap' && reg.name === '胯' && PHRASES.crotchTap
          ? 'crotchTap'
          : (regionToPhraseKey[reg.name] || 'idle')
        touchTalk(reg.name, kind, key)
      }
    },
  })

  // 熱區事件：input.js 自己掛 pointerdown/move/up（之前沒掛上，所以點她完全沒反應）
  regionInput.attach(elStage)
  // 不再跟著滑鼠／手指轉頭（她會一直盯著右上角的按鈕看）。
  // 只有點她的時候朝點的地方瞄一下，1.2 秒後看回前面。
  let lookBackTimer = 0
  elStage.addEventListener('pointerdown', (e) => {
    unlockAudio()
    const { w, h } = viewport.size()
    gaze.setTargetFromScreen(e.clientX, e.clientY, w / 2, h * 0.42, w * 0.5, h * 0.5)
    clearTimeout(lookBackTimer)
    lookBackTimer = setTimeout(() => gaze.setTarget(0, 0), 1200)
  })

  // 執行 AI 或快捷按鈕發出的【動詞|參數】動作
  const gestureToMotion = {
    摸下巴: '托腮', 托腮: '托腮', 打招呼: '挥手打招呼', 捂嘴: '捂嘴偷笑',
    半平举: '半平举', 高举: '高举', 捧胸: '护胸防御', 垂手: '默认手',
  }
  let exprTimers = []
  const showExpression = (name, ms = 4800) => {
    const def = expressions.find((e) => e.name === name)
    if (!def) return false
    layers.addExpression(def.name, def.params, { source: 'ai', fade: 0.25 })
    exprTimers.push(setTimeout(() => layers.removeExpression(def.name), ms))
    return true
  }
  function applyIntentBlocks(blocks) {
    if (!blocks || !blocks.length) return
    const { intents, errors } = parseIntents(normalizeBlocks(blocks.join(' ')))
    if (errors.length) console.warn('[intent] 看不懂的指令', errors)
    for (const { verb, args } of intents) {
      const a0 = norm(args[0])
      if (verb === '情绪' || verb === '动作') {
        // manual：點名的動作不受「讓位」影響，一定會播完
        if (!idleMotions.trigger(a0, { manual: true })) console.warn('[intent] 沒有這個動作', a0)
      } else if (verb === '手势') {
        if (gestureToMotion[a0]) idleMotions.trigger(gestureToMotion[a0], { manual: true })
        else poses.set(a0)
      } else if (verb === '姿势') {
        poses.set(a0)
      } else if (verb === '手') {
        poses.toggleHand(a0 === '右' ? 'right' : 'left')
      } else if (verb === '表情') {
        showExpression(a0, Number(args[1]) || 4800)
      } else if (verb === '换裙') {
        const def = expressions.find((e) => e.name === '裙子切换')
        if (def) layers.toggleExpression(def.name, def.params, { source: 'switch' })
      } else if (verb === '尾巴') {
        const def = expressions.find((e) => e.name === '尾巴开关')
        if (def) layers.toggleExpression(def.name, def.params, { source: 'switch' })
      } else if (verb === '转身') {
        life.flap('B', 1.0)
      } else if (verb === '看') {
        const map = { 上: [0, 0.8], 下: [0, -0.8], 左: [-0.8, 0], 右: [0.8, 0], 正前: [0, 0] }
        const pt = map[a0]
        if (pt) gaze.setTarget(pt[0], pt[1])
      } else if (verb === '说') {
        if (args[0]) { showSubtitle(args[0], Number(args[1]) || 4000); if (!isAudioPlaying) mouth.speakText(args[0]) }
      } else if (verb === '停') {
        exprTimers.forEach(clearTimeout)
        exprTimers = []
        layers.removeSource('ai')
        if (a0 === '全部' || !a0) {
          layers.removeSource('switch')
          poses.release()
          idleMotions.reset?.(300)
        }
      }
    }
  }

  // 搖晃手機：暈頭轉向（慌亂 + 圈圈眼 + 耳朵亂甩 + 一句台詞）
  let lastShakeReact = 0
  function onShake() {
    const now = performance.now()
    if (now - lastShakeReact < 4000) return
    lastShakeReact = now
    unlockAudio()
    idleMotions.reset?.(200)
    idleMotions.trigger('慌乱', { manual: true })
    showExpression('圈圈眼', 3500)
    life.flap('B', 1.0)
    setTimeout(() => life.flap('B', 0.8), 350)
    const line = pickPhrase('shake', lastPhrase)
    if (line) queueItem({ line })
    // 寫進共享記憶（伺服器 10 分鐘內只記一次），下次聊天她會知道你剛剛搖過她
    if (isAuthorized) {
      fetch('/api/event', {
        method: 'POST',
        headers: apiHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ type: 'shake', line }),
      }).catch(() => {})
    }
  }

  return { mouth, life, poses, idleMotions, applyIntentBlocks, onShake }
}

// ---------------- 搖一搖偵測（DeviceMotion） ----------------
// iPhone（iOS 13+）一定要在使用者點擊時呼叫 requestPermission，所以第一次點畫面時才問。
let motionAsked = false
let motionOn = false
const shake = { lastX: null, lastY: null, lastZ: null, hits: [], }
function handleMotion(e) {
  const a = e.accelerationIncludingGravity || e.acceleration
  if (!a || a.x == null) return
  if (shake.lastX != null) {
    const d = Math.abs(a.x - shake.lastX) + Math.abs(a.y - shake.lastY) + Math.abs(a.z - shake.lastZ)
    const now = performance.now()
    if (settings.shake && d > (Number(settings.shakeLevel) || 22)) {
      shake.hits.push(now)
      shake.hits = shake.hits.filter((t) => now - t < 900)
      if (shake.hits.length >= 3) {
        shake.hits = []
        stageCtrl?.onShake()
      }
    }
  }
  shake.lastX = a.x; shake.lastY = a.y; shake.lastZ = a.z
}
function startMotion() {
  if (motionOn) return
  motionOn = true
  window.addEventListener('devicemotion', handleMotion)
}
function askMotionPermission() {
  if (motionAsked || typeof window.DeviceMotionEvent === 'undefined') return
  motionAsked = true
  const DME = window.DeviceMotionEvent
  if (typeof DME.requestPermission === 'function') {
    DME.requestPermission()
      .then((res) => { if (res === 'granted') startMotion() })
      .catch((e) => console.warn('[motion] 權限被拒', e))
  } else {
    startMotion()
  }
}
// click / touchend 才算 iOS 的「使用者手勢」
document.addEventListener('click', askMotionPermission, { once: false, capture: true })
document.addEventListener('touchend', askMotionPermission, { once: false, capture: true })

// ---------------- API 溝通與共享記憶 ----------------
let authResolve = () => {}
const authReady = new Promise((ok) => { authResolve = ok })

let appVersion = ''
async function fetchStatus() {
  // credentials: 'same-origin'：帶上伺服器發的「記住這台裝置」cookie
  const r = await fetch('/api/status', { headers: apiHeaders(), credentials: 'same-origin' })
  if (!r.ok) throw new Error(`伺服器狀態異常 (${r.status})`)
  const data = await r.json()
  if (data.auth_required && !data.authorized) {
    isAuthorized = false
    elAuthModal.classList.remove('hidden')
    return false
  }
  isAuthorized = true
  appVersion = data.version || ''
  authResolve()
  elAuthModal.classList.add('hidden')
  elAuthError.classList.add('hidden')
  return true
}

async function loadHistory() {
  const r = await fetch('/api/history?limit=30', { headers: apiHeaders() })
  if (!r.ok) return
  const data = await r.json()
  elHistoryList.innerHTML = ''
  for (const m of data.messages || []) {
    const div = document.createElement('div')
    div.className = `msg ${m.role === 'user' ? 'user' : 'assistant'}`
    div.textContent = m.content
    elHistoryList.appendChild(div)
  }
  elHistoryList.scrollTop = elHistoryList.scrollHeight
}

let sending = false
// ---------------- 她畫的圖（雲端千問）：點一下關閉，長按可以存到相簿 ----------------
function showDrawnImage(src) {
  if (!/^data:image\/(png|jpeg|webp);base64,/.test(src)) return
  const old = document.getElementById('drawnImage')
  if (old) old.remove()
  const wrap = document.createElement('div')
  wrap.id = 'drawnImage'
  wrap.style.cssText = 'position:fixed;inset:0;z-index:50;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;background:rgba(5,12,28,.82);padding:16px'
  const img = document.createElement('img')
  img.src = src
  img.alt = '蔚畫的圖'
  img.style.cssText = 'max-width:92vw;max-height:74vh;border-radius:14px;box-shadow:0 10px 30px rgba(0,0,0,.5)'
  const tip = document.createElement('div')
  tip.textContent = '長按圖片可以存起來，點旁邊關閉'
  tip.style.cssText = 'color:#9db7d6;font-size:13px'
  wrap.appendChild(img)
  wrap.appendChild(tip)
  wrap.addEventListener('click', (e) => { if (e.target !== img) wrap.remove() })
  document.body.appendChild(wrap)
}

// 她回的貼圖：放在字幕「上面」靠右（排在下方區塊裡，字幕多長都會自動往上推），幾秒後自己消失（點一下可放大）
// 以前是固定在螢幕右下角往上 150px，字幕一長、或打字列打開，貼圖就蓋住字幕。
function showSticker(st) {
  if (!st || !st.url || !/^\/sticker\//.test(st.url)) return
  const old = document.getElementById('wxStickerPop')
  if (old) old.remove()
  const img = document.createElement('img')
  img.id = 'wxStickerPop'
  img.src = st.url
  img.alt = st.caption || '貼圖'
  img.style.cssText = 'align-self:flex-end;flex:none;width:112px;max-height:112px;object-fit:contain;border-radius:14px;background:rgba(255,255,255,.08);box-shadow:0 8px 22px rgba(0,0,0,.35);transition:opacity .4s,width .2s,max-height .2s'
  img.addEventListener('click', () => {
    const big = img.style.width === '112px'
    img.style.width = big ? '56vw' : '112px'
    img.style.maxHeight = big ? '40dvh' : '112px'
  })
  const dock = document.getElementById('bottom-dock')
  if (dock) dock.insertBefore(img, dock.firstChild)
  else document.body.appendChild(img)
  setTimeout(() => { img.style.opacity = '0'; setTimeout(() => img.remove(), 500) }, 9000)
}

// extra：{ image: 照片 data URL } 或 { sticker_id: 貼圖編號 }（📷😀 在 media.js）
// extra.voiceBlob／voiceSecs：🎙️ 用說的（voicechat.js 會把你的錄音和她的語音存成聊天裡的語音泡泡）
async function sendChat(text, extra = {}) {
  const clean = (text || '').trim()
  if ((!clean && !extra.image && !extra.sticker_id) || sending) return
  const { voiceBlob, voiceSecs, callMode, ...body } = extra
  // 像 LINE：你用說的，她就用語音回（就算 🔊 關著）；☰ → 聊天紀錄 底下可以關
  const voiceReply = !!callMode || (!!voiceBlob && localStorage.getItem('whale_voice_reply') !== '0')   // 📞 通話中一定用語音回
  sending = true
  setStatus('蔚正在思考…', 'busy')
  showSubtitle('……', 0)

  try {
    const r = await fetch('/api/chat', {
      method: 'POST',
      headers: apiHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ text: clean, want_tts: ttsEnabled || voiceReply, ...body }),
    })
    if (r.status === 401) {
      elAuthModal.classList.remove('hidden')
      setStatus('需要授權', 'busy')
      return
    }
    const data = await r.json()
    if (!r.ok) {
      showSubtitle(data.error || '好像斷線了…', 4000)
      setStatus('在線中', 'ready')
      return
    }

    if (data.secret) {            // 🤫 偷偷餵：只給你看一行字，她不開口
      showSubtitle(data.reply, 3500)
      setStatus('在線中', 'ready')
      return
    }
    if (data.actions?.length) stageCtrl?.applyIntentBlocks(data.actions)
    showSubtitle(data.reply, 9000)
    if (data.image) showDrawnImage(data.image)
    if (data.sticker) showSticker(data.sticker)
    if (data.videos) window.whale?.showVideos?.(data.videos)
    if (data.reminder) window.whale?.onReminderAdded?.(data.reminder)
    try { window.whale?.onExchange?.({ text: clean, voice: voiceBlob, secs: voiceSecs, reply: data.reply, audio: data.audio_base64 }) } catch {}
    // 🐛 以前「她用語音回」在 🔊 關著時有拿到聲音卻沒播，現在照樣念出來
    if (voiceReply && !ttsEnabled && data.audio_base64) await window.whale.playVoice(data.audio_base64, data.reply)
    else await playBase64Mp3(data.audio_base64, data.reply, stageCtrl?.mouth)
    if (!isAudioPlaying) setStatus('在線中', 'ready')
  } catch (e) {
    console.error('[chat]', e)
    showSubtitle('網路好像有點卡，等一下再試試看。', 4000)
    setStatus('在線中', 'ready')
  } finally {
    sending = false
  }
}

// ---------------- iPhone 錄音 (MediaRecorder -> /api/stt) ----------------
let mediaStream = null
let mediaRecorder = null
let recChunks = []
let isRecording = false
let recStartedAt = 0

function pickAudioMime() {
  const types = ['audio/mp4', 'audio/webm;codecs=opus', 'audio/webm', 'audio/ogg']
  for (const t of types) {
    if (window.MediaRecorder && MediaRecorder.isTypeSupported?.(t)) return t
  }
  return ''
}

async function startRecording() {
  if (isRecording || sending) return
  unlockAudio()
  stopCurrentAudio()
  try {
    if (!mediaStream) {
      mediaStream = await navigator.mediaDevices.getUserMedia({ audio: true })
    }
    const mimeType = pickAudioMime()
    recChunks = []
    mediaRecorder = mimeType ? new MediaRecorder(mediaStream, { mimeType }) : new MediaRecorder(mediaStream)
    mediaRecorder.ondataavailable = (ev) => {
      if (ev.data && ev.data.size > 0) recChunks.push(ev.data)
    }
    mediaRecorder.onstop = async () => {
      const blob = new Blob(recChunks, { type: mediaRecorder.mimeType || 'audio/mp4' })
      recChunks = []
      if (blob.size < 800) {
        setStatus('在線中', 'ready')
        return
      }
      setStatus('辨識語音中…', 'busy')
      try {
        const fd = new FormData()
        const ext = (blob.type || '').includes('webm') ? 'webm' : 'mp4'
        fd.append('audio', blob, `voice.${ext}`)
        const r = await fetch('/api/stt', { method: 'POST', headers: apiHeaders(), body: fd })
        const data = await r.json()
        if (!r.ok) {
          showSubtitle(data.error || '聽不清楚你說什麼…', 4000)
          setStatus('在線中', 'ready')
          return
        }
        const spoken = (data.text || '').trim()
        if (!spoken) {
          setStatus('沒聽到聲音', 'ready')
          setTimeout(() => setStatus('在線中', 'ready'), 1600)
          return
        }
        await sendChat(spoken, { voiceBlob: blob, voiceSecs: Math.max(1, Math.round((Date.now() - recStartedAt) / 1000)) })
      } catch (e) {
        console.error('[stt]', e)
        showSubtitle('語音辨識失敗了…', 3500)
        setStatus('在線中', 'ready')
      }
    }
    isRecording = true
    elBtnMic.classList.add('recording')
    elBtnTapTalk.classList.add('active')
    elMicLabel.textContent = '放開送出'
    setStatus('正在聽你說…', 'rec')
    recStartedAt = Date.now()
    mediaRecorder.start()
  } catch (e) {
    console.error('[mic]', e)
    showSubtitle('無法開啟麥克風（請確認使用 HTTPS 並允許麥克風權限）', 5000)
    setStatus('無法使用麥克風', 'busy')
  }
}

// 🔋 麥克風用完就還給手機：以前第一次錄音後麥克風一直開著（iPhone 右上角橘點一直亮），很耗電。
// 現在講完 20 秒沒再錄就關掉；切到別的 App 也馬上關。下次按住說話會再打開（不用重新允許）。
let micIdleTimer = 0
function releaseMic() {
  clearTimeout(micIdleTimer)
  if (isRecording || !mediaStream) return
  try { mediaStream.getTracks().forEach((t) => t.stop()) } catch {}
  mediaStream = null
}
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) return
  if (isRecording) stopRecording()
  releaseMic()
  // 聲音沒在播：把音訊引擎暫停（下次點畫面會自動恢復）
  try { if (audioCtx && !isAudioPlaying && audioCtx.state === 'running') audioCtx.suspend() } catch {}
})

function stopRecording() {
  if (!isRecording) return
  clearTimeout(micIdleTimer)
  micIdleTimer = setTimeout(releaseMic, 20000)
  isRecording = false
  elBtnMic.classList.remove('recording')
  elBtnTapTalk.classList.remove('active')
  elMicLabel.textContent = '按住說話'
  try {
    if (mediaRecorder && mediaRecorder.state !== 'inactive') mediaRecorder.stop()
  } catch {}
}

// ---------------- UI 事件綁定 ----------------
elBtnMic.addEventListener('pointerdown', (e) => {
  e.preventDefault()
  elBtnMic.setPointerCapture?.(e.pointerId)
  startRecording()
})
elBtnMic.addEventListener('pointerup', (e) => {
  e.preventDefault()
  stopRecording()
})
elBtnMic.addEventListener('pointercancel', stopRecording)

elBtnTapTalk.addEventListener('click', () => {
  if (isRecording) stopRecording()
  else startRecording()
})

elBtnKeyboard.addEventListener('click', () => {
  elTextBar.classList.toggle('hidden')
  if (!elTextBar.classList.contains('hidden')) elTextInput.focus()
})

const submitText = () => {
  unlockAudio()
  const v = elTextInput.value
  elTextInput.value = ''
  sendChat(v)
}
elBtnSend.addEventListener('click', submitText)
elTextInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter') {
    e.preventDefault()
    submitText()
  }
})

elBtnTts.addEventListener('click', () => {
  ttsEnabled = !ttsEnabled
  elBtnTts.textContent = ttsEnabled ? '🔊' : '🔇'
  if (!ttsEnabled) stopCurrentAudio()
})

elBtnActions.addEventListener('click', () => {
  elQuickPanel.classList.toggle('hidden')
})

elQuickPanel.addEventListener('click', (e) => {
  const btn = e.target.closest('.chip')
  if (!btn) return
  unlockAudio()
  const cmd = btn.dataset.cmd
  if (cmd) stageCtrl?.applyIntentBlocks([cmd])
})

elBtnHistory.addEventListener('click', async () => {
  elHistoryDrawer.classList.remove('hidden')
  await loadHistory()
})
elHistoryBackdrop.addEventListener('click', () => elHistoryDrawer.classList.add('hidden'))
elBtnCloseHistory.addEventListener('click', () => elHistoryDrawer.classList.add('hidden'))

async function submitAuth() {
  unlockAudio()
  const val = elAuthInput.value.trim()
  if (!val) {
    elAuthError.textContent = '請輸入密碼'
    elAuthError.classList.remove('hidden')
    return
  }
  elAuthSubmit.disabled = true
  elAuthSubmit.textContent = '驗證中…'
  elAuthError.classList.add('hidden')
  authToken = val
  localStorage.setItem('whale_token', authToken)
  try {
    const ok = await fetchStatus()
    if (!ok) {
      elAuthError.textContent = '密碼不對喔（請輸入 Render 環境變數 WEB_ACCESS_TOKEN 設定的值）'
      elAuthError.classList.remove('hidden')
    } else if (stageCtrl) {
      setStatus('在線中', 'ready')
      showSubtitle('嗯？你來了啊。', 3200)
    }
  } catch (e) {
    elAuthError.textContent = `連線失敗：${e?.message || e}`
    elAuthError.classList.remove('hidden')
  } finally {
    elAuthSubmit.disabled = false
    elAuthSubmit.textContent = '解鎖'
  }
}

elAuthSubmit.addEventListener('click', submitAuth)
elAuthInput.addEventListener('keydown', (e) => {
  if (e.key === 'Enter') {
    e.preventDefault()
    submitAuth()
  }
})

// 忘記這台裝置：長按左上角「在線中」2 秒
let forgetTimer = 0
const elStatusPill = elStatus.parentElement || elStatus
elStatusPill.addEventListener('pointerdown', () => {
  forgetTimer = setTimeout(async () => {
    if (!window.confirm('要讓這台裝置忘記密碼嗎？下次打開要重新輸入。')) return
    localStorage.removeItem('whale_token')
    authToken = ''
    try { await fetch('/api/logout', { method: 'POST', credentials: 'same-origin' }) } catch {}
    location.reload()
  }, 2000)
})
;['pointerup', 'pointercancel', 'pointerleave'].forEach((ev) => elStatusPill.addEventListener(ev, () => clearTimeout(forgetTimer)))

// ---------------- 啟動 ----------------
;(async () => {
  try {
    setStatus('檢查連線中…', 'busy')
    await fetchStatus()
    // 模型檔放在密碼後面（避免任何人都能從你的網址下載模型），所以先等解鎖再載入
    if (!isAuthorized) { setStatus('等待輸入密碼', 'busy'); await authReady }
    stageCtrl = DESK ? createDeskStage() : await initStage()   // 🖥️ 桌面模式不載入網頁上的 Live2D
    stageCtrl.idleMotions.setEnabled(!!settings.idleMotion)
    if (isAuthorized) {
      setStatus('在線中', 'ready')
      showSubtitle('嗯？你來了啊。', 3200)
    } else {
      setStatus('等待輸入密碼', 'busy')
    }
  } catch (e) {
    console.error('[init]', e)
    // 沒有 Live2D 模型或 Cubism Core 時：畫面上沒有角色，但聊天、遊戲、行事曆照常（見 docs/04）
    setStatus(isAuthorized ? '在線中（沒載入 Live2D）' : '模型載入失敗', isAuthorized ? 'ready' : 'busy')
    showSubtitle('Live2D 沒載入：' + String(e?.message || e), 8000)
    // 🛟 伺服器剛好在重開才載不到的話：等它好了自己重新整理。伺服器正常（只是還沒放模型）就維持現狀
    try { const r = await fetch('/healthz', { cache: 'no-store' }); if (r.status >= 500) throw 0 } catch {
      window.__whaleBoot?.fail('模型沒載到，伺服器可能剛重開')
    }
  }
})()

// ---------------- 🍚 餵她：跟摸她一樣，她回一句、寫進聊天紀錄 ----------------
// 以前她正在回話時按「餵」會直接被丟掉（畫面完全沒反應）；現在等她講完（最多 8 秒），等不到就跟你說一聲。
async function feedTalk(name) {
  if (!isAuthorized) { elAuthModal.classList.remove('hidden'); return }
  for (let i = 0; i < 16 && sending; i++) await new Promise((ok) => setTimeout(ok, 500))
  if (sending) { showSubtitle('她還在講話，等她講完再餵一次。', 3000); return }
  sending = true
  unlockAudio()
  powerBoost(6000)
  setStatus('蔚正在吃…', 'busy')
  showSubtitle('……（接過來）', 0)
  try {
    const r = await fetch('/api/feed', {
      method: 'POST',
      credentials: 'same-origin',
      headers: apiHeaders({ 'Content-Type': 'application/json' }),
      body: JSON.stringify({ name, want_tts: ttsEnabled }),
    })
    const data = await r.json().catch(() => ({}))
    if (!r.ok || !data.line) {
      showSubtitle(data.error || '好像斷線了…', 4000)
      return
    }
    if (data.actions?.length) { try { stageCtrl?.applyIntentBlocks(data.actions) } catch {} }
    showSubtitle(data.line, 7000)
    for (const [role, text] of [['user', data.said], ['assistant', data.line]]) {
      if (!text) continue
      const div = document.createElement('div')
      div.className = `msg ${role}`
      div.textContent = text
      elHistoryList.appendChild(div)
    }
    elHistoryList.scrollTop = elHistoryList.scrollHeight
    await playBase64Mp3(data.audio_base64, data.line, stageCtrl?.mouth)
  } catch (e) {
    showSubtitle('網路好像有點卡，等一下再試試看。', 4000)
  } finally {
    sending = false
    if (!isAudioPlaying) setStatus('在線中', 'ready')
  }
}

// ---------------- 給 extras.js（⭐ 星圖、🎨 畫圖／影片、⚙ 設定）用的接口 ----------------
// 🎮 小遊戲裡她講的話：字先出來，聲音再補（8 秒拿不到聲音就只動嘴）
let gameSpeakSeq = 0
async function gameSpeak(line, opt = {}) {
  if (!line) return
  const seq = ++gameSpeakSeq
  const mouth = stageCtrl?.mouth
  if (opt.actions?.length) { try { stageCtrl?.applyIntentBlocks(opt.actions) } catch {} }
  if (opt.subtitle !== false) showSubtitle(line, 5000)
  if (!ttsEnabled || opt.voice === false || sending) { mouth?.speakText(line); return }
  unlockAudio()
  try {
    const t = await Promise.race([
      fetch('/api/tts', {
        method: 'POST',
        credentials: 'same-origin',
        headers: apiHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ text: line }),
      }).then((x) => (x.ok ? x.json() : null)),
      new Promise((ok) => setTimeout(() => ok(null), 8000)),
    ])
    if (seq !== gameSpeakSeq || sending) return          // 已經講下一句了，這句的聲音不要了
    if (t?.audio_base64) await playBase64Mp3(t.audio_base64, line, mouth)
    else mouth?.speakText(line)
  } catch { mouth?.speakText(line) }
}

window.whale = {
  feedTalk,
  sendChat: (t, extra) => { unlockAudio(); return sendChat(t, extra || {}) },
  isSending: () => sending,
  isTalking: () => isHeld(),               // 她正在回話／字幕還沒讓你看完（nudge.js 用來等一下再跳）
  holdFor,                                 // 讓某句字幕停夠久，摸她的反應排在後面
  showSticker,
  showSubtitle,
  startRecording,                          // 🎙️ 聊天紀錄裡的「按住說話」（voicechat.js）
  stopRecording,
  isRecording: () => isRecording,
  loadHistory,
  apiHeaders,
  // 🎮 小遊戲用：讓她講一句（字幕可關、有聲音就念出來）、做表情動作
  speak: (line, opt = {}) => gameSpeak(line, opt),
  // 🌙 晚安語音（together.js）：你自己點的，就算 🔊 關著也念出來
  // 🎙️ 試聽聲線：語音關著也念（你按了試聽就是想聽），嘴巴會跟著動
  previewAudio: async (b64, subtitle) => {
    unlockAudio()
    if (subtitle) showSubtitle(subtitle, 5000)
    const was = ttsEnabled
    ttsEnabled = true
    try { await playBase64Mp3(b64, subtitle, stageCtrl?.mouth) } finally { ttsEnabled = was }
  },
  unlockAudio,
  playVoice: async (b64, text) => {
    unlockAudio()
    const was = ttsEnabled
    ttsEnabled = true
    try { await playBase64Mp3(b64, text, stageCtrl?.mouth) } finally { ttsEnabled = was }
  },
  act: (blocks) => { try { if (blocks?.length) stageCtrl?.applyIntentBlocks(blocks) } catch {} },
  // 🎙️ 聊天紀錄裡她的語音泡泡重播：走同一條播放路線，嘴巴會跟著動（voicechat.js、voicecall.js 用）
  playBlob: async (blob, text) => {
    const u = new Uint8Array(await blob.arrayBuffer())
    let bin = ''
    for (let i = 0; i < u.length; i += 0x8000) bin += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000))
    return window.whale.playVoice(btoa(bin), text)
  },
  stopVoice: () => { stopCurrentAudio(); try { stageCtrl?.mouth?.speak?.(0) } catch {} },
  isAudioPlaying: () => isAudioPlaying,
  version: () => appVersion,
  authReady,                                // 🖥️ desk.js：登入好才打開指定的功能
  desk: DESK,                // ☰ 選單最下面顯示（ui.js）
  mouthState: () => stageCtrl?.mouth?.state?.() ?? null,   // 除錯用：看嘴巴有沒有在動（level／open）
  ttsOn: () => ttsEnabled,
  settings,
  saveSettings,
  forgetDevice: async () => {
    localStorage.removeItem('whale_token')
    try { await fetch('/api/logout', { method: 'POST', credentials: 'same-origin' }) } catch {}
    location.reload()
  },
}
import('/ui.js').then(() => {
  // 🎮 桌面版「玩遊戲」會打開 網址#games：登入好就直接進遊戲間
  import('/desk.js').catch((e) => console.warn('[desk] 載入失敗', e))   // 🖥️ 電腦版「全部功能」視窗＋ #open=功能 直接打開
  if (location.hash === '#games') authReady.then(() => setTimeout(() => window.whale?.ui?.openGames?.(), 800))
}).catch((e) => console.warn('[ui] 載入失敗', e))      // 側拉選單＋📅 行事曆
import('/extras.js').catch((e) => console.warn('[extras] 載入失敗', e))
import('/media.js').catch((e) => console.warn('[media] 載入失敗', e))
import('/vitals.js').catch((e) => console.warn('[vitals] 載入失敗', e))   // 🩺 頂部狀態列：心情、肚子、生理期、課表
import('/nudge.js').catch((e) => console.warn('[nudge] 載入失敗', e))     // 她主動傳的話跳出來＋已讀
import('/voice.js').catch((e) => console.warn('[voice] 載入失敗', e))     // 🎙️ 她的聲線（中文／外國腔／英文）
