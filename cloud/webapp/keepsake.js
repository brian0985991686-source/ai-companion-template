// 📒 理財小本本、📔 回憶相簿、📱 桌面小工具：三個面板。由 extras.js 最後一行載入。
// 只用 window.whale 的 apiHeaders / showSubtitle；按鈕放進 #topbar .top-actions，ui.js 會整理成 ☰ 選單的一列。
const W = window.whale
const bar = document.querySelector('#topbar .top-actions')

const css = document.createElement('style')
css.textContent = `
.ks-sheet{position:fixed;left:10px;right:10px;top:calc(env(safe-area-inset-top) + 64px);bottom:calc(env(safe-area-inset-bottom) + 90px);z-index:55;padding:14px;border-radius:18px;color:#dbe8ff;display:flex;flex-direction:column}
.ks-sheet.hidden{display:none}
.ks-head{display:flex;align-items:center;justify-content:space-between;gap:8px}
.ks-head b{font-size:17px;color:#fff}
.ks-head small{color:#8ea7c7;font-size:12px}
.ks-body{flex:1;overflow:auto;margin-top:10px;-webkit-overflow-scrolling:touch}
.ks-close{background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.18);color:#fff;border-radius:999px;width:32px;height:32px;flex:none}
.ks-card{padding:12px;margin-bottom:10px;border-radius:14px;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.08)}
.ks-btn{padding:9px 12px;border-radius:12px;border:1px solid rgba(120,180,255,.35);background:rgba(60,120,220,.35);color:#fff;font-size:14px}
.ks-btn.ghost{background:rgba(255,255,255,.08);border-color:rgba(255,255,255,.18)}
.ks-btn:disabled{opacity:.5}
.ks-hint{color:#8ea7c7;font-size:12px;line-height:1.5}
.ks-big{font-size:28px;font-weight:700;color:#fff}
.ks-row{display:flex;align-items:center;gap:8px}
.ks-sp{flex:1}
.ks-bar{height:8px;border-radius:4px;background:linear-gradient(90deg,#ff9ec8,#8fb8ff);margin-top:3px}
.ks-cat{margin:8px 0}
.ks-cat .ks-row{font-size:13px}
.ks-day{font-size:12px;color:#8ea7c7;margin:12px 2px 4px}
.ks-item{display:flex;align-items:center;gap:8px;padding:7px 2px;border-bottom:1px solid rgba(255,255,255,.06);font-size:14px}
.ks-item .n{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.ks-item .a{font-variant-numeric:tabular-nums;color:#fff}
.ks-item .a.in{color:#9be3b0}
.ks-x{background:none;border:none;color:#6f8bb0;font-size:15px;padding:2px 6px}
.ks-add{display:grid;grid-template-columns:1fr 1.4fr 1fr auto;gap:6px;margin-top:8px}
.ks-add input,.ks-add select{min-width:0;padding:8px;border-radius:10px;border:1px solid rgba(255,255,255,.18);background:rgba(0,0,0,.25);color:#fff;font-size:14px}
.ks-q{display:block;quotes:none;color:#ffd6ea;font-size:15px;line-height:1.5;margin:6px 0}
.ks-quote{border-left:3px solid #ff9ec8;padding:2px 8px;margin:6px 0;font-size:14px;line-height:1.45}
.ks-quote small{color:#8ea7c7}
.ks-chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:6px}
.ks-chip{font-size:12px;padding:3px 8px;border-radius:999px;background:rgba(255,255,255,.09)}
.ks-pics{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;margin-top:8px}
.ks-pics figure{margin:0}
.ks-pics img{width:100%;aspect-ratio:1;object-fit:cover;border-radius:10px;display:block}
.ks-pics figcaption{font-size:10px;color:#8ea7c7;margin-top:2px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.ks-wprev{border-radius:18px;padding:14px;background:linear-gradient(135deg,#1b2a4a,#3a2a55);color:#fff}
.ks-wprev .g{color:#ffd6ea;margin:8px 0;font-size:15px}
.ks-steps{margin:8px 0 0 0;padding-left:20px;font-size:14px;line-height:1.6}
.ks-steps li{margin-bottom:6px}
`
document.head.appendChild(css)

