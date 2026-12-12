// 📈 生活紀錄（lifelog.py）：✅ 習慣打卡、😴 睡眠紀錄、📈 每週報告。☰ → 生活 那一區。
import { esc, makeSheet, openSheet, api, addButton, toast } from '/panels.js'

const css = document.createElement('style')
css.textContent = `
.ll-hb{display:flex;align-items:center;gap:10px;padding:10px 4px;border-bottom:1px solid rgba(255,255,255,.06)}
.ll-hb .ck{width:40px;height:40px;border-radius:12px;border:1px solid rgba(255,255,255,.25);background:rgba(255,255,255,.06);font-size:20px;flex:none}
.ll-hb .ck.on{background:rgba(80,200,140,.45);border-color:rgba(120,230,170,.8)}
.ll-hb .n{flex:1;min-width:0}
.ll-hb .n b{color:#fff;font-size:15px}
.ll-dots{display:flex;gap:3px;margin-top:4px}
.ll-dots i{width:9px;height:9px;border-radius:3px;background:rgba(255,255,255,.12)}
.ll-dots i.on{background:#5fd39a}
.ll-bars{display:flex;align-items:flex-end;gap:6px;height:110px;margin:8px 0 4px}
.ll-bars .c{flex:1;display:flex;flex-direction:column;align-items:center;gap:3px;font-size:10px;color:#8ea7c7}
.ll-bars .b{width:100%;border-radius:6px 6px 2px 2px;background:linear-gradient(180deg,#8fb7ff,#5f7fd8)}
.ll-bars .b.short{background:linear-gradient(180deg,#ffb27a,#e46a6a)}
.ll-pre{white-space:pre-wrap;font-size:14px;line-height:1.6;color:#e8f0ff}
`
document.head.appendChild(css)

const H = makeSheet('習慣打卡')
const S = makeSheet('睡眠紀錄')
const R = makeSheet('每週報告')
let data = null

async function load() {
  data = await api('/api/lifelog')
  return data
}
async function post(body) {
  data = await api('/api/lifelog', { method: 'POST', body: JSON.stringify(body) })
  if (data.msg) toast(data.msg)
  return data
}
const hrs = (m) => (m / 60).toFixed(1)

// ---------------- ✅ 習慣打卡 ----------------
function renderHabits() {
  const hv = data.habits || []
  const done = hv.filter((x) => x.today).length
  H.sub.textContent = hv.length ? `今天 ${done}/${hv.length}` : '想養成什麼習慣？'
  let h = ''
  if (!hv.length) h += '<div class="ks-card ks-hint">新增一個想每天做的事（喝水、運動、背單字…），每天點一下打卡。連續天數會累積，斷掉她會鼓勵你。<br>Discord 也可以：<code>!打卡 運動</code></div>'
  h += '<div class="ks-card">'
  for (const x of hv) {
    const dots = x.last14.map((on) => `<i class="${on ? 'on' : ''}"></i>`).join('')
    h += `<div class="ll-hb"><button class="ck ${x.today ? 'on' : ''}" data-id="${esc(x.id)}" type="button" aria-pressed="${x.today}" aria-label="${esc(x.name)} 今天${x.today ? '已打卡，點一下取消' : '打卡'}">${esc(x.emoji)}</button>
      <div class="n"><b>${esc(x.name)}</b><div class="ks-hint">連續 ${x.streak} 天・最長 ${x.best} 天</div><div class="ll-dots" aria-hidden="true">${dots}</div></div>
      <button class="pn-x" data-del="${esc(x.id)}" type="button" aria-label="刪除 ${esc(x.name)}">✕</button></div>`
  }
  h += `<div class="ks-row" style="margin-top:10px"><input class="pn-in" id="ll-emo" maxlength="4" placeholder="🏃" style="width:56px;text-align:center">
    <input class="pn-in" id="ll-name" maxlength="16" placeholder="新增習慣（例：運動）" style="flex:1"><button class="ks-btn" id="ll-add" type="button">新增</button></div></div>
    <div class="ks-hint">點圖示就是打卡（再點一次取消）。晚上 21:30 還沒打的她會提醒一次（Render 的 <code>HABIT_REMIND</code> 可以改時間）。</div>`
  H.body.innerHTML = h
  H.body.querySelectorAll('.ck').forEach((b) => b.addEventListener('click', async () => {
    const on = b.classList.contains('on')
    try { await post({ op: on ? 'uncheck' : 'check', id: b.dataset.id }); renderHabits(); if (!on) toast('打卡！') } catch (e) { toast(e.message) }
  }))
  H.body.querySelectorAll('[data-del]').forEach((b) => b.addEventListener('click', async () => {
    const x = hv.find((y) => y.id === b.dataset.del)
    if (!confirmLike(b, `再點一次刪除「${x?.name}」`)) return
    try { await post({ op: 'del', id: b.dataset.del }); renderHabits() } catch (e) { toast(e.message) }
  }))
  const add = async () => {
    const name = H.body.querySelector('#ll-name').value.trim()
    if (!name) return
    try { await post({ op: 'add', name, emoji: H.body.querySelector('#ll-emo').value.trim() }); renderHabits() } catch (e) { toast(e.message) }
  }
  H.body.querySelector('#ll-add').addEventListener('click', add)
  H.body.querySelector('#ll-name').addEventListener('keydown', (e) => { if (e.key === 'Enter') add() })
}
// 不用跳出視窗的「再點一次確認」
function confirmLike(btn, tip) {
  if (btn.dataset.armed) return true
  btn.dataset.armed = '1'
  btn.textContent = '刪?'
  toast(tip)
  setTimeout(() => { delete btn.dataset.armed; btn.textContent = '✕' }, 3000)
  return false
}

