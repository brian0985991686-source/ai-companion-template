# -*- coding: utf-8 -*-
"""
角色的內分泌系統  endocrine.py

改寫自 dsh-fatfish-endocrine（shiliman，MIT）：15 種激素的晝夜節律、28 天生理週期、
事件脈衝、17 種小病、12 種常見藥＋6 種心情藥＋15 種食物點心、4 個場景。資料在 endocrine_data.json（已轉繁體）。

  * 只影響她說話的語氣和風格，不影響任何判斷；數值是行為刻度，不是醫學指標。
  * 狀態存在 endocrine_state.json，關掉再開會接著算。

聊天視窗指令：
    /身體                 看激素、週期、生病狀態（也可以按上方 🧪）
    /吃 咖啡              給她吃藥／喝東西（咖啡、濃茶、褪黑素、布洛芬、優甲樂、二甲雙胍、葡萄糖、
                          補液鹽、普萘洛爾、避孕藥、潑尼松、啤酒）；也可以直接說「給妳喝咖啡」
    /餵 大白飯            給她吃東西（大白飯、滷肉飯、白粥、泡麵、炸雞排、麻辣鍋、珍珠奶茶、巧克力、
                          冰淇淋、草莓蛋糕、布丁、洋芋片、水果盤、熱牛奶、熱可可）；她會回一句
    /偷偷 開心藥丸        偷偷加進她的東西裡：她不會知道、不會回話、不會記住，只有心情跟著變
                          （開心藥丸、安神藥、安眠藥、提神藥、黏人藥、叛逆藥，上面的東西也都可以）
    /場景 熬夜            熬夜／驚嚇／飽食／平靜（平靜＝清掉所有脈衝）
    /生病 偏頭痛          讓她得一種病；/治好 偏頭痛（或 /治好 全部）
    /週期 14              把生理週期跳到第 14 天
settings.txt：
    ENDOCRINE=1           0＝整個關掉
    ENDOCRINE_PROMPT=1    0＝不把身體狀態告訴 LLM（只在面板看）
    ENDOCRINE_SICK=0      1＝讓她偶爾自己生小病（每天約 1 次機會，會自己慢慢好）
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import json
import math
import os
import random
import re
import threading
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA_FILE = HERE / "endocrine_data.json"
STATE_FILE = HERE / "endocrine_state.json"

CYCLE_CURVES = {
    "estradiol": [(1, 20), (5, 25), (9, 55), (12, 80), (14, 90), (17, 60), (21, 70), (25, 40), (28, 20)],
    "progesterone": [(1, 8), (5, 10), (10, 10), (14, 15), (17, 30), (21, 75), (24, 60), (27, 25), (28, 15)],
}
PHASE_LABEL = {"menstrual": "月經期", "follicular": "濾泡期", "ovulation": "排卵期", "luteal": "黃體期"}
PHASE_HINT = {
    "menstrual": "經期：身體不太舒服，耐心低，只說必要的。",
    "luteal": "黃體期：容易煩，句子更短，別繞彎。",
    "ovulation": "排卵期：精神好，可以多聊一點。",
}
STYLE_HINTS = {
    "cortisol": "皮質醇高：說話短、少展開，先給結論。",
    "epinephrine": "腎上腺素高：句子更直接，不繞彎。",
    "melatonin": "褪黑素高：夜間模式，想睡，只回必要內容。",
    "insulin": "胰島素高：剛吃飽，語氣鬆一點。",
    "leptin": "瘦素高：不急，慢慢說。",
    "testosterone": "睪酮高：比較敢頂嘴，但不攻擊人。",
    "dopamine": "多巴胺高：興致高，容易聯想跳躍。",
    "estradiol": "雌二醇高：比較溫柔、有點黏人。",
}
DRUG_WORDS = {
    "coffee": "咖啡", "tea": "濃茶|綠茶|喝茶|茶", "melatonin": "褪黑素|褪黑激素", "ibuprofen": "布洛芬|止痛藥|普拿疼",
    "levothyroxine": "優甲樂|甲狀腺素", "metformin": "二甲雙胍", "glucose": "葡萄糖|糖果|方糖",
    "ors": "補液鹽|電解質|運動飲料", "propranolol": "普萘洛爾|心律錠", "pill": "避孕藥",
    "prednisone": "潑尼松|類固醇", "beer": "啤酒",
    # 心情藥（適合 /偷偷）
    "happy": "開心藥丸|開心藥|快樂藥", "calmpill": "安神藥|鎮定劑|鎮靜劑", "sleeppill": "安眠藥",
    "energy": "提神藥|興奮劑", "clingy": "黏人藥|撒嬌藥", "sassy": "叛逆藥|頂嘴藥",
    # 食物點心
    "rice": "大白飯|白飯|白米飯|米飯", "luroufan": "滷肉飯|魯肉飯", "porridge": "白粥|稀飯|粥",
    "noodles": "泡麵|拉麵|麵", "friedchicken": "炸雞排|雞排|炸雞", "hotpot": "麻辣鍋|火鍋|麻辣燙",
    "bubbletea": "珍珠奶茶|珍奶|奶茶", "chocolate": "巧克力", "icecream": "冰淇淋|霜淇淋|冰棒",
    "cake": "草莓蛋糕|蛋糕", "pudding": "布丁", "chips": "洋芋片|薯片|零食", "fruit": "水果盤|水果|草莓|蘋果",
    "milk": "熱牛奶|牛奶", "cocoa": "熱可可|可可",
}
DOSE_TAU = 45 * 60          # 吃下去的東西：效果大約 1～2 小時慢慢退（原本的事件脈衝只有幾分鐘）
KIND_LABEL = {"food": "食物點心", "med": "心情藥", "drug": "藥／飲料"}
SCENE_WORDS = {"stayUp": "熬夜", "scare": "驚嚇|嚇", "full": "飽食|吃飽", "calm": "平靜|冷靜|重置"}


def feed_text(r):
    """正常餵食：變成「你說的一句話」交給她，讓她知道、用自己的話回，也會記進對話。偷偷加的不會用到這個。"""
    if not r:
        return ""
    what = r["name"] + ("（%s）" % r["note"] if r.get("note") else "")
    verb = "喝" if r.get("id") in DRINKS else "吃"
    t = "（我拿了%s給妳，妳%s下去了%s）" % (what, verb, "，%s好像舒服一點了" % r["relieved"] if r.get("relieved") else "")
    return t


# 喝的東西：她要說「喝」不是「吃」（以前熱可可、熱牛奶也寫「吃下去了」，她回得很怪）
DRINKS = {"coffee", "tea", "beer", "ors", "bubbletea", "milk", "cocoa"}
# 聊天裡隨口說的餵法：「餵你熱可可」「給妳一杯熱可可」「我泡了熱可可給你」「幫妳買了雞排」
_GIVE_RE = re.compile(r"給|請|餵|喂|幫|拿|泡|買|煮|端|倒|帶")
_NOT_GIVE_RE = re.compile(r"[？?]|嗎|呢|喜歡|想不想|要不要|好不好|給我|幫我|請我|拿我|我要|我想|我也|我剛|我吃|我喝|偷偷")


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def level_of(v):
    return "偏高" if v >= 65 else "偏低" if v <= 35 else "正常"


def cycle_value(hid, day, length=28):
    pts = CYCLE_CURVES.get(hid)
    if not pts:
        return None
    d = clamp(day, 1, length)
    dd = d if length == 28 else 1 + (d - 1) / (length - 1) * 27
    for i in range(1, len(pts)):
        if dd <= pts[i][0]:
            (x0, y0), (x1, y1) = pts[i - 1], pts[i]
            t = (dd - x0) / ((x1 - x0) or 1)
            return y0 + (y1 - y0) * t
    return pts[-1][1]


def cycle_phase(day, length=28):
    ov = max(2, round(length / 2))
    if day <= 5:
        return "menstrual"
    if day < ov:
        return "follicular"
    if day == ov:
        return "ovulation"
    return "luteal"


class Endocrine:
    def __init__(self, cfg=None):
        cfg = cfg or {}
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        self.H = data["hormones"]
        self.drugs = data["drugs"]
        self.scenes = data["scenarios"]
        self.diseases = data["diseases"]
        self.dz_by_slug = {d["slug"]: d for d in self.diseases}
        self.prompt_on = (cfg.get("ENDOCRINE_PROMPT") or "1").strip().lower() not in ("0", "false", "off", "no")
        self.sick_auto = (cfg.get("ENDOCRINE_SICK") or "0").strip().lower() in ("1", "true", "on", "yes")
        self.lock = threading.Lock()
        now = time.time()
        self.pulse = {h["id"]: 0.0 for h in self.H}
        self.dose = {h["id"]: 0.0 for h in self.H}       # 吃下去的東西（退得比較慢）
        self.dadj = {h["id"]: 0.0 for h in self.H}
        self.cadj = {h["id"]: 0.0 for h in self.H}
        self.dz = {d["slug"]: dict(severity=0.0, active=False, curing=False, relief_until=0.0) for d in self.diseases}
        self.cycle_len = 28
        self.cycle_start = now
        self.last = now
        self.last_saved = 0.0
        self.stayup_night = ""
        self._load()

    # ---- 存檔 ----
    def _load(self):
        try:
            s = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            return
        for k in ("pulse", "dose", "dadj", "cadj"):
            for hid, v in (s.get(k) or {}).items():
                if hid in getattr(self, k):
                    getattr(self, k)[hid] = float(v)
        for slug, v in (s.get("dz") or {}).items():
            if slug in self.dz and isinstance(v, dict):
                self.dz[slug].update({k: v[k] for k in ("severity", "active", "curing", "relief_until") if k in v})
        self.cycle_len = int(clamp(int(s.get("cycle_len") or 28), 21, 45))
        self.cycle_start = float(s.get("cycle_start") or self.cycle_start)
        self.last = float(s.get("last") or self.last)
        self.stayup_night = str(s.get("stayup_night") or "")

    def _save(self, force=False):
        if not force and time.time() - self.last_saved < 30:
            return
        self.last_saved = time.time()
        s = dict(pulse=self.pulse, dose=self.dose, dadj=self.dadj, cadj=self.cadj, dz=self.dz, cycle_len=self.cycle_len,
                 cycle_start=self.cycle_start, last=self.last, stayup_night=self.stayup_night)
        try:
            tmp = STATE_FILE.with_suffix(".tmp")
            tmp.write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, STATE_FILE)
        except Exception as e:
            print("[內分泌存檔失敗] %s" % e)

    # ---- 時間推進 ----
    def cycle_day(self, now=None):
        n = int(((now or time.time()) - self.cycle_start) // 86400)
        return 1 + n % self.cycle_len

    def _tick(self, now=None):
        now = now or time.time()
        dt = clamp(now - self.last, 0, 7 * 86400)
        self.last = now
        for h in self.H:
            hid = h["id"]
            self.pulse[hid] *= math.exp(-dt / h["tau"])
            if abs(self.pulse[hid]) < 0.05:
                self.pulse[hid] = 0.0
            self.dose[hid] *= math.exp(-dt / DOSE_TAU)
            if abs(self.dose[hid]) < 0.05:
                self.dose[hid] = 0.0
        phase = cycle_phase(self.cycle_day(now), self.cycle_len)
        ct = {"menstrual": {"cortisol": 3}, "luteal": {"cortisol": 6, "leptin": -6, "melatonin": -2},
              "ovulation": {"testosterone": 3, "epinephrine": 2}}.get(phase, {})
        ck = 1 - math.exp(-dt / 600)
        for h in self.H:
            hid = h["id"]
            self.cadj[hid] += (clamp(ct.get(hid, 0), -20, 20) - self.cadj[hid]) * ck
        minutes = dt / 60
        mul = 1.5 if phase == "menstrual" else 1.35 if phase == "luteal" else 1.0
        if self.sick_auto and not any(s["active"] for s in self.dz.values()):
            if random.random() < dt / 86400:
                d = random.choice(self.diseases)
                self.dz[d["slug"]].update(severity=20.0, active=True, curing=False)
        for d in self.diseases:
            s = self.dz[d["slug"]]
            if not s["active"] and not s["curing"]:
                continue
            if s["curing"]:
                s["severity"] *= math.exp(-dt / 600)
                if s["severity"] < 0.5:
                    s.update(severity=0.0, active=False, curing=False, relief_until=0.0)
                continue
            s["severity"] = clamp(s["severity"] + (d.get("gain") or 0.3) * minutes * 4, 0, 100)
            if random.random() < (d.get("flareChance") or 0.3) * (dt / 3600) * mul:
                s["severity"] = clamp(s["severity"] + (d.get("flareGain") or 20), 0, 100)
            if s["relief_until"] > now:
                s["severity"] = clamp(s["severity"] - 6 * minutes, 0, 100)
            if self.sick_auto and s["severity"] >= 60 and random.random() < dt / 7200:
                s["curing"] = True              # 自己生的病，自己慢慢好
        target = {h["id"]: 0.0 for h in self.H}
        for d in self.diseases:
            sev = self.dz[d["slug"]]["severity"]
            if sev > 0:
                for hid, v in (d.get("hormones") or {}).items():
                    if hid in target:
                        target[hid] += v * sev / 100
        k = 1 - math.exp(-dt / 300)
        for h in self.H:
            hid = h["id"]
            self.dadj[hid] += (clamp(target[hid], -20, 20) - self.dadj[hid]) * k
        self._save()

    def snapshot(self, now=None):
        with self.lock:
            now = now or time.time()
            self._tick(now)
            dt_ = datetime.fromtimestamp(now)
            hour = dt_.hour + dt_.minute / 60
            day = self.cycle_day(now)
            out = []
            for h in self.H:
                hid = h["id"]
                adj = self.dadj[hid] + self.cadj[hid]
                cv = cycle_value(hid, day, self.cycle_len) if h.get("cyclic") else None
                if cv is not None:
                    v = cv + self.pulse[hid] * 0.3 + self.dose[hid] + adj
                else:
                    v = (h["baseline"] + h["amp"] * math.cos(2 * math.pi * (hour - h["phase"]) / 24) + self.pulse[hid]
                         + self.dose[hid] + adj)
                v = clamp(v, 0, 100)
                out.append(dict(id=hid, name=h["name"], organ=h.get("organ", ""), value=round(v, 1), level=level_of(v)))
            phase = cycle_phase(day, self.cycle_len)
            sick = []
            for d in self.diseases:
                sev = self.dz[d["slug"]]["severity"]
                if sev > 0:
                    tier = "flare" if sev >= 70 else "ache" if sev >= 35 else "stiff"
                    sick.append(dict(slug=d["slug"], name=d["name"], severity=round(sev), tier=tier,
                                     body=(d.get("body") or {}).get(tier, ""),
                                     voice=(d.get("voice") or {}).get("flare" if tier == "flare" else "base", ""),
                                     curing=self.dz[d["slug"]]["curing"]))
            sick.sort(key=lambda x: -x["severity"])
            return dict(items=out, cycle=dict(day=day, length=self.cycle_len, phase=phase, label=PHASE_LABEL[phase]),
                        sick=sick)

    # ---- 給 LLM 的語氣提示（不給數字）----
    def prompt_text(self):
        if not self.prompt_on:
            return ""
        s = self.snapshot()
        items = s["items"]
        high = sorted([i for i in items if i["value"] >= 65], key=lambda i: -i["value"])
        low = sorted([i for i in items if i["value"] <= 35], key=lambda i: i["value"])
        parts = []
        if high:
            parts.append("；".join("%s偏高" % i["name"] for i in high[:3]))
        if low:
            parts.append("；".join("%s偏低" % i["name"] for i in low[:3]))
        hints = []
        ph = PHASE_HINT.get(s["cycle"]["phase"])
        if ph:
            hints.append(ph)
        for i in high:
            if i["id"] in STYLE_HINTS and STYLE_HINTS[i["id"]] not in hints:
                hints.append(STYLE_HINTS[i["id"]])
        sick_lines = []
        for d in s["sick"][:2]:
            sick_lines.append("%s（%s）：%s" % (d["name"], {"flare": "重", "ache": "中度", "stiff": "輕"}[d["tier"]], d["body"]))
            if d["voice"] and d["voice"] not in hints:
                hints.append(d["voice"])
        lines = [f"【{_PN}的身體狀態・只影響語氣和風格】",
                 ("。".join(parts) + "。") if parts else "各項激素大致平穩。",
                 "週期：%s 第 %d/%d 天" % (s["cycle"]["label"], s["cycle"]["day"], s["cycle"]["length"])]
        if sick_lines:
            lines.append("身體不適：" + "；".join(sick_lines))
        lines.append("建議：" + (" ".join(hints[:4]) if hints else "照平常的語氣。"))
        lines.append("不要報數字、不要講醫學名詞，用感覺帶過就好。")
        return "\n".join(lines)

    # ---- 操作 ----
    def push(self, hid, delta):
        if hid in self.pulse:
            self.pulse[hid] = clamp(self.pulse[hid] + delta, -80, 80)

    def menu(self):
        """給面板按鈕用：全部能吃的東西（id、名字、分類）。"""
        return [dict(id=d["id"], name=d.get("name", d["id"]), kind=d.get("kind", "drug")) for d in self.drugs]

    def take_drug(self, drug_id, secret=False):
        """secret=True（偷偷加）：效果完全一樣，只是呼叫的那邊不讓她回話、不寫進對話或記憶。
        這裡不留任何「吃過什麼」的紀錄，給 LLM 的 prompt_text 也只有激素高低，所以她無從得知。"""
        with self.lock:
            self._tick()
            drug = next((d for d in self.drugs if d["id"] == drug_id), None)
            if not drug:
                return None
            for hid, v in drug["push"].items():
                if hid in self.dose:
                    self.dose[hid] = clamp(self.dose[hid] + v, -60, 60)
            relieved = None
            rl = drug.get("relief")
            if rl and self.dz.get(rl["slug"], {}).get("severity", 0) > 0:
                s = self.dz[rl["slug"]]
                s["severity"] = max(0.0, s["severity"] - rl["amount"])
                relieved = self.dz_by_slug[rl["slug"]]["name"]
            self._save(True)
            return dict(id=drug["id"], name=drug["name"], kind=drug.get("kind", "drug"), say=drug.get("say", ""),
                        note=drug.get("note", ""),
                        relieved=relieved, secret=bool(secret))

    def scene(self, sid):
        with self.lock:
            self._tick()
            sc = self.scenes.get(sid)
            if not sc:
                return None
            if sc.get("reset"):
                for k in self.pulse:
                    self.pulse[k] = 0.0
                    self.dose[k] = 0.0
            for hid, v in (sc.get("push") or {}).items():
                self.push(hid, v)
            self._save(True)
            return sc["label"]

    def find_disease(self, name):
        name = (name or "").strip()
        for d in self.diseases:
            if name and (name in d["name"] or d["name"] in name or name == d["slug"]):
                return d
        return None

    def get_sick(self, name):
        with self.lock:
            self._tick()
            d = self.find_disease(name) if name else random.choice(self.diseases)
            if not d:
                return None
            self.dz[d["slug"]].update(severity=max(30.0, self.dz[d["slug"]]["severity"]), active=True, curing=False)
            self._save(True)
            return d["name"]

    def cure(self, name):
        with self.lock:
            self._tick()
            hit = []
            for d in self.diseases:
                s = self.dz[d["slug"]]
                if s["severity"] > 0 and (name in ("", "全部", "all") or name in d["name"] or d["name"] in name):
                    s["curing"] = True
                    hit.append(d["name"])
            self._save(True)
            return hit

    def set_cycle_day(self, day):
        with self.lock:
            self._tick()
            day = int(clamp(day, 1, self.cycle_len))
            self.cycle_start = time.time() - (day - 1) * 86400 - 60
            self._save(True)
            return day

    def on_chat(self):
        """凌晨 1～5 點還在聊天：一晚算一次熬夜。"""
        now = datetime.now()
        if 1 <= now.hour < 5:
            key = now.strftime("%Y-%m-%d")
            if key != self.stayup_night:
                self.stayup_night = key
                self.scene("stayUp")

    # ---- 看懂指令 ----
    def drug_of(self, text):
        """找最長的那個詞（「奶茶」不會被當成「茶」、「滷肉飯」不會被當成「白飯」）。"""
        text = (text or "").strip()
        if not text:
            return None
        for d in self.drugs:
            if text in (d["id"], d.get("name")):
                return d["id"]
        best, blen = None, 0
        known = {d["id"] for d in self.drugs}
        for did, words in DRUG_WORDS.items():
            if did not in known:
                continue
            for m in re.finditer(words, text):
                if len(m.group(0)) > blen:
                    best, blen = did, len(m.group(0))
        return best

    def parse(self, text):
        t = (text or "").strip()
        m = re.match(r"^/(身體|身体|body)\s*$", t, re.I)
        if m or re.fullmatch(r"(?:妳|你)?(?:身體|今天身體)(?:狀況|狀態)?(?:怎麼樣|如何|還好嗎)?[？?]?", t):
            return "status", ""
        m = re.match(r"^[/!！](?:偷偷餵?|偷餵|偷藥|偷加|secret)\s*(.+)$", t, re.I)
        if m:
            return "secret", m.group(1).strip()
        m = re.match(r"^/(?:吃|喝|藥|餵|喂)\s*(.+)$", t)
        if m:
            return "drug", m.group(1)
        m = re.match(rf"^(?:{_PN}[，, ]*)?(?:我)?(?:給|請|幫|餵)(?:妳|你)(?:喝|吃|買)(?:一?[杯顆片粒罐瓶包碗份塊支盒盤])?(.+?)[。!！~～]*$", t)
        if m and self.drug_of(m.group(1)):
            return "drug", m.group(1)
        if len(t) <= 24 and re.search(rf"妳|你|{_PN}", t) and _GIVE_RE.search(t) and not _NOT_GIVE_RE.search(t):
            did = self.drug_of(t)
            if did:
                return "drug", next((d["name"] for d in self.drugs if d["id"] == did), did)
        m = re.match(r"^/場景\s*(.+)$", t)
        if m:
            return "scene", m.group(1)
        m = re.match(r"^/生病\s*(.*)$", t)
        if m:
            return "sick", m.group(1).strip()
        m = re.match(r"^/(?:治好|治療|痊癒)\s*(.*)$", t)
        if m:
            return "cure", m.group(1).strip()
        m = re.match(r"^/週期\s*(\d+)$", t)
        if m:
            return "cycle", m.group(1)
        return None, None
