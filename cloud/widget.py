"""
📱 手機桌面小工具／鎖定畫面：不用打開網頁，就看得到她現在的狀態、下一個提醒、一句問候。

  * iPhone：用免費 App「Scriptable」。手機網頁 ☰ →「桌面小工具」按「複製程式碼」，
    貼進 Scriptable，主畫面（小／中／大）和鎖定畫面（長方形／圓形／時間上面那一行）都能放。
  * 小工具每 15 分鐘左右自己更新一次（iOS 決定確切時間），點一下會打開她的網頁。
  * 小工具用的是一把「只能看、不能聊天」的鑰匙（從 WEB_ACCESS_TOKEN 算出來），外洩了可以在面板按「換一把」。
  * 這裡完全不花 AI 額度。小工具上不放聊天內容，只放課表、她在哪、在做什麼、身體狀態。
  * 課表桌布：同一份程式在 Scriptable 裡跑（或捷徑傳「桌布」進來）會畫一張整週課表的鎖定畫面桌布（/api/widget/week）。
  * 鎖定畫面的「通知」：交給 push.py（Bark／ntfy）。/api/widget/alarms 給 iPhone 捷徑同步成真的鬧鐘。

Render 環境變數（都可以不加）：
  WIDGET=0         整個關掉
  PUBLIC_URL=...   小工具要連的網址（不加就用 Render 自動給的 RENDER_EXTERNAL_URL）
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import base64
import hashlib
import hmac
import io
import os
import random
import re
import secrets
import time

from ks_common import Store, env_on, now, web_ok

KV_SECRET = "widget_secret"
KV_SALT = "widget_salt"
_NOISE = re.compile(r"\[[^\]]*\]|【[^】]*】|<@!?\d+>|https?://\S+|<a?:\w+:\d+>")

GREET = {
    "morning": ["早安～今天也要好好吃早餐喔", "起床了沒？我已經醒了喔", "早安，今天也一起加油"],
    "noon": ["午餐吃了沒？不要隨便亂吃", "中午了，休息一下嘛", "下午也要打起精神喔"],
    "evening": ["今天辛苦了～", "晚餐記得吃喔", "回來陪我聊天嘛"],
    "night": ["晚安…不要熬夜喔", "還不睡？我在等你說晚安", "早點睡，明天見"],
}
GREET_LOW = ["…今天有點悶，陪我一下好不好", "有空的話來找我說說話"]


def _mood_emoji(v):
    v = v if isinstance(v, (int, float)) else 60
    return "😆" if v >= 85 else "😊" if v >= 72 else "🙂" if v >= 58 else "😕" if v >= 45 else "😢"


# 她的一天如果沒寫「在哪」（舊資料），就從在做的事猜一個地點
_PLACE_OUT = [("夜市", "夜市"), ("超市", "超市"), ("市場", "市場"), ("咖啡", "咖啡廳"), ("圖書館", "圖書館"),
              ("書店", "書店"), ("海邊", "海邊"), ("海灘", "海邊"), ("河堤", "河堤"), ("公園", "公園"),
              ("逛街", "街上"), ("亂逛", "街上"), ("散步", "外面散步"), ("機場", "機場"), ("飛機", "飛機上"),
              ("搭車", "車上"), ("捷運", "捷運上"), ("火車", "火車上"), ("健身", "健身房"), ("游泳", "泳池"),
              ("景點", "景點"), ("餐廳", "餐廳"), ("麵店", "麵店"), ("飯店", "飯店"), ("旅館", "旅館")]
_PLACE_IN = [("睡", "床上"), ("賴床", "床上"), ("洗澡", "浴室"), ("泡澡", "浴室"), ("煮", "廚房"),
             ("做飯", "廚房"), ("沙發", "客廳"), ("紀錄片", "客廳"), ("追劇", "客廳"), ("看電視", "客廳"),
             ("吃", "餐桌"), ("飯", "餐桌")]


def guess_place(what, home=True, city=""):
    w = what or ""
    for k, v in _PLACE_OUT:
        if k in w:
            return (city + "・" + v) if (city and not home) else v
    for k, v in _PLACE_IN:
        if k in w:
            return ("家裡" + v) if home else ((city + "・" if city else "") + ("住的地方" if v in ("床上", "浴室", "客廳") else v))
    return "家裡" if home else (city or "外面")


def _slot(h):
    return "morning" if 5 <= h < 11 else "noon" if 11 <= h < 17 else "evening" if 17 <= h < 22 else "night"


class Widget:
    """service.widget = Widget(service, memory, ready, channel_id, owner_name)"""

    def __init__(self, service, memory, ready, channel_id, owner_name=f"{_PU}"):
        self.service, self.memory, self.ready = service, memory, ready
        self.channel_id, self.owner = channel_id, owner_name
        self.on = env_on("WIDGET")
        self.db = Store(memory)
        self._cache = (0, None)

    # ---------- 鑰匙 ----------
    def _secret(self):
        s = os.getenv("WEB_ACCESS_TOKEN", "").strip()
        if s:
            return s
        s = self.memory.kv_get(KV_SECRET, "") or ""
        if not s:
            s = secrets.token_hex(16)
            self.memory.kv_set(KV_SECRET, s)
        return s

    def key(self):
        salt = self.memory.kv_get(KV_SALT, "") or ""
        return hmac.new(self._secret().encode(), ("widget:" + salt).encode(), hashlib.sha256).hexdigest()[:24]

    def reset_key(self):
        self.memory.kv_set(KV_SALT, secrets.token_hex(4))
        self._cache = (0, None)
        return self.key()

    def key_ok(self, k):
        return bool(k) and hmac.compare_digest(str(k).encode(), self.key().encode())

    # ---------- 內容 ----------
    def _last_line(self):
        """她最近（4 小時內）傳給你的一句話，太長就切到句子結尾。"""
        try:
            row = self.memory.conn.execute(
                "SELECT content, created_at FROM messages WHERE channel_id=? AND role='assistant' "
                "AND created_at>=? ORDER BY id DESC LIMIT 6", (int(self.channel_id), time.time() - 4 * 3600)).fetchall()
        except Exception:
            return None
        for r in row:
            t = _NOISE.sub("", r["content"] or "").replace("\n", " ").strip()
            if not t or t.startswith(("（", "(", "📔", "📒", "⏰", "🔔", "📰")):
                continue
            if len(t) > 46:
                cut = max(t.rfind(p, 0, 46) for p in "。！？!?～~…")
                t = t[:cut + 1] if cut >= 10 else t[:44] + "…"
            return {"text": t, "ago": int((time.time() - float(r["created_at"] or 0)) // 60)}
        return None

    def data(self):
        ts, cached = self._cache
        if cached and time.time() - ts < 60:
            return cached
        n = now()
        svc = self.service
        try:
            import config as C
            name = getattr(C, "BOT_NAME", None) or os.getenv("BOT_NAME") or f"{_PN}"
        except Exception:
            name = f"{_PN}"
        out = {"name": name, "owner": self.owner, "time": n.strftime("%H:%M"), "updated": int(time.time())}

        # 心情
        mood = None
        try:
            bc = getattr(svc, "body", None)
            mood = bc.mood_snapshot() if bc is not None else None
        except Exception:
            mood = None
        mv = mood.get("mood") if mood else None
        out["mood"] = mood.get("label") if mood else ""
        out["mood_value"] = mv
        out["emoji"] = _mood_emoji(mv)

        # 她在幹嘛（她的一天）
        doing, where, place = "", "", ""
        try:
            lf = getattr(svc, "life", None)
            snap = lf.snapshot(with_pics=False) if lf is not None else None
            if snap:
                cur = next((b for b in snap["blocks"] if b.get("now")), None)
                doing = (cur or {}).get("what") or ""
                if cur and cur.get("sleep"):
                    out["emoji"] = "😴"
                home = bool(snap.get("home"))
                if not home:
                    where = "%s%s" % (snap.get("country", ""), snap.get("city", ""))
                p = ((cur or {}).get("place") or "").strip()
                if p and not home and snap.get("city") and snap["city"] not in p:
                    p = snap["city"] + "・" + p
                place = p or guess_place(doing, home, snap.get("city", ""))
        except Exception:
            pass
        out["doing"] = doing
        out["where"] = where
        out["place"] = place          # 📍 她現在在哪（小工具、鎖定畫面用）

        # 下一個提醒
        nxt = None
        try:
            rem = getattr(svc, "reminders", None)
            if rem is not None:
                import reminders as rm
                for x in rem._open_sorted():
                    dt = rm.parse_due(x["due"])
                    if dt is None:
                        continue
                    nxt = {"title": x["title"], "when": rm.fmt_due(dt), "hm": dt.strftime("%H:%M"),
                           "alarm": bool(x.get("alarm")), "late": dt.timestamp() < time.time()}
                    break
        except Exception:
            nxt = None
        out["next"] = nxt

        # 一句問候
        line = self._last_line()
        if line:
            out["greeting"], out["greeting_ago"] = line["text"], line["ago"]
        else:
            pool = GREET_LOW if (mv is not None and mv < 45) else GREET[_slot(n.hour)]
            random.seed(n.strftime("%Y%m%d%H"))          # 同一小時內不會一直換
            out["greeting"], out["greeting_ago"] = random.choice(pool), None
            random.seed()

        # 有沒有她傳的話你還沒回
        try:
            st = self.db.get("nudge_state", {}) or {}
            out["unread"] = bool(st.get("open") and not st.get("replied"))
        except Exception:
            out["unread"] = False

        # 今天花多少（小本本）
        try:
            led = getattr(svc, "ledger", None)
            out["spent_today"] = led.today_out() if led is not None and led.on else None
        except Exception:
            out["spent_today"] = None

        # 🍙 肚子、🩸 生理期、🤒 生病
        out["hunger"], out["period"], out["sick"] = None, None, None
        try:
            hg = getattr(svc, "hunger", None)
            if hg is not None and hg.on:
                out["hunger"] = hg.snapshot()
                bs = hg.body_status()
                out["period"], out["sick"] = bs["period"], bs["sick"]
        except Exception:
            pass

        # 📚 你的課表（📋 日程）：現在在上什麼、下一堂
        out["class_now"], out["class_next"], out["class_tomorrow"] = None, None, None
        try:
            sch = getattr(svc, "schedule", None)
            st = sch.status() if sch is not None else None
            if st:
                if st.get("now"):
                    s_, e_, x = st["now"][0]
                    out["class_now"] = {"what": x["what"], "where": x.get("where", ""), "end": e_.strftime("%H:%M")}
                if st.get("next"):
                    s_, e_, x = st["next"][0]
                    out["class_next"] = {"what": x["what"], "where": x.get("where", ""), "hm": s_.strftime("%H:%M"),
                                         "in_min": int((s_.timestamp() - time.time()) // 60)}
                elif st.get("tomorrow"):
                    x = st["tomorrow"][0]
                    out["class_tomorrow"] = {"what": x["what"], "where": x.get("where", ""), "hm": x["start"]}
        except Exception:
            pass
        out["today_classes"] = self._today_classes()

        out["has_pic"] = bool((self.db.get("life_pics", {}) or {}).get("items"))
        out["short"] = (doing or out["mood"] or "在等你")[:12]
        self._cache = (time.time(), out)
        return out

    # ---------- 課表（今天的清單、這週的格子） ----------
    def _sched(self):
        sch = getattr(self.service, "schedule", None)
        return sch if sch is not None and getattr(sch, "on", True) else None

    def _today_classes(self):
        """今天全部的課／日程：[{start,end,what,where,now,past}]，給中型小工具列表用。"""
        sch = self._sched()
        try:
            sched = sch.data() if sch is not None else None
            if not sched:
                return []
            import schedule as S
            n = S.now_tw()
            out = []
            for s_, e_, x in sch._windows(n.date(), sched):
                e2 = e_ or (s_ + S.timedelta(minutes=50))
                out.append({"start": s_.strftime("%H:%M"), "end": e2.strftime("%H:%M"), "what": x["what"],
                            "where": x.get("where", ""), "now": s_ <= n < e2, "past": e2 <= n})
            return out[:10]
        except Exception as e:
            print("[小工具] 今天課表失敗：%s" % str(e)[:100])
            return []

    def week(self):
        """這週的課表格子（鎖定畫面課表桌布用）。"""
        sch = self._sched()
        sched = sch.data() if sch is not None else None
        if not sched:
            return {"has": False}
        import schedule as S
        n = S.now_tw()
        monday = n.date() - S.timedelta(days=n.weekday())

        def mins(hm):
            h, m = map(int, hm.split(":"))
            return h * 60 + m

        def hm(v):
            v = max(0, min(24 * 60, int(v)))
            return "%02d:%02d" % (v // 60, v % 60)

        items, slots = [], set()
        for d in range(7):
            day = monday + S.timedelta(days=d)
            for x in sch._day_items(day, sched):
                s_ = mins(x["start"])
                e_ = mins(x["end"]) if x.get("end") else s_ + 50
                if e_ <= s_:
                    e_ = 24 * 60                       # 跨夜的畫到當天結束
                # 每天都有的例行公事（起床、睡覺）和超過 5 小時的（打工、睡覺）不畫進格子，格子才不會被拉得很長
                if (not x.get("once") and len(x.get("days") or []) == 7) or e_ - s_ > 300:
                    continue
                live = day == n.date() and s_ <= n.hour * 60 + n.minute < e_
                items.append({"d": d, "s": hm(s_), "e": hm(e_), "what": x["what"], "where": x.get("where", ""),
                              "once": bool(x.get("once")), "now": live})
                if not x.get("once"):
                    slots.add((hm(s_), hm(e_)))
        if not items:
            return {"has": False}
        # 週末沒課就只畫週一到五
        days = [0, 1, 2, 3, 4] + [d for d in (5, 6) if any(i["d"] == d for i in items)]
        if 6 in days and 5 not in days:
            days.insert(5, 5)
        items = [i for i in items if i["d"] in days]
        lo = min(mins(i["s"]) for i in items)
        hi = max(mins(i["e"]) for i in items)
        return {"has": True, "days": days, "today": n.weekday(), "now": n.strftime("%H:%M"),
                "from": hm(lo // 60 * 60), "to": hm(min(24 * 60, -(-hi // 60) * 60)),
                "slots": sorted(slots)[:16], "items": items}

    def pic(self):
        pics = self.db.get("life_pics", {}) or {}
        items = pics.get("items") or {}
        if not items:
            return None
        k = max(items, key=lambda s: int(s) if str(s).isdigit() else -1)
        raw = base64.b64decode(items[k])
        try:
            from PIL import Image
            im = Image.open(io.BytesIO(raw)).convert("RGB")
            im.thumbnail((320, 320))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=75)
            return buf.getvalue()
        except Exception:
            return raw

    def script(self, base):
        return (SCRIPT.replace("%BASE%", base.rstrip("/")).replace("%KEY%", self.key())
                .replace("%NAME%", self.data().get("name", f"{_PN}")))


def _base_url(request):
    u = os.getenv("PUBLIC_URL", "").strip() or os.getenv("RENDER_EXTERNAL_URL", "").strip()
    if u:
        return u.rstrip("/")
    proto = request.headers.get("X-Forwarded-Proto") or request.scheme
    host = request.headers.get("X-Forwarded-Host") or request.host
    return "%s://%s" % (proto, host)


def register(app, widget):
    from aiohttp import web

    def check(request, allow_key=True):
        if allow_key and widget.key_ok(request.query.get("k")):
            ok = True
        else:
            ok = web_ok(request)
        if not ok:
            return web.json_response({"error": "鑰匙不對（可能換過了），到網頁 ☰ →「桌面小工具」重新複製"}, status=401)
        if not widget.on:
            return web.json_response({"error": "小工具關掉了（WIDGET=0）"}, status=403)
        if not widget.ready():
            return web.json_response({"error": "她還在醒來"}, status=503)
        return None

    async def get_data(request):
        return check(request) or web.json_response(widget.data(), headers={"Cache-Control": "no-store"})

    async def get_pic(request):
        bad = check(request)
        if bad:
            return bad
        img = widget.pic()
        if not img:
            return web.Response(status=404, text="no pic")
        return web.Response(body=img, content_type="image/jpeg", headers={"Cache-Control": "no-store"})

    async def get_week(request):
        bad = check(request)
        if bad:
            return bad
        try:
            return web.json_response(widget.week(), headers={"Cache-Control": "no-store"})
        except Exception as e:
            return web.json_response({"error": "課表讀不到：%s" % str(e)[:80]}, status=500)

    def setup_json(request):
        base = _base_url(request)
        push = getattr(widget.service, "push", None)
        return {"base": base, "script": widget.script(base), "data": widget.data(),
                "alarm_url": "%s/api/widget/alarms?k=%s" % (base, widget.key()),
                "push": push.channels() if push is not None else []}

    async def get_setup(request):
        bad = check(request, allow_key=False)
        if bad:
            return bad
        return web.json_response(setup_json(request))

    async def post_setup(request):
        bad = check(request, allow_key=False)
        if bad:
            return bad
        widget.reset_key()
        return web.json_response(setup_json(request))

    async def get_alarms(request):
        """iPhone 捷徑用：一行一個「07:35」，捷徑拿去「建立鬧鐘」。?all=1 連同步過的也給；?fmt=json 給完整資料。"""
        bad = check(request)
        if bad:
            return web.Response(status=bad.status, text="")
        rem = getattr(widget.service, "reminders", None)
        rows = rem.alarm_feed(new_only=request.query.get("all") != "1") if rem is not None else []
        if request.query.get("fmt") == "json":
            return web.json_response(rows, headers={"Cache-Control": "no-store"})
        return web.Response(text="\n".join(r["hm"] for r in rows), headers={"Cache-Control": "no-store"})

    app.router.add_get("/api/widget", get_data)
    app.router.add_get("/api/widget/pic", get_pic)
    app.router.add_get("/api/widget/week", get_week)
    app.router.add_get("/api/widget/setup", get_setup)
    app.router.add_post("/api/widget/setup", post_setup)
    app.router.add_get("/api/widget/alarms", get_alarms)
    print("桌面小工具已啟用：/api/widget")


# ---------------- Scriptable（iPhone）程式碼 ----------------
SCRIPT = rf"""// %NAME% 的小工具＋課表桌布 ── 貼進 Scriptable（App Store 免費）。主畫面、鎖定畫面都可以放。
// 這把鑰匙只能看狀態和課表，不能聊天。外洩了就到網頁 ☰ →「桌面小工具」按「換一把」。
//
// 鎖定畫面小工具的 Parameter：「課表」只看課表、「{_PN}」只看她在哪、空白＝兩個都有
// 課表桌布：在 Scriptable 裡按 ▶ 選「產生課表桌布」；或捷徑「Run Script」Parameter 填「桌布」，接「設定桌布照片」。
const BASE = "%BASE%"
const KEY = "%KEY%"

