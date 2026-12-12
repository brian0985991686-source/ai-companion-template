// 🔢 2048：滑動合併數字。可以悔一步。蔚在旁邊看，合出 512／1024／2048 會講話（內建台詞），結束時講一句。
// 不是即時遊戲：只有滑的時候才更新畫面，完全不耗電。
import { useCss, onSwipe, pick, best } from '/arcade.js'

useCss('g48', `
.g48{position:relative;width:min(92vw,340px,52vh);aspect-ratio:1;margin:8px auto 0;background:#bbada0;border-radius:12px;padding:6px;display:grid;
  grid-template-columns:repeat(4,1fr);gap:6px;touch-action:none}
.g48 div{border-radius:8px;background:rgba(238,228,218,.35);display:flex;align-items:center;justify-content:center;font-weight:800;color:#776e65;font-size:clamp(16px,7vw,30px)}
.g48 .n{animation:g48pop .14s ease}
@keyframes g48pop{0%{transform:scale(.7)}100%{transform:scale(1)}}
`)
const COL = { 2: '#eee4da', 4: '#ede0c8', 8: '#f2b179', 16: '#f59563', 32: '#f67c5f', 64: '#f65e3b', 128: '#edcf72', 256: '#edcc61', 512: '#edc850', 1024: '#edc53f', 2048: '#edc22e' }

export default function start(ctx) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  const hud = document.createElement('div'); hud.className = 'ac-hud'; ui.appendChild(hud)
  const box = document.createElement('div'); box.className = 'g48'; ui.appendChild(box)
  const btns = document.createElement('div'); btns.className = 'gm-btns'; ui.appendChild(btns)
  btns.innerHTML = '<button type="button" class="gm-btn" data-a="undo">↶ 悔一步</button><button type="button" class="gm-btn" data-a="new">重新開始</button>'
  const cells = []
  for (let i = 0; i < 16; i++) { const d = document.createElement('div'); box.appendChild(d); cells.push(d) }

  let b, score, prev, over, said, fresh = -1
  function add() {
    const free = b.map((v, i) => (v ? -1 : i)).filter((i) => i >= 0)
    if (!free.length) return
    fresh = free[(Math.random() * free.length) | 0]
    b[fresh] = Math.random() < 0.9 ? 2 : 4
  }
  function render() {
    b.forEach((v, i) => {
      const c = cells[i]
      c.textContent = v || ''
      c.style.background = v ? (COL[v] || '#3c3a32') : ''
      c.style.color = v > 4 ? '#f9f6f2' : '#776e65'
      c.style.fontSize = v >= 1024 ? 'clamp(13px,5vw,22px)' : ''
      c.classList.toggle('n', i === fresh)
    })
    hud.innerHTML = `<span>分數 <b>${score}</b></span><span>最大 <b>${Math.max(...b)}</b></span><span>最高 <b>${best('2048')}</b></span>`
  }
  function slide(dir) {
    if (over) return
    const before = b.slice()
    let gain = 0
    for (let k = 0; k < 4; k++) {
      const idx = [0, 1, 2, 3].map((j) => dir === 'left' ? k * 4 + j : dir === 'right' ? k * 4 + 3 - j : dir === 'up' ? j * 4 + k : (3 - j) * 4 + k)
      const vals = idx.map((i) => b[i]).filter(Boolean)
      const out = []
      for (let j = 0; j < vals.length; j++) {
        if (vals[j] === vals[j + 1]) { out.push(vals[j] * 2); gain += vals[j] * 2; j++ } else out.push(vals[j])
      }
      idx.forEach((i, j) => { b[i] = out[j] || 0 })
    }
    if (b.every((v, i) => v === before[i])) return
    prev = { b: before, score }
    score += gain
    ctx.started()
    add(); render()
    best('2048', score)
    const mx = Math.max(...b)
    for (const m of [512, 1024, 2048]) if (mx >= m && !said[m]) {
      said[m] = true
      ctx.react(`他合出了${m}`, '', [m === 2048 ? '2048！……好啦，你很厲害。' : m === 1024 ? '1024 了耶，不要現在搞砸喔。' : pick(['512，還行。', '有點樣子了。'])], { prio: true })
    }
    if (!canMove()) end()
  }
  function canMove() {
    if (b.includes(0)) return true
    for (let i = 0; i < 16; i++) { if (i % 4 < 3 && b[i] === b[i + 1]) return true; if (i < 12 && b[i] === b[i + 4]) return true }
    return false
  }
  function end() {
    over = true
    const mx = Math.max(...b), bs = best('2048', score)
    ctx.finish(mx >= 2048 ? 'win' : 'end', `2048 拿了${score}分，最大${mx}（最高${bs}）`, `看${ctx.owner}玩 2048 最大合到${mx}`, ['卡死了吧。', '換我來應該可以更大。', '還不錯啦。'])
    hud.insertAdjacentHTML('beforeend', '<span style="width:100%;text-align:center;color:var(--pink)">動不了了！按「重新開始」再一次</span>')
  }
  function reset() { b = Array(16).fill(0); score = 0; prev = null; over = false; said = {}; add(); add(); render() }
  btns.addEventListener('click', (e) => {
    const a = e.target.closest('[data-a]')?.dataset.a
    if (a === 'undo' && prev && !over) { b = prev.b; score = prev.score; prev = null; fresh = -1; render(); ctx.react('他悔了一步', '', ['悔棋喔？好啦，一次。', '……我有看到喔。']) }
    if (a === 'new') { ctx.again(); reset() }
  })
  const unSw = onSwipe(box, (d) => { if (d !== 'tap') slide(d) }, 20)
  const kd = (e) => { const d = { ArrowLeft: 'left', ArrowRight: 'right', ArrowUp: 'up', ArrowDown: 'down' }[e.key]; if (d) { e.preventDefault(); slide(d) } }
  window.addEventListener('keydown', kd)
  reset()
  ctx.status = () => `${score}分，最大${Math.max(...b)}`
  ctx.say('要玩 2048', '', ['滑歪了我會笑。', '來，合給我看。'])
  return () => { unSw(); window.removeEventListener('keydown', kd) }
}
