// 9️⃣ 數獨：題目在手機上產生（保證唯一解），三種難度。填錯會變紅；卡住可以按「問她」，她幫你填一格（內建台詞，不叫 AI）。
// 完成時她講一句（1 次 AI）。不是即時遊戲，不耗電。
import { useCss, makeSeg, shuffle, pick } from '/arcade.js'

useCss('sd', `
.sd-grid{display:grid;grid-template-columns:repeat(9,1fr);width:min(94vw,380px,50vh);aspect-ratio:1;margin:6px auto 0;border:2px solid var(--text);border-radius:6px;overflow:hidden}
.sd-grid button{border:0;border-right:1px solid var(--border);border-bottom:1px solid var(--border);background:var(--surface-2);color:var(--tint);font-size:clamp(14px,5vw,22px);padding:0;font-weight:600}
.sd-grid button.g{color:var(--text);font-weight:800}
.sd-grid button.r3{border-right:2px solid var(--text)}
.sd-grid button.b3{border-bottom:2px solid var(--text)}
.sd-grid button.hl{background:var(--surface-3)}
.sd-grid button.sel{background:rgba(77,163,255,.35)}
.sd-grid button.bad{color:#ff5d5d}
.sd-grid button.hint{color:var(--pink)}
.sd-pad{display:grid;grid-template-columns:repeat(5,1fr);gap:6px;width:min(94vw,380px);margin:10px auto 0}
.sd-pad button{height:46px;border-radius:12px;border:1px solid var(--border);background:var(--surface-2);color:var(--text);font-size:20px;font-weight:700}
.sd-pad button.sm{font-size:14px}
`)

function solveCount(g, limit = 2) {
  let count = 0
  const rows = Array.from({ length: 9 }, () => new Set()), cols = Array.from({ length: 9 }, () => new Set()), boxes = Array.from({ length: 9 }, () => new Set())
  const empty = []
  for (let i = 0; i < 81; i++) {
    const r = (i / 9) | 0, c = i % 9, b = ((r / 3) | 0) * 3 + ((c / 3) | 0)
    if (g[i]) { rows[r].add(g[i]); cols[c].add(g[i]); boxes[b].add(g[i]) } else empty.push(i)
  }
  function rec(k) {
    if (count >= limit) return
    if (k === empty.length) { count++; return }
    // 挑候選最少的格子（比較快）
    let bi = k, bc = 10
    for (let j = k; j < empty.length; j++) {
      const i = empty[j], r = (i / 9) | 0, c = i % 9, b = ((r / 3) | 0) * 3 + ((c / 3) | 0)
      let n = 0
      for (let v = 1; v <= 9; v++) if (!rows[r].has(v) && !cols[c].has(v) && !boxes[b].has(v)) n++
      if (n < bc) { bc = n; bi = j; if (n <= 1) break }
    }
    ;[empty[k], empty[bi]] = [empty[bi], empty[k]]
    const i = empty[k], r = (i / 9) | 0, c = i % 9, b = ((r / 3) | 0) * 3 + ((c / 3) | 0)
    for (let v = 1; v <= 9; v++) {
      if (rows[r].has(v) || cols[c].has(v) || boxes[b].has(v)) continue
      rows[r].add(v); cols[c].add(v); boxes[b].add(v); g[i] = v
      rec(k + 1)
      rows[r].delete(v); cols[c].delete(v); boxes[b].delete(v); g[i] = 0
      if (count >= limit) break
    }
    ;[empty[k], empty[bi]] = [empty[bi], empty[k]]
  }
  rec(0)
  return count
}
function fullGrid() {
  const g = Array(81).fill(0)
  // 先隨機填三個對角宮，再解出其他格
  for (const bx of [0, 4, 8]) {
    const vals = shuffle([1, 2, 3, 4, 5, 6, 7, 8, 9])
    for (let k = 0; k < 9; k++) g[(((bx / 3) | 0) * 3 + ((k / 3) | 0)) * 9 + (bx % 3) * 3 + (k % 3)] = vals[k]
  }
  const fill = (i) => {
    if (i === 81) return true
    if (g[i]) return fill(i + 1)
    for (const v of shuffle([1, 2, 3, 4, 5, 6, 7, 8, 9])) {
      if (ok(g, i, v)) { g[i] = v; if (fill(i + 1)) return true; g[i] = 0 }
    }
    return false
  }
  fill(0)
  return g
}
function ok(g, i, v) {
  const r = (i / 9) | 0, c = i % 9
  for (let k = 0; k < 9; k++) if (g[r * 9 + k] === v || g[k * 9 + c] === v) return false
  const br = r - (r % 3), bc = c - (c % 3)
  for (let a = 0; a < 3; a++) for (let b = 0; b < 3; b++) if (g[(br + a) * 9 + bc + b] === v) return false
  return true
}
function makePuzzle(clues) {
  const sol = fullGrid()
  const p = sol.slice()
  let filled = 81
  for (const i of shuffle([...Array(81).keys()])) {
    if (filled <= clues) break
    const v = p[i]; p[i] = 0
    if (solveCount(p.slice()) !== 1) p[i] = v; else filled--
  }
  return { sol, p }
}

