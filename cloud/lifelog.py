"""
📈 生活紀錄  lifelog.py（2026-12-08 新增）

三件事放在一起，因為每週報告要一起看：

✅ 習慣打卡
  * 手機 ☰ →「習慣打卡」：新增想養成的習慣（喝水、運動、背單字…），每天點一下打卡。
  * Discord：!習慣（看今天）、!習慣 新增 運動 🏃、!習慣 刪除 運動、!打卡 運動（只有一個習慣時 !打卡 就好）
  * 連續天數（streak）＋最長紀錄。晚上 HABIT_REMIND（預設 21:30）還有沒打的，她會提醒一次（台詞，不花 AI）。
  * 連續 3 天以上斷掉，隔天早上她會鼓勵你重新開始（一次）。
  * 她聊天時知道你今天打了哪些、還沒打哪些（系統提示多一行）。

😴 睡眠紀錄（自動推算，不用自己填）
  * 她看得到的「你醒著」：跟她聊天（Discord／網頁）、手機網頁開著、電腦版的解鎖／鎖螢幕／開關機／正在用電腦。
  * 晚上最後一次醒著 → 早上第一次醒著，中間空了 3 小時以上（SLEEP_GAP_H）就算一晚：幾點睡、幾點起、睡多久。
    （開始睡要在 19:00～05:59、起床在 04:00～13:59；一天只算一晚，以第一次為準）
  * 只算得到她看得到的：你關掉網頁後躺著滑別的 App，她不知道，會算成比較早睡。可以在面板手動改。
  * 早上她知道你昨晚睡多久；這週睡太少／太晚睡，晚上聊天她會唸你；連 3 天睡不到 6 小時，晚上會主動叫你早點睡。

📚 每週報告（週一早上 9 點後，Discord＋手機跳出來）
  * 讀書：手機番茄鐘（study.py）＋電腦版專注陪伴（desktop_life.py 送上來的專注時間）
  * 睡眠：平均幾點睡、幾點起、睡幾小時、哪天最晚
  * 習慣：每個習慣這週打了幾天、目前連續幾天
  * 最後是她的一段評語（一次很短的 AI 呼叫；失敗就用台詞）
  * 隨時看：手機 ☰ →「每週報告」或 Discord !週報

網址
  手機  GET /api/lifelog、POST /api/lifelog（WEB_ACCESS_TOKEN／記住這台裝置）
  桌面  POST /pet/presence {"kind":"active|lock|unlock|on|off"}、POST /pet/focus {"min":50,"what":"VS Code"}
        （Bearer PET_API_TOKEN，跟桌寵其他入口同一把）

Render 環境變數（都可以不加）：
  LIFELOG=0            整個關掉
  HABIT_REMIND=21:30   晚上幾點提醒還沒打卡的（空白＝不提醒）
  SLEEP_GAP_H=3        空了幾小時算「睡了一覺」
  SLEEP_WANT_H=7       你想睡幾小時（用來判斷「睡太少」）
  WEEKLY_REPORT=0      不要每週一自動傳報告（面板和 !週報 還是可以看）
"""
import hmac
import os
import random
import re
import time
from datetime import datetime, timedelta, timezone

from ks_common import Store, env_on, start_loop, tell_owner

TW = timezone(timedelta(hours=8))
KV_SLEEP = "sleep_log"
KV_HABIT = "habits"
KV_FOCUS = "desk_focus"
KV_STATE = "lifelog_state"
KV_REPORTS = "weekly_reports"

GN_RE = re.compile(r"晚安|我去睡|去睡了|要睡了|睡覺了|先睡了|good ?night", re.I)
MORNING_RE = re.compile(r"早安|早啊|起床了|我醒了|醒來了|good ?morning", re.I)
HABIT_EMOJI = ["✅", "💧", "🏃", "📖", "🧘", "🦷", "💊", "🥗", "🛏️", "✍️"]

REMIND_LINES = ["今天的打卡還沒完成喔：{left}。睡前弄一下？", "欸，{left} 今天還沒打卡。", "提醒你：{left}，做完跟我說。"]
BREAK_LINES = ["昨天「{name}」斷了（之前連續 {n} 天）。沒關係，今天重新開始，我陪你。",
               "「{name}」昨天漏了一天，之前撐了 {n} 天很厲害欸。今天補回來就好。"]
