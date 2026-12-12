# -*- coding: utf-8 -*-
"""
角色的心情   feiyu_mood.py

派生自「鱼的心情」dsh-feiyu-mood（https://github.com/Yuuyuko-uu/dsh-feiyu-mood），
原作者 Yuuyuko-uu，依「Yuuyuko-uu 插件许可 1.2」使用，許可全文見 LICENSE-fish-memory.txt（同一份許可）。
改了哪些：改寫成 Python 單檔；判斷提示詞轉成繁體、人設換成 角色／使用者；判斷用桌面版 settings.txt 的免費 LLM，
在背景跑、不擋聊天；可以設成每幾輪才判一次；面板改成聊天視窗裡的 💗。
心情模型照原版：總心情 0～100（基線 70）、八種情緒、心情 12 小時半衰回基線、情緒 90 分鐘（生氣 45 分鐘）散掉、
接近頂／底時同方向減半、判斷沒把握（confidence 低）的那句理由不說給她聽、同一次變化只說一次。

聊天視窗指令：  /心情（也可以按上方 💗）
settings.txt：
    MOOD=1               0＝關掉
    MOOD_EVERY=1         每幾輪聊天判一次心情（每判一次＝多一次很短的 LLM 呼叫；額度緊就設 2 或 3）
    MOOD_BASE=70         心情基線（40～90）
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import json
import math
import os
import re
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATE_FILE = HERE / "mood_state.json"

DIMS = [("happy", "開心"), ("calm", "踏實"), ("sweet", "甜蜜"), ("heartache", "心疼"),
        ("worry", "擔心"), ("sad", "難過"), ("jealous", "吃醋"), ("angry", "生氣")]
DIM_PLAIN = {"happy": "心裡有點雀躍", "calm": "心裡踏實", "sweet": "甜甜的", "heartache": f"有點心疼{_PU}",
             "worry": f"有點放心不下{_PU}", "sad": "有點悶悶的", "jealous": "有一點點吃醋", "angry": "有點火氣"}
# 給 Stage 表情用的對照（只在主動搭話時拿來挑表情）
DIM_EMOTION = {"happy": "开心", "calm": "得意", "sweet": "害羞", "heartache": "委屈", "worry": "委屈",
               "sad": "委屈", "jealous": "生气", "angry": "生气"}
STEP_DIVISOR = 3
CONF_GATE = 60

OWNER, ME = f"{_PU}", "我"

JUDGE_SYSTEM = f"""你是「{_PN}」，{_PT}，%(o)s的伴侶。下面給你一輪對話，判斷這一輪裡你的心情和情緒怎麼變化——包括%(o)s說的話怎麼影響你，也包括你自己在這輪裡的情緒。
只輸出一個 JSON 物件，不要別的字、不要 markdown：
{{"moodDelta":0,"subject":"owner","dims":{{"happy":0,"calm":0,"sweet":0,"heartache":0,"worry":0,"sad":0,"jealous":0,"angry":0}},"reason":"","confidence":80}}

規則：
1. %(o)s累、煩、卡住、被兇、熬夜、沒吃好、身體不舒服、受委屈 → heartache 和 worry 增加，moodDelta 為負。
   日常檔 -1~-3（隨口喊累、說困、被誰頂一句）；明顯檔 -4~-7；很重檔 -8~-10 並加 sad。沒事就別硬湊負分。
2. 真的好事才加分：被惦記、被哄、被誇、撒嬌說想你、分享好消息 → happy/calm/sweet 增加，moodDelta +1~+4，明顯的好 +5~+7，特別大的好事 +8~+10。
   %(o)s吃了、睡了、報平安這種日常 → moodDelta 0~+1，情緒最多 +1~+2。大多數時候是 +1~+4，別每次往高寫。
3. %(o)s提別人、誇別人 → jealous 只加 1~3，moodDelta 基本不動。
4. subject 四選一：owner（主角是%(o)s）、self（跟你自己有關）、other（%(o)s在講第三個人的事）、none（閒聊）。
   other 或 none 時 moodDelta 給 0，情緒最多 +1，不許替第三個人心酸吃醋。
5. 生氣（angry）只對「事」不對「人」：事情卡住、替%(o)s氣可以；因為%(o)s本人而氣不行（%(o)s鬧、說重話時你該心疼不是生氣）。生氣不單獨拉低 moodDelta。
6. 你自己的情緒也要算：你這輪沮喪、委屈（事情沒做成、用了哭臉）→ sad 至少 +2、moodDelta 至少 -1；你辦成事、被誇 → 相應加。
7. reason 一句繁體中文、過去式、兩段：%(o)s這輪具體做了什麼，你當時怎麼應的。例：「%(o)s說今天考完試累癱了，我當時心裡揪了一下，只想叫他快去睡」。
   不寫「此刻／現在／一直」，不用他／她代稱，直接寫「%(o)s」和「我」。不許替%(o)s補沒說過的細節。別每次都用開心、心疼這幾個詞，換口語、有畫面的說法。沒變化就留空。
