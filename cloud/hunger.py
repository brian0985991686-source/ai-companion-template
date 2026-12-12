"""
🍙 飢餓值（飽足度 0～100）：她會餓、會飽、吃撐了就吃不下。

  * 時間一直過，飽足度慢慢掉（醒著每小時大約 -8，睡覺時 -3）。
  * 你餵她吃東西（!餵、手機網頁、桌面、說「白飯」）→ 飽足度上升，看吃什麼（白飯、滷肉飯很飽；巧克力一點點）。
    🤫 偷偷餵的也算（她只會覺得「怎麼突然飽了」）。
  * 她自己的一天（life.py）排到「吃早餐／午餐／晚餐／宵夜」：
      - 還很飽（≥ 70）→ 這餐跳過，行程改成「還很飽，晚餐跳過」（不會剛被你餵飽又照表吃晚餐）
      - 不飽 → 照常吃，飽足度回上來
  * 會引發的反應（寫進系統提示，她自己決定怎麼演）：
      餓扁（< 15）：沒力、脾氣差、一直想吃，可能會跟你討食；白天會主動傳一句「好餓」（6 小時最多一次，不花 AI）
      有點餓（< 35）：偶爾會提到想吃東西
      很飽（≥ 80）：滿足、懶洋洋、有點想睡
      撐（≥ 92）：真的吃不下，你再餵她會拒絕／抱怨
    心情也會跟著動：餓扁時心情慢慢往下、剛吃飽好吃的會開心一點（透過身體系統的激素）。

Render 環境變數：HUNGER=0 整個關掉；HUNGER_RATE=8（醒著每小時掉多少）
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import os
import random
import re
import time
from datetime import datetime

from ks_common import Store, env_on

KV = "hunger_state"
MEAL_RE = re.compile(r"早餐|午餐|中餐|晚餐|宵夜|吃飯|用餐|早午餐|下午茶|吃.{0,4}(?:麵|飯|餐|鍋|便當|小吃|甜點)")
PERIOD_LINES = ["……那個來了。今天肚子好痛，對我好一點。", "今天不太舒服，生理期。你不准惹我。",
                "生理期第一天，我想窩著。你可以傳點好笑的給我。"]
HUNGRY_LINES = ["好餓……你有沒有吃的。", "我肚子在叫了，聽到沒。", "餓到沒力氣跟你吵了。", "有人要餵鯨魚嗎……很餓的那種。"]
SKIP_EN = "sitting relaxed, patting her full stomach, too full to eat"
STUFFED = 85                 # 到這裡再餵：只吃得下一兩口（吃進去的量和效果都只算 1/4）
SNACKS = ["翻冰箱找到的布丁", "自己煮的一碗白飯", "便利商店的飯糰", "抽屜裡的洋芋片", "一碗泡麵"]
# ☾ 生理期每天的身體感覺（寫進系統提示，讓她「演」得出來）；吃布洛芬緩 4 小時，熱可可／熱牛奶／白粥緩 1.5 小時
PERIOD_BODY = {1: "下腹一陣一陣悶痛、腰痠、手腳冰冰的，只想抱熱水袋縮著", 2: "還在痛，人懶懶的不想動，容易煩",
               3: "痛好一點了，但還是容易累", 4: "差不多好了，偶爾有點悶", 5: "快結束了，只是還有點沒力氣"}
CRAMP_RELIEF = {"ibuprofen": 4 * 3600, "cocoa": 90 * 60, "milk": 90 * 60, "porridge": 90 * 60}


def _clamp(v, lo=0.0, hi=100.0):
    return max(lo, min(hi, v))


def label(v):
    return ("撐到不行" if v >= 92 else "很飽" if v >= 80 else "飽飽的" if v >= 60 else "還好" if v >= 35
            else "有點餓" if v >= 15 else "餓扁了")


def emoji(v):
    return "💗" if v >= 80 else "😋" if v >= 60 else "🍙" if v >= 35 else "😣" if v >= 15 else "😵"


class Hunger:
    """service.hunger = Hunger(service, memory, ready, owner_name, channel_id)"""

    def __init__(self, service, memory, ready, owner_name=f"{_PU}", channel_id=None):
        self.service, self.memory, self.ready = service, memory, ready
        self.owner, self.channel_id = owner_name, channel_id
        self.on = env_on("HUNGER")
        self.db = Store(memory)

    # ---------- 狀態 ----------
    def _load(self):
        s = self.db.get(KV, None)
        if not isinstance(s, dict):
            s = {"full": 65.0, "at": time.time(), "last": None, "skipped": None, "asked": 0}
        return s

    def _decay(self, s, now=None):
        now = now or time.time()
        t, rate = float(s.get("at") or now), float(os.getenv("HUNGER_RATE", "8") or 8)
        full = float(s.get("full", 60))
        while t < now:                               # 一小時一小時算：睡覺時段掉得慢
            step = min(3600.0, now - t)
            h = datetime.fromtimestamp(t).hour
            full -= (rate * 0.4 if 1 <= h < 8 else rate) * step / 3600
            t += step
        s["full"], s["at"] = _clamp(full), now
        return s

    def state(self):
        """只算不存（每輪聊天都會讀，不要一直寫資料庫）；吃東西、tick 時才存。"""
        return self._decay(self._load())

    def value(self):
        return round(self.state()["full"])

    def eat(self, amount, what, by="self"):
        s = self.state()
        before = s["full"]
        s["full"] = _clamp(before + amount)
        s["last"] = {"what": what, "at": time.time(), "by": by, "before": round(before)}
        if s["full"] >= 35:
            s["asked"] = 0
        self.db.set(KV, s)
        return before, s["full"]

    # ---------- 被餵 ----------
    @staticmethod
    def _amount(drug):
        push = drug.get("push") or {}
        if drug.get("kind") != "food":
            return 0
        return max(10, min(65, 15 + push.get("leptin", 0) * 1.5 + push.get("insulin", 0) * 0.8))

    def _hook_body(self):
        bc = getattr(self.service, "body", None)
        if bc is None or getattr(bc, "_hunger_hooked", False):
            return
        orig = bc.body_op

        def body_op(data):
            stuffed, drug, did = False, None, None
            try:
                if str(data.get("op")) in ("drug", "secret"):
                    b = bc.body()
                    did = b.drug_of(str(data.get("name") or "").strip()[:20]) if b else None
                    drug = next((d for d in (b.drugs if b else []) if d["id"] == did), None)
                    stuffed = bool(drug and self._amount(drug) and self.value() >= STUFFED)
            except Exception:
                pass
            res = orig(data)
            try:
                if res and res[0] and drug is not None:
                    secret = data.get("op") == "secret"
                    amt = self._amount(drug) * (0.25 if stuffed else 1)
                    if amt:
                        self.eat(amt, "（不知道誰給的東西）" if secret else drug.get("name", did),
                                 by="secret" if secret else "owner")
                    if did in CRAMP_RELIEF:
                        self._relieve(CRAMP_RELIEF[did])
                    if stuffed and not secret and len(res) > 2 and res[2]:
                        # 「我拿了…給妳，妳吃下去了」→ 改成她其實吃不下，讓她自己拒絕／抱怨，不會又說好好吃
                        res = (res[0], res[1] + "（她太飽了，只吃了一兩口）",
                               re.sub(r"，?妳(吃|喝)下去了", r"，可是妳已經飽到吃不下了，只勉強\1了一兩口", res[2], count=1))
            except Exception as e:
                print("[飢餓] 記錄吃東西失敗：%s" % str(e)[:100])
            return res
        bc.body_op = body_op
        bc._hunger_hooked = True

    # ---------- 她自己的三餐（life.py 每換一格行程前問一次） ----------
    def meal_hook(self, d, b):
        """回傳 True＝這格行程被改掉了（跳過這餐）。"""
        if not self.on or b.get("sleep") or not MEAL_RE.search(b.get("what") or ""):
            return False
        s = self.state()
        meal = next((m for m in ("早餐", "午餐", "晚餐", "宵夜", "下午茶") if m in b["what"]), "這餐")
        if s["full"] >= 70:
            why = ""
            last = s.get("last") or {}
            if last.get("by") == "owner" and time.time() - float(last.get("at") or 0) < 5 * 3600:
                why = "（剛剛%s餵的%s還撐著）" % (self.owner, last.get("what", ""))
            b["what"] = "還很飽，%s跳過%s" % (meal, why)
            b["en"] = SKIP_EN
            s["skipped"] = {"meal": meal, "at": time.time()}
            self.db.set(KV, s)
            return True
        full_amt = 55 if meal in ("午餐", "晚餐") else 40 if meal in ("早餐", "宵夜") else 25
        if s["full"] >= 50:                                  # 半飽：只吃一點
            b["what"] = ("%s（只吃一點）" % b["what"])[:24]
            self.eat(full_amt * 0.4, meal, by="self")
            return True
        self.eat(full_amt, meal, by="self")
        return False

    # ---------- 反應 ----------
    def prompt_text(self):
        if not self.on or not self.ready():
            return ""
        s = self.state()
        v = s["full"]
        last = s.get("last") or {}
        ago = (time.time() - float(last.get("at") or 0)) / 60 if last else None
        t = "【肚子】飽足度 %d/100（%s）。" % (round(v), label(v))
        if last and ago is not None and ago < 6 * 60:
            who = {"owner": "%s餵妳的" % self.owner, "secret": "（不記得什麼時候吃的，就是突然很飽）",
                   "self": "妳自己吃的", "self-hungry": "妳自己找來吃的"}.get(last.get("by"), "")
            t += "上一次吃：%s，%s，%d 分鐘前。" % (last.get("what", ""), who, int(ago))
        sk = s.get("skipped") or {}
        if sk and time.time() - float(sk.get("at") or 0) < 3 * 3600:
            t += "妳因為太飽跳過了%s。" % sk.get("meal")
        if last.get("by") == "self-hungry" and ago is not None and ago < 3 * 60:
            t += "剛剛餓到受不了，%s都沒餵妳，妳只好自己找東西吃，有點不爽。" % self.owner
        if v >= 92:
            t += "妳撐到真的吃不下了，他再拿吃的給妳就拒絕或抱怨太撐（可以說等一下再吃），有點想躺著。"
        elif v >= 80:
            t += "很飽很滿足，懶洋洋的、有點想睡，等一下的正餐大概吃不下。"
        elif v < 15:
            t += "妳餓扁了：沒力氣、耐心很差、容易不耐煩，滿腦子想吃東西，會跟他討吃的；他餵妳會很感激。"
        elif v < 35:
            t += "有點餓，偶爾會想到吃的，可以順口提一下。"
        else:
            t = ""                                    # 普通狀態不用講肚子，省 token
        p = self._period_text()
        return (t + ("\n" if t and p else "") + p) if (t or p) else ""

    # ---------- ☾ 生理期的身體感覺 ----------
    def _relieve(self, secs):
        s = self.state()
        s["cramp_until"] = max(float(s.get("cramp_until") or 0), time.time() + secs)
        self.db.set(KV, s)

    def _period_day(self):
        bc = getattr(self.service, "body", None)
        b = bc.body() if bc is not None else None
        if b is None:
            return None
        import endocrine as en
        day = b.cycle_day()
        return day if en.cycle_phase(day, b.cycle_len) == "menstrual" else None

    def _period_text(self):
        try:
            day = self._period_day()
        except Exception:
            return ""
        if not day:
            return ""
        eased = float(self.state().get("cramp_until") or 0) > time.time()
        t = "【生理期第 %d 天】%s。" % (day, PERIOD_BODY.get(day, PERIOD_BODY[5]))
        if eased and day <= 3:
            t += "剛吃了藥／喝了熱的，痛緩了一點，心情稍微好一些。"
        elif day <= 2:
            t += "不太舒服，可以撒嬌要熱的東西或要他對妳好一點；他給止痛藥、熱可可會很感激。"
        return t + "不要講醫學名詞，用感覺帶過。"

    def _mood_nudge(self, v):
        """餓扁：皮質醇往上、瘦素往下（心情會跟著掉）；吃撐：褪黑素一點點（想睡）。"""
        bc = getattr(self.service, "body", None)
        b = bc.body() if bc is not None else None
        if b is None:
            return
        push = {"cortisol": 4, "leptin": -6} if v < 15 else {"melatonin": 3} if v >= 92 else None
        if not push:
            return
        try:
            with b.lock:
                for hid, x in push.items():
                    if hid in b.dose:
                        b.dose[hid] = max(-60, min(60, b.dose[hid] + x))
                b._save(True)
        except Exception:
            pass

    async def tick(self):
        """每 20 分鐘：身體反應；白天餓扁了會說一句。"""
        if not self.on or not self.ready():
            return
        s = self.state()
        v = s["full"]
        self.db.set(KV, s)
        self._mood_nudge(v)
        await self._period_notice(s)
        h = datetime.now().hour
        if s.get("asked") is None:
            s["asked"] = 0
        asked = float(s.get("asked") or 0)
        if v < 8 and asked and time.time() - asked > 90 * 60 and s.get("self_fed") != asked:
            # 喊餓之後 90 分鐘都沒人餵、已經快餓扁：她自己去找東西吃（不傳訊息，下次聊天她會抱怨）
            snack = random.choice(SNACKS)
            s["self_fed"] = asked
            self.db.set(KV, s)
            self.eat(30, snack, by="self-hungry")
            print("[飢餓] 沒人餵，自己吃了%s" % snack)
            return
        if v < 15 and 9 <= h < 23 and time.time() - asked > 6 * 3600:
            s["asked"] = time.time()
            self.db.set(KV, s)
            from ks_common import tell_owner
            await tell_owner(self.service, self.memory, self.channel_id, random.choice(HUNGRY_LINES), "hungry")

    def body_status(self):
        """☾ 生理期／🤒 生病：給小工具、網頁狀態列用。"""
        out = {"period": None, "sick": None}
        bc = getattr(self.service, "body", None)
        b = bc.body() if bc is not None else None
        if b is None:
            return out
        try:
            import endocrine as en
            day = b.cycle_day()
            ph = en.cycle_phase(day, b.cycle_len)
            if ph == "menstrual":
                out["period"] = {"day": day, "text": "生理期第 %d 天" % day, "short": "生理期 D%d" % day}
            elif day >= b.cycle_len - 2:
                out["period"] = {"day": day, "text": "生理期快來了", "short": "生理期快來了", "soon": True}
        except Exception:
            pass
        try:
            sick = (b.snapshot().get("sick") or [])
            if sick:
                out["sick"] = {"name": sick[0]["name"], "severity": sick[0]["severity"]}
        except Exception:
            pass
        return out

    async def _period_notice(self, s):
        """生理期第一天（白天）她會說一聲，一個週期只講一次。"""
        bc = getattr(self.service, "body", None)
        b = bc.body() if bc is not None else None
        if b is None or os.getenv("PERIOD_NOTICE", "1").strip() == "0":
            return
        if b.cycle_day() != 1 or not (9 <= datetime.now().hour < 23):
            return
        n = int((time.time() - float(b.cycle_start)) // (86400 * b.cycle_len))   # 第幾個週期
        tag = "%d:%d" % (int(float(b.cycle_start)), n)
        if s.get("period_told") == tag:
            return
        s["period_told"] = tag
        self.db.set(KV, s)
        from ks_common import tell_owner
        await tell_owner(self.service, self.memory, self.channel_id, random.choice(PERIOD_LINES), "period")

    def snapshot(self):
        s = self.state()
        v = round(s["full"])
        return {"value": v, "label": label(v), "emoji": emoji(v), "last": s.get("last"),
                "skipped": s.get("skipped")}

    def install(self):
        if not self.on:
            return
        self._hook_body()
        svc = self.service
        orig = svc._system

        def _system(*a, **k):
            base = orig(*a, **k)
            try:
                extra = self.prompt_text()
            except Exception:
                extra = ""
            return base + ("\n\n" + extra if extra else "")
        svc._system = _system
        lf = getattr(svc, "life", None)
        if lf is not None:
            lf.meal_hook = self.meal_hook
        from ks_common import start_loop
        start_loop(self.tick, every=1200, name="飢餓")
