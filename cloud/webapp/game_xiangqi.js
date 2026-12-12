// 🀄 象棋：你執紅在下面先走，她執黑。完整規則：蹩馬腿、塞象眼、炮要隔一子吃、兵過河可以橫走、
// 帥將不能照面、不能送將。沒有合法的步就輸（被將死或困斃）。
// 她用 alpha-beta 往下看幾步（限時 1.2 秒，手機上算，不叫 AI）；將軍、吃大子時講內建台詞，結束時講一句。
import { useCss, makeSeg, pick, MV } from '/arcade.js'

useCss('xq', `
.xq-wrap{position:relative;margin:6px auto 0;background:#e8c48a;border-radius:10px;box-shadow:inset 0 0 0 2px #8b5a2b}
.xq-wrap svg{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
.xq-grid{position:absolute;inset:0;display:grid;grid-template-columns:repeat(9,1fr);grid-template-rows:repeat(10,1fr)}
.xq-grid button{border:0;background:transparent;padding:0;position:relative}
.xq-grid b{position:absolute;inset:6%;border-radius:50%;background:radial-gradient(circle at 40% 35%,#fff8e7,#f0d6a6 70%);border:2px solid currentColor;
  display:flex;align-items:center;justify-content:center;font-size:clamp(14px,5.2vw,24px);font-weight:900;box-shadow:0 2px 3px rgba(0,0,0,.35);font-family:serif}
.xq-grid b.red{color:#c8102e}.xq-grid b.blk{color:#1b1b1b}
.xq-grid button.sel b{outline:3px solid #2f86f0;outline-offset:1px}
.xq-grid button.dot::after{content:"";position:absolute;left:50%;top:50%;width:26%;height:26%;margin:-13%;border-radius:50%;background:rgba(47,134,240,.6)}
.xq-grid button.dot b{box-shadow:0 0 0 3px rgba(47,134,240,.8)}
.xq-grid button.last::before{content:"";position:absolute;inset:4%;border:2px dashed rgba(200,16,46,.6);border-radius:50%}
.xq-grid button.mv-from,.xq-grid button.mv-to,.xq-grid button.mv-pick{box-shadow:none!important;outline:none!important;animation:none}
.xq-grid button.mv-from::before{content:"";position:absolute;inset:6%;border:3px dashed #ffb300;border-radius:50%}
.xq-grid button.mv-to b{animation:xqPulse .7s ease-in-out 3;box-shadow:0 0 0 3px #ffd400}
.xq-grid button.mv-pick b{animation:mvPick .45s ease-in-out infinite;box-shadow:0 0 0 3px #ffd400}
@keyframes xqPulse{0%,100%{box-shadow:0 0 0 3px #ffd400}50%{box-shadow:0 0 0 3px #ffd400,0 0 14px 5px rgba(255,212,0,.9)}}
`)
const NAME = { K: '帥', A: '仕', B: '相', N: '傌', R: '俥', C: '炮', P: '兵', k: '將', a: '士', b: '象', n: '馬', r: '車', c: '包', p: '卒' }
const VAL = { k: 10000, r: 900, n: 400, c: 450, b: 200, a: 200, p: 100 }
const isRed = (ch) => ch && ch === ch.toUpperCase()
const sideOf = (ch) => (!ch ? 0 : isRed(ch) ? 1 : -1)
const at = (b, x, y) => (x < 0 || y < 0 || x > 8 || y > 9 ? undefined : b[y * 9 + x])

function init() {
  const rows = ['rnbakabnr', '.........', '.c.....c.', 'p.p.p.p.p', '.........', '.........', 'P.P.P.P.P', '.C.....C.', '.........', 'RNBAKABNR']
  return rows.join('').split('').map((c) => (c === '.' ? '' : c))
}
const inPalace = (x, y, s) => x >= 3 && x <= 5 && (s > 0 ? y >= 7 : y <= 2)

