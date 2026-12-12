// 🗺️ 文字冒險：她說故事、也一起冒險。每段給 3 個選項，也可以自己打想做什麼。大約 10 段到結局。
// 進度存在這支手機，關掉下次可以接著玩。結局會記進聊天紀錄和記憶星圖，她之後會提。
const KEY = 'story_save'
const MAX_TURNS = 10
const THEMES = ['海底古城探險', '奇幻異世界', '校園怪談', '太空站漂流', '古代江湖', '偵探推理', '末日生存', '甜點王國']
const MOODS = ['傲娇', '害羞', '得意', '惊讶', '委屈', '好奇', '心动', '生气', '撒娇']
const css = `
.st-text{font-size:16px;line-height:1.75;white-space:pre-wrap;padding:4px 2px 8px}
.st-title{font-size:13px;color:var(--text-3);margin:2px 2px 4px;letter-spacing:1px}
.st-ch{display:flex;flex-direction:column;gap:8px;margin-top:6px}
.st-ch button{min-height:46px;text-align:left;padding:10px 14px;border-radius:14px;border:1px solid var(--border);background:var(--surface-2);color:var(--text);font-size:15px;line-height:1.4}
.st-ch button:active{background:var(--surface-3)}
.st-themes{display:flex;flex-wrap:wrap;gap:8px;justify-content:center;margin:10px 0}
.st-themes button{min-height:40px;padding:0 14px;border-radius:999px;border:1px solid var(--border);background:var(--surface-2);color:var(--text);font-size:14px}
.st-bar{display:flex;gap:4px;margin:4px 2px 8px}.st-bar i{flex:1;height:4px;border-radius:2px;background:var(--surface-3)}.st-bar i.on{background:var(--pink)}
.st-end{text-align:center;font-size:22px;font-weight:800;margin:10px 0}
`