// ---------------- 😴 睡眠紀錄 ----------------
function renderSleep() {
  const sl = data.sleep || {}
  const ns = sl.nights || []
  S.sub.textContent = sl.n ? `最近 ${sl.n} 晚：平均 ${sl.avg_bed} 睡、${hrs(sl.avg_min)} 小時` : '自動推算你幾點睡、幾點起'
  let h = ''
  if (!ns.length) {
    h += '<div class="ks-card ks-hint">還沒有紀錄。她會從「你最後一次找她／開網頁／用電腦」到「早上第一次」推算。用幾天就會出現。</div>'
  } else {
    const max = Math.max(9 * 60, ...ns.map((n) => n.min))
    h += '<div class="ks-card"><b style="color:#fff">每晚睡幾小時</b><div class="ll-bars">'
    for (const n of ns.slice(-14)) {
      h += `<div class="c"><span>${hrs(n.min)}</span><div class="b ${n.min < 360 ? 'short' : ''}" style="height:${Math.max(6, Math.round(n.min / max * 80))}px"></div><span>${esc(n.day.slice(5))}</span></div>`
    }
    h += `</div><div class="ks-hint">橘色＝睡不到 6 小時。平均 ${esc(sl.avg_bed)} 睡、${esc(sl.avg_wake)} 起。</div></div><div class="ks-card">`
    for (const n of [...ns].reverse()) {
      h += `<div class="pn-li"><span class="n">${esc(n.day.slice(5))}　${esc(n.bed)} → ${esc(n.wake)}　<b style="color:#fff">${hrs(n.min)}h</b>${n.fixed ? ' <small class="ks-hint">手動</small>' : ''}</span>
        <button class="pn-x" data-fix="${esc(n.day)}" data-bed="${esc(n.bed)}" data-wake="${esc(n.wake)}" type="button" aria-label="修改 ${esc(n.day)}">✏️</button></div>`
    }
    h += '</div>'
  }
  h += `<div class="ks-card"><b style="color:#fff">手動補一晚／修改</b>
    <div class="ks-row" style="margin-top:6px"><span class="ks-hint" style="width:3em">哪天</span><input class="pn-in" id="sl-day" type="date" style="flex:1"></div>
    <div class="ks-row" style="margin-top:6px"><span class="ks-hint" style="width:3em">睡</span><input class="pn-in" id="sl-bed" type="time" value="23:30" style="flex:1"><span class="ks-hint">起</span><input class="pn-in" id="sl-wake" type="time" value="07:30" style="flex:1"></div>
    <div class="ks-row" style="margin-top:6px"><button class="ks-btn" id="sl-save" type="button">存</button><button class="ks-btn ghost" id="sl-del" type="button">刪掉這天</button></div>
    <div class="ks-hint" style="margin-top:6px">她只看得到你跟她聊天、開這個網頁、用電腦版的時間。關掉網頁後還在滑別的 App，她會算成比較早睡，可以在這裡改。</div></div>`
  S.body.innerHTML = h
  const $ = (q) => S.body.querySelector(q)
  const today = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10)
  $('#sl-day').value = today
  S.body.querySelectorAll('[data-fix]').forEach((b) => b.addEventListener('click', () => {
    $('#sl-day').value = b.dataset.fix; $('#sl-bed').value = b.dataset.bed; $('#sl-wake').value = b.dataset.wake
    $('#sl-bed').focus()
  }))
  $('#sl-save').addEventListener('click', async () => {
    try { await post({ op: 'sleep_fix', day: $('#sl-day').value, bed: $('#sl-bed').value, wake: $('#sl-wake').value }); renderSleep(); toast('存好了') } catch (e) { toast(e.message) }
  })
  $('#sl-del').addEventListener('click', async () => {
    try { await post({ op: 'sleep_del', day: $('#sl-day').value }); renderSleep() } catch (e) { toast(e.message) }
  })
}