const esc = (t) => String(t ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))
const money = (n) => Number(n || 0).toLocaleString('en-US')
const sheets = []

function makeSheet(title) {
  const el = document.createElement('div')
  el.className = 'ks-sheet glass hidden'
  el.innerHTML = `<div class="ks-head"><div><b>${esc(title)}</b><br><small class="ks-sub"></small></div>
    <button class="ks-close" type="button" aria-label="關閉">✕</button></div><div class="ks-body"></div>`
  document.body.appendChild(el)
  el.querySelector('.ks-close').addEventListener('click', () => el.classList.add('hidden'))
  sheets.push(el)
  return { el, sub: el.querySelector('.ks-sub'), body: el.querySelector('.ks-body') }
}
function toggle(s) {
  document.querySelectorAll('.wx-sheet, .lf-sheet, .nw-sheet').forEach((x) => x.classList.add('hidden'))
  for (const x of sheets) if (x !== s.el) x.classList.add('hidden')
  if (!s.el.classList.contains('hidden')) { s.el.classList.add('hidden'); return false }
  s.el.classList.remove('hidden')
  s.body.innerHTML = '<div class="ks-hint">讀取中…</div>'
  return true
}
async function api(path, opt = {}) {
  const r = await fetch(path, { credentials: 'same-origin', headers: W.apiHeaders({ 'Content-Type': 'application/json' }), ...opt })
  const j = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(j.error || ('HTTP ' + r.status))
  return j
}
function addButton(icon, title, fn) {
  const b = document.createElement('button')
  b.className = 'icon-btn'
  b.textContent = icon
  b.title = title
  b.setAttribute('aria-label', title)
  b.addEventListener('click', fn)
  bar?.appendChild(b)
}

// ---------------- 📒 理財小本本 ----------------
const L = makeSheet('理財小本本')
let ledgerMonth = null

