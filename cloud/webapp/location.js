// 📍 我的位置＋☂️ 今天天氣：☰ →「我的位置」。
// 開關打開後，網頁開著時照你選的間隔傳位置（預設 15 分鐘；也可以選「只在我按的時候傳」）。關掉網頁就不傳。
// 🚶 出門提醒：第一堂課前 N 分鐘，網頁開著的話會自動抓一次位置，她照第一堂課的地點提醒帶傘、穿外套。
import { W, esc, makeSheet, openSheet, api, addButton, toast, switchRow, ago } from '/panels.js'

const KEY = 'whale_loc'                 // 這支手機有沒有打開位置分享
const LAST = 'whale_loc_sent'
const EVERY_KEY = 'whale_loc_every'      // 自動傳的間隔（分鐘）；0＝只在我按的時候傳
const EVERY_OPTS = [[5, '每 5 分鐘'], [15, '每 15 分鐘'], [30, '每 30 分鐘'], [60, '每 1 小時'], [0, '不要自動，我按了才傳']]
const everyMin = () => { const v = localStorage.getItem(EVERY_KEY); return v === null ? 15 : Number(v) }
const S = makeSheet('我的位置・天氣')
let snap = null
let busy = false

const on = () => localStorage.getItem(KEY) === '1'

function getPos() {
  return new Promise((ok, bad) => {
    if (!navigator.geolocation) return bad(new Error('這個瀏覽器不能定位'))
    navigator.geolocation.getCurrentPosition(ok, bad, { enableHighAccuracy: false, maximumAge: 5 * 60 * 1000, timeout: 20000 })
  })
}

function posError(e) {
  if (e && e.code === 1) return '定位權限被拒絕了：iPhone 設定 → Safari（或主畫面那個 App）→ 位置 → 使用期間'
  if (e && e.code === 3) return '定位逾時，等一下再試'
  return '拿不到位置：' + (e?.message || '不知道為什麼')
}

async function send(force = false) {
  if (busy || (!force && (!on() || document.hidden || !everyMin()))) return null
  if (!force && Date.now() - Number(localStorage.getItem(LAST) || 0) < everyMin() * 60000 - 30000) return null
  busy = true
  try {
    const p = await getPos()
    const j = await api('/api/location', { method: 'POST', body: JSON.stringify({ op: 'update', lat: p.coords.latitude, lon: p.coords.longitude, acc: Math.round(p.coords.accuracy || 0) }) })
    localStorage.setItem(LAST, String(Date.now()))
    if (snap) snap.last = j.last
    return j.last
  } catch (e) {
    if (force) toast(e.code ? posError(e) : (e.message || '傳送失敗'))
    if (e && e.code === 1) { localStorage.setItem(KEY, '0'); toast('定位權限被拒絕，位置分享先關掉了') }
    return null
  } finally {
    busy = false
  }
}

async function setOn(v) {
  if (v) {
    try {
      await api('/api/location', { method: 'POST', body: JSON.stringify({ op: 'enable', on: true }) })
      localStorage.setItem(KEY, '1')
      const last = await send(true)
      toast(last ? '好，她現在知道你大概在哪了' : '開了，但還沒拿到位置')
    } catch (e) { toast(e.message) }
  } else {
    localStorage.setItem(KEY, '0')
    try { await api('/api/location', { method: 'POST', body: JSON.stringify({ op: 'enable', on: false }) }) } catch {}
    toast('關掉了，伺服器上的最後位置也清掉了')
  }
  await refresh()            // 重新拿一次（天氣、狀態跟著更新）
}

function whereText(l) {
  if (!l) return '還不知道你在哪'
  const w = l.place ? `「${l.place}」` + (l.area ? `（${l.area}）` : '') : (l.area || '某個地方')
  return `${w}・${ago(l.at)}` + (l.from_home ? `・離家 ${l.from_home}` : '')
}

function weatherCard(wx) {
  if (!wx || !wx.today) return '<div class="ks-card"><div class="ks-hint">天氣：還沒有位置，或查不到（存一個「家」或「學校」也可以）。</div></div>'
  const t = wx.today
  return `<div class="ks-card"><div class="ks-row"><div class="ks-big">${wx.now ? esc(wx.now.t) + '°' : ''}</div>
    <div><b style="color:#fff">${esc(wx.now?.text || t.text || '')}</b><br><small class="ks-hint">${esc(wx.where || '你附近')}・今天 ${t.tmin}～${t.tmax}°C・降雨 ${t.rain}%</small></div></div>
    ${wx.tip ? `<div style="margin-top:8px;color:#ffd6ea">☂️ ${esc(wx.tip)}</div>` : '<div class="ks-hint" style="margin-top:6px">今天不用特別帶傘或加外套。</div>'}
    <div class="ks-hint" style="margin-top:4px">早安那句她會照這個提醒你（看第一堂課在哪）。</div></div>`
}