export default async function start(ctx, ld) {
  const st = document.createElement('style'); st.textContent = css; ctx.root.appendChild(st)
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  let s = null          // { theme, turn, summary, last, scene, history:[] }
  let busy = false
  let readAloud = localStorage.getItem('story_read') === '1'
  const save = () => { if (s) localStorage.setItem(KEY, JSON.stringify(s)); else localStorage.removeItem(KEY) }

  function menu() {
    ctx.again()
    let saved = null
    try { saved = JSON.parse(localStorage.getItem(KEY) || 'null') } catch {}
    ui.innerHTML = `<div class="gm-big">要去哪裡冒險？</div>
      ${saved?.scene ? `<div class="gm-btns"><button type="button" class="gm-btn pri" id="st-cont">接著玩「${ctx.esc(saved.theme)}」（第 ${saved.turn} 段）</button></div>` : ''}
      <div class="st-themes" id="st-th"></div>
      <div class="gm-input"><input id="st-own" type="text" placeholder="或自己打一個主題" enterkeyhint="go" maxlength="30"><button type="button" class="gm-btn" id="st-go">出發</button></div>
      <div class="gm-btns"><button type="button" class="gm-btn" id="st-read"></button></div>`
    const th = ui.querySelector('#st-th')
    for (const t of [...THEMES].sort(() => Math.random() - 0.5).slice(0, 6).concat(['隨便妳決定'])) {
      const b = document.createElement('button'); b.type = 'button'; b.textContent = t
      b.addEventListener('click', () => begin(t === '隨便妳決定' ? '' : t)); th.appendChild(b)
    }
    ui.querySelector('#st-go').addEventListener('click', () => { const v = ui.querySelector('#st-own').value.trim(); if (v) begin(v) })
    ui.querySelector('#st-cont')?.addEventListener('click', () => { s = saved; show(); ctx.line(ctx.pick(['你終於回來了，我們剛剛走到這裡。', '繼續吧，別再丟下我跑掉。'])) })
    const rb = ui.querySelector('#st-read')
    const syncR = () => { rb.textContent = readAloud ? '🔊 她會唸故事（點一下關掉）' : '🔇 故事不唸出來（點一下打開）' }
    syncR()
    rb.addEventListener('click', () => { readAloud = !readAloud; localStorage.setItem('story_read', readAloud ? '1' : '0'); syncR() })
  }

  async function begin(theme) {
    s = { theme: theme || '', turn: 1, summary: '', last: '', scene: null, history: [] }
    const L = ctx.loading('她在想故事…')
    const ok = await turn('')
    L.done()
    if (!ok) { s = null; menu() }
  }

  async function turn(choice) {
    if (busy) return false
    busy = true
    let j = null
    try {
      j = await ctx.ai('story', { theme: s.theme, summary: s.summary, last: s.last, choice, turn: s.turn }, 45000)
    } catch {}
    busy = false
    if (!ctx.alive()) return false
    if (!j) { ctx.toast?.('她卡住了（網路或 AI 額度），再按一次試試'); return false }
    if (!s.theme) s.theme = j.title || '冒險'
    if (choice) s.history.push(`→ ${choice}`)
    s.scene = j
    s.summary = j.summary || s.summary
    s.last = j.text
    save()
    show(true)
    return true
  }

  function show(fresh) {
    const j = s.scene
    const bar = Array.from({ length: MAX_TURNS }, (_, i) => `<i class="${i < s.turn ? 'on' : ''}"></i>`).join('')
    ui.innerHTML = `<div class="st-bar">${bar}</div>
      <div class="st-title">第 ${s.turn} 段${j.title ? '・' + ctx.esc(j.title) : ''}</div>
      <div class="st-text"></div><div id="st-act"></div>`
    ui.querySelector('.st-text').textContent = j.text
    ctx.root.parentElement?.scrollTo?.({ top: 0 })
    if (MOODS.includes(j.mood)) window.whale?.act?.([`【情緒|${j.mood}】`])
    if (fresh) {
      if (readAloud) ctx.line(j.text.slice(0, 220))
      else ctx.line(j.title ? `「${j.title}」……你要怎麼做？` : '你要怎麼做？')
    }
    const act = ui.querySelector('#st-act')
    if (j.end) {
      const good = j.end === 'good'
      act.innerHTML = `<div class="st-end">${good ? '🌟 好結局' : '💀 壞結局'}</div><div class="gm-btns"><button type="button" class="gm-btn pri">再冒險一次</button></div>`
      act.querySelector('button').addEventListener('click', () => { s = null; save(); menu() })
      const detail = `「${s.theme}」${good ? '好結局' : '壞結局'}：${(s.summary || j.text).slice(0, 80)}`
      const theme = s.theme
      s = null; save()
      ctx.finish('end', detail, `跟${ctx.owner}的文字冒險「${theme}」走到${good ? '好' : '壞'}結局`, good ? ['……還不錯嘛，跟你一起。'] : ['都是你亂選，害我們。'])
      return
    }
    const ch = document.createElement('div'); ch.className = 'st-ch'
    for (const c of j.choices || []) {
      const b = document.createElement('button'); b.type = 'button'; b.textContent = c
      b.addEventListener('click', () => go(c)); ch.appendChild(b)
    }
    act.appendChild(ch)
    const own = document.createElement('div'); own.className = 'gm-input'
    own.innerHTML = '<input type="text" placeholder="或自己打要做什麼" enterkeyhint="go" maxlength="60"><button type="button" class="gm-btn">做</button>'
    const inp = own.querySelector('input')
    own.querySelector('button').addEventListener('click', () => { if (inp.value.trim()) go(inp.value.trim()) })
    inp.addEventListener('keydown', (e) => { if (e.key === 'Enter' && inp.value.trim()) go(inp.value.trim()) })
    act.appendChild(own)
  }

  async function go(choice) {
    if (busy) return
    const act = ui.querySelector('#st-act')
    act.innerHTML = `<div class="gm-big" style="font-size:16px">你選了「${ctx.esc(choice)}」<br><span class="gm-think">…</span></div>`
    s.turn += 1
    const ok = await turn(choice)
    if (!ok && ctx.alive() && s) { s.turn -= 1; show(false) }
  }

  menu()
  ctx.line(ctx.pick(['要跟我去冒險？好啊，你跟緊我。', '選一個地方，我帶你去。', '冒險可以，不准丟下我。']))
}