SLEEP_NAG_LINES = ["你這幾天都睡不到 6 小時，今天早點睡好不好。", "連續好幾天睡很少了……今天不准熬夜。"]
REPORT_LINES = ["這週辛苦了，下週也一起加油。", "整體還不錯，不過睡覺那邊我會盯著你。", "看完了，下週要比這週更好喔。"]


def _now():
    return datetime.now(TW)


def _day(dt=None):
    return (dt or _now()).strftime("%Y-%m-%d")


def _hm(ts):
    return datetime.fromtimestamp(ts, TW).strftime("%H:%M")


def _int(name, default):
    try:
        return int(float(os.getenv(name, str(default)) or default))
    except ValueError:
        return default


def _clip(s, n):
    return str(s or "").strip()[:n]


def _bed_minutes(hm):
    """把睡覺時間換成「從傍晚 18:00 算起幾分鐘」，跨午夜才好平均（23:30 → 330、01:00 → 420）。"""
    h, m = map(int, hm.split(":"))
    v = h * 60 + m - 18 * 60
    return v + 24 * 60 if v < 0 else v


def _from_bed_minutes(v):
    v = int(round(v)) + 18 * 60
    return "%02d:%02d" % ((v // 60) % 24, v % 60)


def _fmt_h(mins):
    return "%.1f" % (mins / 60.0)


class LifeLog:
    """service.lifelog = LifeLog(service, memory, ready, owner_name, channel_id)"""

    def __init__(self, service, memory, ready, owner="你", channel_id=None):
        self.service, self.memory, self.ready = service, memory, ready
        self.owner, self.channel_id = owner, channel_id
        self.on = env_on("LIFELOG")
        self.db = Store(memory)
        self._last = 0.0                 # 最後一次「醒著」（記憶體；每 5 分鐘或重要事件才寫進資料庫）
        self._saved_last = 0.0
        self._report_ai_at = 0.0

    # ======================================================================
    # 😴 睡眠
    # ======================================================================
    def _sleep(self):
        s = self.db.get(KV_SLEEP, {})
        if not isinstance(s, dict):
            s = {}
        s.setdefault("last", 0.0)
        s.setdefault("nights", [])
        return s

    def activity(self, src="chat", kind="active", at=None):
        """你醒著的證據。src：chat／web／desk；kind：active／gn（說晚安）／morning／lock／unlock／on／off。"""
        if not self.on or not self.ready():
            return None
        t = float(at or time.time())
        s = self._sleep()
        last = max(float(s.get("last") or 0), self._last)
        night = None
        gap = t - last
        if last and gap >= _int("SLEEP_GAP_H", 3) * 3600 and gap <= 16 * 3600:
            bh = datetime.fromtimestamp(last, TW).hour
            wh = datetime.fromtimestamp(t, TW).hour
            # 睡覺要在 19:00～隔天 05:59 之間開始、起床在 04:00～13:59 之間（早上醒來後下午才又出現，不算睡覺）
            if (bh >= 19 or bh < 6) and 4 <= wh < 14:
                night = {"day": _day(datetime.fromtimestamp(t, TW)), "bed": _hm(last), "wake": _hm(t),
                         "min": int(gap / 60), "bed_ts": int(last), "wake_ts": int(t),
                         "by": s.get("last_src", "") + "→" + src}
                if any(n.get("day") == night["day"] for n in s["nights"]):
                    night = None                     # 這天已經有一晚了（或你手動改過）：以第一次為準
                else:
                    s["nights"] = sorted(s["nights"] + [night], key=lambda n: n["day"])[-60:]
                    print("[睡眠] %s 睡、%s 起，%s 小時" % (night["bed"], night["wake"], _fmt_h(night["min"])))
        if t >= last:
            self._last = t
            s["last"] = t
            s["last_src"] = "%s:%s" % (src, kind)
        if kind == "gn":
            s["gn_at"] = t
        important = night is not None or kind in ("gn", "lock", "off", "morning") or t - self._saved_last > 300
        if important:
            self.db.set(KV_SLEEP, s)
            self._saved_last = t
        return night

    def nights(self, n=7):
        return self._sleep()["nights"][-n:]

    def sleep_summary(self, days=7, end=None):
        end = end or _now().date()
        start = end - timedelta(days=days - 1)
        ns = [x for x in self._sleep()["nights"] if start.isoformat() <= x["day"] <= end.isoformat()]
        if not ns:
            return {"n": 0, "nights": []}
        avg_min = sum(x["min"] for x in ns) / len(ns)
        avg_bed = sum(_bed_minutes(x["bed"]) for x in ns) / len(ns)
        avg_wake = sum(int(x["wake"][:2]) * 60 + int(x["wake"][3:]) for x in ns) / len(ns)
        latest = max(ns, key=lambda x: _bed_minutes(x["bed"]))
        short = sum(1 for x in ns if x["min"] < 6 * 60)
        return {"n": len(ns), "avg_min": int(avg_min), "avg_bed": _from_bed_minutes(avg_bed),
                "avg_wake": "%02d:%02d" % (int(avg_wake) // 60, int(avg_wake) % 60),
                "latest": {"day": latest["day"], "bed": latest["bed"]}, "short": short, "nights": ns}

    def fix_night(self, day, bed, wake):
        """手動改一晚（面板用）。bed、wake 是 HH:MM。"""
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", day or "") or not all(re.match(r"^\d{1,2}:\d{2}$", x or "") for x in (bed, wake)):
            return False
        bm = _bed_minutes(bed) + 18 * 60
        wm = int(wake.split(":")[0]) * 60 + int(wake.split(":")[1]) + 24 * 60
        mins = wm - bm if wm > bm else wm - bm + 24 * 60
        mins = max(30, min(16 * 60, mins))
        s = self._sleep()
        ns = [n for n in s["nights"] if n.get("day") != day]
        ns.append({"day": day, "bed": "%02d:%s" % (int(bed.split(":")[0]), bed.split(":")[1]),
                   "wake": "%02d:%s" % (int(wake.split(":")[0]), wake.split(":")[1]), "min": mins, "fixed": True, "by": "手動"})
        s["nights"] = sorted(ns, key=lambda n: n["day"])[-60:]
        self.db.set(KV_SLEEP, s)
        return True

    def del_night(self, day):
        s = self._sleep()
        s["nights"] = [n for n in s["nights"] if n.get("day") != day]
        self.db.set(KV_SLEEP, s)

    # ======================================================================
    # ✅ 習慣打卡
    # ======================================================================
    def _habits(self):
        h = self.db.get(KV_HABIT, {})
        if not isinstance(h, dict):
            h = {}
        h.setdefault("list", [])
        h.setdefault("done", {})
        h.setdefault("seq", 0)
        return h

    def _find(self, h, key):
        key = str(key or "").strip()
        for x in h["list"]:
            if x["id"] == key or x["name"] == key:
                return x
        for x in h["list"]:
            if key and (key in x["name"] or x["name"] in key):
                return x
        return None

    def add_habit(self, name, emoji=""):
        name = _clip(name, 16)
        if not name:
            return None, "名字不能空白"
        h = self._habits()
        if self._find(h, name) and self._find(h, name)["name"] == name:
            return None, "已經有「%s」了" % name
        if len(h["list"]) >= 12:
            return None, "最多 12 個習慣，先刪掉一個"
        h["seq"] += 1
        x = {"id": "h%d" % h["seq"], "name": name, "emoji": _clip(emoji, 4) or HABIT_EMOJI[(h["seq"] - 1) % len(HABIT_EMOJI)],
             "since": _day()}
        h["list"].append(x)
        self.db.set(KV_HABIT, h)
        return x, "新增了 %s %s" % (x["emoji"], name)

    def del_habit(self, key):
        h = self._habits()
        x = self._find(h, key)
        if not x:
            return False
        h["list"] = [y for y in h["list"] if y["id"] != x["id"]]
        h["done"].pop(x["id"], None)
        self.db.set(KV_HABIT, h)
        return True

    def check(self, key, done=True, day=None):
        h = self._habits()
        x = self._find(h, key)
        if not x:
            return None
        day = day or _day()
        days = set(h["done"].get(x["id"], []))
        if done:
            days.add(day)
        else:
            days.discard(day)
        cutoff = (_now() - timedelta(days=400)).strftime("%Y-%m-%d")
        h["done"][x["id"]] = sorted(d for d in days if d >= cutoff)
        self.db.set(KV_HABIT, h)
        return x

    @staticmethod
    def _streak(days, today):
        """連續天數：今天打了從今天算；今天還沒打，從昨天算（今天還有機會）。"""
        ds = set(days)
        d = today if today.isoformat() in ds else today - timedelta(days=1)
        n = 0
        while d.isoformat() in ds:
            n += 1
            d -= timedelta(days=1)
        return n

    @staticmethod
    def _best(days):
        best = cur = 0
        prev = None
        for s in sorted(days):
            d = datetime.strptime(s, "%Y-%m-%d").date()
            cur = cur + 1 if prev and (d - prev).days == 1 else 1
            best = max(best, cur)
            prev = d
        return best

    def habit_view(self):
        h = self._habits()
        today = _now().date()
        out = []
        for x in h["list"]:
            days = h["done"].get(x["id"], [])
            ds = set(days)
            out.append({**x, "today": today.isoformat() in ds, "streak": self._streak(days, today),
                        "best": self._best(days),
                        "last14": [(today - timedelta(days=i)).isoformat() in ds for i in range(13, -1, -1)]})
        return out

    # ======================================================================
    # 🖥️ 電腦版專注時間
    # ======================================================================
    def add_focus(self, mins, what=""):
        mins = max(1, min(600, int(mins or 0)))
        log = self.db.get(KV_FOCUS, [])
        if not isinstance(log, list):
            log = []
        day = _day()
        if not log or log[-1].get("day") != day:
            log.append({"day": day, "min": 0, "n": 0, "longest": 0, "what": []})
        d = log[-1]
        d["min"] += mins
        d["n"] += 1
        d["longest"] = max(d["longest"], mins)
        w = _clip(what, 24)
        if w and w not in d["what"]:
            d["what"] = (d["what"] + [w])[-5:]
        self.db.set(KV_FOCUS, log[-45:])
        return d

    # ======================================================================
    # 📚 每週報告
    # ======================================================================
    def week_data(self, end=None):
        """end 那天往回 7 天（含）。預設：到今天。"""
        end = end or _now().date()
        start = end - timedelta(days=6)
        a, b = start.isoformat(), end.isoformat()
        study = [x for x in (self.db.get("study_log", []) or []) if a <= x.get("day", "") <= b]
        focus = [x for x in (self.db.get(KV_FOCUS, []) or []) if a <= x.get("day", "") <= b]
        tasks = []
        for x in study:
            for t in x.get("tasks", []):
                if t not in tasks:
                    tasks.append(t)
        whats = []
        for x in focus:
            for t in x.get("what", []):
                if t not in whats:
                    whats.append(t)
        per_day = {}
        for x in study:
            per_day[x["day"]] = per_day.get(x["day"], 0) + int(x.get("min", 0))
        for x in focus:
            per_day[x["day"]] = per_day.get(x["day"], 0) + int(x.get("min", 0))
        best_day = max(per_day.items(), key=lambda kv: kv[1]) if per_day else None
        h = self._habits()
        habits = []
        for x in h["list"]:
            days = [d for d in h["done"].get(x["id"], []) if a <= d <= b]
            habits.append({"name": x["name"], "emoji": x["emoji"], "days": len(days),
                           "streak": self._streak(h["done"].get(x["id"], []), end)})
        return {
            "from": a, "to": b,
            "study": {"pomos": sum(x.get("pomos", 0) for x in study), "min": sum(x.get("min", 0) for x in study),
                      "tasks": tasks[:6]},
            "desk": {"min": sum(x.get("min", 0) for x in focus), "n": sum(x.get("n", 0) for x in focus),
                     "longest": max([x.get("longest", 0) for x in focus] or [0]), "what": whats[:6]},
            "total_min": sum(per_day.values()),
            "best_day": {"day": best_day[0], "min": best_day[1]} if best_day else None,
            "sleep": self.sleep_summary(7, end),
            "habits": habits,
        }

    def report_text(self, w, comment=""):
        L = ["📈 每週報告（%s ～ %s）" % (w["from"][5:].replace("-", "/"), w["to"][5:].replace("-", "/"))]
        st, dk = w["study"], w["desk"]
        if w["total_min"]:
            L.append("📚 讀書／專注：共 %s 小時" % _fmt_h(w["total_min"]))
            if st["min"]:
                L.append("   ・手機番茄鐘 %d 個、%d 分鐘%s" % (st["pomos"], st["min"], "（%s）" % "、".join(st["tasks"]) if st["tasks"] else ""))
            if dk["min"]:
                L.append("   ・電腦專注 %d 段、%d 分鐘，最長一次 %d 分鐘" % (dk["n"], dk["min"], dk["longest"]))
            if w["best_day"]:
                L.append("   ・最認真的一天：%s（%d 分鐘）" % (w["best_day"]["day"][5:].replace("-", "/"), w["best_day"]["min"]))
        else:
            L.append("📚 讀書／專注：這週沒有紀錄")
        sl = w["sleep"]
        if sl.get("n"):
            L.append("😴 睡眠（%d 晚）：平均 %s 睡、%s 起，睡 %s 小時" % (sl["n"], sl["avg_bed"], sl["avg_wake"], _fmt_h(sl["avg_min"])))
            L.append("   ・最晚：%s %s 才睡%s" % (sl["latest"]["day"][5:].replace("-", "/"), sl["latest"]["bed"],
                                         "；有 %d 晚睡不到 6 小時" % sl["short"] if sl["short"] else ""))
        else:
            L.append("😴 睡眠：還沒有紀錄（跟她聊天、開網頁或電腦版，她才算得出來）")
        if w["habits"]:
            L.append("✅ 習慣：" + "、".join("%s%s %d/7%s" % (x["emoji"], x["name"], x["days"],
                                                           "（連續 %d 天）" % x["streak"] if x["streak"] >= 3 else "")
                                           for x in w["habits"]))
        if comment:
            L.append("")
            L.append("💬 " + comment)
        return "\n".join(L)

    async def comment(self, w):
        facts = []
        if w["total_min"]:
            facts.append("讀書／專注共 %s 小時" % _fmt_h(w["total_min"]))
        else:
            facts.append("這週沒有讀書紀錄")
        sl = w["sleep"]
        if sl.get("n"):
            facts.append("平均 %s 睡、睡 %s 小時%s" % (sl["avg_bed"], _fmt_h(sl["avg_min"]),
                                                "，%d 晚睡不到 6 小時" % sl["short"] if sl["short"] else ""))
        if w["habits"]:
            facts.append("習慣：" + "、".join("%s %d/7 天" % (x["name"], x["days"]) for x in w["habits"]))
        prompt = ("（系統：這不是%s打的字）這是%s這一週的紀錄：%s。用妳的語氣給他一段週報評語，"
                  "先誇做得好的、再點一件下週要改的，60 字以內，只寫說出口的話，不要動作描寫、括號、表情符號。"
                  % (self.owner, self.owner, "；".join(facts)))
        try:
            import asyncio
            text = await asyncio.wait_for(self.service.quick(prompt, max_tokens=160), 30)
            text = (text or "").strip().strip("「」\"").replace("\n", " ")[:160]
            if text:
                return text
        except Exception as e:
            print("[週報] AI 評語失敗，用台詞：%s" % str(e)[:80])
        return random.choice(REPORT_LINES)

    async def build_report(self, end=None, use_ai=True):
        w = self.week_data(end)
        c = await self.comment(w) if use_ai else ""
        return w, self.report_text(w, c), c

    # ======================================================================
    # 背景：每 5 分鐘
    # ======================================================================
    def _state(self):
        s = self.db.get(KV_STATE, {})
        return s if isinstance(s, dict) else {}

    async def tick(self):
        if not self.on or not self.ready():
            return
        now = _now()
        st = self._state()
        changed = False
        today = now.date().isoformat()
        # 每週一 9:00 後：上週報告
        if os.getenv("WEEKLY_REPORT", "1").strip() != "0" and now.weekday() == 0 and now.hour >= 9:
            if st.get("weekly") != today:
                st["weekly"] = today
                changed = True
                self.db.set(KV_STATE, st)
                w, text, c = await self.build_report(now.date() - timedelta(days=1))
                reps = self.db.get(KV_REPORTS, []) or []
                reps = [r for r in reps if r.get("to") != w["to"]] + [{"from": w["from"], "to": w["to"], "text": text}]
                self.db.set(KV_REPORTS, reps[-8:])
                await tell_owner(self.service, self.memory, self.channel_id, text, "weekly")
                print("[週報] 傳了 %s～%s" % (w["from"], w["to"]))
        # 晚上：還沒打卡
        rm = (os.getenv("HABIT_REMIND", "21:30") or "").strip()
        if re.match(r"^\d{1,2}:\d{2}$", rm) and st.get("habit_remind") != today:
            hh, mm = map(int, rm.split(":"))
            if (now.hour, now.minute) >= (hh, mm) and now.hour < 24:
                left = [x for x in self.habit_view() if not x["today"]]
                st["habit_remind"] = today
                changed = True
                if left:
                    names = "、".join(x["emoji"] + x["name"] for x in left[:4])
                    await tell_owner(self.service, self.memory, self.channel_id,
                                     random.choice(REMIND_LINES).format(left=names), "habit")
        # 早上：連續 3 天以上斷掉 → 鼓勵
        if 8 <= now.hour < 12 and st.get("habit_break") != today:
            st["habit_break"] = today
            changed = True
            h = self._habits()
            y = now.date() - timedelta(days=1)
            for x in h["list"]:
                days = h["done"].get(x["id"], [])
                if y.isoformat() in days:
                    continue
                n = self._streak(days, y - timedelta(days=1))
                if n >= 3:
                    await tell_owner(self.service, self.memory, self.channel_id,
                                     random.choice(BREAK_LINES).format(name=x["name"], n=n), "habit")
                    break
        # 晚上 22:30～23:30：連 3 晚睡不到 6 小時，你還醒著 → 叫你早點睡
        if (now.hour == 22 and now.minute >= 30 or now.hour == 23 and now.minute < 30) and st.get("sleep_nag") != today:
            ns = self.nights(3)
            if len(ns) == 3 and all(n["min"] < 6 * 60 for n in ns) and time.time() - self._last < 20 * 60:
                st["sleep_nag"] = today
                changed = True
                await tell_owner(self.service, self.memory, self.channel_id, random.choice(SLEEP_NAG_LINES), "sleep")
        if changed:
            self.db.set(KV_STATE, st)

    # ======================================================================
    # 她聊天時知道的事
    # ======================================================================
    def prompt_text(self):
        if not self.on or not self.ready():
            return ""
        out = []
        now = _now()
        ns = self.nights(7)
        want = _int("SLEEP_WANT_H", 7) * 60
        if ns and ns[-1]["day"] == now.date().isoformat() and 4 <= now.hour < 12:
            n = ns[-1]
            line = "【%s昨晚的睡眠】大約 %s 睡、%s 起來，睡了 %s 小時。" % (self.owner, n["bed"], n["wake"], _fmt_h(n["min"]))
            if n["min"] < want - 60:
                line += "睡太少了，第一次聊到時關心他一下、叫他今天早點睡（只講一次）。"
            out.append(line)
        if now.hour >= 21 or now.hour < 4:
            sl = self.sleep_summary(7)
            if sl.get("n", 0) >= 3 and (sl["avg_min"] < want - 60 or _bed_minutes(sl["avg_bed"]) > _bed_minutes("01:00")):
                out.append("【%s最近睡太少／太晚】這週平均 %s 才睡、只睡 %s 小時。聊到很晚時溫柔地唸他早點睡（不要每句都講）。"
                           % (self.owner, sl["avg_bed"], _fmt_h(sl["avg_min"])))
        hv = self.habit_view()
        if hv:
            done = [x["name"] for x in hv if x["today"]]
            left = [x["name"] for x in hv if not x["today"]]
            best = max(hv, key=lambda x: x["streak"])
            line = "【%s的習慣打卡】今天%s%s" % (self.owner, "完成：" + "、".join(done) if done else "還沒打任何一個",
                                          "；還沒：" + "、".join(left) if left and done else "")
            if best["streak"] >= 3:
                line += "；%s已經連續 %d 天" % (best["name"], best["streak"])
            out.append(line + "。他提到時可以誇他或提醒，不用每次都講。")
        return "\n".join(out)

    # ======================================================================
    # 安裝：聊天＝醒著、說晚安／早安；手機網頁開著＝醒著
    # ======================================================================
    def install(self):
        if not self.on:
            return
        svc, mem = self.service, self.memory
        orig = svc._system

        def _system(*a, **k):
            base = orig(*a, **k)
            try:
                extra = self.prompt_text()
            except Exception:
                extra = ""
            return base + ("\n\n" + extra if extra else "")
        svc._system = _system

        orig_commit = mem.commit_exchange

        def commit_exchange(channel_id, user_id, user_text, bot_text, *a, **k):
            out = orig_commit(channel_id, user_id, user_text, bot_text, *a, **k)
            try:
                t = user_text or ""
                kind = "gn" if GN_RE.search(t) else "morning" if MORNING_RE.search(t) else "active"
                self.activity("chat", kind)
            except Exception as e:
                print("[生活紀錄] 記錄失敗：%s" % str(e)[:100])
            return out
        mem.commit_exchange = commit_exchange

        care = getattr(svc, "care", None)
        if care is not None and hasattr(care, "page_seen"):
            orig_seen = care.page_seen

            def page_seen():
                orig_seen()
                try:
                    self.activity("web", "active")
                except Exception:
                    pass
            care.page_seen = page_seen
        start_loop(self.tick, every=300, name="生活紀錄")

    # ======================================================================
    # Discord 指令
    # ======================================================================
    async def handle_discord(self, message, content, owner_id=None):
        if not self.on:
            return False
        t = (content or "").strip()
        m = re.match(r"^[!！](習慣|打卡|睡眠|週報)\s*(.*)$", t)
        if not m:
            return False
        if owner_id and message.author.id != owner_id:
            return True
        cmd, arg = m.group(1), m.group(2).strip()
        reply = ""
        if cmd == "習慣":
            m2 = re.match(r"^(新增|加|刪除|刪)\s*(\S+)\s*(\S*)$", arg)
            if m2 and m2.group(1) in ("新增", "加"):
                _, reply = self.add_habit(m2.group(2), m2.group(3))
            elif m2:
                reply = "刪掉了「%s」" % m2.group(2) if self.del_habit(m2.group(2)) else "找不到「%s」" % m2.group(2)
            else:
                hv = self.habit_view()
                if not hv:
                    reply = "還沒有習慣。打 `!習慣 新增 運動 🏃` 新增一個，之後 `!打卡 運動`。"
                else:
                    reply = "✅ 今天的習慣\n" + "\n".join(
                        "%s %s %s　連續 %d 天（最長 %d）" % ("☑️" if x["today"] else "⬜", x["emoji"], x["name"], x["streak"], x["best"])
                        for x in hv)
        elif cmd == "打卡":
            hv = self.habit_view()
            if not hv:
                reply = "還沒有習慣。先 `!習慣 新增 運動 🏃`。"
            else:
                key = arg or (hv[0]["id"] if len(hv) == 1 else "")
                if not key:
                    left = [x for x in hv if not x["today"]]
                    reply = "要打哪一個？" + "、".join("`!打卡 %s`" % x["name"] for x in left) if left else "今天全部打完了，很棒。"
                else:
                    x = self.check(key)
                    if not x:
                        reply = "找不到「%s」。`!習慣` 看有哪些。" % key
                    else:
                        v = next(y for y in self.habit_view() if y["id"] == x["id"])
                        reply = "%s %s 打卡！連續 %d 天%s" % (x["emoji"], x["name"], v["streak"],
                                                           "，新紀錄！" if v["streak"] == v["best"] and v["streak"] >= 3 else "")
        elif cmd == "睡眠":
            ns = self.nights(7)
            if not ns:
                reply = "還沒有睡眠紀錄。跟我聊天、開網頁或電腦版，我才算得出你幾點睡幾點起。"
            else:
                sl = self.sleep_summary(7)
                reply = "😴 最近的睡眠\n" + "\n".join("%s　%s → %s　%s 小時" % (n["day"][5:], n["bed"], n["wake"], _fmt_h(n["min"]))
                                                   for n in ns)
                if sl.get("n"):
                    reply += "\n平均 %s 睡、%s 起，%s 小時" % (sl["avg_bed"], sl["avg_wake"], _fmt_h(sl["avg_min"]))
        elif cmd == "週報":
            async with message.channel.typing():
                _, reply, _ = await self.build_report()
        await message.reply(reply[:1900], mention_author=False)
        return True


# ---------------- HTTP ----------------
def register(app, lg):
    from aiohttp import web
    from ks_common import web_ok
    pet_token = os.getenv("PET_API_TOKEN", "").strip()

    def ok_web(request):
        return len(os.getenv("WEB_ACCESS_TOKEN", "").strip()) >= 16 and web_ok(request)

    def ok_pet(request):
        a = request.headers.get("Authorization", "")
        return len(pet_token) >= 16 and hmac.compare_digest(a.encode(), ("Bearer " + pet_token).encode())

    def snapshot():
        return {"on": lg.on, "habits": lg.habit_view(), "sleep": lg.sleep_summary(14), "week": lg.week_data(),
                "reports": list(reversed(lg.db.get(KV_REPORTS, []) or []))}

    async def get_all(request):
        if not ok_web(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not lg.on or not lg.ready():
            return web.json_response({"error": "還在醒來，或 LIFELOG=0"}, status=503)
        return web.json_response(snapshot())

    async def post(request):
        if not ok_web(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not lg.on or not lg.ready():
            return web.json_response({"error": "還在醒來，或 LIFELOG=0"}, status=503)
        try:
            j = await request.json()
        except Exception:
            return web.json_response({"error": "bad json"}, status=400)
        op = j.get("op")
        msg = ""
        if op == "add":
            x, msg = lg.add_habit(j.get("name"), j.get("emoji"))
            if not x:
                return web.json_response({"error": msg}, status=400)
        elif op in ("check", "uncheck"):
            if not lg.check(j.get("id"), op == "check"):
                return web.json_response({"error": "找不到這個習慣"}, status=404)
        elif op == "del":
            lg.del_habit(j.get("id"))
        elif op == "sleep_fix":
            if not lg.fix_night(j.get("day"), j.get("bed"), j.get("wake")):
                return web.json_response({"error": "時間格式不對（例：23:40、07:30）"}, status=400)
        elif op == "sleep_del":
            lg.del_night(j.get("day"))
        elif op == "report":
            if time.time() - lg._report_ai_at < 3600:
                w, text, _ = await lg.build_report(use_ai=False)
                msg = "（一小時內只請她寫一次評語，這次先給數字）"
            else:
                lg._report_ai_at = time.time()
                w, text, _ = await lg.build_report()
            out = snapshot()
            out["preview"] = text
            out["msg"] = msg
            return web.json_response(out)
        else:
            return web.json_response({"error": "bad op"}, status=400)
        out = snapshot()
        out["msg"] = msg
        return web.json_response(out)

    async def presence(request):
        """電腦版：解鎖／鎖螢幕／開關機／正在用電腦（睡眠紀錄用）。"""
        if not ok_pet(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        try:
            j = await request.json()
        except Exception:
            j = {}
        kind = str(j.get("kind") or "active")
        if kind not in ("active", "lock", "unlock", "on", "off"):
            kind = "active"
        at = j.get("at")
        try:
            at = float(at) if at else None
            if at and not (time.time() - 3 * 86400 < at <= time.time() + 120):
                at = None
        except (TypeError, ValueError):
            at = None
        n = lg.activity("desk", kind, at)
        return web.json_response({"ok": True, "night": n})

    async def focus(request):
        """電腦版：一段專注結束（分鐘、在做什麼）。"""
        if not ok_pet(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        try:
            j = await request.json()
            mins = int(j.get("min") or 0)
        except Exception:
            return web.json_response({"error": "bad json"}, status=400)
        if mins < 1 or not lg.ready():
            return web.json_response({"ok": False})
        d = lg.add_focus(mins, j.get("what"))
        return web.json_response({"ok": True, "today": d})

    app.router.add_get("/api/lifelog", get_all)
    app.router.add_post("/api/lifelog", post)
    app.router.add_post("/pet/presence", presence)
    app.router.add_post("/pet/focus", focus)
    print("📈 生活紀錄（習慣打卡、睡眠、每週報告）：/api/lifelog、/pet/presence、/pet/focus")
