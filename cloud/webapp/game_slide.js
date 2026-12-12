// 🧩 數字推盤：點空格旁邊的數字推過去，排回 1、2、3… 的順序。3×3 或 4×4。
// 不是即時遊戲，不耗電。完成時她講一句（1 次 AI）。
import { useCss, makeSeg, pick } from '/arcade.js'

useCss('sl', `
.sl-grid{display:grid;gap:6px;width:min(88vw,340px,50vh);aspect-ratio:1;margin:8px auto 0;background:var(--surface-3);padding:6px;border-radius:14px}
.sl-grid button{border-radius:10px;border:0;background:linear-gradient(135deg,#4da3ff,#7c6cff);color:#fff;font-weight:800;font-size:clamp(18px,7vw,30px);padding:0}
.sl-grid button.e{background:transparent}
.sl-grid button.ok{background:linear-gradient(135deg,#5cc26e,#3aa1a1)}
`)

export default function start(ctx) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  let n = 4
  makeSeg(ui, [[3, '3×3'], [4, '4×4']], n, (v) => { n = +v; ctx.again(); reset() })
  const hud = document.createElement('div'); hud.className = 'ac-hud'; ui.appendChild(hud)
  const grid = document.createElement('div'); grid.className = 'sl-grid'; ui.appendChild(grid)
  const btns = document.createElement('div'); btns.className = 'gm-btns'; ui.appendChild(btns)
  btns.innerHTML = '<button type="button" class="gm-btn">重新洗牌</button>'
  btns.firstChild.addEventListener('click', () => { ctx.again(); reset() })

  let b, moves, t0, timer, done
  function reset() {
    b = [...Array(n * n).keys()].map((i) => (i + 1) % (n * n))     // 0＝空格
    // 用合法移動洗牌（一定解得開）
    let e = n * n - 1, last = -1
    for (let k = 0; k < n * n * 30; k++) {
      const opts = nbs(e).filter((j) => j !== last)
      const j = opts[(Math.random() * opts.length) | 0]
      ;[b[e], b[j]] = [b[j], b[e]]; last = e; e = j
    }
    moves = 0; done = false; t0 = 0; clearInterval(timer)
    grid.style.gridTemplateColumns = `repeat(${n},1fr)`
    render()
  }
  const nbs = (i) => { const x = i % n, y = (i / n) | 0, r = []; if (x > 0) r.push(i - 1); if (x < n - 1) r.push(i + 1); if (y > 0) r.push(i - n); if (y < n - 1) r.push(i + n); return r }
  function render() {
    grid.innerHTML = ''
    b.forEach((v, i) => {
      const c = document.createElement('button'); c.type = 'button'
      c.textContent = v || ''
      c.className = v ? (v === i + 1 ? 'ok' : '') : 'e'
      c.addEventListener('click', () => tap(i))
      grid.appendChild(c)
    })
    const s = t0 ? Math.round((Date.now() - t0) / 1000) : 0
    hud.innerHTML = `<span>步數 <b>${moves}</b></span><span>⏱ <b>${s}</b> 秒</span>`
  }
  function tap(i) {
    if (done) return
    const e = b.indexOf(0)
    // 同一行／列可以一次推好幾格
    const sameRow = ((i / n) | 0) === ((e / n) | 0), sameCol = i % n === e % n
    if (!sameRow && !sameCol || i === e) return
    if (!t0) { t0 = Date.now(); timer = setInterval(render, 1000); ctx.started() }
    const step = sameRow ? (i > e ? 1 : -1) : (i > e ? n : -n)
    for (let k = e; k !== i; k += step) { [b[k], b[k + step]] = [b[k + step], b[k]]; moves++ }
    render()
    if (b.every((v, k) => v === (k + 1) % (n * n))) {
      done = true; clearInterval(timer)
      const s = Math.round((Date.now() - t0) / 1000)
      ctx.finish('win', `數字推盤 ${n}×${n} 用了${moves}步、${s}秒`, `${ctx.owner}把 ${n}×${n} 數字推盤排好了`, ['排好了？我看看……嗯，還行。', '這個我閉著眼睛都會。'])
      hud.innerHTML += '<span style="width:100%;text-align:center;color:var(--tint)">🎉 完成！</span>'
    } else if (moves === 150) ctx.react('他推了150步還沒排好', '', ['還沒好喔？', '要不要我幫你……才不要。'])
  }
  reset()
  ctx.status = () => `推了${moves}步`
  ctx.say('要玩數字推盤', '', ['排好之前不准放棄。', '看你要推幾步。'])
  return () => clearInterval(timer)
}