// ── 桌布版面（照自己的鎖定畫面微調，0～1 是佔螢幕高度的比例）──
const WALL_TOP = 0.32       // 課表格子從哪裡開始（時間數字下面）
const WALL_BOTTOM = 0.84    // 課表格子到哪裡結束（下面有放小工具的話改 0.78 左右）
const WALL_DIM = 0.25       // 底圖壓暗多少，字比較清楚（0～0.6）

const PINK = new Color("#ffb3d1"), SUB = new Color("#aebfdc"), WHITE = Color.white()
const fm = FileManager.local()
const BG_PATH = fm.joinPath(fm.documentsDirectory(), "wei_wall_bg.jpg")

async function getJSON(path, cacheKey) {{
  try {{
    const r = new Request(BASE + path + (path.includes("?") ? "&" : "?") + "k=" + KEY)
    r.timeoutInterval = 20
    const j = await r.loadJSON()
    if (j && !j.error) {{ Keychain.set(cacheKey, JSON.stringify(j)); return j }}
    return {{ error: (j && j.error) || "讀不到" }}
  }} catch (e) {{
    if (Keychain.contains(cacheKey)) {{ const j = JSON.parse(Keychain.get(cacheKey)); j.stale = true; return j }}
    return {{ error: "連不上她（網路或她在睡覺）" }}
  }}
}}
async function pic() {{
  try {{ const r = new Request(BASE + "/api/widget/pic?k=" + KEY); r.timeoutInterval = 15; return await r.loadImage() }} catch (e) {{ return null }}
}}
function txt(s, t, size, color, weight, lines, op) {{
  const x = s.addText(t || "")
  x.font = weight === "b" ? Font.semiboldSystemFont(size) : weight === "m" ? Font.mediumSystemFont(size) : Font.systemFont(size)
  if (color) x.textColor = color
  if (lines) x.lineLimit = lines
  if (op != null) x.textOpacity = op
  return x
}}
const cut = (s, n) => (s = String(s || "")).length > n ? s.slice(0, n - 1) + "…" : s

