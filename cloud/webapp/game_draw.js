// 🎨 你畫我猜：你從三個題目挑一個畫，畫完按「畫好了」才把圖送給她看一次（不是每一筆都送），她猜三個答案。
// 一局 5 題，比的是默契：她第一個就猜中 2 分、備選猜中 1 分。
// 額度：每題送一次圖（約 2000 token），加上開局、結束各一句，一局大約 1.2～1.5 萬 token。額度不夠時她改成亂猜（內建）。
// 省電：只有手指在畫的時候才畫圖，沒有動畫迴圈；倒數一秒更新一次。
import { useCss, pick, shuffle } from '/arcade.js'

useCss('dr', `
.dr-top{display:flex;justify-content:space-between;align-items:center;font-size:14px;color:var(--text-2);margin:0 2px 6px}
.dr-top b{color:var(--text)}
.dr-word{font-size:18px;font-weight:800;color:var(--text)}
.dr-cv{display:block;margin:0 auto;background:#fff;border-radius:14px;touch-action:none;box-shadow:0 1px 6px rgba(0,0,0,.25)}
.dr-tools{display:flex;justify-content:center;gap:6px;flex-wrap:wrap;margin:8px 0 2px}
.dr-tools button{width:36px;height:36px;border-radius:50%;border:2px solid var(--border);font-size:15px;background:var(--surface-2);color:var(--text)}
.dr-tools button.on{outline:3px solid var(--tint);outline-offset:1px}
.dr-pick{display:flex;flex-direction:column;gap:10px;align-items:center;margin-top:16px}
.dr-pick button{min-width:200px}
.dr-res{text-align:center;margin:8px 0;font-size:15px;line-height:1.7}
.dr-res .ok{color:#2fbf71;font-weight:800}
.dr-res .no{color:var(--danger,#e5484d);font-weight:800}
.dr-thumbs{display:flex;gap:6px;justify-content:center;flex-wrap:wrap;margin-top:8px}
.dr-thumbs figure{margin:0;text-align:center;font-size:11px;color:var(--text-2)}
.dr-thumbs img{width:58px;height:58px;border-radius:8px;background:#fff;display:block}
`)

// 題庫：[答案, 其他算對的說法...]，分類會當提示告訴她
const BANK = {
  動物: [['貓', '貓咪', '小貓'], ['狗', '狗狗', '小狗'], ['兔子', '兔'], ['魚', '小魚'], ['鯨魚', '鯨'], ['章魚'], ['烏龜', '龜', '海龜'],
    ['蛇'], ['長頸鹿'], ['大象', '象'], ['企鵝'], ['蝴蝶'], ['螃蟹', '蟹'], ['豬', '小豬'], ['雞', '小雞'], ['鳥', '小鳥'], ['蝸牛'], ['獅子']],
  食物: [['西瓜'], ['蘋果'], ['香蕉'], ['披薩', '比薩'], ['漢堡'], ['冰淇淋', '甜筒', '霜淇淋'], ['蛋糕'], ['白米飯', '飯', '米飯', '一碗飯'],
    ['壽司'], ['甜甜圈'], ['荷包蛋', '煎蛋', '蛋'], ['珍珠奶茶', '奶茶', '珍奶', '飲料'], ['葡萄'], ['草莓'], ['熱狗'], ['棒棒糖', '糖果']],
  東西: [['雨傘', '傘'], ['眼鏡'], ['手機', '電話'], ['電視'], ['椅子'], ['杯子', '馬克杯'], ['鑰匙'], ['剪刀'], ['書', '書本'],
    ['時鐘', '鐘', '時鐘'], ['燈泡', '電燈'], ['帽子'], ['襪子'], ['吉他'], ['相機', '照相機'], ['氣球'], ['禮物', '禮物盒'], ['鉛筆', '筆']],
  交通: [['汽車', '車', '車子'], ['腳踏車', '自行車', '單車'], ['飛機'], ['船', '帆船'], ['火車'], ['公車', '巴士'], ['火箭'], ['機車', '摩托車']],
  自然: [['太陽'], ['月亮'], ['星星', '星'], ['雲', '雲朵'], ['彩虹'], ['山', '高山'], ['樹', '大樹'], ['花', '花朵'], ['閃電'], ['雪人'], ['火山'], ['仙人掌']],
  地方: [['房子', '家', '房屋'], ['城堡'], ['學校'], ['海灘', '沙灘'], ['帳篷'], ['摩天輪'], ['橋']],
}
const ALL = Object.entries(BANK).flatMap(([c, ws]) => ws.map((w) => ({ cat: c, w: w[0], alias: w })))
const ROUNDS = 5
const TIME = 80
const COLORS = ['#111', '#e5484d', '#2f80ed', '#2fbf71', '#f5b301', '#8b5a2b', '#ff8fc0']

