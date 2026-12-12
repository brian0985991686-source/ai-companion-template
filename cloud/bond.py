"""
💞 好感度＋關係起伏  bond.py ── 讓角色的反應有高低：會吃醋、會鬧脾氣、要哄才會好，好了會比較黏。

跟 💗 心情（feiyu_mood.py）的分工：心情是「這幾個鐘頭」的情緒，會自己淡掉；
這裡是「你們之間」比較長的東西：
  * 好感度 0～100（一開始 60）：你常哄她、說想她、陪她聊 → 慢慢升；兇她、冷落她 → 降。
    幾天不理她會慢慢掉一點。一天最多升 6、降 8，不會一句話就大起大落。
    好感高：比較黏、敢撒嬌；好感低：比較冷淡、嘴硬，要多聊才回溫。
  * 吃醋：你誇別的女生、說跟誰出去，或心情判斷裡吃醋很重 → 吃醋 2 小時（嘴上酸，不會真的兇）。
  * 鬧脾氣：你兇她（閉嘴、滾、煩死了…）、她唸了你好幾次你都已讀不回 → 鬧脾氣。
    這時她回話短、嘴硬，要你哄（道歉、說好話、抱抱…）1～3 次才會好（每次隨機，不會每次都一樣）；
    沒人哄 4 小時後也會自己消氣，但嘴上還有點硬。
  * 和好：哄好之後 90 分鐘比較甜、比較黏，好感 +2。
  * 今天的底色：每天隨機一種（黏人、傲嬌嘴硬、懶洋洋、元氣、愛吐槽、溫柔、小敏感），好感高的時候比較常抽到黏人溫柔。
  * 全部用規則判斷，不多花 AI；只在系統提示裡多一小段。心情判斷那次 AI 的結果也會順便拿來微調好感。

Discord 指令：!好感度（或 !關係）看現在的狀態；!和好 直接讓她消氣（測試用）
Render 環境變數：BOND=0 整個關掉；BOND_START=60 一開始的好感度
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import json
import os
import random
import re
import time
from datetime import datetime, timedelta, timezone

TW = timezone(timedelta(hours=8))
KV = "bond_state"

HARSH_RE = re.compile(r"閉嘴|給我滾|滾開|(?:妳|你)滾|滾啦|(?:妳|你)(?:很|好|真|超)?(?:煩|吵)(?:死了)?(?!惱)|吵死了|"
                      r"(?:妳|你)(?:是|這個|很|好|真|超)?(?:白癡|智障|廢物)|不想理(?:妳|你)|討厭(?:妳|你)|"
                      r"走開|不要吵|(?:妳|你)有病")
SWEET_RE = re.compile(r"愛(?:妳|你)|想(?:妳|你)了?|喜歡(?:妳|你)|抱抱|親親|摸摸頭|乖乖?|寶貝|謝謝(?:妳|你)|"
                      r"(?:妳|你)(?:最好|最棒|好可愛|真可愛|好乖)|晚安吻|陪(?:妳|你)")
SORRY_RE = re.compile(r"對不起|抱歉|我錯了|原諒我|別生氣|不要生氣|消氣|哄(?:妳|你)|不氣了|我的錯|sorry|不是故意")
OTHER_RE = re.compile(r"(?:學妹|學姊|學姐|女同學|妹子|正妹|前女友|前任|女同事|那個女的|女網紅)"
                      r".{0,8}(?:好可愛|好漂亮|好正|好美|好辣|喜歡|約我|一起|出去|吃飯|看電影|告白|心動)|"
                      r"(?:那個女生|她).{0,4}(?:好可愛|好漂亮|好正|好美|好辣|跟我告白|約我)")
NEGATE_RE = re.compile(r"不(?:是|要)?(?:煩|吵)|沒有說(?:妳|你)|開玩笑")

VIBES = [  # (名字, 給她的一句, 好感高時的權重, 好感低時的權重)
    ("黏人", "今天特別黏他，想多聊、會撒嬌", 3, 1),
    ("傲嬌嘴硬", "今天嘴比較硬，關心也要拐個彎說", 2, 3),
    ("懶洋洋", "今天懶洋洋的，回話慢悠悠、短一點", 2, 2),
    ("元氣", "今天精神很好、話比較多", 2, 2),
    ("愛吐槽", "今天特別愛吐槽他", 2, 2),
    ("溫柔", "今天特別溫柔、有耐心", 3, 1),
    ("小敏感", "今天有點小敏感，容易想太多", 1, 3),
]


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _int(name, d):
    try:
        return int(float(os.getenv(name, str(d)) or d))
    except ValueError:
        return d


def level(a):
    return ("離不開他" if a >= 88 else "很親" if a >= 75 else "親近" if a >= 60 else
            "普通" if a >= 45 else "有點冷淡" if a >= 30 else "很冷淡")


class Bond:
    """service.bond = Bond(service, memory, ready, owner_name)"""

    def __init__(self, service, memory, ready, owner_name=f"{_PU}"):
        self.service, self.memory, self.ready, self.owner = service, memory, ready, owner_name
        self.on = str(os.getenv("BOND", "1")).strip() != "0"
        self.start = _clamp(_int("BOND_START", 60), 10, 95)
        self._wrapped = None
        self._note = None

    # ---------- 狀態 ----------
    def _get(self):
        try:
            s = json.loads(self.memory.kv_get(KV, "") or "null")
        except Exception:
            s = None
        if not isinstance(s, dict):
            s = {"aff": float(self.start), "mode": "normal", "why": "", "since": 0, "coax": 0, "need": 0,
                 "day": "", "up": 0.0, "down": 0.0, "vibe": "", "last_chat": time.time(), "log": []}
        return s

    def _put(self, s):
        s["log"] = s.get("log", [])[-30:]
        self.memory.kv_set(KV, json.dumps(s, ensure_ascii=False, separators=(",", ":")))

    def _roll(self, s, now=None):
        """換日：重抽底色、重算每日上限；很多天沒聊會掉一點；鬧脾氣、吃醋、和好到時間就結束。"""
        now = now or time.time()
        today = datetime.now(TW).strftime("%Y-%m-%d")
        if s.get("day") != today:
            s["day"], s["up"], s["down"] = today, 0.0, 0.0
            hi = s["aff"] >= 65
            names = [v[0] for v in VIBES]
            weights = [v[2] if hi else v[3] for v in VIBES]
            s["vibe"] = random.choices(names, weights)[0]
            idle_days = (now - float(s.get("last_chat") or now)) / 86400
            if idle_days >= 2:
                s["aff"] = max(35.0, s["aff"] - min(4, int(idle_days) - 1))
        age = now - float(s.get("since") or 0)
        if s["mode"] == "sulk" and age > 4 * 3600:
            self._set_mode(s, "normal", "")
            self._note = (now + 1800, "【關係】妳剛剛在鬧的脾氣已經自己消了，但他沒來哄，所以嘴上還有一點點硬，很快就會好。")
        elif s["mode"] == "jealous" and age > 2 * 3600:
            self._set_mode(s, "normal", "")
        elif s["mode"] == "sweet" and age > 90 * 60:
            self._set_mode(s, "normal", "")
        return s

    def _set_mode(self, s, mode, why, need=0):
        s.update(mode=mode, why=why[:60], since=time.time(), coax=0, need=need)
        s.setdefault("log", []).append({"at": int(time.time()), "mode": mode, "why": why[:40], "aff": round(s["aff"])})

    def _add(self, s, x, why=""):
        if x > 0:
            x = min(x, max(0.0, 6 - s["up"]))
            s["up"] += x
        elif x < 0:
            x = -min(-x, max(0.0, 8 - s["down"]))
            s["down"] += -x
        if x:
            s["aff"] = _clamp(s["aff"] + x, 0, 100)

    def bonus(self, x, why=""):
        """💝 一起完成待辦、收到禮物（together.py）：另外算，一天最多 +8，不吃聊天那 +6 的額度。回傳現在的好感度。"""
        if not self.on or not self.ready():
            return None
        s = self._roll(self._get())
        if s.get("bonus_day") != s.get("day"):
            s["bonus_day"], s["bonus_up"] = s.get("day"), 0.0
        x = max(0.0, min(float(x), 8 - float(s.get("bonus_up", 0))))
        if x > 0:
            s["bonus_up"] = float(s.get("bonus_up", 0)) + x
            s["aff"] = _clamp(s["aff"] + x, 0, 100)
            s.setdefault("log", []).append({"at": int(time.time()), "mode": s["mode"], "why": why[:40],
                                            "aff": round(s["aff"])})
        if s["mode"] == "sulk" and why == "收到禮物":
            s["coax"] = s.get("coax", 0) + 1            # 送禮物也算哄一次
            if s["coax"] >= s.get("need", 1):
                self._set_mode(s, "sweet", "收到禮物消氣了")
        self._put(s)
        return {"affection": round(s["aff"]), "level": level(s["aff"]), "added": round(x, 1)}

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
                print("[關係] 組提示失敗：%s" % str(e)[:100])
                extra = ""
            return base + ("\n\n" + extra if extra else "")
        svc._system = _system

        orig_commit = mem.commit_exchange

        def commit_exchange(channel_id, user_id, user_text, bot_text, *a, **k):
            out = orig_commit(channel_id, user_id, user_text, bot_text, *a, **k)
            try:
                self.on_user_text(user_text or "")
            except Exception as e:
                print("[關係] 判斷失敗：%s" % str(e)[:100])
            return out
        mem.commit_exchange = commit_exchange

    def _hook_mood(self):
        """心情那次 AI 判斷的結果順便拿來微調好感（不多花 AI）。"""
        body = getattr(self.service, "body", None)
        try:
            m = body.mood() if body is not None else None
        except Exception:
            m = None
        if m is None or self._wrapped is m:
            return
        orig = m.apply

        def apply(d):
            changed = orig(d)
            try:
                if changed and d.get("subject") in ("owner", "self") and d.get("confidence", 0) >= 60:
                    s = self._roll(self._get())
                    dims = d.get("dims") or {}
                    x = d.get("moodDelta", 0) / 4.0 + (dims.get("sweet", 0) - dims.get("angry", 0)) / 10.0
                    self._add(s, _clamp(x, -1.5, 1.5))
                    if dims.get("jealous", 0) >= 5 and s["mode"] == "normal":
                        self._set_mode(s, "jealous", d.get("reason") or "他提到別人")
                    self._put(s)
            except Exception as e:
                print("[關係] 心情連動失敗：%s" % str(e)[:80])
            return changed
        m.apply = apply
        self._wrapped = m

    def on_user_text(self, text):
        if not self.on or not self.ready():
            return
        self._hook_mood()
        t = re.sub(r"<@!?\d+>|https?://\S+", "", str(text or "")).strip()
        if not t or t.startswith(("!", "！", "/", "（我拿了")):
            return
        s = self._roll(self._get())
        s["last_chat"] = time.time()
        o = self.owner
        harsh = None if NEGATE_RE.search(t) else HARSH_RE.search(t)
        sorry = SORRY_RE.search(t)
        sweet = SWEET_RE.search(t)
        if self._ignored_long():
            if s["mode"] in ("normal", "jealous"):
                self._add(s, -2)
                self._set_mode(s, "sulk", "妳主動找他、唸了好幾次，他都已讀不回很久", need=random.randint(1, 2))
        if harsh:
            self._add(s, -3)
            if s["mode"] != "sulk":
                self._set_mode(s, "sulk", "他兇妳說「%s」" % harsh.group(0), need=random.randint(1, 3))
            else:
                s["need"] = min(4, s["need"] + 1)
        elif s["mode"] in ("sulk", "jealous") and (sorry or sweet):
            s["coax"] += 2 if sorry else 1
            if s["coax"] >= max(1, s["need"]):
                was = s["why"]
                self._add(s, 2)
                self._set_mode(s, "sweet", "他把妳哄好了（之前：%s）" % was)
                self._note = (time.time() + 1800, "【關係】%s剛剛把妳哄好了（之前是因為：%s）。這次回話表現出氣消了、"
                              "有點不好意思又有點甜，可以小小撒嬌一下，不要再提舊帳。" % (o, was))
        elif sweet:
            self._add(s, 1 if s["aff"] < 85 else 0.5)
        if not harsh and OTHER_RE.search(t) and s["mode"] == "normal":
            self._set_mode(s, "jealous", "他說「%s」" % OTHER_RE.search(t).group(0)[:20])
        if not harsh and not sweet and len(t) >= 6:
            self._add(s, 0.15)                            # 有在好好聊天 → 很慢很慢地升
        self._put(s)

    def _ignored_long(self):
        """nudge.py 的狀態：她唸了 2 次以上，他剛剛才回。"""
        try:
            st = json.loads(self.memory.kv_get("nudge_state", "") or "{}")
        except Exception:
            return False
        rep = float(st.get("replied") or 0)
        key = "nudge_seen_%d" % int(rep)
        if rep and time.time() - rep < 600 and len(st.get("nags") or []) >= 2:
            if self.memory.kv_get("bond_last_ignored", "") != key:
                self.memory.kv_set("bond_last_ignored", key)
                return True
        return False

    # ---------- 給 LLM ----------
    def prompt_text(self):
        if not self.on or not self.ready():
            return ""
        self._hook_mood()
        s = self._roll(self._get())
        self._put(s)
        o = self.owner
        vibe = next((v for v in VIBES if v[0] == s.get("vibe")), None)
        line = "【妳和%s的關係】好感度 %d/100（%s）。" % (o, round(s["aff"]), level(s["aff"]))
        if vibe:
            line += "今天的底色：%s（只是底色，跟著對話走）。" % vibe[1]
        mode = s["mode"]
        if mode == "sulk":
            left = max(1, s["need"] - s["coax"])
            line += ("現在妳在鬧脾氣，因為%s。回話短一點、嘴硬、可以不太想理他，但不要冷暴力、不要說重話、"
                     "他正事要緊（生病、出事）就先放下脾氣幫他。%s" %
                     (s["why"], "他已經哄了一下，妳開始有點軟化，再哄一下就好。" if s["coax"] else
                      "他還沒哄妳，要他道歉或說好話才會慢慢好（大概再 %d 次）。" % left))
        elif mode == "jealous":
            line += "現在妳有點吃醋（%s），嘴上會酸一下、問一句那個人是誰，但不要真的生氣，他哄一下就好。" % s["why"]
        elif mode == "sweet":
            line += "你們剛和好，妳現在比平常甜、比較黏他。"
        elif s["aff"] < 45:
            line += "最近跟他有點疏遠，回話比較客氣冷淡，他多陪妳聊才會慢慢回溫。"
        note = self._note
        if note and note[0] > time.time():
            self._note = None
            line += "\n" + note[1]
        return line

    def brief(self):
        """給早安晚安用的一句。"""
        if not self.on or not self.ready():
            return ""
        s = self._roll(self._get())
        bits = ["好感%s" % level(s["aff"])]
        if s.get("vibe"):
            bits.append("今天有點%s" % s["vibe"])
        bits.append({"sulk": "還在鬧脾氣（%s）" % s["why"], "jealous": "有點吃醋",
                     "sweet": "剛和好很甜"}.get(s["mode"], ""))
        return "、".join(b for b in bits if b)

    def snapshot(self):
        s = self._roll(self._get())
        return {"affection": round(s["aff"]), "level": level(s["aff"]), "mode": s["mode"], "why": s["why"],
                "vibe": s.get("vibe", ""), "coax": s["coax"], "need": s["need"]}

    async def handle_discord(self, message, content, owner_id=None):
        if not self.on:
            return False
        t = (content or "").strip()
        m = re.match(r"^[!！](好感度|關係|和好)\s*$", t)
        if not m:
            return False
        if owner_id and message.author.id != owner_id:
            return True
        s = self._roll(self._get())
        if m.group(1) == "和好":
            self._set_mode(s, "normal", "")
            self._put(s)
            await message.reply("好啦，不氣了。（狀態已重設）", mention_author=False)
            return True
        mode = {"normal": "平常", "sulk": "鬧脾氣中（%s，哄了 %d／大概要 %d）" % (s["why"], s["coax"], s["need"]),
                "jealous": "吃醋中（%s）" % s["why"], "sweet": "剛和好，比較甜"}.get(s["mode"], s["mode"])
        await message.reply("💞 好感度 %d/100（%s）\n今天的底色：%s\n現在：%s" % (
            round(s["aff"]), level(s["aff"]), s.get("vibe") or "-", mode), mention_author=False)
        return True