function renderLedger(s) {
  ledgerMonth = s.month
  const [y, m] = s.month.split('-')
  const idx = s.months.indexOf(s.month)
  L.sub.textContent = `今天花了 ${money(s.today)} 元・跟她說「今天花了 120 吃飯」就會記`
  const max = Math.max(1, ...s.by.map((x) => x.amt))
  let h = `<div class="ks-card">
    <div class="ks-row"><button class="ks-btn ghost" data-mv="-1" ${idx <= 0 ? 'disabled' : ''}>‹</button>
      <div class="ks-sp" style="text-align:center">${+y} 年 ${+m} 月</div>
      <button class="ks-btn ghost" data-mv="1" ${idx >= s.months.length - 1 ? 'disabled' : ''}>›</button></div>
    <div style="margin-top:10px" class="ks-hint">這個月花了</div>
    <div class="ks-big">${money(s.out)} <small style="font-size:14px">元</small></div>
    ${s.in ? `<div class="ks-hint">收入 ${money(s.in)} 元・結餘 ${money(s.in - s.out)} 元</div>` : ''}
    ${s.top_day ? `<div class="ks-hint">花最多的一天：${esc(s.top_day[0].slice(5).replace('-', '/'))}（${money(s.top_day[1])} 元）</div>` : ''}
    ${s.by.map((x) => `<div class="ks-cat"><div class="ks-row"><span>${x.emoji} ${esc(x.cat)}</span><span class="ks-sp"></span><span>${money(x.amt)}・${Math.round(x.amt * 100 / Math.max(1, s.out))}%</span></div>
      <div class="ks-bar" style="width:${Math.max(3, x.amt * 100 / max)}%"></div></div>`).join('')}
    <div class="ks-row" style="margin-top:10px;gap:6px">
      <button class="ks-btn ghost" id="ks-xlsx" ${s.rows.length ? '' : 'disabled'}>⬇️ 下載 Excel</button>
      <button class="ks-btn ghost" id="ks-report" ${s.rows.length ? '' : 'disabled'}>📨 傳月報給我</button></div>
    <div class="ks-hint" style="margin-top:6px">每月 1 號早上 10 點後，她會自動私訊上個月的月報＋Excel。</div>
  </div>
  <div class="ks-card"><div class="ks-hint">手動記一筆</div>
    <div class="ks-add"><input id="ks-amt" type="number" inputmode="numeric" placeholder="金額">
      <input id="ks-note" placeholder="買了什麼">
      <select id="ks-cat">${s.cats.map((c) => `<option>${esc(c)}</option>`).join('')}</select>
      <button class="ks-btn" id="ks-addbtn">記</button></div></div>`
  if (!s.rows.length) h += '<div class="ks-hint">這個月還沒有紀錄。聊天時說「午餐 85」「昨天買衣服 890」「領薪水 32000」她就會記；說錯了講「剛剛那筆記錯了」。</div>'
  let day = ''
  for (const x of s.rows) {
    if (x.day !== day) { day = x.day; h += `<div class="ks-day">${esc(day.slice(5).replace('-', '/'))}</div>` }
    h += `<div class="ks-item"><span>${x.kind === 'in' ? '💰' : ({ 飲食: '🍚', 交通: '🚌', 娛樂: '🎮', 購物: '🛍️', 生活: '🏠', 學習: '📚', 醫療: '💊', 人情: '🎁' }[x.cat] || '📦')}</span>
      <span class="n">${esc(x.note)}</span><span class="a ${x.kind === 'in' ? 'in' : ''}">${x.kind === 'in' ? '+' : ''}${money(x.amt)}</span>
      <button class="ks-x" data-del="${esc(x.id)}" aria-label="刪除">✕</button></div>`
  }
  L.body.innerHTML = h
  L.body.querySelectorAll('[data-mv]').forEach((b) => b.addEventListener('click', () => {
    const t = s.months[idx + Number(b.dataset.mv)]
    if (t) loadLedger(t)
  }))
  L.body.querySelectorAll('[data-del]').forEach((b) => b.addEventListener('click', async () => {
    b.disabled = true
    try { renderLedger(await api('/api/ledger', { method: 'POST', body: JSON.stringify({ op: 'del', id: b.dataset.del, month: ledgerMonth }) })) } catch (e) { W.showSubtitle?.('刪不掉：' + e.message); b.disabled = false }
  }))
  L.body.querySelector('#ks-xlsx').addEventListener('click', async (ev) => {
    const b = ev.currentTarget
    b.disabled = true
    try {
      const r = await fetch('/api/ledger/export?month=' + encodeURIComponent(s.month), { credentials: 'same-origin', headers: W.apiHeaders({}) })
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || ('HTTP ' + r.status))
      const url = URL.createObjectURL(await r.blob())
      const a = document.createElement('a')
      a.href = url
      a.download = `蔚的小本本_${+y}年${+m}月.xlsx`
      document.body.appendChild(a)
      a.click()
      a.remove()
      setTimeout(() => URL.revokeObjectURL(url), 30000)
    } catch (e) { W.showSubtitle?.('下載不了：' + e.message) }
    b.disabled = false
  })
  L.body.querySelector('#ks-report').addEventListener('click', async (ev) => {
    const b = ev.currentTarget
    b.disabled = true
    b.textContent = '傳送中…'
    try {
      const r = await api('/api/ledger', { method: 'POST', body: JSON.stringify({ op: 'report', month: s.month }) })
      W.showSubtitle?.(r.reported ? `${+m} 月月報和 Excel 傳到 Discord 了` : '月報傳了，但 Excel 沒傳出去，可以按「下載 Excel」')
    } catch (e) { W.showSubtitle?.('傳不出去：' + e.message) }
    b.disabled = false
    b.textContent = '📨 傳月報給我'
  })
  L.body.querySelector('#ks-addbtn').addEventListener('click', async () => {
    const amt = L.body.querySelector('#ks-amt').value
    if (!(Number(amt) > 0)) return
    try {
      renderLedger(await api('/api/ledger', { method: 'POST', body: JSON.stringify({ op: 'add', amt, note: L.body.querySelector('#ks-note').value, cat: L.body.querySelector('#ks-cat').value, month: ledgerMonth }) }))
    } catch (e) { W.showSubtitle?.('記不起來：' + e.message) }
  })
}
async function loadLedger(month) {
  try { renderLedger(await api('/api/ledger' + (month ? '?month=' + encodeURIComponent(month) : ''))) } catch (e) { L.body.innerHTML = `<div class="ks-hint">讀不到：${esc(e.message)}</div>` }
}