const norm = (t) => String(t || '').replace(/[\s「」『』"'，。！？、.!?（）()]/g, '').replace(/^(一個|一隻|一顆|一台|一碗|一杯|一棵|一朵|一把|一張|一輛|一條)/, '').replace(/^是/, '')
function matches(guess, item) {
  const g = norm(guess)
  if (!g) return false
  return item.alias.some((a) => { const n = norm(a); return g === n || (n.length >= 2 && g.includes(n)) || (g.length >= 2 && n.includes(g) && g.length >= n.length - 1) })
}

export default function start(ctx) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  ctx.status = () => false          // 她的話都在猜圖那一次，不另外陪聊（額度留給猜）
  let round = 0, score = 0, item = null, timer = 0, left = TIME, strokes = [], cur = null, color = COLORS[0], size = 6, busy = false
  const thumbs = []
  const used = new Set()

  function choose() {
    clearInterval(timer)
    round++
    if (round > ROUNDS) return end()
    const opts = shuffle(ALL.filter((x) => !used.has(x.w))).slice(0, 3)
    ui.innerHTML = `<div class="dr-top"><span>第 <b>${round}</b> / ${ROUNDS} 題</span><span>默契 <b>${score}</b> 分</span></div>
      <div class="gm-big">挑一個你要畫的</div><div class="dr-pick"></div>
      <div class="gm-hint">她只會知道是哪一類（動物、食物…），畫完才看得到你的圖</div>`
    const box = ui.querySelector('.dr-pick')
    for (const o of opts) {
      const b = document.createElement('button'); b.type = 'button'; b.className = 'gm-btn'
      b.textContent = `${o.w}（${o.cat}）`
      b.addEventListener('click', () => { item = o; used.add(o.w); ctx.started(); drawView() })
      box.appendChild(b)
    }
  }

  let cv, g, scale = 1
  function drawView() {
    strokes = []; left = TIME; busy = false
    ui.innerHTML = `<div class="dr-top"><span>畫：<span class="dr-word">${ctx.esc(item.w)}</span></span><span>⏱ <b class="t">${left}</b></span></div>
      <canvas class="dr-cv"></canvas><div class="dr-tools"></div>
      <div class="gm-btns"><button type="button" class="gm-btn" data-a="undo">↶ 上一筆</button><button type="button" class="gm-btn" data-a="clear">清掉</button>
      <button type="button" class="gm-btn pri" data-a="send">畫好了</button></div>`
    cv = ui.querySelector('canvas')
    const side = Math.min(ui.clientWidth || 320, window.innerHeight * 0.48, 420)
    const dpr = Math.min(2, window.devicePixelRatio || 1)
    cv.style.width = cv.style.height = side + 'px'
    cv.width = cv.height = Math.round(side * dpr)
    scale = cv.width / 360
    g = cv.getContext('2d')
    g.lineCap = 'round'; g.lineJoin = 'round'
    paint()
    const tools = ui.querySelector('.dr-tools')
    COLORS.forEach((c) => {
      const b = document.createElement('button'); b.type = 'button'; b.style.background = c; b.setAttribute('aria-label', '顏色')
      if (c === color) b.classList.add('on')
      b.addEventListener('click', () => { color = c; tools.querySelectorAll('button').forEach((x) => x.classList.toggle('on', x === b)) })
      tools.appendChild(b)
    })
    for (const [s, t] of [[3, '細'], [6, '中'], [14, '粗'], [0, '擦']]) {
      const b = document.createElement('button'); b.type = 'button'; b.textContent = t
      if (s === size) b.classList.add('on')
      b.addEventListener('click', () => { size = s; tools.querySelectorAll('button').forEach((x) => { if (!x.style.background) x.classList.toggle('on', x === b) }) })
      tools.appendChild(b)
    }
    const at = (e) => { const r = cv.getBoundingClientRect(); return [(e.clientX - r.left) / r.width * 360, (e.clientY - r.top) / r.height * 360] }
    cv.addEventListener('pointerdown', (e) => {
      if (busy) return
      e.preventDefault(); cv.setPointerCapture(e.pointerId)
      cur = { c: size ? color : '#fff', s: size || 22, p: [at(e)] }
      strokes.push(cur); seg(cur, 0)
    })
    cv.addEventListener('pointermove', (e) => { if (!cur) return; cur.p.push(at(e)); seg(cur, cur.p.length - 2) })
    const up = () => { cur = null }
    cv.addEventListener('pointerup', up); cv.addEventListener('pointercancel', up)
    ui.querySelector('.gm-btns').addEventListener('click', (e) => {
      const a = e.target.closest('[data-a]')?.dataset.a
      if (!a || busy) return
      if (a === 'undo') { strokes.pop(); paint() }
      if (a === 'clear') { strokes = []; paint() }
      if (a === 'send') send()
    })
    const tEl = ui.querySelector('.t')
    clearInterval(timer)
    timer = setInterval(() => {
      if (document.hidden || busy) return
      left--; tEl.textContent = left
      if (left === 20) ctx.line(pick(['快點，我等不及了。', '還沒好喔？', '畫那麼久，很難喔？']))
      if (left <= 0) send()
    }, 1000)
    ctx.line(pick([`${item.cat}啊……畫清楚一點。`, '畫好再給我看，不准偷講。', '我不會偷看的。', '你的畫功我很懷疑。']))
  }
  function seg(st, i) {
    g.strokeStyle = st.c; g.lineWidth = st.s * scale
    g.beginPath()
    const a = st.p[Math.max(0, i)], b = st.p[i + 1] || a
    g.moveTo(a[0] * scale, a[1] * scale); g.lineTo(b[0] * scale + (a === b ? 0.01 : 0), b[1] * scale)
    g.stroke()
  }
  function paint() {
    g.fillStyle = '#fff'; g.fillRect(0, 0, cv.width, cv.height)
    for (const st of strokes) for (let i = 0; i < Math.max(1, st.p.length - 1); i++) seg(st, i)
  }

  async function send() {
    if (busy) return
    clearInterval(timer)
    busy = true
    if (!strokes.length) { ctx.line('你什麼都沒畫耶。'); busy = false; return drawViewKeep() }
    // 縮成 384 的 JPEG 再送（省流量也省 token）
    const small = document.createElement('canvas'); small.width = small.height = 384
    const sg = small.getContext('2d'); sg.fillStyle = '#fff'; sg.fillRect(0, 0, 384, 384); sg.drawImage(cv, 0, 0, 384, 384)
    const url = small.toDataURL('image/jpeg', 0.8)
    thumbs.push({ url, w: item.w })
    ui.querySelector('.gm-btns').innerHTML = '<div class="gm-hint">她在看你的圖<span class="gm-think">…</span></div>'
    ctx.line('讓我看看……')
    let res = null
    try {
      res = await ctx.ai('draw', { session: ctx.session(), image: url, n: round, hint: item.cat }, 30000)
      ctx.setLeft(res.left)
    } catch (e) {
      res = null
    }
    if (!ctx.alive()) return
    let guesses, ai = !!res
    if (res) guesses = [res.guess, ...(res.alts || [])]
    else {
      // 額度用完／網路不好：她只能亂猜（同類別裡挑）
      const same = shuffle(ALL.filter((x) => x.cat === item.cat))
      guesses = (Math.random() < 0.25 ? [item, ...same] : same).slice(0, 3).map((x) => x.w)
    }
    const hit = guesses.findIndex((x) => matches(x, item))
    const pts = hit === 0 ? 2 : hit > 0 ? 1 : 0
    score += pts
    thumbs[thumbs.length - 1].ok = pts > 0
    if (res?.say) ctx.line(res.say, [])
    const verdict = pts === 2 ? '<span class="ok">一次就猜中！</span>' : pts === 1 ? '<span class="ok">備選猜中了</span>' : '<span class="no">沒猜到</span>'
    const btns = ui.querySelector('.gm-btns')
    btns.innerHTML = ''
    const box = document.createElement('div'); box.className = 'dr-res'
    box.innerHTML = `她猜：<b>${ctx.esc(guesses[0] || '？')}</b>${guesses.length > 1 ? `（備選：${guesses.slice(1).map(ctx.esc).join('、')}）` : ''}<br>
      答案是 <b>${ctx.esc(item.w)}</b>　${verdict} <small>+${pts}</small>${ai ? '' : '<br><small>（她現在看不到圖：這局額度用完或網路不好，這題是亂猜的）</small>'}`
    btns.before(box)
    setTimeout(() => {
      if (!ctx.alive()) return
      ctx.line(pick(pts === 2 ? ['看吧，我們很有默契。', '這種程度我一眼就看穿。', '哼，太簡單了。'] :
        pts === 1 ? ['差一點，算我對。', '我第二個就想到了好嗎。'] : ['這誰看得出來啦。', '你畫的跟答案完全沒關係。', '……下次畫好一點。']))
    }, res?.say ? 2600 : 0)
    const nx = document.createElement('button'); nx.type = 'button'; nx.className = 'gm-btn pri'
    nx.textContent = round >= ROUNDS ? '看結果' : '下一題'
    nx.addEventListener('click', choose)
    btns.appendChild(nx)
  }
  function drawViewKeep() {
    // 什麼都沒畫：繼續畫，時間給回 20 秒
    left = Math.max(left, 20)
    const tEl = ui.querySelector('.t')
    clearInterval(timer)
    timer = setInterval(() => { if (document.hidden) return; left--; if (tEl) tEl.textContent = left; if (left <= 0) send() }, 1000)
  }

  function end() {
    clearInterval(timer)
    const max = ROUNDS * 2
    ui.innerHTML = `<div class="gm-big">默契 ${score} / ${max} 分</div><div class="dr-thumbs"></div><div class="gm-btns"></div>`
    const th = ui.querySelector('.dr-thumbs')
    for (const t of thumbs) {
      const f = document.createElement('figure')
      f.innerHTML = `<img alt=""><figcaption>${ctx.esc(t.w)} ${t.ok ? '✓' : '✗'}</figcaption>`
      f.querySelector('img').src = t.url
      th.appendChild(f)
    }
    ctx.finish('end', `你畫我猜 5 題，默契 ${score}/${max} 分，畫了${thumbs.map((t) => t.w).join('、')}`,
      score >= max * 0.7 ? `你畫我猜妳猜中很多，默契很好（${score}/${max}）` : score <= max * 0.3 ? `你畫我猜妳幾乎都沒猜到（${score}/${max}），怪他畫太醜` : `你畫我猜玩完了（${score}/${max}）`,
      score >= max * 0.7 ? ['我們果然很有默契。', '看吧，我最懂你。'] : ['你的畫功要加強。', '下次換你猜我。'])
    const a = document.createElement('button'); a.type = 'button'; a.className = 'gm-btn pri'; a.textContent = '再一局'
    a.addEventListener('click', () => { ctx.again(); round = 0; score = 0; thumbs.length = 0; choose() })
    ui.querySelector('.gm-btns').appendChild(a)
  }

  choose()
  ctx.say('要玩你畫我猜，他畫妳猜', '', ['好啊，畫醜了我會笑。', '你畫，我一定猜得到。'])
  return () => { clearInterval(timer) }
}
