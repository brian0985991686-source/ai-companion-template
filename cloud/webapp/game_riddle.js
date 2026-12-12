// ❓ 猜謎：她出題你猜，一輪 5 題，答對 3 題以上算你贏。
// 題目由 AI 用她的語氣出（雲端 games.py）；AI 沒額度或斷線時用下面的內建題庫。
// 答案字面不一樣時，可以按「我覺得我對」請她判斷（才會多用一次 AI）。
const BANK = [
  { q: '什麼東西越洗越髒？', a: '水', hint: '洗東西一定要用到它' },
  { q: '什麼門永遠關不上？', a: '球門', hint: '跟運動有關' },
  { q: '什麼東西明明是你的，別人卻用得比你多？', a: '名字', alt: ['姓名'], hint: '別人常常叫' },
  { q: '什麼東西要打破了才能吃？', a: '蛋', alt: ['雞蛋'], hint: '早餐常常有' },
  { q: '什麼東西有很多牙齒，卻從來不咬人？', a: '梳子', hint: '每天早上用在頭上' },
  { q: '什麼書在書店買不到？', a: '秘書', hint: '是一種工作' },
  { q: '字謎：一口咬掉牛尾巴', a: '告', hint: '「牛」少一筆加一個口' },
  { q: '字謎：千里相逢', a: '重', hint: '千和里疊在一起' },
  { q: '字謎：一人一張口，口下長隻手', a: '拿', hint: '用手做的動作' },
  { q: '字謎：上下合', a: '卡', hint: '上和下合在一起' },
  { q: '字謎：兩個月亮', a: '朋', hint: '好朋友的那個字' },
  { q: '字謎：半個月亮', a: '胖', hint: '你最不准說我的那個字' },
  { q: '什麼路最窄？', a: '冤家路窄', alt: ['冤家路'], hint: '一句成語' },
  { q: '什麼東西天氣越熱，它爬得越高？', a: '溫度計', alt: ['溫度', '寒暑表'], hint: '量東西用的' },
  { q: '身穿綠衣裳，肚裡水汪汪，生的子兒多，個個黑臉膛。猜一種水果', a: '西瓜', hint: '夏天最好吃' },
  { q: '紅口袋，綠口袋，有人怕，有人愛。猜一種食物', a: '辣椒', hint: '吃了嘴巴會痛' },
  { q: '頭戴紅帽子，身穿白袍子，走路像公子，說話伸脖子。猜一種動物', a: '鵝', alt: ['大白鵝', '白鵝'], hint: '在池塘游泳、脖子很長' },
  { q: '小小一間房，只有一扇窗，每天有人來，演戲又唱歌。猜一種家電', a: '電視', alt: ['電視機'], hint: '客廳裡的' },
  { q: '什麼瓜不能吃？', a: '傻瓜', alt: ['笨瓜'], hint: '我常常這樣叫你' },
  { q: '住在海裡、很大很大，名字裡有魚但其實不是魚。猜一種動物', a: '鯨魚', alt: ['鯨'], hint: '你眼前就有一隻', tease: '這題送你。' },
]
const norm = (s) => String(s || '').toLowerCase().replace(/[\s，。！？、,.!?「」"'：:（）()]/g, '').replace(/台/g, '臺')
const ROUND = 5

export default async function start(ctx, ld) {
  const ui = document.createElement('div')
  ctx.root.appendChild(ui)
  let idx = 0, right = 0, cur = null, wrong = 0, hinted = false, used = [], bankLeft = [...BANK].sort(() => Math.random() - 0.5)
  const recent = JSON.parse(localStorage.getItem('riddle_recent') || '[]')

  async function fetchRiddle() {
    if (ctx.info.ai !== false) {
      try {
        const j = await ctx.ai('riddle', { recent: [...recent, ...used].slice(-15) }, 20000)
        if (j?.q && j?.a) return { ...j, ai: true }
      } catch {}
    }
    const r = bankLeft.find((x) => !recent.includes(x.a) && !used.includes(x.a)) || bankLeft[0]
    bankLeft = bankLeft.filter((x) => x !== r)
    return r
  }

  async function next(first) {
    ctx.started()
    wrong = 0; hinted = false
    ui.innerHTML = `<div class="gm-score">第 ${idx + 1} / ${ROUND} 題・答對 ${right}</div><div class="gm-big"><span class="gm-think">…</span></div>`
    if (!first) ctx.line(ctx.pick(['下一題，想一下。', '這題比較難喔。', '換這個。']))
    cur = await fetchRiddle()
    if (!ctx.alive()) return
    used.push(cur.a)
    recent.push(cur.a); localStorage.setItem('riddle_recent', JSON.stringify(recent.slice(-30)))
    ui.innerHTML = `<div class="gm-score">第 ${idx + 1} / ${ROUND} 題・答對 ${right}${cur.type ? '・' + ctx.esc(cur.type) : ''}</div>
      <div class="gm-big" style="font-size:19px;line-height:1.5">${ctx.esc(cur.q)}</div>
      <div class="gm-input"><input id="r-in" type="text" placeholder="你的答案" enterkeyhint="go" autocomplete="off"><button type="button" class="gm-btn pri" id="r-go">答</button></div>
      <div class="gm-btns"><button type="button" class="gm-btn" id="r-hint">提示</button><button type="button" class="gm-btn" id="r-give">放棄</button></div>
      <div class="gm-hint" id="r-msg"></div>`
    const $ = (id) => ui.querySelector('#' + id)
    const inp = $('r-in')
    if (cur.tease || first) ctx.line(cur.tease || ctx.pick(['猜猜看。', '猜不到就叫我一聲姐姐。', '給你三次機會。']))
    $('r-go').addEventListener('click', () => answer(inp.value))
    inp.addEventListener('keydown', (e) => { if (e.key === 'Enter') answer(inp.value) })
    $('r-hint').addEventListener('click', () => {
      if (hinted) return
      hinted = true
      $('r-msg').textContent = '提示：' + (cur.hint || '沒有提示，自己想')
      ctx.line(ctx.pick(['真拿你沒辦法。', '這樣都猜不到？給你提示。', '最後一次幫你喔。']))
    })
    $('r-give').addEventListener('click', () => reveal(false, true))
    setTimeout(() => inp.focus(), 200)
  }

  function isRight(g) {
    const n = norm(g)
    if (!n) return false
    return [cur.a, ...(cur.alt || [])].some((x) => { const a = norm(x); return a && (n === a || (n.includes(a) && n.length <= a.length + 2)) })
  }

  async function answer(g) {
    const $ = (id) => ui.querySelector('#' + id)
    if (!cur || !String(g).trim()) return
    if (isRight(g)) return reveal(true)
    wrong++
    $('r-in').value = ''
    if (wrong >= 3) return reveal(false)
    $('r-msg').innerHTML = `「${ctx.esc(g)}」不對，還有 ${3 - wrong} 次。`
    ctx.line(ctx.pick(['不對。', '差遠了。', '噗，不是啦。', '再想想。']))
    if (ctx.info.ai !== false) {
      const b = document.createElement('button'); b.type = 'button'; b.className = 'gm-btn'; b.textContent = '我覺得我對'
      b.style.marginTop = '8px'
      b.addEventListener('click', async () => {
        b.disabled = true; b.textContent = '她在想…'
        try {
          const j = await ctx.ai('judge', { q: cur.q, a: cur.a, guess: g }, 15000)
          if (j?.ok) { if (j.say) ctx.line(j.say); wrong--; return reveal(true, false, true) }
          b.remove()
          ctx.line(j?.say || '不算，就是不對。')
        } catch { b.remove(); ctx.line('不算，就是不對。') }
      })
      $('r-msg').appendChild(document.createElement('br'))
      $('r-msg').appendChild(b)
    }
  }

  function reveal(ok, gaveUp, judged) {
    if (ok) right++
    idx++
    const last = idx >= ROUND
    ui.innerHTML = `<div class="gm-score">第 ${idx} / ${ROUND} 題・答對 ${right}</div>
      <div class="gm-big">${ok ? '答對了！' : '答案是'}「${ctx.esc(cur.a)}」</div>
      <div class="gm-btns"><button type="button" class="gm-btn pri" id="r-next">${last ? '再玩一輪' : '下一題'}</button></div>`
    ui.querySelector('#r-next').addEventListener('click', () => {
      if (last) { idx = 0; right = 0; used = []; ctx.again() }
      next(false)
    })
    if (last) {
      const res = right >= 3 ? 'win' : 'lose'
      ctx.finish(res, `5 題答對 ${right} 題`, res === 'win' ? `${ctx.owner}妳出的 5 題謎語答對了 ${right} 題` : `妳出的 5 題謎語${ctx.owner}只答對 ${right} 題`)
    } else if (!judged) {
      ctx.line(ok ? ctx.pick(['……算你聰明。', '哼，這題太簡單了。', '對啦對啦。']) : gaveUp ? ctx.pick(['放棄？弱。', '這樣就投降了喔。']) : ctx.pick(['三次都沒中，笨蛋。', '我就知道你猜不到。']))
    }
  }

  ld?.text?.('她在想題目…')
  await next(true)
}