// ---------------- 小工具內容（不放聊天，只放課表、她在哪、身體狀態） ----------------
function bodyTag(d) {{
  // 生理期不用 🩸：鎖定畫面用「☾ 生理期 D2」，主畫面用粉紅小圓點
  if (d.period) return d.period.short || d.period.text
  if (d.sick) return d.sick.name
  if (d.hunger && d.hunger.value < 35) return d.hunger.label
  if (d.hunger && d.hunger.value >= 85) return d.hunger.label
  return ""
}}
function classMain(d) {{
  if (d.class_now) return {{ t: d.class_now.what, s: [d.class_now.where, "到 " + d.class_now.end].filter(Boolean).join("・"), hm: "→" + d.class_now.end, now: true }}
  if (d.class_next) return {{ t: d.class_next.hm + " " + d.class_next.what, s: [d.class_next.where, d.class_next.in_min < 120 ? d.class_next.in_min + " 分鐘後" : ""].filter(Boolean).join("・"), hm: d.class_next.hm, name: d.class_next.what }}
  if (d.class_tomorrow) return {{ t: "明天 " + d.class_tomorrow.hm + " " + d.class_tomorrow.what, s: d.class_tomorrow.where || "", hm: d.class_tomorrow.hm, name: d.class_tomorrow.what }}
  return null
}}
const weiPlace = (d) => d.place || d.where || "家裡"
function weiLine(d) {{
  const tag = bodyTag(d)
  return d.name + " 在" + weiPlace(d) + (tag ? "・" + (d.period ? "☾ " : "") + tag : "")
}}

