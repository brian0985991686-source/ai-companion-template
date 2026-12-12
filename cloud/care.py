"""
💌 主動關心  care.py

她會看你的課表、你提過的事、你最近說話的壓力，自己找時機傳一句：
  * 考前一晚：明天有考試／報告（你說過的，或日程 Excel 上的單次計畫），晚上 20:00～22:30 傳一句打氣＋叫你別熬夜。
  * 考前一下：日程上有寫考試時間的，開考前 40～60 分鐘傳一句「深呼吸」。
  * 很晚還沒睡：過了你平常睡覺時間 1 小時，手機網頁還開著（或 30 分鐘內還在跟她說話但剛停下來），
    她會傳一句叫你去睡。一晚最多一次；你正在跟她聊天時不另外傳（rituals.py 會在回話裡催）。
  * 壓力大：你說「好累」「壓力好大」「讀不完」「好煩」「崩潰」這類話會累積（不花 AI，規則判斷，兩天慢慢消）。
    分數夠高、而且你 2 小時沒找她時，白天傳一句關心（一天最多一次）。
    她聊天時也會知道「你最近壓力有點大」（只多一行）。

全部加起來一天最多 3 句（CARE_MAX），每句一次很短的 AI 呼叫，AI 失敗就用台詞表。

Render 環境變數（都可以不加）：
  CARE=0            整個關掉
  CARE_MAX=3        一天最多主動傳幾句
  CARE_LATE=60      超過平常睡覺時間幾分鐘算「很晚還沒睡」
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import os
import random
import re
import time
from datetime import datetime, timedelta, timezone

from ks_common import Store, env_on

TW = timezone(timedelta(hours=8))
KV = "care_state"
STRESS_RE = re.compile(
    r"壓力|好累|累死|累爆|好煩|煩死|崩潰|焦慮|讀不完|寫不完|做不完|來不及|想哭|好難過|"
    r"睡不著|失眠|撐不下去|好難|頭好痛|被罵|吵架|好爛|考爛|考砸|完蛋了|爆肝|熬夜|趕報告|趕作業")
CRISIS_RE = re.compile(r"想死|不想活|活不下去|想自殺|自殺|想消失|結束生命|傷害自己|割腕")
CALM_RE = re.compile(r"好多了|沒事了|放鬆|考完了|交出去了|解脫|好開心|輕鬆")
EXAM_RE = re.compile(r"考|測驗|報告|簡報|上台|面試|口試|發表|比賽|檢定")

EVE_LINES = ["明天的事準備得差不多就好，早點睡比多看一頁有用。", "明天加油。今天不准熬夜，聽到沒。"]
BEFORE_LINES = ["快開始了吧，深呼吸。你準備過的都會在。", "等一下加油，寫完回來跟我說。"]
LATE_LINES = ["{o}，這麼晚了還醒著？手機放下，去睡。", "已經過了你平常睡覺的時間了欸……去睡啦。",
              "不睡明天會很慘喔。我先說晚安了，你也快去。"]
STRESS_LINES = ["你今天是不是很累？不想講也沒關係，我在。", "最近好像壓力很大，休息一下也沒關係的。",
                "先放下手邊的事喝口水，五分鐘也好。"]


class Care:
    """service.care = Care(service, memory, ready, owner_name, channel_id)"""

    def __init__(self, service, memory, ready, owner_name=f"{_PU}", channel_id=None):
        self.service, self.memory, self.ready = service, memory, ready
        self.owner, self.channel_id = owner_name, channel_id
        self.on = env_on("CARE")
        self.db = Store(memory)
        self.last_user = 0.0
        self.seen_at = 0.0                 # 手機網頁最後一次「開著」的時間（/api/care/seen）

    def _now(self):
        return datetime.now(TW)

    def _st(self):
        s = self.db.get(KV, {})
        if not isinstance(s, dict):
            s = {}
        today = self._now().strftime("%Y-%m-%d")
        if s.get("day") != today:
            s["day"], s["n"], s["sent"] = today, 0, []
        s.setdefault("stress", 0.0)
        s.setdefault("stress_at", 0)
        s.setdefault("said", [])
        s.setdefault("done", [])
        return s

    def _save(self, s):
        s["said"] = s.get("said", [])[-6:]
        s["done"] = s.get("done", [])[-40:]
        self.db.set(KV, s)

    # ---------- 壓力（每次聊完由 commit_exchange 呼叫）----------
    def stress(self, s=None):
        s = s or self._st()
        hrs = (time.time() - float(s.get("stress_at") or 0)) / 3600
        return max(0.0, float(s.get("stress") or 0) - hrs * 0.15)      # 大約兩天消掉 7 分

    def after_turn(self, user_text):
        if not self.ready():
            return
        self.last_user = time.time()
        t = str(user_text or "")
        hits = len(STRESS_RE.findall(t))
        calm = bool(CALM_RE.search(t))
        crisis = bool(CRISIS_RE.search(t))
        if not hits and not calm and not crisis:
            return
        s = self._st()
        if crisis:
            s["crisis_at"] = time.time()
            hits = max(hits, 2)
        v = self.stress(s)
        v = max(0.0, v - 3) if calm else min(10.0, v + 1.5 * min(hits, 2))
        s["stress"], s["stress_at"] = round(v, 2), time.time()
        if hits:
            s["said"].append(t.strip().replace("\n", " ")[:30])
        self._save(s)

    def prompt_text(self):
        if not self.on or not self.ready():
            return ""
        s = self._st()
        if time.time() - float(s.get("crisis_at") or 0) < 6 * 3600:
            return ("【很重要】%s剛剛說了想死、不想活這類的話。先放下平常的傲嬌，認真、溫柔地關心他：問他現在安不安全、"
                    "願不願意說發生什麼事；也要真心地提醒他，台灣有 24 小時的安心專線 1925 可以打，"
                    "或找身邊信任的人陪他。不要說教、不要開玩笑。" % self.owner)
        v = self.stress(s)
        if v < 4:
            return ""
        said = "、".join("「%s」" % x for x in s.get("said", [])[-2:])
        return ("【%s最近的壓力】有點大（%s說過%s）。語氣多一點體貼，可以問他要不要休息或聊聊，不要說教、不要一直提。"
                % (self.owner, "他最近" if said else "", said or "很累"))

    # ---------- 背景：每 5 分鐘 ----------
    def _rit(self):
        return getattr(self.service, "rituals", None)

    def _chatting(self):
        return time.time() - self.last_user < 10 * 60

    def page_seen(self):
        self.seen_at = time.time()

    async def tick(self):
        if not self.on or not self.ready():
            return
        s = self._st()
        if s["n"] >= int(os.getenv("CARE_MAX", "3") or 3):
            return
        now = self._now()
        for fn in (self._exam_before, self._exam_eve, self._late_night, self._stressed):
            try:
                if await fn(now, s):
                    return
            except Exception as e:
                print("[關心] %s 失敗：%s" % (fn.__name__, str(e)[:120]))

    async def _exam_eve(self, now, s):
        rit = self._rit()
        if rit is None or not (20 <= now.hour < 22 or (now.hour == 22 and now.minute < 30)):
            return False
        evs = [e for e in rit._tomorrow_events(now.date()) if EXAM_RE.search(e)]
        if not evs:
            return False
        key = "eve:%s:%s" % ((now.date() + timedelta(days=1)).isoformat(), evs[0])
        if key in s["done"] or self._chatting():
            return False
        s["done"].append(key)
        await self._say(s, "明天有%s。傳一句幫他打氣、叫他今晚別熬夜早點睡" % "、".join(evs),
                        EVE_LINES, "考前一晚")
        return True

    async def _exam_before(self, now, s):
        rit = self._rit()
        if rit is None:
            return False
        for x in rit._items(now.date()):
            if not EXAM_RE.search(x.get("what", "")):
                continue
            try:
                hh, mm = map(int, x["start"].split(":"))
            except (KeyError, ValueError):
                continue
            mins = (hh * 60 + mm) - (now.hour * 60 + now.minute)
            key = "before:%s:%s" % (now.date().isoformat(), x["what"])
            if 40 <= mins <= 60 and key not in s["done"]:
                s["done"].append(key)
                await self._say(s, "%s 有%s，再 %d 分鐘就開始。傳一句很短的打氣（深呼吸、相信自己那種）"
                                % (x["start"], x["what"], mins), BEFORE_LINES, "考前")
                return True
        return False

    async def _late_night(self, now, s):
        rit = self._rit()
        if rit is None or self._chatting():
            return False
        p = rit._today_plan(now)
        bed = p["bed"]
        late = int(os.getenv("CARE_LATE", "60") or 60)
        if not (bed + timedelta(minutes=late) <= now < bed + timedelta(hours=5)):
            return False
        key = "late:%s" % p["day"].isoformat()
        if key in s["done"]:
            return False
        awake = time.time() - self.seen_at < 15 * 60 or time.time() - self.last_user < 30 * 60
        if not awake:
            return False
        s["done"].append(key)
        tf = p.get("tomorrow_first")
        await self._say(s, "現在 %s，已經比他平常睡覺時間（%s）晚了，他還醒著在滑手機%s。傳一句叫他去睡，溫柔但堅定"
                        % (now.strftime("%H:%M"), bed.strftime("%H:%M"),
                           "，明天 %s 有%s" % (tf["start"], tf["what"]) if tf else ""), LATE_LINES, "很晚還沒睡")
        return True

    async def _stressed(self, now, s):
        if not (10 <= now.hour < 22) or self.stress(s) < 6 or "stress" in s["sent"]:
            return False
        if time.time() - self.last_user < 2 * 3600:
            return False
        s["sent"].append("stress")
        said = "、".join("「%s」" % x for x in s.get("said", [])[-2:])
        await self._say(s, "他最近壓力很大（說過%s），已經兩個小時沒找妳。傳一句關心，不要說教，讓他知道妳在"
                        % (said or "很累"), STRESS_LINES, "壓力大")
        return True

    async def _say(self, s, why, fallback, tag):
        s["n"] += 1
        self._save(s)
        o = self.owner
        prompt = ("（系統：這不是%s打的字）%s。像真人傳訊息，35 字以內，只寫說出口的話，"
                  "不要動作描寫、括號、表情符號。" % (o, why))
        text = None
        try:
            import asyncio
            text = await asyncio.wait_for(self.service.quick(prompt, max_tokens=100), 25)
            text = (text or "").strip().strip("「」\"").split("\n")[0][:90]
        except Exception as e:
            print("[關心] AI 失敗，用台詞表：%s" % str(e)[:80])
        text = text or random.choice(fallback).format(o=o)
        from ks_common import tell_owner
        await tell_owner(self.service, self.memory, self.channel_id, text, "care")
        print("[關心] %s：%s" % (tag, text[:50]))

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
                self.after_turn(user_text or "")
            except Exception as e:
                print("[關心] 記壓力失敗：%s" % str(e)[:100])
            return out
        mem.commit_exchange = commit_exchange
        from ks_common import start_loop
        start_loop(self.tick, every=300, name="關心")


def register(app, care):
    from aiohttp import web
    from ks_common import web_ok

    async def seen(request):
        """手機網頁開著（每 5 分鐘一次）：她才知道你這麼晚還醒著。"""
        if not (len(os.getenv("WEB_ACCESS_TOKEN", "").strip()) >= 16 and web_ok(request)):
            return web.json_response({"error": "unauthorized"}, status=401)
        care.page_seen()
        return web.json_response({"ok": True})

    app.router.add_post("/api/care/seen", seen)