// 不檢查送將的走法
function pseudo(b, s) {
  const out = []
  for (let i = 0; i < 90; i++) {
    const ch = b[i]
    if (sideOf(ch) !== s) continue
    const x = i % 9, y = (i / 9) | 0, t = ch.toLowerCase()
    const add = (nx, ny) => {
      if (nx < 0 || ny < 0 || nx > 8 || ny > 9) return
      const v = b[ny * 9 + nx]
      if (sideOf(v) === s) return
      out.push({ f: i, t: ny * 9 + nx, cap: v })
    }
    if (t === 'k') {
      for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) if (inPalace(x + dx, y + dy, s)) add(x + dx, y + dy)
      // 對面將帥照面：可以直接吃
      for (let yy = y - s; yy >= 0 && yy <= 9; yy -= s) { const v = at(b, x, yy); if (v) { if (v.toLowerCase() === 'k') add(x, yy); break } }
    } else if (t === 'a') {
      for (const [dx, dy] of [[1, 1], [-1, 1], [1, -1], [-1, -1]]) if (inPalace(x + dx, y + dy, s)) add(x + dx, y + dy)
    } else if (t === 'b') {
      for (const [dx, dy] of [[2, 2], [-2, 2], [2, -2], [-2, -2]]) {
        const nx = x + dx, ny = y + dy
        if (nx < 0 || ny < 0 || nx > 8 || ny > 9) continue
        if (s > 0 ? ny < 5 : ny > 4) continue
        if (at(b, x + dx / 2, y + dy / 2)) continue
        add(nx, ny)
      }
    } else if (t === 'n') {
      for (const [lx, ly, opts] of [[0, -1, [[-1, -2], [1, -2]]], [0, 1, [[-1, 2], [1, 2]]], [-1, 0, [[-2, -1], [-2, 1]]], [1, 0, [[2, -1], [2, 1]]]]) {
        const leg = at(b, x + lx, y + ly)
        if (leg === undefined || leg) continue
        for (const [dx, dy] of opts) add(x + dx, y + dy)
      }
    } else if (t === 'r' || t === 'c') {
      for (const [dx, dy] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) {
        let nx = x + dx, ny = y + dy, jumped = false
        while (nx >= 0 && ny >= 0 && nx <= 8 && ny <= 9) {
          const v = b[ny * 9 + nx]
          if (t === 'r') { if (!v) add(nx, ny); else { add(nx, ny); break } }
          else if (!jumped) { if (!v) add(nx, ny); else jumped = true }
          else if (v) { if (sideOf(v) !== s) add(nx, ny); break }
          nx += dx; ny += dy
        }
      }
    } else if (t === 'p') {
      add(x, y - s)
      const crossed = s > 0 ? y <= 4 : y >= 5
      if (crossed) { add(x - 1, y); add(x + 1, y) }
    }
  }
  return out
}
const doMove = (b, m) => { const n = b.slice(); n[m.t] = n[m.f]; n[m.f] = ''; return n }
function inCheck(b, s) {
  const k = b.indexOf(s > 0 ? 'K' : 'k')
  if (k < 0) return true
  return pseudo(b, -s).some((m) => m.t === k)
}
const legalMoves = (b, s) => pseudo(b, s).filter((m) => !inCheck(doMove(b, m), s))

function evalB(b, s) {
  let v = 0
  for (let i = 0; i < 90; i++) {
    const ch = b[i]; if (!ch) continue
    const t = ch.toLowerCase(), side = sideOf(ch), y = (i / 9) | 0, x = i % 9
    let w = VAL[t]
    if (t === 'p') { const crossed = side > 0 ? y <= 4 : y >= 5; if (crossed) w += 90 - Math.abs(x - 4) * 10 }
    if (t === 'n' || t === 'c') w += 10 - Math.abs(x - 4) * 3
    v += side * w
  }
  return v * s
}
let deadline = 0
class TimeUp extends Error {}
function negamax(b, s, d, a, be) {
  if (performance.now() > deadline) throw new TimeUp()
  if (!d) return evalB(b, s)
  const ms = pseudo(b, s)
  ms.sort((m1, m2) => (m2.cap ? VAL[m2.cap.toLowerCase()] : 0) - (m1.cap ? VAL[m1.cap.toLowerCase()] : 0))
  let best = -1e9
  for (const m of ms) {
    if (m.cap && m.cap.toLowerCase() === 'k') return 20000 + d     // 吃到將：贏
    const v = -negamax(doMove(b, m), -s, d - 1, -be, -a)
    if (v > best) best = v
    if (v > a) a = v
    if (a >= be) break
  }
  return best
}