export default function start(ctx) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  let lv = 'easy'
  try { lv = localStorage.getItem('sudoku_lv') || 'easy' } catch {}
  makeSeg(ui, [['easy', '簡單'], ['mid', '普通'], ['hard', '困難']], lv, (v) => { lv = v; try { localStorage.setItem('sudoku_lv', v) } catch {}; ctx.again(); newGame() })
  const hud = document.createElement('div'); hud.className = 'ac-hud'; ui.appendChild(hud)
  const grid = document.createElement('div'); grid.className = 'sd-grid'; ui.appendChild(grid)
  const pad = document.createElement('div'); pad.className = 'sd-pad'; ui.appendChild(pad)
  const cells = []
  for (let i = 0; i < 81; i++) {
    const b = document.createElement('button'); b.type = 'button'
    if (i % 9 === 2 || i % 9 === 5) b.classList.add('r3')
    if (((i / 9) | 0) === 2 || ((i / 9) | 0) === 5) b.classList.add('b3')
    b.addEventListener('click', () => { sel = i; render() })
    grid.appendChild(b); cells.push(b)
  }
  for (const v of [1, 2, 3, 4, 5, 6, 7, 8, 9, 'x', 'h']) {
    const b = document.createElement('button'); b.type = 'button'
    b.textContent = v === 'x' ? '擦掉' : v === 'h' ? '問她' : v
    if (typeof v !== 'number') b.className = 'sm'
    b.addEventListener('click', () => input(v))
    pad.appendChild(b)
  }
  pad.lastChild.style.gridColumn = 'span 4'

  let sol, given, cur, sel = -1, hints, mistakes, t0, timer, done
  function newGame() {
    hud.textContent = '出題中…'
    setTimeout(() => {
      const { sol: s, p } = makePuzzle({ easy: 40, mid: 32, hard: 26 }[lv])
      sol = s; given = p.map(Boolean); cur = p.slice(); sel = -1; hints = 0; mistakes = 0; done = false
      t0 = Date.now(); clearInterval(timer); timer = setInterval(hudText, 1000)
      render()
    }, 30)
  }
  function hudText() {
    if (!cur) return
    const s = Math.round((Date.now() - t0) / 1000)
    hud.innerHTML = `<span>⏱ <b>${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}</b></span><span>填錯 <b>${mistakes}</b></span><span>問她 <b>${hints}</b> 次</span>`
  }
  function render() {
    const sv = sel >= 0 ? cur[sel] : 0
    cells.forEach((b, i) => {
      b.textContent = cur[i] || ''
      b.classList.toggle('g', given[i])
      b.classList.toggle('sel', i === sel)
      const same = sel >= 0 && (((i / 9) | 0) === ((sel / 9) | 0) || i % 9 === sel % 9 || (sv && cur[i] === sv))
      b.classList.toggle('hl', same && i !== sel)
      b.classList.toggle('bad', !!cur[i] && !given[i] && cur[i] !== sol[i])
    })
    hudText()
  }
  function input(v) {
    if (done || !cur) return
    if (v === 'h') {
      let i = sel >= 0 && !given[sel] && cur[sel] !== sol[sel] ? sel : -1
      if (i < 0) { const empt = cur.map((x, k) => (x !== sol[k] ? k : -1)).filter((k) => k >= 0); i = empt[(Math.random() * empt.length) | 0] }
      if (i == null || i < 0) return
      cur[i] = sol[i]; given[i] = true; cells[i].classList.add('hint'); hints++; sel = i
      ctx.line(pick(['這格是 ' + sol[i] + '，看好喔。', '真是的，只幫你這次。', '這麼簡單也要問我？', '……給你，' + sol[i] + '。']))
    } else {
      if (sel < 0 || given[sel]) return
      ctx.started()
      if (v === 'x') cur[sel] = 0
      else {
        cur[sel] = v
        if (v !== sol[sel]) { mistakes++; if (mistakes % 3 === 0) ctx.react('他數獨又填錯了', '', ['又填錯了喔。', '紅色的那格，再想想。']) }
      }
    }
    render()
    if (cur.every((x, i) => x === sol[i])) finish()
  }
  function finish() {
    done = true; clearInterval(timer)
    const s = Math.round((Date.now() - t0) / 1000)
    ctx.finish('win', `數獨（${{ easy: '簡單', mid: '普通', hard: '困難' }[lv]}）${Math.floor(s / 60)}分${s % 60}秒完成，問了妳${hints}次`, `${ctx.owner}解完一題數獨${hints ? `（問了妳${hints}次）` : ''}`, 'userWin')
    hud.innerHTML += '<span style="width:100%;text-align:center;color:var(--tint)">🎉 完成！換難度或重選一次就出新題</span>'
  }
  const kd = (e) => { if (/^[1-9]$/.test(e.key)) input(+e.key); if (e.key === 'Backspace') input('x') }
  window.addEventListener('keydown', kd)
  newGame()
  ctx.status = () => cur && `填了${cur.filter(Boolean).length}/81格，填錯${mistakes}次，問妳${hints}次`
  ctx.say('要玩數獨', '卡住可以問妳', ['卡住可以問我，但我會笑你。', '慢慢想，不急。'])
  return () => { clearInterval(timer); window.removeEventListener('keydown', kd) }
}