// ---------------- 📔 回憶相簿 ----------------
const A = makeSheet('回憶相簿')

function weekCard(w, isPreview) {
  const range = `${w.week.slice(5).replace('-', '/')}～${w.end.slice(5).replace('-', '/')}`
  const games = (w.games || []).map((g) => `<span class="ks-chip">🎮 ${esc(g.name)} ${g.n} 局${g.win || g.lose ? `（你贏 ${g.win}・她贏 ${g.lose}）` : ''}</span>`).join('')
  const facts = [
    w.msgs ? `<span class="ks-chip">💬 聊了 ${w.talk_days} 天・你講了 ${w.msgs} 句</span>` : '',
    w.spent && w.spent.out ? `<span class="ks-chip">📒 花了 ${money(w.spent.out)} 元</span>` : '',
    w.pics ? `<span class="ks-chip">📸 ${w.pics} 張自拍</span>` : '',
  ].join('')
  return `<div class="ks-card">
    <div class="ks-hint">${isPreview ? '這週（到目前為止）' : range}</div>
    <div style="font-size:17px;color:#fff;margin-top:2px">${esc(w.title)}</div>
    ${w.recap ? `<q class="ks-q">${esc(w.recap)}</q>` : ''}
    ${(w.quotes || []).map((q) => `<div class="ks-quote">「${esc(q.text)}」<br><small>── ${q.who === '他' ? '你' : '她'}</small></div>`).join('')}
    <div class="ks-chips">${games}${facts}</div>
    ${w.pics ? `<div class="ks-pics" data-week="${esc(w.week)}"><div class="ks-hint">照片讀取中…</div></div>` : ''}
  </div>`
}
async function loadPics(box) {
  try {
    const j = await api('/api/album/pics?week=' + encodeURIComponent(box.dataset.week))
    box.innerHTML = j.pics.map((p) => `<figure><img src="${p.src}" alt="${esc(p.cap)}" loading="lazy"><figcaption>${esc(p.day.slice(5).replace('-', '/'))} ${esc(p.cap)}</figcaption></figure>`).join('') || '<div class="ks-hint">照片已經清掉了（只留 12 週）</div>'
  } catch (e) { box.innerHTML = '' }
}
function renderAlbum(s) {
  A.sub.textContent = `每週一早上她會整理上一週，也會跟你說一聲`
  let h = ''
  if (s.preview) h += weekCard(s.preview, true)
  else h += `<div class="ks-card"><div class="ks-hint">這週到目前為止收了 ${s.current_pics} 張自拍。想先看看這週的樣子？（她會讀這週的聊天挑名句，花一次 AI）</div>
    <button class="ks-btn" id="ks-prev" style="margin-top:8px">📔 先整理這週看看</button></div>`
  h += s.weeks.length ? s.weeks.map((w) => weekCard(w, false)).join('') : '<div class="ks-hint">還沒有整理好的週。下週一早上 10 點後就會有第一本。一起玩的遊戲、她傳的自拍會自動收進來。</div>'
  A.body.innerHTML = h
  A.body.querySelectorAll('.ks-pics[data-week]').forEach(loadPics)
  A.body.querySelector('#ks-prev')?.addEventListener('click', async (ev) => {
    const b = ev.currentTarget
    b.disabled = true
    b.textContent = '她在翻這週的聊天…（10～40 秒）'
    try { renderAlbum(await api('/api/album', { method: 'POST', body: JSON.stringify({ op: 'preview' }) })) } catch (e) { W.showSubtitle?.('整理失敗：' + e.message); b.disabled = false; b.textContent = '📔 先整理這週看看' }
  })
}