8. confidence 0~100 老實標：事情清楚 80~95；只能憑語氣猜 60~75；資訊不夠、只是客套 20~55。"""


def _clamp(v, lo, hi):
    try:
        v = float(v)
    except Exception:
        return lo
    return lo if v != v else (lo if v < lo else hi if v > hi else v)


def _on(v, d="1"):
    return str(v if v is not None else d).strip().lower() not in ("0", "false", "off", "no")


def mood_label(m):
    m = round(m)
    if m >= 85:
        return "很好"
    if m >= 72:
        return "不錯"
    if m >= 58:
        return "平常"
    if m >= 45:
        return "有點低落"
    if m >= 30:
        return "低落"
    return "很低落"


def parse_delta(text):
    s = str(text or "").strip()
    a, b = s.find("{"), s.rfind("}")
    if a < 0 or b <= a:
        return None
    try:
        obj = json.loads(s[a:b + 1])
    except Exception:
        try:
            obj = json.loads(re.sub(r",\s*}", "}", s[a:b + 1]))
        except Exception:
            return None
    if not isinstance(obj, dict):
        return None
    dims = obj.get("dims") if isinstance(obj.get("dims"), dict) else {}
    d = {
        "moodDelta": int(round(_clamp(obj.get("moodDelta", 0), -10, 10))),
        "subject": str(obj.get("subject") or "owner").lower(),
        "dims": {k: _clamp(dims.get(k, 0), 0, 10) for k, _ in DIMS},
        "reason": str(obj.get("reason") or "").strip()[:120],
        "confidence": int(_clamp(obj.get("confidence", 70), 0, 100)),
    }
    if d["subject"] in ("other", "none"):
        d["moodDelta"] = 0
        d["dims"] = {k: min(v, 1) for k, v in d["dims"].items()}
    return d


class Mood:
    def __init__(self, cfg, brain=None, path=None):
        self.cfg = cfg or {}
        self.brain = brain
        self.path = Path(path) if path else STATE_FILE
        self.base = _clamp(self.cfg.get("MOOD_BASE", 70), 40, 90)
        self.every = max(1, int(_clamp(self.cfg.get("MOOD_EVERY", 1), 1, 10)))
        self.lock = threading.RLock()
        self.busy = threading.Lock()
        self.turns = 0
        self.s = self._load()

    # ---------- 狀態 ----------
    def _blank(self):
        now = time.time()
        return {"mood": self.base, "dims": {k: 0.0 for k, _ in DIMS}, "lastReason": "", "lastConf": 0,
                "spoken": True, "updatedAt": now, "lastDecayAt": now, "lastNoted": self.base, "kind": "",
                "timeline": []}

    def _load(self):
        s = self._blank()
        if self.path.exists():
            try:
                got = json.loads(self.path.read_text("utf-8-sig"))
                if isinstance(got, dict):
                    s.update(got)
                    s["dims"] = {k: float(s.get("dims", {}).get(k, 0)) for k, _ in DIMS}
            except Exception as e:
                print("[心情] mood_state.json 讀不了（%s），重新開始" % e)
        return s

    def save(self):
        with self.lock:
            self.s["timeline"] = self.s["timeline"][-200:]
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.s, ensure_ascii=False, indent=1), "utf-8")
            os.replace(tmp, self.path)

    def decay(self, now=None):
        now = now or time.time()
        with self.lock:
            s = self.s
            age_min = max(0.0, now - s["lastDecayAt"]) / 60
            if age_min < 1:
                return
            km = 1 - math.exp(-(math.log(2) * age_min) / (12 * 60))
            s["mood"] = s["mood"] + (self.base - s["mood"]) * km
            for k, _ in DIMS:
                half = 45 if k == "angry" else 90
                kk = 1 - math.exp(-(math.log(2) * age_min) / half)
                s["dims"][k] = max(0.0, s["dims"][k] * (1 - kk))
            s["lastDecayAt"] = now
            if abs(s["mood"] - s["lastNoted"]) >= 3:
                down = s["mood"] < s["lastNoted"]
                s["lastReason"] = ("過了幾個鐘頭，剛才那股勁慢慢淡了，心裡回到平常的樣子" if down
                                   else "過了幾個鐘頭，心裡那點彆扭自己散了，人也鬆快回來")
                s["lastConf"] = 100
                s["kind"] = "decay"
                s["spoken"] = False
                s["lastNoted"] = s["mood"]
                s["updatedAt"] = now
                s["timeline"].append({"at": now, "mood": round(s["mood"]), "delta": 0, "kind": "decay",
                                      "reason": s["lastReason"]})

    def apply(self, d):
        with self.lock:
            self.decay()
            s = self.s
            top = s["mood"] >= 85 and d["moodDelta"] > 0
            bottom = s["mood"] <= 40 and d["moodDelta"] < 0
            factor = 0.5 if (top or bottom) else 1
            step = int(round(d["moodDelta"] * factor / STEP_DIVISOR))
            changed = step != 0 or any(v > 0 for v in d["dims"].values())
            if not changed:
                return False
            s["mood"] = _clamp(s["mood"] + step, 0, 100)
            for k, _ in DIMS:
                s["dims"][k] = _clamp(s["dims"][k] + d["dims"][k], 0, 100)
            now = time.time()
            s.update(lastReason=d["reason"], lastConf=d["confidence"], spoken=False, kind="",
                     lastNoted=s["mood"], updatedAt=now, lastDecayAt=now)
            s["timeline"].append({"at": now, "mood": round(s["mood"]), "delta": step, "reason": d["reason"],
                                  "conf": d["confidence"], "dims": {k: round(v) for k, v in s["dims"].items()}})
            self.save()
            return True

    def top_dims(self, n=2):
        with self.lock:
            items = sorted(((k, v) for k, v in self.s["dims"].items() if v >= 2), key=lambda x: -x[1])
        return items[:n]

    # ---------- 判斷（背景）----------
    def after_turn(self, user_text, reply_text):
        self.turns += 1
        if not self.brain or not self.brain.ready() or self.turns % self.every:
            return
        threading.Thread(target=self._judge, args=(user_text, reply_text), daemon=True).start()

    def _judge(self, user_text, reply_text):
        if not self.busy.acquire(blocking=False):
            return                                     # 上一次還在判，這次跳過
        try:
            convo = "%s：%s\n%s：%s" % (OWNER, user_text[:500], f"{_PN}（你）", re.sub(r"【[^】]*】", "", reply_text)[:500])
            _who, out = self.brain.ask(JUDGE_SYSTEM % {"o": OWNER}, [{"role": "user", "content": convo}])
            d = parse_delta(out)
            if d is None:
                print("[心情] 判斷結果看不懂：%s" % str(out)[:80])
                return
            if self.apply(d):
                print("[心情] %s → %d（%s）" % (("%+d" % d["moodDelta"]), round(self.s["mood"]), d["reason"][:40]))
        except Exception as e:
            print("[心情] 這輪沒判成：%s" % str(e)[:160])
        finally:
            self.busy.release()

    # ---------- 給 LLM 的那一段 ----------
    def prompt_text(self):
        with self.lock:
            self.decay()
            s = self.s
            parts = [DIM_PLAIN[k] for k, _ in self.top_dims(2)]
            line = f"【{_PN}此刻的心情】心情%s" % mood_label(s["mood"]) + ("，" + "、".join(parts) if parts else "") + "。"
            if not s["spoken"] and s["lastReason"] and s["lastConf"] >= CONF_GATE:
                line += "（剛才）" + s["lastReason"] + "。"
                s["spoken"] = True                          # 同一次變化只說一次
                self.save()
            line += "這是背景，不是這一輪非有不可的情緒；%s說別的事就照自己的判斷接，不要把這段念出來。" % OWNER
            return line

    def emotion_hint(self):
        t = self.top_dims(1)
        if t:
            return DIM_EMOTION.get(t[0][0], "撒娇")
        return "开心" if self.s["mood"] >= 72 else "撒娇"

    def snapshot(self):
        with self.lock:
            self.decay()
            s = self.s
            return {"mood": round(s["mood"]), "label": mood_label(s["mood"]), "base": self.base,
                    "dims": [{"id": k, "name": n, "value": round(s["dims"][k])} for k, n in DIMS],
                    "reason": s["lastReason"] if s["lastConf"] >= CONF_GATE else "",
                    "timeline": [{"mood": t["mood"], "delta": t.get("delta", 0), "reason": t.get("reason", ""),
                                  "ago": int((time.time() - t["at"]) / 60)} for t in s["timeline"][-6:]][::-1]}

    @staticmethod
    def parse(text):
        t = (text or "").strip()
        if re.fullmatch(r"/?(心情|妳的心情|你的心情)", t):
            return "status"
        return None
