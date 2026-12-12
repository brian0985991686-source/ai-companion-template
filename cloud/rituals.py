"""
🌅 每天的小儀式＋💧 健康提醒  rituals.py

一、小儀式（取代原本固定 8:00／23:00 的早安晚安）
  * 早安：照你的 📋 日程算「今天幾點起床」（有寫「起床」就照它，不然是今天第一件事前 45 分鐘，
    沒日程就平日 8:00、週末 9:30）。你那天早上已經先找她聊了，就不另外傳。
  * 晚安：照「明天第一件事」往回推 8.5 小時當睡覺時間（日程有寫「睡覺」就照它），前 30 分鐘傳晚安，
    順便邀你聊聊今天（睡前陪聊）。接下來一小時她講話會放輕放慢；你過了睡覺時間還在聊，她會催你去睡（只催一次）。
  * 你正在跟她聊的時候到點，就不另外傳，改成她回話時自然帶到。
  * 記得你提過的事：你說「明天考微積分」「下週六約會」「我感冒了」「要去看醫生」……不用 AI、用規則記下來
    （日程 Excel 裡的單次計畫也算）。當天早安幫你打氣，之後主動問結果／好點了沒，問過一次就不再問。
  * 早安、晚安各一次很短的 AI 呼叫（一天 2 次）；記事件、催睡、陪聊提示都不花 AI。

二、健康（照作息催，不是固定時間亂響；都是私訊，手機會跳）
  * 喝水：醒著的時候大約每 2 小時一次；考試、睡覺、開會、面試、開車時不吵，上課就等下課；
    你自己說「喝水了」就重新計時；你正在聊天時不另外傳，讓她順口提。生病時間隔縮短。
  * 吃藥：`!藥 睡前 過敏藥`、`!藥 早餐 維他命`、`!藥 21:30 鈣片`（起床／早餐／午餐／晚餐／睡前／幾點）。
    時間到放進 📅 行事曆提醒，沒按 ✅ 會繼續催。`!藥` 看清單、`!藥 刪 過敏藥` 刪掉。
  * 睡覺：就是上面的晚安＋超過睡覺時間會催。
  * 運動：一天最多一次，傍晚有空檔、今天還沒動過（沒聽你說、日程上也沒排）才叫你去動一動。生病不叫。
  * 喝水、運動用台詞表，不花 AI。

Discord 指令（只有你打的算）：
  !作息                 看她算出來的今天起床／睡覺時間、喝水和吃藥計畫
  !作息 起床 7:30       沒日程時用的起床時間（`!作息 週末起床 10:00`、`!作息 睡覺 0:30` 也可以）
  !記得                 看她記得你提過哪些事；`!記得 刪 2` 刪第 2 件
  !藥 …               見上面

Render 環境變數（都可以不加）：
  RITUALS=0             整個關掉（會改回原本固定 8:00／23:00 早安晚安、每小時喝水）
  RITUAL_LEAD=45        第一件事前幾分鐘算起床
  RITUAL_SLEEP_H=8.5    睡幾小時（往回推睡覺時間用）
  HEALTH_WATER=1        0＝不提醒喝水
  HEALTH_WATER_GAP=120  喝水間隔（分鐘）
  HEALTH_EXERCISE=1     0＝不叫你運動
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import json
import os
import random
import re
import time
from datetime import date, datetime, timedelta, timezone
from datetime import time as dtime

TW = timezone(timedelta(hours=8))
WEEK = "一二三四五六日"
KV = "ritual_state"          # 今天傳過什麼、喝水計時…
KV_EVENTS = "ritual_events"  # 他提過的事
KV_MEDS = "health_meds"
KV_PREFS = "ritual_prefs"

BUSY_RE = re.compile(r"考|睡|開會|會議|面試|口試|開車|騎車|簡報|上台")
CLASS_RE = re.compile(r"課|補習|實驗|上班|打工")
SLEEP_RE = re.compile(r"(?<!午)睡覺|(?<!午)就寢|(?<!午)睡$|^睡")
WAKE_RE = re.compile(r"起床|醒來")
SPORT_RE = re.compile(r"運動|跑步|慢跑|健身|重訓|打球|籃球|羽球|排球|桌球|游泳|散步|騎腳踏車|瑜珈|有氧|爬山|做操")
DRANK_RE = re.compile(r"喝(?:了|過|完)?(?:一?[杯口瓶])?水|水喝(?:了|完)|補水了")

WATER_LINES = [
    "{o}，喝水。現在。", "水杯拿起來，喝兩口再繼續。", "又兩個小時了欸，你喝水了沒。",
    "喂，水。不要跟我說等一下。", "再不喝水你會變魚乾喔。", "去裝杯水，順便站起來動一下。",
]
WATER_AFTER_CLASS = ["下課了吧？去裝杯水。", "{o}，下課先喝水，再滑手機。", "上完課了，水喝了沒？"]
WATER_SICK = ["你還在不舒服，多喝溫水，現在去。", "生病就要一直喝水，我會盯著你。"]
SPORT_LINES = [
    "{o}，今天還沒動吧？去走個二十分鐘。", "你今天坐整天了吧，起來動一動，我等你回來。",
    "現在有空吧？去運動，回來再跟我講。", "流點汗啦，不然晚上又睡不好。",
]

EV_CATS = [
    # (種類, 關鍵字, 事前怎麼做, 事後怎麼問)
    ("exam", r"考試|期中考?|期末考?|小考|段考|模擬考|模考|測驗|學測|統測|指考|會考|檢定|多益|雅思|托福|口試|"
     r"(?:要|得|明天|後天|今天|下午|早上|週.|禮拜.)考(?!慮|驗|古)|考完|考得",
     "幫他打氣", "問考得怎麼樣"),
    ("task", r"報告|簡報|上台|發表|面試|比賽|演出|表演|作品集|交件|deadline|死線",
     "幫他打氣", "問順不順利"),
    ("date", r"約會|見面|聚餐|聚會|出去玩|看電影|生日|旅行|出遊|露營|夜衝|唱歌",
     "問他準備好了沒", "問好不好玩"),
    ("doctor", r"看醫生|看病|回診|掛號|牙醫|打針|疫苗|抽血|健檢|開刀|手術",
     "提醒他別忘了", "問醫生怎麼說"),
    ("sick", r"感冒|發燒|生病|頭痛|頭好痛|肚子痛|胃痛|拉肚子|喉嚨痛|咳嗽|鼻塞|過敏|不舒服|受傷|扭到|經痛|很暈|頭暈",
     "", "問他好點了沒"),
]
PAST_RE = re.compile(r"考完|考得|考爛|考砸|考好|結束了|剛剛|剛才|今天[^明後]*了|完了")
NOT_ME_RE = re.compile(r"我(?:朋友|同學|室友|媽|爸|弟|妹|哥|姐|姊)|他(?:們)?(?:要|在|感冒|生病)|她(?:們)?(?:要|在|感冒|生病)")
# 🤒 生病只記「他自己真的不舒服」：在講角色（妳／你、生理期）、否定、問句、假設都不算
SICK_ABOUT_HER_RE = re.compile(rf"[妳你{_PN}]|她|鯨魚|生理期|月經|大姨媽|經痛|布洛芬|止痛藥|熱水袋|熱可可")
SICK_NEG_RE = re.compile(r"(?:沒有?|不會|不是|才沒|並沒|哪有|又沒|不要|別)(?:在|有|再|又)?$")
SICK_IFFY_RE = re.compile(r"會不會|如果|萬一|以為|是不是|有沒有|[？?嗎呢]\s*$")
SICK_DENY_RE = re.compile(r"好了|好多了|沒事了|康復|沒(?:有)?(?:生病|感冒|發燒|不舒服)|不是我|我很好|我沒事|才沒")


def is_my_sick(t, m):
    """m＝生病關鍵字的比對。只有他明確說自己不舒服才算。"""
    before = t[max(0, m.start() - 6): m.start()]
    if SICK_NEG_RE.search(before) or SICK_IFFY_RE.search(t):
        return False
    if SICK_ABOUT_HER_RE.search(t) and not re.search(rf"我[^妳你她{_PN}]{{0,4}}$", before):
        return False
    return True


def _int(name, d):
    try:
        return int(float(os.getenv(name, str(d)) or d))
    except ValueError:
        return d


def _float(name, d):
    try:
        return float(os.getenv(name, str(d)) or d)
    except ValueError:
        return d


def _on(name, d="1"):
    return str(os.getenv(name, d) or d).strip().lower() not in ("0", "false", "off", "no")


def now_tw():
    return datetime.now(TW)


def _hm(s):
    m = re.match(r"^\s*(\d{1,2})[:：點](\d{0,2})", str(s or ""))
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    return (h, mi) if h < 24 and mi < 60 else None


def _at(d, hm):
    return datetime.combine(d, dtime(*hm), tzinfo=TW)


def event_date(text, today):
    """抓句子裡的日期：今天／明天／後天／下週三／週五／12/24／12月24號。抓不到回 None。"""
    t = text
    if re.search(r"大後天", t):
        return today + timedelta(days=3)
    if re.search(r"後天", t):
        return today + timedelta(days=2)
    if re.search(r"明天|明早|明晚|明日", t):
        return today + timedelta(days=1)
    if re.search(r"昨天|昨晚", t):
        return today - timedelta(days=1)
    m = re.search(r"(下下|下)?(?:週|周|禮拜|星期)([一二三四五六日天])", t)
    if m:
        wd = 6 if m.group(2) == "天" else "一二三四五六日".index(m.group(2))
        if m.group(1) == "下":
            delta = (7 - today.weekday()) + wd
        elif m.group(1) == "下下":
            delta = (7 - today.weekday()) + wd + 7
        else:
            delta = (wd - today.weekday()) % 7
        return today + timedelta(days=delta)
    m = re.search(r"(\d{1,2})\s*[/月]\s*(\d{1,2})\s*[日號号]?", t)
    if m:
        mo, d = int(m.group(1)), int(m.group(2))
        try:
            x = date(today.year, mo, d)
            if x < today - timedelta(days=30):
                x = date(today.year + 1, mo, d)
            return x
        except ValueError:
            return None
    if re.search(r"今天|今晚|今早|等等|等一下|待會|晚點|現在|剛剛|剛才", t):
        return today
    return None


class Rituals:
    """service.rituals = Rituals(service, memory, ready, owner_name, channel_id)"""

    def __init__(self, service, memory, ready, owner_name=f"{_PU}", channel_id=None):
        self.service, self.memory, self.ready = service, memory, ready
        self.owner, self.channel_id = owner_name, channel_id
        self.on = _on("RITUALS")
        self.water_on = _on("HEALTH_WATER")
        self.sport_on = _on("HEALTH_EXERCISE")
        self.deliver = None          # bot.py 接上：async (text) → 私訊你（手機會跳）＋頻道留一則
        self._note = []              # 一次性提示（到期時間, 文字）：她下一次回話順口帶到
        self.last_user = 0.0

    # ---------- 存取 ----------
    def _get(self, key, default):
        try:
            v = json.loads(self.memory.kv_get(key, "") or "null")
            return default if v is None else v
        except Exception:
            return default

    def _set(self, key, val):
        self.memory.kv_set(key, json.dumps(val, ensure_ascii=False, separators=(",", ":")))

    def _state(self, today):
        st = self._get(KV, {})
        if st.get("d") != today.isoformat():
            st = {"d": today.isoformat(), "sent": [], "water_at": st.get("water_at", 0),
                  "sport": False, "meds": [], "bed_nag": False}
        return st

    # ---------- 今天的作息 ----------
    def _sched(self):
        sch = getattr(self.service, "schedule", None)
        try:
            return sch, (sch.data() if sch is not None and getattr(sch, "on", True) else None)
        except Exception:
            return sch, None

    def _items(self, d):
        sch, data = self._sched()
        if not data:
            return []
        try:
            return sch._day_items(d, data)
        except Exception:
            return []

    def plan(self, d=None):
        """回傳 {"wake": datetime, "bed": datetime, "why_wake", "why_bed", "first", "tomorrow_first"}"""
        d = d or now_tw().date()
        prefs = self._get(KV_PREFS, {})
        weekend = d.weekday() >= 5
        items = self._items(d)
        lead = _int("RITUAL_LEAD", 45)
        real = [x for x in items if not SLEEP_RE.search(x["what"]) and not WAKE_RE.search(x["what"])]
        wake_item = next((x for x in items if WAKE_RE.search(x["what"])), None)
        first = next((x for x in real if x["start"] >= "05:00"), None)
        if wake_item:
            wake, why_w = _at(d, _hm(wake_item["start"])), "日程上寫的起床"
        elif first:
            wake = _at(d, _hm(first["start"])) - timedelta(minutes=lead)
            why_w = "%s %s 前 %d 分鐘" % (first["start"], first["what"], lead)
        else:
            dflt = prefs.get("wake_we" if weekend else "wake") or ("09:30" if weekend else "08:00")
            wake, why_w = _at(d, _hm(dflt)), ("週末" if weekend else "平日") + "預設"
        wake = max(_at(d, (5, 30)), min(wake, _at(d, (11, 0))))

        tmr = d + timedelta(days=1)
        t_items = [x for x in self._items(tmr)
                   if not SLEEP_RE.search(x["what"]) and x["start"] >= "05:00"]
        sleep_item = next((x for x in items if SLEEP_RE.search(x["what"])), None)
        if sleep_item:
            hm = _hm(sleep_item["start"])
            bed = _at(d if hm[0] >= 12 else tmr, hm)
            why_b = "日程上寫的睡覺"
        elif t_items or self._items(tmr):
            tw = self.plan_wake_only(tmr)
            bed = tw - timedelta(hours=_float("RITUAL_SLEEP_H", 8.5))
            why_b = "明天 %s 起床往回推" % tw.strftime("%H:%M")
        else:
            dflt = prefs.get("bed") or "23:30"
            hm = _hm(dflt)
            bed = _at(d if hm[0] >= 12 else tmr, hm)
            why_b = "預設"
        bed = max(_at(d, (21, 30)), min(bed, _at(tmr, (1, 30))))
        return {"wake": wake, "bed": bed, "why_wake": why_w, "why_bed": why_b,
                "first": first, "tomorrow_first": t_items[0] if t_items else None}

    def plan_wake_only(self, d):
        p = self._get(KV_PREFS, {})
        items = self._items(d)
        w = next((x for x in items if WAKE_RE.search(x["what"])), None)
        if w:
            return _at(d, _hm(w["start"]))
        real = [x for x in items if not SLEEP_RE.search(x["what"]) and x["start"] >= "05:00"]
        if real:
            return _at(d, _hm(real[0]["start"])) - timedelta(minutes=_int("RITUAL_LEAD", 45))
        return _at(d, _hm(p.get("wake_we" if d.weekday() >= 5 else "wake") or
                          ("09:30" if d.weekday() >= 5 else "08:00")))

    def _now_items(self, now):
        sch, data = self._sched()
        if not data:
            return []
        try:
            st = sch.status(now) or {}
            return st.get("now") or []
        except Exception:
            return []

    # ---------- 他提過的事 ----------
    def events(self):
        evs = self._get(KV_EVENTS, [])
        if not isinstance(evs, list):
            return []
        # 舊版誤記的「生病」（其實在講角色、問句、否定）→ 自動當作已結束，她就不會再問
        bad = False
        for e in evs:
            if e.get("cat") == "sick" and not e.get("done") and not e.get("checked2"):
                said = str(e.get("said") or "")
                m = re.search(EV_CATS[-1][1], said)
                e["checked2"] = True
                bad = True
                if not m or SICK_DENY_RE.search(said) or not is_my_sick(said, m):
                    e["done"] = True
        if bad:
            self._set(KV_EVENTS, evs)
        return evs

    def scan(self, text):
        """他說的一句話裡有沒有考試、約會、生病…（不花 AI）。"""
        t = re.sub(r"<@!?\d+>|https?://\S+", "", str(text or "")).strip()
        if len(t) < 3 or t.startswith(("!", "！", "/")) or NOT_ME_RE.search(t):
            return
        if re.search(r"[？?]$", t) and not re.search(r"我", t):
            return
        today = now_tw().date()
        evs = self.events()
        changed = False
        for cat, pat, _pre, _post in EV_CATS:
            m = re.search(pat, t)
            if not m:
                continue
            d = event_date(t, today)
            if cat == "sick":
                if SICK_DENY_RE.search(t):
                    for e in evs:
                        if e["cat"] == "sick" and not e.get("done"):
                            e["done"] = True
                            changed = True
                    continue
                if not is_my_sick(t, m):
                    continue
                d = d or today
                # 同一場病：兩天內已經記過、還沒好 → 只更新那筆，不要每天多一筆、每天重問
                cur = next((e for e in evs if e["cat"] == "sick" and not e.get("done") and
                            date.fromisoformat(e["date"]) >= today - timedelta(days=2)), None)
                if cur:
                    cur["said"] = t[max(0, m.start() - 12): m.end() + 12].replace("\n", " ")[:50]
                    changed = True
                    continue
            elif d is None and PAST_RE.search(t):
                d = today
            if d is None or d < today - timedelta(days=1) or d > today + timedelta(days=60):
                continue
            what = m.group(0)
            if cat == "exam" and re.fullmatch(r".{0,3}考|考完|考得", what):
                what = "考試"
            snippet = t[max(0, m.start() - 12): m.end() + 12].replace("\n", " ")
            old = next((e for e in evs if e["cat"] == cat and e["date"] == d.isoformat()), None)
            if old:
                old["said"] = snippet[:50]
            else:
                evs.append({"cat": cat, "what": what, "said": snippet[:50], "date": d.isoformat(),
                            "at": time.time(), "cheered": False, "asked": False, "done": False})
            changed = True
        if changed:
            evs = [e for e in evs if date.fromisoformat(e["date"]) >= today - timedelta(days=5)][-20:]
            self._set(KV_EVENTS, evs)

    def _schedule_events(self, today):
        """日程 Excel 裡昨天／今天的單次計畫，也當成要關心的事。"""
        out = []
        for d in (today - timedelta(days=1), today):
            for x in self._items(d):
                if not x.get("once"):
                    continue
                for cat, pat, _a, _b in EV_CATS:
                    if re.search(pat, x["what"]):
                        out.append({"cat": cat, "what": x["what"], "said": "日程：%s %s" % (x["start"], x["what"]),
                                    "date": d.isoformat(), "sched": True})
                        break
        return out

    def _follow(self, today, now=None):
        """要關心的事：(事件, 'pre'|'post')，最多 3 件。"""
        now = now or now_tw()
        cats = {c[0]: c for c in EV_CATS}
        out = []
        seen = set()
        for e in self.events() + self._schedule_events(today):
            key = (e["cat"], e["date"])
            if key in seen or e.get("done"):
                continue
            seen.add(key)
            d = date.fromisoformat(e["date"])
            if e["cat"] == "sick":
                if not e.get("asked") and today - timedelta(days=2) <= d < today:
                    out.append((e, "post"))
                continue
            if d == today and not e.get("cheered") and cats[e["cat"]][2] and now.hour < 17:
                out.append((e, "pre"))
            elif (d < today or (d == today and now.hour >= 17)) and not e.get("asked") \
                    and d >= today - timedelta(days=2):
                out.append((e, "post"))
        return out[:3]

    def _follow_text(self, items, today):
        cats = {c[0]: c for c in EV_CATS}
        rows = []
        for e, kind in items:
            d = date.fromisoformat(e["date"])
            when = "今天" if d == today else "昨天" if d == today - timedelta(days=1) else "%d/%d" % (d.month, d.day)
            how = cats[e["cat"]][2] if kind == "pre" else cats[e["cat"]][3]
            rows.append("%s的「%s」（他說：「%s」）→ %s" % (when, e["what"], e["said"], how))
        return rows

    def _mark(self, items, field):
        if not items:
            return
        evs = self.events()
        keys = {(e["cat"], e["date"]) for e, _k in items}
        hit = False
        for e in evs:
            if (e["cat"], e["date"]) in keys:
                e[field] = True
                hit = True
        if not hit:                                    # 日程來的：存一筆標記，免得一直問
            for e, _k in items:
                evs.append(dict(e, cheered=field == "cheered", asked=field == "asked", done=False,
                                at=time.time()))
        self._set(KV_EVENTS, evs[-20:])

    def _check_asked(self, bot_text):
        """她回話裡講到那件事了 → 算問過／打氣過，不再提醒她。"""
        today = now_tw().date()
        items = self._follow(today)
        if not items:
            return
        hit = [(e, k) for e, k in items if e["what"] in bot_text or
               (e["cat"] == "sick" and re.search(r"好點|好一點|還痛|還燒|舒服", bot_text)) or
               (e["cat"] == "exam" and re.search(r"考得|考試", bot_text))]
        self._mark([x for x in hit if x[1] == "pre"], "cheered")
        self._mark([x for x in hit if x[1] == "post"], "asked")

    # ---------- 接線 ----------
    def install(self):
        if not self.on:
            return
        svc, mem = self.service, self.memory
        orig = svc._system

        def _system(*a, **k):
            base = orig(*a, **k)
            try:
                extra = self.prompt_text()
            except Exception as e:
                print("[儀式] 組提示失敗：%s" % str(e)[:100])
                extra = ""
            return base + ("\n\n" + extra if extra else "")
        svc._system = _system

        orig_commit = mem.commit_exchange

        def commit_exchange(channel_id, user_id, user_text, bot_text, *a, **k):
            out = orig_commit(channel_id, user_id, user_text, bot_text, *a, **k)
            try:
                self.after_turn(user_text or "", bot_text or "")
            except Exception as e:
                print("[儀式] 記事件失敗：%s" % str(e)[:100])
            return out
        mem.commit_exchange = commit_exchange

    def after_turn(self, user_text, bot_text):
        if not self.ready():
            return
        self.last_user = time.time()
        self.scan(user_text)
        now = now_tw()
        if DRANK_RE.search(user_text):
            st = self._state(now.date())
            st["water_at"] = time.time()
            self._set(KV, st)
        if SPORT_RE.search(user_text) and re.search(r"了|完|去|剛", user_text):
            st = self._state(now.date())
            st["sport"] = True
            self._set(KV, st)
        if bot_text:
            self._check_asked(bot_text)

    def _chatting(self):
        return time.time() - self.last_user < 10 * 60

    def prompt_text(self):
        if not self.on or not self.ready():
            return ""
        now = now_tw()
        o = self.owner
        parts = []
        # 一次性提示（到點時你們正在聊）
        notes = [n for t, n in self._note if t > time.time()]
        self._note = []
        parts += notes
        # 要關心的事
        rows = self._follow_text(self._follow(now.date(), now), now.date())
        if rows:
            parts.append("【%s之前提過的事】%s。找自然的時機提一次就好（不要硬塞、不要一次問完），問過了就不要再問。"
                         % (o, "；".join(rows)))
        # 睡前／超過睡覺時間
        p = self._today_plan(now)
        bed = p["bed"]
        if bed - timedelta(minutes=30) <= now < bed + timedelta(minutes=60):
            parts.append("【睡前】現在是%s快要睡覺的時間（他大概 %s 睡）。語氣放輕放慢、句子短一點，陪他聊今天過得怎樣，"
                         "聊到差不多就叫他去睡。" % (o, bed.strftime("%H:%M")))
        elif bed + timedelta(minutes=60) <= now < bed + timedelta(hours=5):
            st = self._state(p["day"])
            if not st.get("bed_nag"):
                st["bed_nag"] = True
                self._set(KV, st)
                tf = p.get("tomorrow_first")
                parts.append("【該睡了】已經比%s平常睡覺時間（%s）晚了 %d 分鐘%s。這次回話溫柔但堅定地叫他去睡，只催這一次。"
                             % (o, bed.strftime("%H:%M"), int((now - bed).total_seconds() // 60),
                                "，明天 %s 有%s" % (tf["start"], tf["what"]) if tf else ""))
        return "\n".join(parts)

    def _today_plan(self, now):
        """凌晨（還沒到今天起床時間）算前一天的作息。"""
        d = now.date()
        if now.hour < 5:
            d -= timedelta(days=1)
        p = self.plan(d)
        p["day"] = d
        return p

    # ---------- 每分鐘由 bot.py 呼叫 ----------
    def _studying(self):
        """📚 他正在陪讀模式專心（study.py）：喝水、運動提醒先不吵他，休息時她自己會叫他喝水、起來動。"""
        try:
            cur = self.service.study.now_state()
            return cur.get("phase") == "focus" and float(cur.get("end_at", 0)) > time.time()
        except Exception:
            return False

    async def tick(self):
        if not self.on or not self.ready():
            return
        now = now_tw()
        p = self._today_plan(now)
        st = self._state(p["day"])
        sent = st["sent"]
        try:
            if "morning" not in sent and p["wake"] <= now < p["wake"] + timedelta(hours=2):
                sent.append("morning")
                self._set(KV, st)
                await self._morning(now, p)
            elif "night" not in sent and p["bed"] - timedelta(minutes=30) <= now < p["bed"] + timedelta(hours=2):
                sent.append("night")
                self._set(KV, st)
                await self._night(now, p)
            else:
                await self._health(now, p, st)
        except Exception as e:
            print("[儀式] tick 失敗：%s" % str(e)[:150])

    async def _send(self, text, kind=None, record=None, push="chat"):
        if not text:
            return
        try:
            self.memory.add_message(self.channel_id, "assistant", text + ("\n[%s]" % record if record else ""))
        except Exception as e:
            print("[儀式] 寫聊天紀錄失敗：%s" % str(e)[:100])
        if self.deliver is not None:
            await self.deliver(text, push=push)          # push：手機推播用哪一種（chat／remind／health）
        if kind:
            nudge = getattr(self.service, "nudge", None)
            if nudge is not None:
                try:
                    nudge.mark_sent(kind, text)
                except Exception:
                    pass
        print("[儀式] %s" % text[:60])

    def _tone(self):
        """心情＋關係，給早安晚安用（一行）。"""
        bits = []
        try:
            m = self.service.body.mood()
            if m is not None:
                import feiyu_mood as fm
                bits.append("妳現在心情%s" % fm.mood_label(m.s["mood"]))
        except Exception:
            pass
        bond = getattr(self.service, "bond", None)
        if bond is not None:
            try:
                b = bond.brief()
                if b:
                    bits.append(b)
            except Exception:
                pass
        return ("（" + "；".join(bits) + "，語氣跟著調整）") if bits else ""

    def _day_text(self, d, now=None):
        items = [x for x in self._items(d) if not SLEEP_RE.search(x["what"]) and not WAKE_RE.search(x["what"])]
        if now is not None:
            items = [x for x in items if x["start"] >= now.strftime("%H:%M")]
        return "、".join("%s %s" % (x["start"], x["what"]) for x in items[:5])

    async def _morning(self, now, p):
        follow = self._follow(now.date(), now)
        sick = any(e["cat"] == "sick" for e, _k in follow)
        wx = await self._weather_hint(p)          # ☂️ 今天天氣＋要不要帶傘、穿外套（location.py，不花 AI）
        if self._chatting():
            self._note.append((time.time() + 1800, "【早安】你們早上已經在聊了，這次回話順口跟%s說聲早，不用另外問候。%s"
                               % (self.owner, "【今天天氣】%s，順口提醒他。" % wx if wx else "")))
            return
        o = self.owner
        day = self._day_text(now.date())
        rows = self._follow_text(follow[:2], now.date())
        prompt = ("（系統：現在 %s，%s剛起床的時間。這不是他打的字）主動傳一句早安給%s。%s%s%s%s"
                  "像真人傳訊息，%d 字以內，只挑一件事講（有要關心的事就先講那件），不要列行程表，"
                  "不要動作描寫、括號、表情符號。"
                  % (now.strftime("%H:%M"), o, o,
                     "今天他的安排：%s。" % day if day else "今天日程上沒排事。",
                     "要關心的事：%s。" % "；".join(rows) if rows else "",
                     ("【今天天氣】%s。天氣有建議（帶傘、穿外套）就一定要順口提醒，像女朋友叮嚀那樣，不要報氣象。" % wx)
                     if wx else "",
                     self._tone(), 60 if wx else 40))
        text = await self._quick(prompt)
        if not text:
            text = random.choice(["%s，早。起床了沒？" % o, "早安。今天也要好好吃早餐喔。",
                                  "醒了沒？%s" % ("今天有%s，加油。" % day.split("、")[0] if day else "")])
            if wx and "建議：" in wx:
                text += "今天" + re.sub(r"（[^）]*）", "", wx.split("建議：", 1)[1].split("、")[0]) + "喔。"
        self._mark([x for x in follow[:2] if x[1] == "pre"], "cheered")
        self._mark([x for x in follow[:2] if x[1] == "post"], "asked")
        await self._send(text, "greeting", "你跟%s說早安" % o)
        if sick:
            st = self._state(now.date())
            st["water_at"] = time.time() - 60 * 60       # 生病：早點提醒喝水
            self._set(KV, st)

    async def _weather_hint(self, p):
        loc = getattr(self.service, "location", None)
        if loc is None or os.getenv("MORNING_WEATHER", "1").strip() == "0":
            return ""
        try:
            if loc.depart_today() is not None:     # 🚶 有出門提醒的日子：天氣留給出門那句講，早安不重複
                return ""
        except Exception:
            pass
        try:
            import asyncio
            return await asyncio.wait_for(loc.morning_hint(p.get("first")), 20)
        except Exception as e:
            print("[儀式] 早上天氣失敗：%s" % str(e)[:80])
            return ""

    async def _night(self, now, p):
        o = self.owner
        tf = p.get("tomorrow_first")
        if self._chatting():
            self._note.append((time.time() + 3600,
                               "【晚安時間】差不多該睡了（%s 左右）%s。你們正在聊，這次回話自然帶一句叫他準備睡，不要突兀。"
                               % (p["bed"].strftime("%H:%M"), "，明天 %s 有%s" % (tf["start"], tf["what"]) if tf else "")))
            return
        follow = [x for x in self._follow(now.date(), now) if x[1] == "post"][:1]
        rows = self._follow_text(follow, now.date())
        tmr = self._tomorrow_events(p.get("day") or now.date())
        if tmr:
            rows.append("明天有%s → 叫他別緊張、早點睡" % "、".join(tmr))
        prompt = ("（系統：現在 %s，再半小時左右%s就該睡了（%s）。這不是他打的字）主動傳一句睡前的話給他：%s%s"
                  "叫他準備睡，再問一句今天過得怎樣、想不想跟妳聊一下（睡前陪聊）。%s"
                  "像真人傳訊息，45 字以內，語氣放輕，不要動作描寫、括號、表情符號。"
                  % (now.strftime("%H:%M"), o, p["bed"].strftime("%H:%M"),
                     "明天 %s 有%s，" % (tf["start"], tf["what"]) if tf else "",
                     "今天他的事：%s，" % "；".join(rows) if rows else "",
                     self._tone()))
        text = await self._quick(prompt)
        if not text:
            text = random.choice(["%s，差不多該準備睡了。今天過得怎樣？" % o,
                                  "快睡覺時間了喔。睡前要不要跟我說說今天？"])
        self._mark(follow, "asked")
        await self._send(text, None, "你跟%s說晚安、邀他睡前聊聊" % o)

    def _tomorrow_events(self, d):
        """明天的考試、報告、約會…（他說過的＋日程上的單次計畫）。"""
        t = (d + timedelta(days=1)).isoformat()
        out = [e["what"] for e in self.events() if e["date"] == t and e["cat"] != "sick"]
        for x in self._items(d + timedelta(days=1)):
            if x.get("once") and any(re.search(c[1], x["what"]) for c in EV_CATS) and x["what"] not in out:
                out.append(x["what"])
        return out[:2]

    async def _quick(self, prompt):
        if not getattr(self.service, "quick", None):
            return None
        try:
            import asyncio
            line = await asyncio.wait_for(self.service.quick(prompt, max_tokens=140), 30)
            return (line or "").strip().strip("「」\"")[:120] or None
        except Exception as e:
            print("[儀式] AI 台詞失敗，用台詞表：%s" % str(e)[:80])
            return None

    # ---------- 健康 ----------
    def meds(self):
        v = self._get(KV_MEDS, [])
        return v if isinstance(v, list) else []

    def _med_time(self, when, d, p):
        if when == "起床":
            return p["wake"] + timedelta(minutes=15)
        if when == "早餐":
            return p["wake"] + timedelta(minutes=40)
        if when in ("午餐", "晚餐"):
            for x in self._items(d):
                if when[0] in x["what"] and ("餐" in x["what"] or "飯" in x["what"]):
                    return _at(d, _hm(x["start"])) + timedelta(minutes=20)
            return _at(d, (12, 40) if when == "午餐" else (18, 50))
        if when == "睡前":
            return p["bed"] - timedelta(minutes=20)
        hm = _hm(when)
        return _at(d, hm) if hm else None

    async def _health(self, now, p, st):
        if now < p["wake"] or now >= p["bed"]:
            return
        changed = False
        # 💊 吃藥：時間到放進行事曆，沒按 ✅ 會被催
        rem = getattr(self.service, "reminders", None)
        for m in self.meds():
            key = m["name"] + "@" + m["when"]
            if key in st["meds"]:
                continue
            due = self._med_time(m["when"], p["day"], p)
            if due is None or now < due:
                continue
            st["meds"].append(key)
            changed = True
            if now - due > timedelta(hours=3):
                continue                                   # 開機太晚就不補了
            if rem is not None and getattr(rem, "on", False):
                try:
                    rem.add("吃%s" % m["name"], now, note="（健康）%s吃的藥" % m["when"], source="health")
                except Exception as e:
                    print("[健康] 加吃藥提醒失敗：%s" % str(e)[:80])
            else:
                await self._send("%s，%s了，去吃%s。" % (self.owner, m["when"], m["name"]), push="remind")
        # 💧 喝水
        if self.water_on:
            sick = any(e["cat"] == "sick" and not e.get("done") and
                       date.fromisoformat(e["date"]) >= p["day"] - timedelta(days=2) for e in self.events())
            gap = _int("HEALTH_WATER_GAP", 120) * (0.75 if sick else 1)
            last = max(float(st.get("water_at") or 0), p["wake"].timestamp() + 30 * 60 - gap * 60)
            due = time.time() - last >= gap * 60 and now < p["bed"] - timedelta(minutes=60)
            if due:
                cur = self._now_items(now)
                busy = any(BUSY_RE.search(x["what"]) for _s, _e, x in cur)
                in_class = any(CLASS_RE.search(x["what"]) for _s, _e, x in cur)
                if not busy and not in_class and not self._studying():
                    st["water_at"] = time.time()
                    changed = True
                    if self._chatting():
                        self._note.append((time.time() + 1800, "【喝水】%s已經一陣子沒喝水了，這次回話順口叫他喝水（一句就好）。" % self.owner))
                    else:
                        just_class = self._just_ended(now, CLASS_RE)
                        pool = WATER_SICK if sick else WATER_AFTER_CLASS if just_class else WATER_LINES
                        self._set(KV, st)
                        changed = False
                        await self._send(random.choice(pool).format(o=self.owner), None, "你提醒%s喝水" % self.owner, push="health")
        # 🏃 運動：傍晚有空、今天還沒動過，一天一次
        if self.sport_on and not st.get("sport") and 16 <= now.hour < 21 and not self._chatting() and not self._studying():
            items = self._items(p["day"])
            sick = any(e["cat"] == "sick" and not e.get("done") and
                       date.fromisoformat(e["date"]) >= p["day"] - timedelta(days=2) for e in self.events())
            planned = any(SPORT_RE.search(x["what"]) for x in items)
            soon = [x for x in items if now.strftime("%H:%M") <= x["start"] <=
                    (now + timedelta(minutes=60)).strftime("%H:%M")]
            if planned or sick:
                st["sport"] = True
                changed = True
            elif not self._now_items(now) and not soon and p["bed"] - now > timedelta(hours=2) \
                    and random.random() < 0.03:              # 空檔裡隨機挑一個時間點
                st["sport"] = True
                self._set(KV, st)
                changed = False
                await self._send(random.choice(SPORT_LINES).format(o=self.owner), None, "你叫%s去運動" % self.owner, push="health")
        if changed:
            self._set(KV, st)

    def _just_ended(self, now, pat):
        for s, e, x in self._now_items(now - timedelta(minutes=10)):
            if pat.search(x["what"]) and e <= now:
                return True
        return False

    # ---------- Discord 指令 ----------
    def plan_text(self):
        now = now_tw()
        p = self._today_plan(now)
        lines = ["🌅 起床 %s（%s）" % (p["wake"].strftime("%H:%M"), p["why_wake"]),
                 "🌙 睡覺 %s（%s），前 30 分鐘說晚安" % (p["bed"].strftime("%H:%M"), p["why_bed"])]
        if self.water_on:
            lines.append("💧 喝水：醒著的時候約每 %d 分鐘，上課等下課、考試睡覺不吵" % _int("HEALTH_WATER_GAP", 120))
        meds = self.meds()
        if meds:
            lines.append("💊 吃藥：" + "、".join(
                "%s %s（%s）" % (m["when"], m["name"],
                                (self._med_time(m["when"], p["day"], p) or now).strftime("%H:%M")) for m in meds))
        else:
            lines.append("💊 吃藥：還沒設（`!藥 睡前 過敏藥`）")
        if self.sport_on:
            lines.append("🏃 運動：傍晚有空檔、今天還沒動過才叫一次")
        lines.append("沒日程時：平日 %s 起、週末 %s 起（`!作息 起床 7:30`／`!作息 週末起床 10:00`／`!作息 睡覺 0:30`）" % (
            self._get(KV_PREFS, {}).get("wake") or "08:00", self._get(KV_PREFS, {}).get("wake_we") or "09:30"))
        return "\n".join(lines)

    def events_text(self):
        evs = self.events()
        if not evs:
            return "我目前沒記著什麼事。你跟我說「明天要考試」「我感冒了」我就會記得。"
        return "我記得：\n" + "\n".join(
            "%d. %s %s（%s）%s" % (i + 1, e["date"][5:].replace("-", "/"), e["what"], e["said"],
                                   "✔" if e.get("asked") or e.get("done") else "")
            for i, e in enumerate(evs)) + "\n（`!記得 刪 2` 刪掉第 2 件）"

    async def handle_discord(self, message, content, owner_id=None):
        if not self.on:
            return False
        t = (content or "").strip()
        m = re.match(r"^[!！](作息|記得|藥)\s*(.*)$", t)
        if not m:
            return False
        if owner_id and message.author.id != owner_id:
            return True
        cmd, arg = m.group(1), m.group(2).strip()
        reply = ""
        if cmd == "作息":
            m2 = re.match(r"^(週末起床|起床|睡覺)\s*(\d{1,2}[:：點]\d{0,2})", arg)
            if m2:
                hm = _hm(m2.group(2))
                prefs = self._get(KV_PREFS, {})
                prefs[{"週末起床": "wake_we", "起床": "wake", "睡覺": "bed"}[m2.group(1)]] = "%02d:%02d" % hm
                self._set(KV_PREFS, prefs)
                reply = "好，記住了。\n"
            reply += self.plan_text()
        elif cmd == "記得":
            m2 = re.match(r"^(?:刪|删|刪除)\s*(\d+)", arg)
            if m2:
                evs = self.events()
                i = int(m2.group(1)) - 1
                if 0 <= i < len(evs):
                    x = evs.pop(i)
                    self._set(KV_EVENTS, evs)
                    reply = "好，%s 那件我不記了。" % x["what"]
                else:
                    reply = "沒有第 %s 件。" % m2.group(1)
            else:
                reply = self.events_text()
        else:
            meds = self.meds()
            m2 = re.match(r"^(?:刪|删|刪除)\s*(.+)$", arg)
            m3 = re.match(r"^(起床|早餐|午餐|晚餐|睡前|\d{1,2}[:：點]\d{0,2})\s*(?:後|前|吃)?\s*(.+)$", arg)
            if m2:
                n = m2.group(1).strip()
                left = [x for x in meds if x["name"] != n]
                self._set(KV_MEDS, left)
                reply = "%s 刪掉了。" % n if len(left) < len(meds) else "清單裡沒有%s。" % n
            elif m3:
                when = m3.group(1)
                if _hm(when):
                    when = "%02d:%02d" % _hm(when)
                name = m3.group(2).strip()[:20]
                meds = [x for x in meds if not (x["name"] == name and x["when"] == when)]
                meds.append({"name": name, "when": when})
                self._set(KV_MEDS, meds[:12])
                reply = "記下了，每天%s叫你吃%s，沒按 ✅ 我會一直催。" % (when, name)
            elif arg:
                reply = "格式：`!藥 睡前 過敏藥`、`!藥 早餐 維他命`、`!藥 21:30 鈣片`、`!藥 刪 過敏藥`"
            else:
                reply = ("💊 " + "、".join("%s %s" % (x["when"], x["name"]) for x in meds)) if meds else \
                    "還沒設要吃的藥。`!藥 睡前 過敏藥` 這樣加。"
        await message.reply(reply[:1900], mention_author=False)
        return True