// ---------------- 📈 每週報告 ----------------
function renderReport(preview) {
  const w = data.week
  R.sub.textContent = `${w.from.slice(5)} ～ ${w.to.slice(5)}（最近 7 天）`
  let h = `<div class="ks-card"><div class="ks-row"><div><div class="ks-hint">讀書＋專注</div><div class="ks-big">${hrs(w.total_min)} h</div></div><span class="ks-sp"></span>
    <div><div class="ks-hint">平均睡眠</div><div class="ks-big">${w.sleep.n ? hrs(w.sleep.avg_min) + ' h' : '—'}</div></div><span class="ks-sp"></span>
    <div><div class="ks-hint">習慣達成</div><div class="ks-big">${w.habits.length ? Math.round(w.habits.reduce((a, x) => a + x.days, 0) / (w.habits.length * 7) * 100) + '%' : '—'}</div></div></div>
    <div class="ks-hint" style="margin-top:6px">手機番茄鐘 ${w.study.pomos} 個（${w.study.min} 分）・電腦專注 ${w.desk.n} 段（${w.desk.min} 分）${w.sleep.n ? `・平均 ${esc(w.sleep.avg_bed)} 睡` : ''}</div></div>`
  if (preview) h += `<div class="ks-card"><div class="ll-pre">${esc(preview)}</div></div>`
  h += '<button class="ks-btn" id="rp-go" type="button" style="width:100%">請她看這週、寫評語</button><div class="ks-hint" style="margin:6px 0 12px">每週一早上 9 點後她也會自動傳上週的報告到 Discord（Render 加 <code>WEEKLY_REPORT=0</code> 可以關）。</div>'
  for (const r of data.reports || []) h += `<details class="ks-card"><summary>${esc(r.from.slice(5))} ～ ${esc(r.to.slice(5))}</summary><div class="ll-pre" style="margin-top:8px">${esc(r.text)}</div></details>`
  R.body.innerHTML = h
  R.body.querySelector('#rp-go').addEventListener('click', async (e) => {
    e.target.disabled = true
    e.target.textContent = '她在看…'
    try { const d = await post({ op: 'report' }); renderReport(d.preview) } catch (err) { toast(err.message); e.target.disabled = false }
  })
}

function opener(sheet, render) {
  return async () => {
    if (!openSheet(sheet)) return
    sheet.body.innerHTML = '<div class="ks-hint">讀取中…</div>'
    try { await load(); render() } catch (e) { sheet.body.innerHTML = `<div class="ks-card ks-hint">${esc(e.message)}</div>` }
  }
}
addButton('✅', '習慣打卡', opener(H, renderHabits))
addButton('😴', '睡眠紀錄', opener(S, renderSleep))
addButton('📈', '每週報告', opener(R, () => renderReport('')))
