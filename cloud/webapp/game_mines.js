// 💣 踩地雷：點開格子，數字＝周圍有幾顆雷。第一下一定安全。插旗模式／長按插旗；點數字可以一次開周圍。
// 不是即時遊戲：只有點的時候才更新。贏／輸時蔚講一句（1 次 AI）。
import { useCss, makeSeg, best } from '/arcade.js'

useCss('mn', `
.mn-grid{display:grid;gap:2px;margin:6px auto 0;touch-action:manipulation;user-select:none;-webkit-user-select:none}
.mn-grid button{aspect-ratio:1;border:0;border-radius:4px;background:#5d7aa3;color:#fff;font-weight:800;padding:0;font-size:clamp(11px,3.6vw,17px);line-height:1}
.mn-grid button.o{background:var(--surface-3);color:var(--text)}
.mn-grid button.b{background:#e25555}
.mn-tools{display:flex;justify-content:center;gap:8px;margin-top:8px}
.mn-tools button{min-height:40px;padding:0 14px;border-radius:999px;border:1px solid var(--border);background:var(--surface-2);color:var(--text);font-size:14px}
.mn-tools button.on{background:var(--tint);color:#fff;border-color:transparent}
`)
const LV = { easy: [9, 9, 10], mid: [12, 14, 28], hard: [14, 18, 45] }
const NC = ['', '#4da3ff', '#5cc26e', '#ff6b6b', '#b48cff', '#ffa94d', '#4dd0e1', '#fff', '#aaa']

