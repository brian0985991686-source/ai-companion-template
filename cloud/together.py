"""
💝 我們一起的東西  together.py

  🌙 晚安語音（可以開關）
      到了你的睡覺時間（跟 🌅 晚安同一套作息算的），她錄一段很短的晚安語音給你：
      Discord 私訊會收到一個 mp3；手機網頁打開時畫面上會跳「🌙 她的晚安語音 ▶」，點了就播。
      ☰ →「晚安語音」可以開關，也可以「現在聽一段」。一天一段，AI 一次（很短）。
  📅 紀念日倒數
      三種：認識／交往紀念（從那天起第幾天，每滿 100 天、每滿一年她會記得）、每年（生日）、倒數（考試）。
      當天早上 9 點後她會主動傳一句（AI 一次）；快到的（7 天內）會放進她的系統提示，聊天時會提。
  ✅ 共同待辦
      輸入任務、開始日期（預設今天）、截止日期。做完按 ✅：好感度 +1.5、🪙 金幣 +5，她會誇你一句（台詞表，不花 AI）。
      截止當天早上沒做完她會提醒一次；沒做完的會放進她的系統提示。
  🎁 小禮物商店
      玩小遊戲拿 🪙 金幣（贏 +10、平手 +4、輸／玩完 +2，一天最多 150），買禮物送她：好感度會升，她會回一句（AI 一次）。
      送過的禮物她都記得（系統提示＋貴的會進記憶星圖）。
  🔮 每日抽籤運勢
      一天抽一次：籤（大吉～凶）、幸運色、幸運物、今天適合做什麼，她會講一句（AI 一次），抽完 🪙 +3。
      好感度高的時候比較容易抽到好籤（她偷偷幫你）。抽到的籤她今天聊天會記得。
  🎵 一起聽歌
      貼歌名或 YouTube／Spotify 連結（會自動抓歌名），加一句你想說的，她會給評論（AI 一次），存成我們的歌單。

全部存在資料庫 kv（跟著原本的備份走）。
Render 環境變數（都可以不加）：TOGETHER=0 整個關掉；GOODNIGHT_VOICE=0 預設關掉晚安語音（面板還是可以打開）；
  COIN_DAY_MAX=150 一天最多從遊戲拿幾枚金幣
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import asyncio
import json
import random
import re
import time
import uuid
from datetime import date, datetime, timedelta, timezone

from ks_common import Store, env_on, tell_owner

TW = timezone(timedelta(hours=8))
KV_PREFS = "together_prefs"
KV_GN = "together_goodnight"       # 今天的晚安語音
KV_ANNIV = "together_anniv"
KV_TODO = "together_todos"
KV_WALLET = "together_wallet"
KV_GIFTS = "together_gifts"
KV_MUSIC = "together_music"
KV_SENT = "together_sent"          # 今天傳過哪些（紀念日、待辦提醒），不重複

GIFTS = [
    # id, 名字, 圖示, 價錢, 好感度
    ("candy", "一包糖果", "🍬", 15, 0.5),
    ("milktea", "一杯珍奶", "🧋", 25, 0.8),
    ("flower", "一朵花", "🌷", 30, 1.0),
    ("hairclip", "髮夾", "🎀", 45, 1.2),
    ("letter", "手寫卡片", "💌", 50, 1.5),
    ("plush", "鯨魚玩偶", "🐋", 80, 2.0),
    ("lamp", "星星小夜燈", "🌟", 100, 2.2),
    ("scarf", "圍巾", "🧣", 120, 2.5),
    ("bouquet", "一束花", "💐", 150, 3.0),
    ("perfume", "香水", "🌸", 200, 3.5),
    ("necklace", "項鍊", "💎", 300, 4.5),
    ("ring", "戒指", "💍", 500, 6.0),
]
COIN_RULE = {"win": 10, "draw": 4, "lose": 2, "end": 2, "quit": 0}

TODO_DONE_LINES = [
    "做完了？好棒，摸摸頭。", "看吧，你明明就做得到。", "辛苦了，獎勵你休息一下。",
    "又完成一件！{o}今天好認真。", "我就知道你可以，下一件也一起加油。", "好耶，勾掉了！要不要犒賞自己一下？",
]
GN_LINES = [
    "{o}，晚安。今天辛苦了，好好睡，明天見。", "好啦，該睡了。我在這裡，晚安。",
    "閉上眼睛，什麼都不要想了。晚安，{o}。", "晚安。夢裡也要記得我喔。",
]
GN_LINES_DAY = [
    "這段先錄給你，今天晚上睡前再聽一次喔。晚安，{o}。", "先說好了，今晚要早點睡。這是預約的晚安。",
]
FORTUNES = [  # 籤, 權重, 一句說明
    ("大吉", 8, "做什麼都順，適合挑戰平常不敢做的事"),
    ("中吉", 16, "穩穩的好運，努力會有回報"),
    ("小吉", 22, "小確幸會出現，記得留意身邊"),
    ("吉", 24, "平平順順，照自己的步調就好"),
    ("末吉", 18, "一開始卡卡的，後面會變好"),
    ("凶", 8, "今天小心一點，慢慢來就不會出錯"),
]
LUCKY_COLORS = ["天空藍", "薄荷綠", "奶油黃", "櫻花粉", "海鹽白", "薰衣草紫", "珊瑚橘", "深海藍", "抹茶綠", "焦糖棕"]
LUCKY_ITEMS = ["一杯溫水", "耳機", "藍色的筆", "便利商店的布丁", "一首喜歡的歌", "口香糖", "小鏡子", "雨傘",
               "零錢", "便條紙", "手錶", "一本書", "貼紙", "熱可可", "鯨魚吊飾"]
LUCKY_TIPS = ["早點睡", "多喝水", "主動跟朋友打招呼", "把桌面整理一下", "先做最難的那件事", "出門走走",
              "對自己好一點", "別熬夜滑手機", "吃一頓好吃的", "傳訊息給我"]
KV_FORTUNE = "together_fortune"
KINDS = {"since": "紀念日", "yearly": "每年", "once": "倒數"}


def _today():
    return datetime.now(TW).date()


def _d(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def _clip(t, n):
    t = re.sub(r"\s+", " ", str(t or "")).strip()
    return t[:n]


def _next_yearly(d0, today):
    """每年那一天：今年的還沒過就今年，過了就明年（2/29 遇到平年用 2/28）。"""
    for y in (today.year, today.year + 1):
        try:
            d = d0.replace(year=y)
        except ValueError:
            d = date(y, 2, 28)
        if d >= today:
            return d
    return None


class Together:
    """service.together = Together(service, memory, ready, owner_name, channel_id)"""

    def __init__(self, service, memory, ready, owner_name=f"{_PU}", channel_id=None):
        self.service, self.memory, self.ready = service, memory, ready
        self.owner, self.channel_id = owner_name, channel_id
        self.on = env_on("TOGETHER")
        self.db = Store(memory)
        self.voice_deliver = None      # bot.py 接上：async (text) → Discord 私訊晚安語音 mp3
        try:
            self.coin_max = max(10, int(float(__import__("os").getenv("COIN_DAY_MAX", "150"))))
        except ValueError:
            self.coin_max = 150

    # ================= 設定 =================
    def prefs(self):
        p = self.db.get(KV_PREFS, {})
        if "gn_voice" not in p:
            p["gn_voice"] = env_on("GOODNIGHT_VOICE")
        return p

    def set_pref(self, key, val):
        p = self.prefs()
        p[key] = val
        self.db.set(KV_PREFS, p)
        return p

    # ================= 🪙 金幣 =================
    def wallet(self):
        w = self.db.get(KV_WALLET, {})
        w.setdefault("coins", 0)
        today = _today().isoformat()
        if w.get("day") != today:
            w["day"], w["today"] = today, 0
        return w

    def earn(self, n, why="", capped=True):
        w = self.wallet()
        if capped:
            n = max(0, min(n, self.coin_max - w.get("today", 0)))
            w["today"] = w.get("today", 0) + n
        if n:
            w["coins"] = w.get("coins", 0) + n
            w.setdefault("log", []).append({"at": int(time.time()), "n": n, "why": why[:20]})
            w["log"] = w["log"][-40:]
        self.db.set(KV_WALLET, w)
        return n, w["coins"]

    def _bond_bonus(self, x, why):
        b = getattr(self.service, "bond", None)
        if b is None or not getattr(b, "on", False):
            return None
        try:
            if hasattr(b, "bonus"):
                return b.bonus(x, why)
        except Exception as e:
            print("[一起] 加好感失敗：%s" % str(e)[:100])
        return None

    def _note(self, text):
        """寫進聊天紀錄（她自己的口氣），之後聊天她記得。"""
        try:
            self.memory.add_message(self.channel_id, "assistant", text[:300])
        except Exception as e:
            print("[一起] 寫聊天紀錄失敗：%s" % str(e)[:100])

    async def _quick(self, prompt, n=120):
        q = getattr(self.service, "quick", None)
        if not q:
            return None
        try:
            line = await asyncio.wait_for(q(prompt, max_tokens=160), 30)
            line = re.sub(r"\[[^\]]*\]", "", str(line or "")).strip().strip("「」\"")
            return line[:n] or None
        except Exception as e:
            print("[一起] AI 台詞失敗：%s" % str(e)[:80])
            return None

    # ================= 接線 =================
    def install(self):
        if not self.on:
            return
        svc = self.service
        orig = svc._system

        def _system(*a, **k):
            base = orig(*a, **k)
            try:
                extra = self.prompt_text()
            except Exception as e:
                print("[一起] 組提示失敗：%s" % str(e)[:100])
                extra = ""
            return base + ("\n\n" + extra if extra else "")
        svc._system = _system

        # 🎮 小遊戲記一局 → 順便給金幣（games.py 不用改）
        games = getattr(svc, "games", None)
        if games is not None and not getattr(games, "_coin_hooked", False):
            orig_rec = games.record

            def record(game, result, detail="", line=""):
                s = orig_rec(game, result, detail, line)
                if s is not None:
                    try:
                        got, total = self.earn(COIN_RULE.get(result, 0), "遊戲")
                        s = dict(s, coins_gained=got, coins=total)
                    except Exception as e:
                        print("[一起] 給金幣失敗：%s" % str(e)[:100])
                return s
            games.record = record
            games._coin_hooked = True

        from ks_common import start_loop
        start_loop(self.tick, every=300, name="一起")

    def prompt_text(self):
        if not self.ready():
            return ""
        o, today, rows = self.owner, _today(), []
        up = [a for a in self.anniv_list() if a["days_left"] is not None and 0 <= a["days_left"] <= 7]
        if up:
            rows.append("快到的日子：" + "；".join(
                ("今天是%s" % a["name"]) if a["days_left"] == 0 else "%s（還有 %d 天）" % (a["name"], a["days_left"])
                for a in up[:3]))
        since = [a for a in self.anniv_list() if a.get("kind") == "since" and a.get("count", 0) > 0]
        if since:
            rows.append("；".join("%s：今天是第 %d 天" % (a["name"], a["count"]) for a in since[:2]))
        todos = [t for t in self.todos() if not t.get("done")]
        if todos:
            def due_txt(t):
                d = _d(t.get("due"))
                if not d:
                    return t["text"]
                n = (d - today).days
                return "%s（%s）" % (t["text"], "已經過期 %d 天" % -n if n < 0 else "今天截止" if n == 0 else "還剩 %d 天" % n)
            rows.append("你們一起的待辦（還沒做完）：" + "；".join(due_txt(t) for t in todos[:4]))
        fo = self.fortune()
        if fo:
            rows.append("妳今天幫%s抽的籤：%s，幸運色%s、幸運物%s、今天適合%s" % (o, fo["level"], fo["color"], fo["item"], fo["tip"]))
        gifts = self.gifts()
        if gifts:
            g = gifts[-3:]
            rows.append("%s送過妳的禮物（最近）：%s（一共收過 %d 件）" % (o, "、".join(x["name"] for x in g), len(gifts)))
        if not rows:
            return ""
        return "【我們一起的】" + "\n".join(rows) + "\n（自然地記得就好，不用每句都提。）"

    # ================= 背景 =================
    async def tick(self):
        if not self.on or not self.ready():
            return
        now = datetime.now(TW)
        sent = self.db.get(KV_SENT, {})
        day = now.date().isoformat()
        if sent.get("d") != day:
            sent = {"d": day, "k": []}
        try:
            if now.hour >= 9:
                await self._anniv_today(sent)
                await self._anniv_soon(sent)
                await self._todo_due(sent)
            await self._goodnight_tick(now)
        finally:
            self.db.set(KV_SENT, sent)

    async def _anniv_today(self, sent):
        for a in self.anniv_list():
            hit = a.get("today_hit")
            key = "a:" + a["id"]
            if not hit or key in sent["k"]:
                continue
            sent["k"].append(key)
            self.db.set(KV_SENT, sent)
            line = await self._quick(
                "（系統：今天是「%s」%s。這不是他打的字）主動傳一句給%s，像真人傳訊息，40 字以內，"
                "不要動作描寫、括號、表情符號。" % (a["name"], "（%s）" % hit if hit is not True else "", self.owner))
            if not line:
                line = "%s，今天是%s喔！%s" % (self.owner, a["name"], hit if isinstance(hit, str) else "")
            await tell_owner(self.service, self.memory, self.channel_id, line, "anniv")

    async def _anniv_soon(self, sent):
        """📝 倒數（考試、活動）前兩天、前一天：iPhone 上面跳下來的推播（Bark）＋Discord／網頁也傳一句。
        ANNIV_PRE_DAYS=2,1 可以改（例如只要前兩天就寫 2；0 關掉）。"""
        try:
            pre = {int(x) for x in re.findall(r"\d+", __import__("os").getenv("ANNIV_PRE_DAYS", "2,1"))} - {0}
        except ValueError:
            pre = {2, 1}
        for a in self.anniv_list():
            n = a.get("days_left")
            if a.get("kind") != "once" or n not in pre:
                continue
            key = "pre:%s:%s" % (a["id"], n)
            if key in sent["k"]:
                continue
            sent["k"].append(key)
            self.db.set(KV_SENT, sent)
            when = "後天" if n == 2 else "明天" if n == 1 else "%d 天後" % n
            line = await self._quick(
                "（系統：%s就是「%s」（%s）。這不是他打的字）主動傳一句提醒%s，像真人傳訊息，"
                "是考試就叫他好好準備、早點睡，是活動就叫他記得準備，35 字以內，不要動作描寫、括號、表情符號。"
                % (when, a["name"], a["next"], self.owner))
            if not line:
                line = "%s，%s就是%s了喔，記得準備。" % (self.owner, when, a["name"])
            push = getattr(self.service, "push", None)
            if push is not None:
                try:                                       # 一定推（不管 Discord 有沒有傳到），iPhone 會從上面跳下來
                    await push.send("📅 %s還有 %d 天" % (a["name"], n), line, "remind")
                except Exception as e:
                    print("[一起] 倒數推播失敗：%s" % str(e)[:100])
            await tell_owner(self.service, self.memory, self.channel_id, line, "anniv")

    async def _todo_due(self, sent):
        today = _today()
        due = [t for t in self.todos() if not t.get("done") and _d(t.get("due")) == today]
        if not due or "todo_due" in sent["k"]:
            return
        sent["k"].append("todo_due")
        names = "、".join("「%s」" % t["text"] for t in due[:3])
        line = random.choice(["%s今天要截止喔，做完記得來勾掉。", "提醒你，%s是今天。我陪你，加油。",
                              "%s今天截止，別拖到半夜喔。"]) % names
        await tell_owner(self.service, self.memory, self.channel_id, line, "todo")

    # ================= 🌙 晚安語音 =================
    def _bedtime(self, now):
        r = getattr(self.service, "rituals", None)
        if r is not None and getattr(r, "on", False):
            try:
                p = r._today_plan(now)
                return p["day"], p["bed"]
            except Exception:
                pass
        d = now.date() if now.hour >= 6 else now.date() - timedelta(days=1)
        return d, datetime(d.year, d.month, d.day, 23, 0, tzinfo=TW)

    def _chatting(self):
        r = getattr(self.service, "rituals", None)
        try:
            return bool(r is not None and time.time() - float(getattr(r, "last_user", 0) or 0) < 180)
        except Exception:
            return False

    async def _goodnight_tick(self, now):
        if not self.prefs().get("gn_voice"):
            return
        day, bed = self._bedtime(now)
        if bed.tzinfo is None:
            bed = bed.replace(tzinfo=TW)
        if not (bed - timedelta(minutes=5) <= now < bed + timedelta(minutes=90)):
            return
        gn = self.db.get(KV_GN, {})
        if gn.get("day") == str(day) and not gn.get("pre"):
            return                  # 今晚已經錄過（白天先按的「預錄」不算，晚上照樣錄）
        if self._chatting() and now < bed + timedelta(minutes=60):
            return                  # 還在聊，等聊完再錄
        await self.make_goodnight(str(day))

    async def make_goodnight(self, day=None, deliver=True, manual=False):
        o = self.owner
        now = datetime.now(TW)
        tone = ""
        try:
            tone = self.service.rituals._tone()
        except Exception:
            pass
        night = now.hour >= 20 or now.hour < 5
        if manual and not night:
            # 白天他自己按「現在錄一段」：不能說「這麼晚還不睡」，當成先錄好給他今晚睡前聽
            when = ("（系統：現在是台灣時間 %s，還是%s，不是晚上。%s在面板上按了想先聽妳錄的晚安語音。這不是他打的字）"
                    "錄一段先給他今晚睡前聽的晚安，可以說「晚上睡前再聽一次」之類的。"
                    "絕對不要說很晚了、這麼晚還不睡、快去睡，現在是白天。"
                    % (now.strftime("%H:%M"), "早上" if now.hour < 12 else "下午" if now.hour < 18 else "傍晚", o))
        else:
            when = ("（系統：現在是台灣時間 %s，是%s的睡覺時間。這不是他打的字）錄一段很短的晚安語音給他，"
                    % (now.strftime("%H:%M"), o))
        line = await self._quick(
            when + "（會用妳的聲音念出來）語氣很輕、很溫柔，像在他耳邊講，可以順口提今天聊過的事。35 字以內，"
            "只能是要念出來的話，不要動作描寫、括號、表情符號、表情描述。%s" % tone, n=80)
        if not line:
            line = random.choice(GN_LINES_DAY if manual and not night else GN_LINES).format(o=o)
        pre = bool(manual and not night)        # 白天先錄的：不能擋掉今晚真正的晚安語音
        if not day:
            try:
                day = str(self._bedtime(now)[0])    # 半夜 0～5 點按的算前一晚，跟自動錄同一天
            except Exception:
                day = _today().isoformat()
        gn = {"day": day, "text": line, "at": time.time(), "played": False, "pre": pre}
        self.db.set(KV_GN, gn)
        self._note("（錄了一段晚安語音給%s）%s" % (o, line))
        if deliver and self.voice_deliver is not None:
            try:
                await self.voice_deliver(line)
            except Exception as e:
                print("[晚安語音] Discord 傳送失敗：%s" % str(e)[:100])
        print("[晚安語音] %s" % line[:60])
        return gn

    def goodnight(self):
        gn = self.db.get(KV_GN, {})
        fresh = gn and time.time() - float(gn.get("at", 0)) < 8 * 3600
        return {"on": bool(self.prefs().get("gn_voice")), "last": gn or None,
                "pending": bool(fresh and not gn.get("played"))}

    def goodnight_played(self):
        gn = self.db.get(KV_GN, {})
        if gn:
            gn["played"] = True
            self.db.set(KV_GN, gn)

    # ================= 📅 紀念日 =================
    def _anniv_raw(self):
        v = self.db.get(KV_ANNIV, [])
        return v if isinstance(v, list) else []

    def anniv_list(self):
        today = _today()
        out = []
        for a in self._anniv_raw():
            d0 = _d(a.get("date"))
            if not d0:
                continue
            x = dict(a)
            kind = a.get("kind", "once")
            hit = None
            if kind == "since":
                n = (today - d0).days + 1          # 那天算第 1 天
                x["count"] = n
                x["label"] = "第 %d 天" % n if n > 0 else "還有 %d 天開始" % (1 - n)
                nxt_y = _next_yearly(d0, today)
                years = (nxt_y.year - d0.year) if nxt_y else 0
                nxt_100 = ((max(n, 0) // 100) + 1) * 100
                d100 = d0 + timedelta(days=nxt_100 - 1)
                cands = []
                if nxt_y and years >= 1:
                    cands.append((nxt_y, "滿 %d 週年" % years))
                cands.append((d100, "第 %d 天" % nxt_100))
                if n > 0 and n % 100 == 0:
                    cands.append((today, "第 %d 天" % n))
                nd, what = min(cands, key=lambda c: c[0])
                x["next"], x["next_what"], x["days_left"] = nd.isoformat(), what, (nd - today).days
                if x["days_left"] == 0:
                    hit = what
            elif kind == "yearly":
                nd = _next_yearly(d0, today)
                x["next"], x["days_left"] = nd.isoformat(), (nd - today).days
                age = nd.year - d0.year
                x["label"] = "今天！" if x["days_left"] == 0 else "還有 %d 天" % x["days_left"]
                x["next_what"] = ("第 %d 次" % age) if age > 0 and a.get("count_years") else ""
                if x["days_left"] == 0:
                    hit = True
            else:
                left = (d0 - today).days
                x["next"], x["days_left"] = d0.isoformat(), left if left >= 0 else None
                x["label"] = "今天！" if left == 0 else ("還有 %d 天" % left if left > 0 else "已經過了 %d 天" % -left)
                if left == 0:
                    hit = True
            x["today_hit"] = hit
            out.append(x)
        out.sort(key=lambda x: (x["days_left"] is None, x["days_left"] if x["days_left"] is not None else 0))
        return out

    def anniv_add(self, name, d, kind, emoji=""):
        name = _clip(name, 20)
        if not name or not _d(d) or kind not in KINDS:
            return None
        lst = self._anniv_raw()
        if len(lst) >= 40:
            return None
        a = {"id": uuid.uuid4().hex[:8], "name": name, "date": _d(d).isoformat(), "kind": kind,
             "emoji": _clip(emoji, 4) or {"since": "💞", "yearly": "🎂", "once": "📝"}[kind]}
        lst.append(a)
        self.db.set(KV_ANNIV, lst)
        return a

    def anniv_del(self, aid):
        lst = [a for a in self._anniv_raw() if a.get("id") != aid]
        self.db.set(KV_ANNIV, lst)

    # ================= ✅ 共同待辦 =================
    def todos(self):
        v = self.db.get(KV_TODO, [])
        return v if isinstance(v, list) else []

    def todo_add(self, text, start=None, due=None):
        text = _clip(text, 60)
        if not text:
            return None, "任務要寫點東西"
        s = _d(start) or _today()
        du = _d(due) if due else None
        if due and not du:
            return None, "截止日期格式不對"
        if du and du < s:
            return None, "截止日期不能比開始日期早"
        lst = self.todos()
        if len([t for t in lst if not t.get("done")]) >= 60:
            return None, "待辦太多了，先做掉一些吧"
        t = {"id": uuid.uuid4().hex[:8], "text": text, "start": s.isoformat(),
             "due": du.isoformat() if du else "", "done": False, "at": int(time.time())}
        lst.append(t)
        self.db.set(KV_TODO, lst)
        return t, ""

    def todo_done(self, tid, done=True):
        lst = self.todos()
        t = next((x for x in lst if x.get("id") == tid), None)
        if t is None:
            return None
        was = bool(t.get("done"))
        t["done"] = bool(done)
        t["done_at"] = int(time.time()) if done else 0
        out = {"todo": t, "line": "", "coins": None, "aff": None}
        if done and not was and not t.get("rewarded"):
            t["rewarded"] = True                     # 取消再勾不會重複拿獎勵
            got, total = self.earn(5, "待辦", capped=False)
            out["coins"], out["coins_gained"] = total, got
            out["aff"] = self._bond_bonus(1.5, "一起完成待辦")
            out["line"] = random.choice(TODO_DONE_LINES).format(o=self.owner)
            self._note("（%s完成了我們的待辦「%s」）%s" % (self.owner, t["text"], out["line"]))
        self.db.set(KV_TODO, lst)
        return out

    def todo_del(self, tid):
        self.db.set(KV_TODO, [x for x in self.todos() if x.get("id") != tid])

    # ================= 🎁 禮物 =================
    def gifts(self):
        v = self.db.get(KV_GIFTS, [])
        return v if isinstance(v, list) else []

    def shop(self):
        owned = {}
        for g in self.gifts():
            owned[g["id"]] = owned.get(g["id"], 0) + 1
        return [{"id": i, "name": n, "icon": e, "price": p, "owned": owned.get(i, 0)} for i, n, e, p, _a in GIFTS]

    async def buy(self, gid):
        g = next((x for x in GIFTS if x[0] == gid), None)
        if g is None:
            return None, "沒有這個禮物"
        gid, name, icon, price, aff = g
        w = self.wallet()
        if w["coins"] < price:
            return None, "金幣不夠（還差 %d 🪙），去玩小遊戲賺一點吧" % (price - w["coins"])
        w["coins"] -= price
        w.setdefault("log", []).append({"at": int(time.time()), "n": -price, "why": name})
        w["log"] = w["log"][-40:]
        self.db.set(KV_WALLET, w)
        lst = self.gifts()
        times = len([x for x in lst if x["id"] == gid])
        lst.append({"id": gid, "name": name, "icon": icon, "at": int(time.time())})
        self.db.set(KV_GIFTS, lst[-200:])
        a = self._bond_bonus(aff if times < 3 else aff / 2, "收到禮物")
        line = await self._quick(
            "（系統：%s剛剛用玩遊戲贏來的金幣買了「%s」送妳%s。這不是他打的字）收到禮物，用妳自己的口氣回他一句，"
            "30 字以內，可以害羞、開心或嘴硬，不要動作描寫、括號、表情符號。"
            % (self.owner, name, "（他已經送過 %d 次一樣的了）" % times if times else ""))
        if not line:
            line = random.choice(["欸…送我%s？謝謝，我會好好收著。", "%s！你怎麼知道我想要。",
                                  "哼，買%s給我幹嘛……好啦，我很喜歡。"]) % name
        self._note("（%s用遊戲金幣買了%s送我）%s" % (self.owner, name, line))
        if price >= 100:
            fish = getattr(self.service, "fish", None)
            if fish is not None:
                try:
                    fish.remember("%s送了我%s（%s）" % (self.owner, name, _today().isoformat()), importance=0.6)
                except Exception:
                    pass
        return {"line": line, "coins": w["coins"], "aff": a, "gift": {"id": gid, "name": name, "icon": icon}}, ""

    # ================= 🎵 一起聽歌 =================
    def music(self):
        v = self.db.get(KV_MUSIC, [])
        return v if isinstance(v, list) else []

    @staticmethod
    async def _oembed(url):
        """YouTube／Spotify 連結 → 歌名（只問這兩家，不亂連別的網址）。"""
        if re.match(r"^https?://(?:www\.|m\.|music\.)?(?:youtube\.com|youtu\.be)/", url):
            api = "https://www.youtube.com/oembed"
        elif re.match(r"^https?://open\.spotify\.com/", url):
            api = "https://open.spotify.com/oembed"
        else:
            return None
        try:
            import aiohttp
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=8)) as s:
                async with s.get(api, params={"url": url, "format": "json"}) as r:
                    if r.status != 200:
                        return None
                    j = await r.json(content_type=None)
                    t = _clip(j.get("title"), 80)
                    a = _clip(j.get("author_name"), 40)
                    return (t + ("／" + a if a and a not in t and "Topic" not in a else "")) if t else None
        except Exception:
            return None

    async def share_song(self, song, note=""):
        song, note = _clip(song, 300), _clip(note, 80)
        if not song:
            return None, "要寫歌名或貼連結"
        url = song if re.match(r"^https?://", song) else ""
        title = (await self._oembed(url)) if url else song[:80]
        if url and not title:
            title = "（一首歌的連結）"
        o = self.owner
        line = await self._quick(
            "（系統：%s分享了一首歌給妳：「%s」%s。這不是他打的字）"
            "妳戴上耳機聽完，用妳自己的口氣給他評論：說說喜不喜歡、哪裡打動妳、讓妳想到什麼，"
            "不知道這首就照歌名和他說的話猜它的感覺，不要瞎編歌詞。60 字以內，不要動作描寫、括號、表情符號。"
            % (o, title, "，他說：「%s」" % note if note else ""), n=140)
        if not line:
            line = random.choice(["我聽了，很好聽欸。你怎麼找到的？", "這首好適合晚上聽，我記下來了。",
                                  "嗯…是你會喜歡的那種。下次再分享給我。"])
        item = {"id": uuid.uuid4().hex[:8], "title": title, "url": url, "note": note, "her": line,
                "at": int(time.time())}
        lst = self.music()
        lst.append(item)
        self.db.set(KV_MUSIC, lst[-100:])
        try:
            self.memory.add_message(self.channel_id, "user", "（分享了一首歌給妳：%s）%s" % (title, note))
        except Exception:
            pass
        self._note(line)
        return item, ""

    def music_del(self, mid):
        self.db.set(KV_MUSIC, [x for x in self.music() if x.get("id") != mid])

    # ================= 🔮 每日抽籤 =================
    def fortune(self):
        f = self.db.get(KV_FORTUNE, {})
        return f if f.get("day") == _today().isoformat() else None

    async def draw_fortune(self):
        old = self.fortune()
        if old:
            return old, False
        aff = 60
        b = getattr(self.service, "bond", None)
        try:
            aff = b.snapshot()["affection"] if b is not None and b.on else 60
        except Exception:
            pass
        w = [x[1] + (3 if aff >= 75 and i < 2 else 0) for i, x in enumerate(FORTUNES)]   # 好感高，她偷偷幫你一點
        lvl, _w, why = random.choices(FORTUNES, w)[0]
        f = {"day": _today().isoformat(), "level": lvl, "why": why, "color": random.choice(LUCKY_COLORS),
             "item": random.choice(LUCKY_ITEMS), "tip": random.choice(LUCKY_TIPS), "at": int(time.time())}
        line = await self._quick(
            "（系統：妳剛幫%s抽了今天的籤：%s（%s），幸運色%s、幸運物%s、今天適合%s。這不是他打的字）"
            "用妳自己的口氣跟他講這支籤，順便叮嚀一句（%s是凶就安慰他、說妳會陪他），40 字以內，"
            "不要動作描寫、括號、表情符號。" % (self.owner, lvl, why, f["color"], f["item"], f["tip"], "抽到的"), n=100)
        if not line:
            line = {"大吉": "大吉欸！今天你做什麼都會順，但不准得意忘形。",
                    "凶": "凶……沒關係啦，有我在，今天小心一點就好。"}.get(
                lvl, "%s喔。今天記得%s，幸運物是%s。" % (lvl, f["tip"], f["item"]))
        f["her"] = line
        got, total = self.earn(3, "抽籤", capped=False)
        f["coins_gained"] = got
        self.db.set(KV_FORTUNE, f)
        self._note("（幫%s抽了今天的籤：%s）%s" % (self.owner, lvl, line))
        return f, True

    # ================= 給面板 =================
    def snapshot(self):
        w = self.wallet()
        aff = None
        b = getattr(self.service, "bond", None)
        if b is not None and getattr(b, "on", False):
            try:
                aff = b.snapshot()
            except Exception:
                pass
        return {"coins": w["coins"], "coins_today": w.get("today", 0), "coin_max": self.coin_max,
                "bond": aff, "goodnight": self.goodnight(), "anniv": self.anniv_list(),
                "todos": self.todos(), "shop": self.shop(), "gifts": self.gifts()[-30:],
                "music": self.music()[-50:], "fortune": self.fortune(), "today": _today().isoformat()}


def register(app, tg):
    from aiohttp import web
    from ks_common import web_ok

    def guard(request):
        if not web_ok(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not tg.on:
            return web.json_response({"error": "這個功能關著（TOGETHER=0）"}, status=404)
        if not tg.ready():
            return web.json_response({"error": "她還在醒來"}, status=503)
        return None

    async def body(request):
        try:
            j = await request.json()
            return j if isinstance(j, dict) else {}
        except Exception:
            return {}

    async def get_all(request):
        return guard(request) or web.json_response(tg.snapshot())

    async def get_gn(request):
        return guard(request) or web.json_response(tg.goodnight())

    async def post_gn(request):
        bad = guard(request)
        if bad:
            return bad
        j = await body(request)
        op = j.get("op")
        if op == "toggle":
            tg.set_pref("gn_voice", bool(j.get("on")))
        elif op == "played":
            tg.goodnight_played()
        elif op == "now":
            gn = await tg.make_goodnight(deliver=False, manual=True)
            gn["played"] = True
            tg.db.set(KV_GN, gn)
        return web.json_response(tg.goodnight())

    async def post_anniv(request):
        bad = guard(request)
        if bad:
            return bad
        j = await body(request)
        if j.get("op") == "del":
            tg.anniv_del(str(j.get("id", "")))
        elif not tg.anniv_add(j.get("name"), j.get("date"), j.get("kind"), j.get("emoji", "")):
            return web.json_response({"error": "名字或日期不對（最多 40 個）"}, status=400)
        return web.json_response({"anniv": tg.anniv_list()})

    async def post_todo(request):
        bad = guard(request)
        if bad:
            return bad
        j = await body(request)
        op, out = j.get("op", "add"), {}
        if op == "add":
            t, err = tg.todo_add(j.get("text"), j.get("start"), j.get("due"))
            if not t:
                return web.json_response({"error": err}, status=400)
        elif op in ("done", "undo"):
            out = tg.todo_done(str(j.get("id", "")), op == "done") or {}
        elif op == "del":
            tg.todo_del(str(j.get("id", "")))
        out.update(todos=tg.todos(), coins=tg.wallet()["coins"])
        return web.json_response(out)

    async def post_buy(request):
        bad = guard(request)
        if bad:
            return bad
        j = await body(request)
        out, err = await tg.buy(str(j.get("id", "")))
        if not out:
            return web.json_response({"error": err}, status=400)
        return web.json_response(out)

    async def post_music(request):
        bad = guard(request)
        if bad:
            return bad
        j = await body(request)
        if j.get("op") == "del":
            tg.music_del(str(j.get("id", "")))
            return web.json_response({"ok": True})
        item, err = await tg.share_song(j.get("song"), j.get("note", ""))
        if not item:
            return web.json_response({"error": err}, status=400)
        return web.json_response({"item": item})

    app.router.add_get("/api/together", get_all)
    app.router.add_get("/api/together/goodnight", get_gn)
    app.router.add_post("/api/together/goodnight", post_gn)
    app.router.add_post("/api/together/anniv", post_anniv)
    app.router.add_post("/api/together/todo", post_todo)
    app.router.add_post("/api/together/buy", post_buy)
    app.router.add_post("/api/together/music", post_music)

    async def post_fortune(request):
        bad = guard(request)
        if bad:
            return bad
        f, new = await tg.draw_fortune()
        return web.json_response({"fortune": f, "new": new, "coins": tg.wallet()["coins"]})
    app.router.add_post("/api/together/fortune", post_fortune)
    print("💝 一起（晚安語音、紀念日、待辦、禮物、聽歌）：/api/together")