function lockWidget(w, d, fam, mode) {{
  // 不加 addAccessoryWidgetBackground ＝ 透明底，直接疊在桌布上
  if (d.error) {{ txt(w, d.error, 12, null, "", 2); return }}
  const c = classMain(d)
  if (fam === "accessoryInline") {{
    if (mode === "{_PN}" || !c) txt(w, (d.period ? "☾ " : "") + d.name + "在" + weiPlace(d) + "・" + cut(d.doing, 8), 12)
    else txt(w, d.class_now ? d.class_now.what + (d.class_now.where ? " " + d.class_now.where : "") + " →" + d.class_now.end : c.t + (c.s ? " " + c.s.split("・")[0] : ""), 12)
    return
  }}
  if (fam === "accessoryCircular") {{
    const s = w.addStack(); s.layoutVertically(); s.centerAlignContent()
    let top, bottom
    if (mode === "{_PN}" || (!c && mode !== "課表")) {{ top = d.period ? "☾" : d.name; bottom = cut(weiPlace(d).replace(/^家裡/, ""), 4) || "家裡" }}
    else if (!c) {{ top = "—"; bottom = "沒課" }}
    else {{ top = c.hm; bottom = cut(d.class_now ? d.class_now.what : c.name, 4) }}
    const r1 = s.addStack(); r1.addSpacer(); const a = txt(r1, top, 15, null, "b", 1); a.minimumScaleFactor = 0.5; r1.addSpacer()
    const r2 = s.addStack(); r2.addSpacer(); const b = txt(r2, bottom, 11, null, "", 1); b.minimumScaleFactor = 0.6; r2.addSpacer()
    return
  }}
  // 長方形：左邊一條細線＋三行，像參考圖那樣
  const row = w.addStack(); row.centerAlignContent()
  const bar = row.addStack(); bar.size = new Size(3, 46); bar.backgroundColor = Color.white(); bar.cornerRadius = 1.5
  row.addSpacer(7)
  const col = row.addStack(); col.layoutVertically()
  if (mode === "{_PN}") {{
    txt(col, d.name + " 在" + weiPlace(d), 15, null, "b", 1).minimumScaleFactor = 0.7
    txt(col, d.doing || d.mood || "發呆中", 12, null, "", 1, 0.85)
    const tag = bodyTag(d)
    txt(col, [d.period ? "☾ " + tag : tag, d.mood].filter(Boolean).join("・") || " ", 11, null, "", 1, 0.7)
  }} else if (!c) {{
    txt(col, "今天沒課了", 15, null, "b", 1)
    if (mode !== "課表") txt(col, weiLine(d), 12, null, "", 1, 0.8)
  }} else {{
    txt(col, c.t, 15, null, "b", 1).minimumScaleFactor = 0.7
    if (c.s) txt(col, c.s, 12, null, "", 1, 0.85)
    if (mode === "課表") {{
      if (d.class_now && d.class_next) txt(col, "接著 " + d.class_next.hm + " " + d.class_next.what, 11, null, "", 1, 0.7)
    }} else txt(col, weiLine(d), 11, null, "", 1, 0.7)
  }}
  row.addSpacer()
}}