export default function start(ctx) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  let lv = 'mid'
  try { lv = localStorage.getItem('xq_lv') || 'mid' } catch {}
  makeSeg(ui, [['easy', '簡單'], ['mid', '普通'], ['hard', '認真']], lv, (v) => { lv = v; try { localStorage.setItem('xq_lv', v) } catch {} })
  const hud = document.createElement('div'); hud.className = 'ac-hud'; ui.appendChild(hud)
  const wrap = document.createElement('div'); wrap.className = 'xq-wrap'; ui.appendChild(wrap)
  const size = () => {
    const w = Math.min(window.innerWidth * 0.94, 380, (window.innerHeight - 260) * 0.9)
    wrap.style.width = w + 'px'; wrap.style.height = (w * 10 / 9) + 'px'
  }
  size(); window.addEventListener('resize', size)
  // 棋盤線
  const L = []
  for (let y = 0; y < 10; y++) L.push(`M5.5 ${y * 10 + 5}H85.5`)
  for (let x = 0; x < 9; x++) { if (x === 0 || x === 8) L.push(`M${x * 10 + 5.5} 5V95`); else L.push(`M${x * 10 + 5.5} 5V45M${x * 10 + 5.5} 55V95`) }
  L.push('M35.5 5L55.5 25M55.5 5L35.5 25M35.5 75L55.5 95M55.5 75L35.5 95')
  wrap.innerHTML = `<svg viewBox="0 0 91 100" preserveAspectRatio="none"><path d="${L.join('')}" stroke="#8b5a2b" stroke-width=".5" fill="none"/>
    <text x="22" y="52.3" font-size="4.5" fill="#8b5a2b" font-family="serif">楚 河</text><text x="58" y="52.3" font-size="4.5" fill="#8b5a2b" font-family="serif">漢 界</text></svg>`
  const grid = document.createElement('div'); grid.className = 'xq-grid'; wrap.appendChild(grid)
  const cells = []
  for (let i = 0; i < 90; i++) {
    const c = document.createElement('button'); c.type = 'button'
    c.addEventListener('click', () => tap(i))
    grid.appendChild(c); cells.push(c)
  }
  const btns = document.createElement('div'); btns.className = 'gm-btns'; ui.appendChild(btns)

  let b, turn, sel, legal, over, last, hist, hm = null, herNote = ''
  function reset() {
    b = init(); turn = 1; sel = -1; over = false; last = null; hist = []; hm = null; herNote = ''
    legal = legalMoves(b, 1); btns.innerHTML = ''
    const u = document.createElement('button'); u.type = 'button'; u.className = 'gm-btn'; u.textContent = '↶ 悔棋'
    u.addEventListener('click', undo); btns.appendChild(u)
    render()
  }
  function render() {
    const tg = sel >= 0 ? new Set(legal.filter((m) => m.f === sel).map((m) => m.t)) : new Set()
    cells.forEach((c, i) => {
      const ch = b[i]
      c.innerHTML = ch ? `<b class="${isRed(ch) ? 'red' : 'blk'}">${NAME[ch]}</b>` : ''
      c.className = (i === sel ? 'sel ' : '') + (tg.has(i) ? 'dot ' : '') + (hm ? (hm.pick ? (i === hm.f ? ' mv-pick' : '') : (i === hm.f ? ' mv-from' : i === hm.t ? ' mv-to' : '')) : '')
    })
    const chk = !over && inCheck(b, turn)
    hud.innerHTML = `<span>你執<b style="color:#c8102e">紅</b></span><span>${over ? '結束' : turn === 1 ? (chk ? '⚠️ 被將軍了！' : (herNote || '輪到你')) : '她在想…'}</span><span>蔚執<b>黑</b></span>`
  }
  function tap(i) {
    if (over || turn !== 1) return
    if (sideOf(b[i]) === 1) { sel = i; render(); return }
    if (sel < 0) return
    const m = legal.find((x) => x.f === sel && x.t === i)
    if (!m) { if (pseudo(b, 1).some((x) => x.f === sel && x.t === i)) ctx.toast?.('這步會被將（不能送將）'); return }
    ctx.started()
    hist.push(b)
    b = doMove(b, m); last = m; sel = -1; hm = null; herNote = ''
    if (m.cap && VAL[m.cap.toLowerCase()] >= 400) ctx.react(`他吃掉了妳的${NAME[m.cap]}`, '', ['欸！我的' + NAME[m.cap] + '！', '……你給我記住。', '那個是誘餌，懂嗎。'], { prio: true })
    after(-1)
  }
  function after(s) {
    turn = s
    legal = legalMoves(b, s)
    render()
    if (!legal.length) return end(s === 1 ? 'lose' : 'win', inCheck(b, s))
    if (s === -1) setTimeout(herMove, MV.think)
    else if (inCheck(b, 1)) ctx.react('妳將了他的軍', '', ['將軍！', '將！看你怎麼跑。', '嘿嘿，將軍。'], { prio: true })
  }
  function herMove() {
    if (!ctx.alive() || over) return
    const maxD = { easy: 2, mid: 3, hard: 5 }[lv]
    deadline = performance.now() + (lv === 'hard' ? 1600 : 1000)
    const root = legal.slice()
    let best = root[0]
    for (let d = 1; d <= maxD; d++) {
      try {
        let bv = -1e9, bm = best
        // 上一層最好的先算（剪枝比較多）
        root.sort((x, y) => (x === best ? -1 : y === best ? 1 : 0))
        for (const m of root) {
          let v = -negamax(doMove(b, m), 1, d - 1, -1e9, -bv)
          if (lv === 'easy') v += Math.random() * 60
          if (v > bv) { bv = v; bm = m }
        }
        best = bm
      } catch (e) { if (!(e instanceof TimeUp)) throw e; break }
    }
    // 先把要動的棋拿起來閃一下，再走過去
    hm = { f: best.f, t: best.t, pick: true }; render()
    setTimeout(() => {
      if (!ctx.alive() || over) return
      hist.push(b)
      b = doMove(b, best); last = best
      hm = { f: best.f, t: best.t }
      herNote = `她的${NAME[b[best.t]] || '棋'}：虛線→黃框` + (best.cap ? `（吃你的${NAME[best.cap]}）` : '')
      herDone(best)
    }, MV.pick)
  }
  function herDone(best) {
    if (best.cap && VAL[best.cap.toLowerCase()] >= 400) ctx.react(`妳吃掉了他的${NAME[best.cap]}`, '', ['你的' + NAME[best.cap] + '，我收下了。', '吃掉。', '沒看到吧？'])
    after(1)
  }
  function undo() {
    if (over || turn !== 1 || hist.length < 2) return
    hist.pop(); b = hist.pop(); last = null; sel = -1; hm = null; herNote = ''
    legal = legalMoves(b, 1); render()
    ctx.react('他要悔棋，妳答應了', '', ['悔棋？……好啦，一次。', '真是的，下次不准。'])
  }
  function end(res, mate) {
    over = true; render()
    ctx.finish(res, `象棋${mate ? '將死' : '困斃'}，${res === 'win' ? ctx.owner + '贏' : '妳贏'}，${Math.ceil(hist.length / 2)}回合`)
    const a = document.createElement('button'); a.type = 'button'; a.className = 'gm-btn pri'; a.textContent = '再一局'
    a.addEventListener('click', () => { ctx.again(); reset() }); btns.appendChild(a)
  }
  reset()
  ctx.status = () => `下到第${Math.ceil(hist.length / 2)}回合，子力 ${evalB(b, 1) > 150 ? '他領先' : evalB(b, 1) < -150 ? '妳領先' : '差不多'}`
  ctx.say('要跟我下象棋', '', 'start')
  return () => window.removeEventListener('resize', size)
}