// ---------------- 📱 桌面小工具 ----------------
const G = makeSheet('手機桌面小工具')
let widgetScript = ''

function renderWidget(j) {
  widgetScript = j.script
  const d = j.data
  G.sub.textContent = '不用打開網頁，主畫面和鎖定畫面就看得到課表和她在哪'
  G.body.innerHTML = `
    <div class="ks-wprev"><b>${esc(d.emoji)} ${esc(d.name)}</b>${d.unread ? ' 💬' : ''}
      <div class="ks-hint" style="color:#b9cbe6">📍 ${esc(d.place || d.where || '家裡')}${d.doing ? '・' + esc(d.doing) : ''}</div>
      ${d.period ? `<div class="g"><i class="pdot"></i>${esc(d.period.short || d.period.text)}</div>` : ''}
      ${d.class_now ? `<div style="font-size:13px">現在：${esc(d.class_now.what)} ${esc(d.class_now.where || '')} →${esc(d.class_now.end)}</div>` : d.class_next ? `<div style="font-size:13px">下一堂：${esc(d.class_next.hm)} ${esc(d.class_next.what)} ${esc(d.class_next.where || '')}</div>` : ''}
      <div style="font-size:13px">${d.next ? (d.next.alarm ? '⏰ ' : '📅 ') + esc(d.next.when + ' ' + d.next.title) : '沒有待辦'}</div>
      ${d.spent_today != null ? `<div class="ks-hint" style="color:#b9cbe6">📒 今天花了 ${money(d.spent_today)} 元</div>` : ''}</div>
    <div class="ks-hint" style="margin:6px 2px 10px">↑ 小工具上大概長這樣（每 15 分鐘左右更新）</div>
    <div class="ks-card"><b>iPhone 設定（大約 3 分鐘，只要做一次）</b>
      <ol class="ks-steps">
        <li>App Store 下載免費的 <b>Scriptable</b>。</li>
        <li>按下面的「📋 複製程式碼」。</li>
        <li>打開 Scriptable → 右上角 <b>＋</b> → 貼上 → 最上面的標題改成「蔚」→ 左上 <b>Done</b>。</li>
        <li><b>主畫面</b>：長按空白處 → 左上 <b>＋</b> → 搜尋 Scriptable → 選<b>中型</b>（或小型）→ 加入。<br>
            再長按那個小工具 → <b>編輯小工具</b> → Script 選「蔚」，When Interacting 選 <b>Run Script</b> 或 <b>Open URL</b> 都可以。</li>
        <li><b>鎖定畫面</b>（iOS 16 以上）：鎖定時長按畫面 → <b>自訂</b> → 鎖定畫面 → 點時間下面的格子 → Scriptable → 選長方形 → 點它 → Script 選「蔚」。<br>
            Parameter 填「課表」只看課表、填「蔚」只看她在哪，空白兩個都有。圓形、時間上面那一行也可以放。</li>
        <li><b>整週課表桌布</b>（像格子那種）：Scriptable 打開「蔚」按 ▶ →「產生課表桌布」→ 存到相簿 → 設成鎖定畫面桌布。想每週自動換，看說明檔的捷徑做法。</li>
      </ol>
      <div class="ks-row" style="margin-top:8px"><button class="ks-btn" id="ks-copy">📋 複製程式碼</button><span class="ks-sp"></span>
        <button class="ks-btn ghost" id="ks-reset">換一把鑰匙</button></div>
      <textarea id="ks-code" readonly style="width:100%;height:70px;margin-top:8px;font-size:10px;border-radius:8px;background:rgba(0,0,0,.3);color:#9db7d6;border:1px solid rgba(255,255,255,.1)">${esc(j.script)}</textarea>
    </div>
    ${j.alarm_url ? `<div class="ks-card"><b>⏰ 把她設的鬧鐘同步成 iPhone 真的鬧鐘（她睡著也會響）</b>
      <div class="ks-hint" style="margin:4px 0">捷徑 App 的「取得 URL 內容」貼這個網址，做法看說明檔。</div>
      <div class="ks-row"><button class="ks-btn" id="ks-acopy">📋 複製鬧鐘網址</button></div>
      <input id="ks-aurl" readonly value="${esc(j.alarm_url)}" style="width:100%;margin-top:6px;font-size:10px;border-radius:8px;background:rgba(0,0,0,.3);color:#9db7d6;border:1px solid rgba(255,255,255,.1)"></div>` : ''}
    <div class="ks-hint">• 小工具用的是一把「只能看、不能聊天」的鑰匙。不小心傳給別人了就按「換一把鑰匙」，再重新複製貼上一次。<br>
      • 鎖定畫面的通知：${j.push && j.push.length ? '已接上 ' + esc(j.push.join('、')) + '，她的話、提醒和鬧鐘會直接跳到鎖定畫面。' : '還沒接手機推播 → Render 加 <b>BARK_KEY</b>（看「先看這個_鎖屏通知_表情_鬧鐘.md」），鬧鐘才會穿過靜音真的響。'}<br>
      • 小工具完全不花 AI 額度，也不放聊天內容，只有課表、她在哪、在做什麼和身體狀態。</div>`
  G.body.querySelector('#ks-copy').addEventListener('click', async () => {
    let ok = false
    try { await navigator.clipboard.writeText(widgetScript); ok = true } catch {}
    if (!ok) { const t = G.body.querySelector('#ks-code'); t.focus(); t.select(); try { ok = document.execCommand('copy') } catch {} }
    W.showSubtitle?.(ok ? '複製好了，去 Scriptable 貼上吧' : '自動複製失敗，請長按下面的框框全選複製')
  })
  G.body.querySelector('#ks-acopy')?.addEventListener('click', async () => {
    let ok = false
    try { await navigator.clipboard.writeText(j.alarm_url); ok = true } catch {}
    if (!ok) { const t = G.body.querySelector('#ks-aurl'); t.focus(); t.select(); try { ok = document.execCommand('copy') } catch {} }
    W.showSubtitle?.(ok ? '鬧鐘網址複製好了，去捷徑貼上' : '自動複製失敗，請長按下面的框框全選複製')
  })
  G.body.querySelector('#ks-reset').addEventListener('click', async () => {
    try { renderWidget(await api('/api/widget/setup', { method: 'POST', body: '{}' })); W.showSubtitle?.('換好了，舊的小工具會失效，重新複製貼上一次') } catch (e) { W.showSubtitle?.('換不了：' + e.message) }
  })
}

addButton('📒', '理財小本本', () => { if (toggle(L)) loadLedger(null) })
addButton('📔', '回憶相簿', async () => { if (toggle(A)) try { renderAlbum(await api('/api/album')) } catch (e) { A.body.innerHTML = `<div class="ks-hint">讀不到：${esc(e.message)}</div>` } })
addButton('📱', '桌面小工具', async () => { if (toggle(G)) try { renderWidget(await api('/api/widget/setup')) } catch (e) { G.body.innerHTML = `<div class="ks-hint">讀不到：${esc(e.message)}</div>` } })