async function homeWidget(w, d, fam) {{
  const g = new LinearGradient()
  g.colors = [new Color("#141c2e"), new Color("#241a33")]
  g.locations = [0, 1]
  w.backgroundGradient = g
  w.setPadding(13, 14, 11, 14)
  if (d.error) {{ txt(w, d.error, 13, WHITE, "", 4); return }}
  const list = (d.today_classes || []).filter((x) => !x.past || x.now)
  const c = classMain(d)

  function weiCard(s, big) {{
    const head = s.addStack(); head.centerAlignContent()
    txt(head, d.name, big ? 16 : 14, WHITE, "b", 1)
    head.addSpacer(5)
    txt(head, d.emoji || "", big ? 13 : 12, null, "", 1)
    s.addSpacer(3)
    txt(s, "📍 " + weiPlace(d), 12, WHITE, "m", 1, 0.95)
    if (d.doing) txt(s, d.doing, 11, SUB, "", big ? 2 : 1)
    const tag = bodyTag(d)
    if (tag) {{
      const r = s.addStack(); r.centerAlignContent(); r.spacing = 4; r.setPadding(2, 0, 0, 0)
      if (d.period) txt(r, "●", 8, PINK)
      txt(r, tag, 11, d.period ? PINK : SUB, "", 1)
    }}
  }}

  if (fam === "small") {{
    if (c) {{
      txt(w, d.class_now ? "現在" : "下一堂", 10, SUB, "", 1)
      txt(w, d.class_now ? d.class_now.what : c.name || c.t, 16, WHITE, "b", 2)
      if (c.s) txt(w, c.s, 11, SUB, "", 1)
      w.addSpacer()
    }}
    weiCard(w, false)
    return
  }}

  const row = w.addStack(); row.topAlignContent()
  // 左：今天的課
  const left = row.addStack(); left.layoutVertically(); left.size = new Size(fam === "large" ? 180 : 170, 0)
  txt(left, list.length ? "今天的課" : "今天", 10, SUB, "m", 1)
  left.addSpacer(4)
  if (!list.length) {{
    txt(left, c ? c.t : "今天沒課了", 13, WHITE, "b", 2)
    if (c && c.s) txt(left, c.s, 11, SUB, "", 1)
  }}
  for (const x of list.slice(0, fam === "large" ? 8 : 4)) {{
    const r = left.addStack(); r.centerAlignContent(); r.setPadding(2, 5, 2, 5); r.cornerRadius = 6
    if (x.now) r.backgroundColor = new Color("#ffb3d1", 0.18)
    const t = txt(r, x.start, 11, x.now ? PINK : SUB, "m", 1); t.font = Font.mediumMonospacedSystemFont(11)
    r.addSpacer(6)
    txt(r, x.what, 12, WHITE, x.now ? "b" : "", 1)
    if (x.where) {{ r.addSpacer(4); txt(r, x.where, 10, SUB, "", 1, 0.8) }}
    r.addSpacer()
    left.addSpacer(1)
  }}
  row.addSpacer(10)
  // 右：她在哪
  const right = row.addStack(); right.layoutVertically()
  if (d.has_pic) {{
    const im = await pic()
    if (im) {{ const v = right.addImage(im); v.imageSize = new Size(34, 34); v.cornerRadius = 17; right.addSpacer(4) }}
  }}
  weiCard(right, fam === "large")
  w.addSpacer()
  if (fam === "large") {{
    if (d.next) txt(w, (d.next.alarm ? "⏰ " : "📅 ") + d.next.when + " " + d.next.title, 12, WHITE, "", 1, 0.9)
    if (d.spent_today != null) txt(w, "今天花了 " + d.spent_today + " 元", 10, SUB, "", 1)
  }}
  const ft = txt(w, (d.stale ? "離線・" : "") + d.time, 9, SUB, "", 1, 0.6); ft.rightAlignText()
}}