function render() {
  const b = S.body
  b.innerHTML = ''
  S.sub.textContent = snap?.enabled ? '分享中' : '沒有分享'
  if (snap && snap.on === false) {
    b.innerHTML = '<div class="ks-card ks-hint">伺服器把位置功能關了（Render 環境變數 LOCATION=0）。</div>'
    return
  }
  const c1 = document.createElement('div')
  c1.className = 'ks-card'
  c1.appendChild(switchRow('📍', '讓蔚知道我在哪', '只說到「在學校」「在某某區」的程度，網頁關掉就不傳', on, setOn))
  const ev = document.createElement('div')
  ev.className = 'ks-row'
  ev.style.marginTop = '10px'
  ev.innerHTML = '<span class="ks-hint">自動上傳</span>'
  const evSel = document.createElement('select')
  evSel.className = 'pn-in'
  evSel.style.flex = '1'
  for (const [m, n] of EVERY_OPTS) {
    const o = document.createElement('option')
    o.value = String(m)
    o.textContent = n
    if (m === everyMin()) o.selected = true
    evSel.appendChild(o)
  }
  evSel.addEventListener('change', () => {
    localStorage.setItem(EVERY_KEY, evSel.value)
    toast(evSel.value === '0' ? '改成你按「現在傳一次」才傳' : `改成網頁開著時${EVERY_OPTS.find((x) => String(x[0]) === evSel.value)[1]}傳一次`)
  })
  ev.appendChild(evSel)
  c1.appendChild(ev)
  const st = document.createElement('div')
  st.style.marginTop = '10px'
  st.innerHTML = `<div style="color:#fff">${esc(whereText(snap?.last))}</div>`
  const now = document.createElement('button')
  now.className = 'ks-btn ghost'
  now.style.marginTop = '8px'
  now.textContent = '現在傳一次'
  now.disabled = !on()
  now.addEventListener('click', async () => { now.disabled = true; const l = await send(true); if (l) { toast('傳好了'); await refresh() } now.disabled = false })
  st.appendChild(now)
  c1.appendChild(st)
  b.appendChild(c1)

  const wx = document.createElement('div')
  wx.innerHTML = weatherCard(snap?.weather)
  b.appendChild(wx)

  // 🚶 出門提醒
  const dp = snap?.depart || {}
  const cd = document.createElement('div')
  cd.className = 'ks-card'
  cd.appendChild(switchRow('🚶', '出門提醒', '第一堂課前幾分鐘提醒你出門，順便講帶傘、穿外套', () => dp.on !== false, async (v) => {
    try { snap = { ...(await api('/api/location', { method: 'POST', body: JSON.stringify({ op: 'depart', on: v }) })), weather: snap?.weather } } catch (e) { toast(e.message) }
    render()
  }))
  const dr = document.createElement('div')
  dr.className = 'ks-row'
  dr.style.marginTop = '10px'
  dr.innerHTML = '<span class="ks-hint">第一堂課前</span>'
  const lead = document.createElement('select')
  lead.className = 'pn-in'
  for (const m of [15, 20, 30, 45, 60, 90]) {
    const o = document.createElement('option')
    o.value = String(m)
    o.textContent = m + ' 分鐘'
    if (m === (dp.lead || 30)) o.selected = true
    lead.appendChild(o)
  }
  lead.disabled = dp.on === false
  lead.addEventListener('change', async () => {
    try { snap = { ...(await api('/api/location', { method: 'POST', body: JSON.stringify({ op: 'depart', lead: Number(lead.value) }) })), weather: snap?.weather }; toast('出門時間改好了') } catch (e) { toast(e.message) }
    render()
  })
  dr.appendChild(lead)
  dr.insertAdjacentHTML('beforeend', '<span class="ks-hint">算出門時間</span>')
  cd.appendChild(dr)
  const today = document.createElement('div')
  today.className = 'ks-hint'
  today.style.marginTop = '8px'
  const t = dp.today
  today.textContent = dp.on === false ? '關著。天氣會放在早安那句。'
    : t ? `今天 ${t.at} 出門（${t.start} ${t.what}${t.where ? '・' + t.where : ''}）。那時網頁開著的話，會先自動抓一次位置。`
      : '今天日程上沒有排事，天氣會放在早安那句。'
  cd.appendChild(today)
  b.appendChild(cd)

  // 常去的地方
  const c2 = document.createElement('div')
  c2.className = 'ks-card'
  c2.innerHTML = '<b style="color:#fff">常去的地方</b><div class="ks-hint">在那裡的時候存一下，她就會說「你在學校」。名字跟課表的「地點」對得上（例如存「工三館」、課表寫「工三 316」也行），早上天氣就查那裡。</div>'
  for (const p of snap?.places || []) {
    const li = document.createElement('div')
    li.className = 'pn-li'
    li.innerHTML = `<span>${p.home ? '🏠' : '📌'}</span><span class="n">${esc(p.name)} <small class="ks-hint">半徑 ${p.r} 公尺</small></span>`
    const x = document.createElement('button')
    x.className = 'pn-x'
    x.textContent = '✕'
    x.setAttribute('aria-label', '刪掉 ' + p.name)
    x.addEventListener('click', async () => { snap = await api('/api/location', { method: 'POST', body: JSON.stringify({ op: 'delete', name: p.name }) }).catch((e) => { toast(e.message); return snap }); render() })
    li.appendChild(x)
    c2.appendChild(li)
  }
  const add = document.createElement('div')
  add.className = 'ks-row'
  add.style.marginTop = '10px'
  add.innerHTML = `<input class="pn-in" style="flex:1" maxlength="12" placeholder="這裡叫…（學校、宿舍）">
    <select class="pn-in"><option value="150">小（150m）</option><option value="300" selected>中（300m）</option><option value="700">大（700m）</option></select>
    <label class="ks-hint"><input type="checkbox"> 這是家</label>`
  const save = document.createElement('button')
  save.className = 'ks-btn'
  save.textContent = '把現在的位置存起來'
  save.disabled = !on()
  save.addEventListener('click', async () => {
    const name = add.querySelector('input').value.trim()
    if (!name) { toast('先取個名字'); return }
    save.disabled = true
    await send(true)
    try {
      snap = { ...(await api('/api/location', { method: 'POST', body: JSON.stringify({ op: 'save', name, r: Number(add.querySelector('select').value), home: add.querySelector('input[type=checkbox]').checked }) })), weather: snap?.weather }
      toast('存好了：' + name)
    } catch (e) { toast(e.message) }
    render()
  })
  c2.appendChild(add)
  c2.appendChild(save)
  b.appendChild(c2)
  // 資料來源標示（OpenStreetMap ODbL、Open-Meteo CC BY 4.0 要求）
  const credit = document.createElement('div')
  credit.className = 'ks-hint'
  credit.style.cssText = 'text-align:center;margin:10px 0 4px;opacity:.7'
  credit.innerHTML = '地名：© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a> contributors・天氣：<a href="https://open-meteo.com/" target="_blank" rel="noopener">Open-Meteo.com</a>（CC BY 4.0）'
  b.appendChild(credit)

  const c3 = document.createElement('details')
  c3.className = 'ks-card'
  c3.innerHTML = `<summary>隱私和背景更新</summary><div class="ks-hint" style="margin-top:6px">
    ・伺服器只存「最後一次」的位置（約 100 公尺精度），不存走過的路線。<br>
    ・查地名（OpenStreetMap）和天氣（Open-Meteo）時，只送出約 1 公里精度的座標，不帶你的名字。<br>
    ・她每次聊天只多知道一行：大概在哪、天氣、離家多遠。3 小時沒更新就不告訴她。<br>
    ・網頁關掉就不會傳。想要背景也更新，可以用 iPhone「捷徑」自動化（到達／離開某地時執行），做法寫在放置說明。</div>`
  const clr = document.createElement('button')
  clr.className = 'ks-btn danger'
  clr.style.marginTop = '8px'
  clr.textContent = '清除位置紀錄'
  clr.addEventListener('click', async () => { try { snap = { ...(await api('/api/location', { method: 'POST', body: JSON.stringify({ op: 'clear' }) })), weather: snap?.weather }; toast('清掉了（常去的地方還留著）') } catch (e) { toast(e.message) } render() })
  c3.appendChild(clr)
  b.appendChild(c3)
}