export default function start(ctx) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  let lv = 'easy'
  try { lv = localStorage.getItem('mines_lv') || 'easy' } catch {}
  makeSeg(ui, [['easy', '簡單 9×9'], ['mid', '普通'], ['hard', '困難']], lv, (v) => { lv = v; try { localStorage.setItem('mines_lv', v) } catch {}; reset() })
  const hud = document.createElement('div'); hud.className = 'ac-hud'; ui.appendChild(hud)
  const grid = document.createElement('div'); grid.className = 'mn-grid'; ui.appendChild(grid)
  const tools = document.createElement('div'); tools.className = 'mn-tools'; ui.appendChild(tools)
  tools.innerHTML = '<button type="button" data-a="flag">🚩 插旗模式</button><button type="button" data-a="new">重新開始</button>'
  const flagBtn = tools.querySelector('[data-a="flag"]')

  let W, H, M, mine, open, flag, cnt, first, over, flagMode = false, t0, timer
  const id = (x, y) => y * W + x
  const nb = (i) => { const x = i % W, y = (i / W) | 0, r = []; for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) { const a = x + dx, b = y + dy; if ((dx || dy) && a >= 0 && b >= 0 && a < W && b < H) r.push(id(a, b)) } return r }

  function reset() {
    [W, H, M] = LV[lv]
    mine = Array(W * H).fill(false); open = Array(W * H).fill(false); flag = Array(W * H).fill(false); cnt = Array(W * H).fill(0)
    first = true; over = false; t0 = 0; clearInterval(timer)
    grid.style.gridTemplateColumns = `repeat(${W},1fr)`
    const maxW = Math.min(window.innerWidth * 0.94, 420), maxH = window.innerHeight - grid.getBoundingClientRect().top - 90
    grid.style.width = Math.max(200, Math.min(maxW, maxH * W / H)) + 'px'
    grid.innerHTML = ''
    for (let i = 0; i < W * H; i++) {
      const b = document.createElement('button'); b.type = 'button'
      let lt = 0
      b.addEventListener('pointerdown', () => { lt = setTimeout(() => { lt = -1; toggleFlag(i) }, 420) })
      b.addEventListener('pointerup', () => { if (lt !== -1) { clearTimeout(lt); tap(i) } lt = 0 })
      b.addEventListener('pointerleave', () => { if (lt > 0) clearTimeout(lt) })
      b.addEventListener('contextmenu', (e) => e.preventDefault())
      grid.appendChild(b)
    }
    render()
  }
  function plant(safe) {
    const ban = new Set([safe, ...nb(safe)])
    let n = 0
    while (n < M) { const i = (Math.random() * W * H) | 0; if (!mine[i] && !ban.has(i)) { mine[i] = true; n++ } }
    for (let i = 0; i < W * H; i++) cnt[i] = nb(i).filter((j) => mine[j]).length
  }
  function flood(i) {
    const st = [i]
    while (st.length) {
      const k = st.pop()
      if (open[k] || flag[k]) continue
      open[k] = true
      if (!cnt[k] && !mine[k]) st.push(...nb(k))
    }
  }
  function toggleFlag(i) { if (over || open[i]) return; flag[i] = !flag[i]; navigator.vibrate?.(15); render() }
  function tap(i) {
    if (over) return
    if (flagMode && !open[i]) return toggleFlag(i)
    if (flag[i]) return
    if (first) { plant(i); first = false; ctx.started(); t0 = Date.now(); timer = setInterval(render, 1000) }
    if (open[i] && cnt[i]) {
      // 點數字：旗子數對了就開周圍
      const ns = nb(i)
      if (ns.filter((j) => flag[j]).length === cnt[i]) for (const j of ns) if (!flag[j] && !open[j]) { if (mine[j]) return boom(j); flood(j) }
    } else {
      if (mine[i]) return boom(i)
      flood(i)
    }
    render()
    if (open.filter(Boolean).length === W * H - M) win()
  }
  function boom(i) {
    over = true; clearInterval(timer)
    for (let k = 0; k < W * H; k++) if (mine[k]) open[k] = true
    render(); grid.children[i].classList.add('b')
    ctx.finish('lose', `踩地雷（${{ easy: '簡單', mid: '普通', hard: '困難' }[lv]}）踩到雷了`, `${ctx.owner}踩地雷踩到雷了`, ['碰！哈哈哈。', '我就知道那格有雷。', '再一次，這次小心點。'])
  }
  function win() {
    over = true; clearInterval(timer)
    const s = Math.round((Date.now() - t0) / 1000)
    const key = 'mines_' + lv, old = best(key)
    if (!old || s < old) try { localStorage.setItem('gm_best_' + key, String(s)) } catch {}
    ctx.finish('win', `踩地雷（${{ easy: '簡單', mid: '普通', hard: '困難' }[lv]}）${s}秒全部排完`, `${ctx.owner}踩地雷${s}秒排完了`, 'userWin')
    render()
  }
  function render() {
    const kids = grid.children
    for (let i = 0; i < W * H; i++) {
      const b = kids[i]
      b.className = open[i] ? 'o' : ''
      b.textContent = open[i] ? (mine[i] ? '💣' : cnt[i] || '') : flag[i] ? '🚩' : ''
      b.style.color = open[i] && !mine[i] ? NC[cnt[i]] : ''
    }
    const s = t0 ? Math.round(((over ? Date.now() : Date.now()) - t0) / 1000) : 0
    const bt = best('mines_' + lv)
    hud.innerHTML = `<span>💣 <b>${M - flag.filter(Boolean).length}</b></span><span>⏱ <b>${s}</b> 秒</span><span>${bt ? `最快 ${bt} 秒` : ''}</span>${over ? `<span style="width:100%;text-align:center">${open.filter(Boolean).length === W * H ? '' : ''}</span>` : ''}`
  }
  tools.addEventListener('click', (e) => {
    const a = e.target.closest('[data-a]')?.dataset.a
    if (a === 'flag') { flagMode = !flagMode; flagBtn.classList.toggle('on', flagMode) }
    if (a === 'new') { ctx.again(); reset() }
  })
  reset()
  ctx.status = () => `已經開了${open.filter(Boolean).length}格，還有${M}顆雷`
  ctx.say('要玩踩地雷', '', ['踩到雷我會笑很大聲。', '小心喔。'])
  return () => clearInterval(timer)
}