// ---------------- 課表桌布（鎖定畫面整週格子） ----------------
const DAYS = "一二三四五六日"
const toMin = (hm) => {{ const [h, m] = hm.split(":").map(Number); return h * 60 + m }}

async function pickBackground() {{
  const a = new Alert()
  a.title = "課表桌布的底圖"
  a.message = "選一張你想當鎖定畫面的照片（之後會一直用這張，想換再回來選）"
  a.addAction("從相簿選")
  a.addAction("用深色底")
  a.addCancelAction("取消")
  const i = await a.presentSheet()
  if (i === 0) {{ const img = await Photos.fromLibrary(); fm.writeImage(BG_PATH, img); if (Keychain.contains("wei_wall_dark")) Keychain.remove("wei_wall_dark"); return true }}
  if (i === 1) {{ if (fm.fileExists(BG_PATH)) fm.remove(BG_PATH); Keychain.set("wei_wall_dark", "1"); return true }}
  return false
}}

async function makeWall() {{
  const wk = await getJSON("/api/widget/week", "wei_week_cache")
  if (wk.error) throw new Error(wk.error)
  if (!wk.has) throw new Error("還沒上傳課表（網頁 ☰ → 📋 我的日程）")
  const res = Device.screenResolution()
  const W = res.width, H = res.height, k = W / 390
  const ctx = new DrawContext()
  ctx.size = new Size(W, H); ctx.opaque = true; ctx.respectScreenScale = false

  // 底圖（等比例填滿）
  if (fm.fileExists(BG_PATH)) {{
    const bg = fm.readImage(BG_PATH)
    const sc = Math.max(W / bg.size.width, H / bg.size.height)
    const bw = bg.size.width * sc, bh = bg.size.height * sc
    ctx.drawImageInRect(bg, new Rect((W - bw) / 2, (H - bh) / 2, bw, bh))
  }} else {{
    ctx.setFillColor(new Color("#0e1522")); ctx.fillRect(new Rect(0, 0, W, H))
  }}
  ctx.setFillColor(new Color("#000000", WALL_DIM)); ctx.fillRect(new Rect(0, 0, W, H))

  const days = wk.days, n = days.length
  const top = H * WALL_TOP + 26 * k, bottom = H * WALL_BOTTOM
  const left = 50 * k, right = W - 12 * k
  const cw = (right - left) / n
  const t0 = toMin(wk.from), t1 = toMin(wk.to)
  const y = (hm) => top + (toMin(hm) - t0) / (t1 - t0) * (bottom - top)

  // 星期
  ctx.setTextAlignedCenter()
  days.forEach((dd, i) => {{
    const today = dd === wk.today
    ctx.setFont(today ? Font.boldSystemFont(12 * k) : Font.mediumSystemFont(12 * k))
    ctx.setTextColor(new Color("#ffffff", today ? 1 : 0.7))
    ctx.drawTextInRect(DAYS[dd], new Rect(left + i * cw, top - 24 * k, cw, 18 * k))
    if (today) {{ ctx.setFillColor(new Color("#ffffff", 0.9)); ctx.fillEllipse(new Rect(left + i * cw + cw / 2 - 2 * k, top - 6 * k, 4 * k, 4 * k)) }}
  }})
  // 左邊：整點刻度＋很淡的橫線（不再一列塞兩組時間）
  ctx.setTextAlignedRight()
  ctx.setFont(Font.mediumMonospacedSystemFont(9 * k))
  for (let m = Math.ceil(t0 / 60) * 60; m <= t1; m += 60) {{
    const yy = top + (m - t0) / (t1 - t0) * (bottom - top)
    ctx.setFillColor(new Color("#ffffff", 0.08)); ctx.fillRect(new Rect(left, yy, right - left, Math.max(1, 0.6 * k)))
    if (m < t1) {{ ctx.setTextColor(new Color("#ffffff", 0.6)); ctx.drawTextInRect(String(m / 60), new Rect(4 * k, yy - 5 * k, left - 10 * k, 12 * k)) }}
  }}

  // 同一天時間重疊的課：像行事曆那樣並排（分欄），不會疊在一起
  const lanes = []
  for (const dd of days) {{
    const list = wk.items.filter((it) => it.d === dd).map((it) => ({{ it, s: toMin(it.s), e: Math.max(toMin(it.e), toMin(it.s) + 20) }}))
      .sort((p, q) => p.s - q.s || q.e - p.e)
    let group = [], groupEnd = -1
    const flush = () => {{ const n = Math.max(...group.map((g) => g.lane)) + 1; group.forEach((g) => {{ g.of = n; lanes.push(g) }}); group = [] }}
    for (const g of list) {{
      if (group.length && g.s >= groupEnd) {{ flush(); groupEnd = -1 }}
      const used = group.filter((o) => o.e > g.s).map((o) => o.lane)
      let l = 0; while (used.includes(l)) l++
      g.lane = l; group.push(g); groupEnd = Math.max(groupEnd, g.e)
    }}
    if (group.length) flush()
  }}

  // 估字寬：中文一個字 ≈ 字級，英數字大約一半
  const textW = (t, fs) => [...t].reduce((a, ch) => a + (/[\u0000-ÿ]/.test(ch) ? (ch === " " ? 0.3 : 0.6) : 1.02) * fs, 0)
  function fit(name, room, w, h) {{
    for (let fs = 12 * k; fs >= 7.5 * k; fs -= 0.5 * k) {{
      const lh = fs * 1.2
      const lines = Math.ceil(textW(name, fs) / w)
      const roomH = room ? fs * 0.85 * 1.25 : 0
      if (lines * lh + roomH <= h) return {{ fs, lines, room: !!room }}
      if (lines * lh <= h && fs <= 9 * k) return {{ fs, lines, room: false }}   // 太擠就先不放教室
    }}
    const fs = 7.5 * k, lines = Math.max(1, Math.floor(h / (fs * 1.2)))
    return {{ fs, lines, room: false, cut: true }}
  }}

  for (const g of lanes) {{
    const it = g.it, col = days.indexOf(it.d)
    const pad = 2.5 * k, gap = 2 * k
    const colX = left + col * cw + pad, colW = cw - pad * 2
    const lw = (colW - gap * (g.of - 1)) / g.of
    const y0 = top + (g.s - t0) / (t1 - t0) * (bottom - top), y1 = top + (g.e - t0) / (t1 - t0) * (bottom - top)
    const r = new Rect(colX + g.lane * (lw + gap), y0 + 1.5 * k, lw, Math.max(16 * k, y1 - y0 - 3 * k))
    const p = new Path(); p.addRoundedRect(r, 8 * k, 8 * k)
    ctx.addPath(p)
    ctx.setFillColor(it.now ? new Color("#ff8fbf", 0.55) : new Color("#1a1f2b", it.d === wk.today ? 0.62 : 0.5))
    ctx.fillPath()
    ctx.addPath(p); ctx.setStrokeColor(new Color("#ffffff", it.d === wk.today ? 0.35 : 0.18)); ctx.setLineWidth(1 * k); ctx.strokePath()

    const ix = g.of > 1 ? 2 * k : 4 * k
    const inner = r.width - ix * 2, innerH = r.height - 6 * k
    const f = fit(it.what, it.where, inner, innerH)
    let name = it.what
    if (f.cut) {{   // 真的塞不下才截，盡量留多一點字
      while (name.length > 1 && Math.ceil(textW(name + "…", f.fs) / inner) > f.lines) name = name.slice(0, -1)
      if (name !== it.what) name += "…"
    }}
    const nameH = f.lines * f.fs * 1.2
    const blockH = nameH + (f.room ? f.fs * 0.85 * 1.25 : 0)
    const ty = r.y + Math.max(3 * k, (r.height - blockH) / 2)
    ctx.setTextAlignedCenter()
    ctx.setFont(Font.semiboldSystemFont(f.fs)); ctx.setTextColor(Color.white())
    ctx.drawTextInRect(name, new Rect(r.x + ix, ty, inner, nameH + 2 * k))
    if (f.room) {{
      ctx.setFont(Font.systemFont(f.fs * 0.85)); ctx.setTextColor(new Color("#ffffff", 0.75))
      ctx.drawTextInRect(it.where, new Rect(r.x + 1 * k, ty + nameH, r.width - 2 * k, f.fs * 1.2))
    }}
  }}
  return ctx.getImage()
}}