async function refresh() {
  try { snap = await api('/api/location?weather=1') } catch (e) { S.body.innerHTML = `<div class="ks-card ks-hint">${esc(e.message)}</div>`; return }
  if (snap.enabled === false && on()) localStorage.setItem(KEY, '0')      // 伺服器那邊關了（例如在別支手機關掉）
  render()
}

addButton('📍', '我的位置', async () => {
  if (!openSheet(S)) return
  S.body.innerHTML = '<div class="ks-hint">讀取中…</div>'
  await refresh()
})

// 🚶 出門時間快到（前 2 分鐘到後 5 分鐘）而且網頁開著：不管間隔，自動抓一次
let departTs = 0
async function loadDepart() {
  if (!on()) return
  try { const j = await api('/api/location'); snap = snap ? { ...j, weather: snap.weather } : j; departTs = j.depart?.today?.ts || 0 } catch {}
}
function departCheck() {
  if (!on() || !departTs || document.hidden) return
  const now = Date.now() / 1000
  const key = 'whale_loc_depart_' + new Date(departTs * 1000).toDateString()
  if (now >= departTs - 120 && now < departTs + 300 && !localStorage.getItem(key)) {
    localStorage.setItem(key, '1')
    send(true)
  }
}
setTimeout(loadDepart, 6000)
setInterval(() => { if (!document.hidden) loadDepart() }, 30 * 60 * 1000)
setInterval(departCheck, 30 * 1000)

// 網頁開著才傳：打開時、切回來時、之後照你選的間隔
setTimeout(() => send(), 4000)
document.addEventListener('visibilitychange', () => { if (!document.hidden) { send(); loadDepart().then(departCheck) } })
setInterval(() => send(), 60 * 1000)