// ---------------- 主程式 ----------------
const mode = String(args.widgetParameter || "").trim()
const shortcutIn = String(args.shortcutParameter || (args.plainTexts || [])[0] || "").trim()

if (config.runsInWidget) {{
  const d = await getJSON("/api/widget", "wei_widget_cache")
  const fam = config.widgetFamily || "medium"
  const w = new ListWidget()
  w.url = BASE + "/"
  w.refreshAfterDate = new Date(Date.now() + 15 * 60 * 1000)   // iOS 自己決定確切時間，大約 15 分鐘
  if (fam.startsWith("accessory")) lockWidget(w, d, fam, mode)
  else await homeWidget(w, d, fam)
  Script.setWidget(w)
}} else if (shortcutIn.includes("桌布")) {{
  // 捷徑：Run Script（Parameter 填「桌布」）→ 設定桌布照片
  try {{ Script.setShortcutOutput(await makeWall()) }} catch (e) {{ Script.setShortcutOutput(String(e.message || e)) }}
}} else {{
  const a = new Alert()
  a.title = "%NAME%"
  a.addAction("看小工具（中型）")
  a.addAction("看鎖定畫面長方形")
  a.addAction("產生課表桌布")
  a.addAction("換桌布底圖")
  a.addCancelAction("取消")
  const i = await a.presentSheet()
  if (i === 0 || i === 1) {{
    const d = await getJSON("/api/widget", "wei_widget_cache")
    const w = new ListWidget()
    if (i === 0) {{ await homeWidget(w, d, "medium"); await w.presentMedium() }}
    else {{ w.backgroundColor = new Color("#22324a"); lockWidget(w, d, "accessoryRectangular", mode); await w.presentAccessoryRectangular() }}
  }} else if (i === 2 || i === 3) {{
    if (i === 3 || !(fm.fileExists(BG_PATH) || Keychain.contains("wei_wall_dark"))) await pickBackground()
    if (i === 2) {{
      try {{
        const img = await makeWall()
        Photos.save(img)
        await QuickLook.present(img, true)
        const ok = new Alert(); ok.title = "存到相簿了"; ok.message = "設定 → 桌布 → 新增 → 照片，選這張當鎖定畫面（記得關掉「景深效果」）。想每週自動換，看說明檔的捷徑做法。"; ok.addAction("好"); await ok.present()
      }} catch (e) {{ const er = new Alert(); er.title = "做不出來"; er.message = String(e.message || e); er.addAction("好"); await er.present() }}
    }}
  }}
}}
Script.complete()
"""
