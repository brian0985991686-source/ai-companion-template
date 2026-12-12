# -*- coding: utf-8 -*-
"""
角色的長期記憶（會淡忘）＋記憶星圖資料   fish_memory.py

派生自「鱼的记忆」dsh-fish-memory（https://github.com/Yuuyuko-uu/dsh-fish-memory），
原作者 Yuuyuko-uu，依「Yuuyuko-uu 插件许可 1.2」使用，許可全文見 LICENSE-fish-memory.txt。
改了哪些：從 DSH 的 JavaScript 外掛改寫成 Python 單檔；分詞改成「二字詞＋單字」（不帶詞典，
繁簡都能用）；remember 工具改成回話裡的【记忆|…】區塊；加了給聊天視窗畫「記憶星圖」用的座標；
人稱固定為 我／使用者；設定改讀 settings.txt。演算法（鮮活度半衰、證據門檻、稀有度、問句信息量門、
事實鍵只留最新、同一條幾輪內不重複、每天配額）照原版。

  * 每條記憶有「鮮活度」：越久越淡（半衰期預設 30 天，重要的淡得更慢），不刪，只是越來越難想起來。
  * 你說的話命中「夠特別的詞」才會想起來，最多注入 6 條、800 字。
  * 她自己決定要記什麼：在回話最後加【记忆|一句話|重要度|事實鍵】，聊天視窗會拿掉不顯示、不唸出來。
  * 資料存在 fish_memory.json（純文字，可以打開看），每次改動前自動備份到 fish_memory_backup/。

聊天視窗指令：
    /記憶                 打開記憶星圖（也可以按上方 ⭐）
    /記住 一句話           手動幫她記一條
    /忘記 關鍵字           把最像的那條標成刪除（星圖上可以復原）
settings.txt：
    MEMORY=1              0＝整個關掉
    MEMORY_HALF_LIFE=30   普通的事幾天淡一半（15～60）
    MEMORY_DAILY=8        她一天最多自己記幾條（1～30）
    MEMORY_MAX_ITEMS=6    一次最多想起幾條（1～12）
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import hashlib
import json
import math
import os
import re
import shutil
import threading
import time
import unicodedata
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
STORE = HERE / "fish_memory.json"
BACKUP_DIR = HERE / "fish_memory_backup"
TW = timezone(timedelta(hours=8))
DAY = 86400.0

OWNER = f"{_PU}"          # 用戶
SELF = f"{_PN}"           # 她自己（記憶裡寫成「我」）

DEFAULT_POLICY = {
    "baseHalfLifeDays": 30,
    "emotionHalfLifeDays": 7,
    "baselineWeight": 0.55,
    "activationWeight": 0.25,
    "importanceWeight": 0.15,
    "emotionWeight": 0.05,
    "threshold": 0.30,          # 只卡「證據」C
    "maxItems": 6,
    "maxChars": 800,
    "dailyQuota": 8,
    "rarityK": 0.8,
    "queryGate": 0.8,
    "unknownActivation": 0.5,
    "repeatWindow": 15,
    "factCap": 1,
}

# 「記住」區塊：【记忆|內容|重要度|事實鍵】，動詞繁簡都收
MEM_TAG_RE = re.compile(r"[【\[]{1,2}\s*(?:记忆|記憶|记住|記住|记下|記下)\s*[|｜:：]([^】\]]*)[】\]]{1,2}")

HAN = re.compile(r"[㐀-鿿豈-﫿]+")
LATIN = re.compile(r"[a-z0-9][a-z0-9_\-\.]*")
STOP_CHARS = set("的了是在我你他她它們们嗎吗呢吧啊喔哦欸誒呀啦嘛就也都很還还要會会說说有沒没不這这那個个一和跟與与把被讓让給给啥麼么什怎樣样")
EN_STOPS = {"the", "a", "an", "is", "are", "was", "were", "i", "you", "my", "your", "it", "and", "or", "to", "of",
            "what", "where", "do", "did", "does", "ok", "lol"}

TIME_CUES = [
    (re.compile(r"今天|今日|今晚|今早"), 0, 0),
    (re.compile(r"昨天|昨日|昨晚"), 1, 1),
    (re.compile(r"前天"), 2, 2),
    (re.compile(r"這幾天|这几天|最近|前幾天|前几天|這陣子|这阵子|前陣子|前阵子"), 0, 7),
    (re.compile(r"上週|上周|上禮拜|上礼拜|上星期"), 7, 14),
]
TIME_BOOST = 1.3


def _norm(s):
    return unicodedata.normalize("NFKC", str(s or "")).lower()


def tokenize(s):
    """回傳 {詞: 價值}。中文：二字詞（含虛字的打折）＋非虛字單字（打折）；英文數字：整個詞。"""
    s = _norm(s)
    out = {}
    for run in HAN.findall(s):
        for i in range(len(run) - 1):
            bg = run[i:i + 2]
            v = 0.35 if (bg[0] in STOP_CHARS or bg[1] in STOP_CHARS) else 1.0
            out[bg] = max(out.get(bg, 0), v)
        for ch in run:
            if ch not in STOP_CHARS:
                out[ch] = max(out.get(ch, 0), 0.45)
    for w in LATIN.findall(s):
        w = w.strip("._-")
        if len(w) >= 2 and w not in EN_STOPS:
            out[w] = 1.0
    return out


def similarity(a, b):
    """兩句像不像：共有詞數 ÷ 短的那句詞數（只看二字詞和英文詞）。"""
    ta = {k for k, v in tokenize(a).items() if len(k) > 1}
    tb = {k for k, v in tokenize(b).items() if len(k) > 1}
    if not ta or not tb:
        return 1.0 if _norm(a).strip() == _norm(b).strip() else 0.0
    return len(ta & tb) / min(len(ta), len(tb))


def _now():
    return time.time()


def _iso(t=None):
    return datetime.fromtimestamp(t if t is not None else _now(), TW).isoformat(timespec="seconds")


def _parse(s):
    if not s:
        return None
    try:
        return datetime.fromisoformat(str(s)).timestamp()
    except Exception:
        return None


def rel_time(at, now=None):
    t = _parse(at)
    if t is None:
        return ""
    now = now or _now()
    d0 = datetime.fromtimestamp(t, TW)
    n0 = datetime.fromtimestamp(now, TW)
    diff = now - t
    if diff < 3600:
        return "剛剛"
    days = (n0.date() - d0.date()).days
    if days == 0:
        return "今天 %s" % d0.strftime("%H:%M")
    if days == 1:
        return "昨天"
    if days < 7:
        return "%d 天前" % days
    if d0.year == n0.year:
        return d0.strftime("%m-%d")
    if d0.year == n0.year - 1:
        return "去年 " + d0.strftime("%m-%d")
    return d0.strftime("%Y-%m-%d")


def _clamp(v, lo, hi):
    try:
        v = float(v)
    except Exception:
        return lo
    return lo if v < lo else hi if v > hi else v


def _to_int(v, d):
    try:
        return int(str(v).strip())
    except Exception:
        return d


class FishMemory:
    def __init__(self, cfg=None, path=None, store=None):
        """store：另一種存法（Render 上用 SQLite 的 kv 表），要有 load() 和 save(dict)。"""
        cfg = cfg or {}
        self.store = store
        self.path = Path(path) if path else STORE
        self.backup_dir = self.path.parent / (self.path.stem + "_backup")
        self.lock = threading.RLock()
        self.data = self._load()
        p = self.data["policy"]
        if cfg.get("MEMORY_HALF_LIFE"):
            p["baseHalfLifeDays"] = _clamp(cfg.get("MEMORY_HALF_LIFE"), 15, 60)
        if cfg.get("MEMORY_DAILY"):
            p["dailyQuota"] = int(_clamp(cfg.get("MEMORY_DAILY"), 1, 30))
        if cfg.get("MEMORY_MAX_ITEMS"):
            p["maxItems"] = int(_clamp(cfg.get("MEMORY_MAX_ITEMS"), 1, 12))
        self.turn = int(self.data.get("turn") or 0)
        self.last_recall = {"query": "", "picked": [], "gate": None}
        self._df_cache = (None, None)

    # ---------- 存取 ----------
    def _blank(self):
        return {"version": 1, "policy": dict(DEFAULT_POLICY), "memories": [], "daily": {},
                "speech": {"n": 0, "df": {}}, "seen": {}, "turn": 0}

    def _load(self):
        d = self._blank()
        if self.store is not None:
            got = self.store.load()
            if isinstance(got, dict):
                d.update(got)
        elif self.path.exists():
            try:
                got = json.loads(self.path.read_text("utf-8-sig"))
                if isinstance(got, dict):
                    d.update(got)
            except Exception as e:
                # 壞檔另存一份，不覆蓋
                try:
                    bad = self.path.with_suffix(".broken-%d.json" % int(_now()))
                    shutil.copyfile(self.path, bad)
                    print("[記憶] fish_memory.json 讀不了（%s），已另存 %s，先用空白的" % (e, bad.name))
                except Exception:
                    pass
        pol = dict(DEFAULT_POLICY)
        pol.update({k: v for k, v in (d.get("policy") or {}).items() if k in DEFAULT_POLICY})
        d["policy"] = pol
        d.setdefault("speech", {"n": 0, "df": {}})
        d.setdefault("seen", {})
        return d

    def save(self, backup=True):
        with self.lock:
            self.data["turn"] = self.turn
            if self.store is not None:
                self.store.save(self.data)
                return
            tmp = self.path.with_suffix(".tmp")
            if backup and self.path.exists():
                try:
                    self.backup_dir.mkdir(exist_ok=True)
                    day = datetime.now(TW).strftime("%Y%m%d")
                    dst = self.backup_dir / ("fish_memory-%s.json" % day)
                    if not dst.exists():
                        shutil.copyfile(self.path, dst)
                        olds = sorted(self.backup_dir.glob("fish_memory-*.json"))
                        for o in olds[:-14]:          # 留 14 天
                            o.unlink()
                except Exception as e:
                    print("[記憶] 備份失敗：%s" % e)
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), "utf-8")
            os.replace(tmp, self.path)

    # ---------- 共用 ----------
    def active(self):
        return [m for m in self.data["memories"] if not m.get("deleted") and not m.get("superseded")]

    def activation(self, m, now=None):
        """鮮活度 0~1（星圖的亮度和召回用同一套）。"""
        now = now or _now()
        p = self.data["policy"]
        imp = float(m.get("importance") or 0)
        H = float(p["baseHalfLifeDays"]) * (1 + 2 * imp)
        const = _clamp(p.get("unknownActivation", 1), 0, 1)
        if m.get("category") == "stable_profile":
            return const
        anchor = _parse(m.get("anchor") or m.get("at") or m.get("createdAt"))
        if anchor is None:
            return const
        days = max(0.0, (now - anchor) / DAY)
        a0 = _clamp(m.get("a0", 1), 0, 1)
        return a0 * math.pow(2, -days / H)

    def _df(self, mems):
        key = (len(mems), sum(len(m.get("text", "")) for m in mems))
        if self._df_cache[0] == key:
            return self._df_cache[1]
        df = {}
        for m in mems:
            for k in self._mtokens(m):
                df[k] = df.get(k, 0) + 1
        self._df_cache = (key, df)
        return df

    @staticmethod
    def _mtokens(m):
        t = tokenize(m.get("text", ""))
        for tag in m.get("tags") or []:
            for k, v in tokenize(tag).items():
                t[k] = max(t.get(k, 0), 1.0 if len(k) > 1 else v)
        return t

    @staticmethod
    def _rarity(df, n, k):
        if n <= 1:
            return 1.0 if df.get(k) else 0.0
        top = math.log((n + 1) / 2)
        if top <= 0:
            return 0.0
        v = math.log((n + 1) / (df.get(k, 0) + 1)) / top
        return max(0.0, min(1.0, v))

    def _speech_rarity(self, k):
        sp = self.data["speech"]
        n = sp.get("n", 0)
        if n < 20:
            return 1.0
        top = math.log(n + 1)
        v = math.log((n + 1) / (sp["df"].get(k, 0) + 1)) / top
        return max(0.0, min(1.0, v))

    def note_speech(self, text):
        """記下使用者說話的習慣：天天掛嘴邊的詞不算證據（「在嗎」不會翻出一堆記憶）。"""
        with self.lock:
            sp = self.data["speech"]
            sp["n"] = sp.get("n", 0) + 1
            for k in tokenize(text):
                sp["df"][k] = sp["df"].get(k, 0) + 1
            if len(sp["df"]) > 8000:                     # 太大就把只出現一次的丟掉
                sp["df"] = {k: v for k, v in sp["df"].items() if v > 1}

    def _query_info(self, query, df):
        sp = self.data["speech"]
        n = sp.get("n", 0)
        if n < 20:
            return float("inf")
        top = math.log(n + 1)
        v = 0.0
        for k in tokenize(query):
            if df.get(k):
                v += math.log((n + 1) / (sp["df"].get(k, 0) + 1))
        return v / top

    # ---------- 想起來 ----------
    def evaluate(self, m, qtok, query, df, n, now):
        p = self.data["policy"]
        mt = self._mtokens(m)
        s = 0.0
        hits = []
        for k, qv in qtok.items():
            if k not in mt:
                continue
            hits.append(k)
            s += self._rarity(df, n, k) * self._speech_rarity(k) * min(qv, mt[k])
        K = p["rarityK"] if p["rarityK"] > 0 else 1
        C = s / (s + K)
        q = _norm(query).strip()
        if len(q) >= 6 and q in _norm(m.get("text", "")):
            C = max(C, 0.85)
        imp = float(m.get("importance") or 0)
        A = self.activation(m, now)
        at = _parse(m.get("at"))
        days = max(0.0, (now - at) / DAY) if at else 0.0
        emo = m.get("emotion")
        E = 0.0 if emo is None else abs(float(emo)) * math.pow(2, -days / p["emotionHalfLifeDays"])
        P = C * (p["baselineWeight"] + p["activationWeight"] * A + p["importanceWeight"] * imp + p["emotionWeight"] * E)
        time_hit = False
        for rx, lo, hi in TIME_CUES:
            if rx.search(query):
                if at is not None and lo <= int(days) <= hi:
                    time_hit = True
                    P *= TIME_BOOST
                break
        return {"C": C, "A": A, "P": P, "hits": hits, "timeHit": time_hit}

    def recall(self, query, now=None, count_turn=True):
        now = now or _now()
        with self.lock:
            p = self.data["policy"]
            mems = self.active()
            if count_turn:
                self.turn += 1
            if not mems or not (query or "").strip():
                self.last_recall = {"query": query, "picked": [], "gate": None}
                return []
            df = self._df(mems)
            n = len(mems)
            gate = None
            if p["queryGate"] > 0:
                info = self._query_info(query, df)
                gate = {"info": None if info == float("inf") else round(info, 2), "gate": p["queryGate"]}
                if info < p["queryGate"]:
                    gate["blocked"] = True
                    self.last_recall = {"query": query, "picked": [], "gate": gate}
                    return []
            qtok = tokenize(query)
            # 只留在記憶庫裡夠稀有的詞當線索（太常見的詞拿掉）
            rare_cap = max(3, n * 0.25)
            q2 = {k: v for k, v in qtok.items() if 0 < df.get(k, 0) <= rare_cap}
            if q2:
                qtok = q2
            multi = {k: v for k, v in qtok.items() if len(k) > 1 and df.get(k)}
            if multi:                                        # 有命中的詞就不拿單字湊數
                qtok = multi
            rows = []
            for m in mems:
                sc = self.evaluate(m, qtok, query, df, n, now)
                if sc["C"] >= p["threshold"]:
                    # 長期事實要至少兩個詞命中（或一個二字以上專名），免得一直插進來
                    if m.get("category") == "stable_profile" and len([h for h in sc["hits"] if len(h) > 1]) < 1:
                        continue
                    rows.append((m, sc))
            rows.sort(key=lambda r: -r[1]["P"])
            seen = self.data["seen"]
            win = int(p["repeatWindow"])
            picked, chars, facts = [], 0, 0
            for m, sc in rows:
                last = seen.get(m["id"])
                if win > 0 and last is not None and self.turn - last < win:
                    continue
                if m.get("category") == "stable_profile":
                    if facts >= p["factCap"]:
                        continue
                    facts += 1
                L = len(m.get("text", ""))
                if picked and chars + L > p["maxChars"]:
                    continue
                picked.append((m, sc))
                chars += L
                if len(picked) >= p["maxItems"]:
                    break
            for m, sc in picked:
                seen[m["id"]] = self.turn
                a = self.activation(m, now)               # 被想起來＝強化：A' = A + 0.2(1-A)
                m["a0"] = round(a + 0.2 * (1 - a), 4)
                m["anchor"] = _iso(now)
                m["recalls"] = int(m.get("recalls") or 0) + 1
            if len(seen) > 2000:
                for k in sorted(seen, key=seen.get)[:500]:
                    seen.pop(k, None)
            self.last_recall = {"query": query[:80], "gate": gate,
                                "picked": [{"id": m["id"], "C": round(sc["C"], 2), "P": round(sc["P"], 3),
                                            "hits": sc["hits"][:6]} for m, sc in picked]}
            if picked:
                self.save(backup=False)
            return [m for m, _ in picked]

    # ---------- 記住 ----------
    def today_count(self):
        return int(self.data["daily"].get(datetime.now(TW).strftime("%Y-%m-%d"), 0))

    def remember(self, text, importance=0.5, tags=None, fact_key="", supersedes="", emotion=None,
                 source="她自己記", manual=False, category=None):
        text = re.sub(r"\s+", " ", str(text or "")).strip()[:200]
        text = text.replace(SELF, "我") if not re.search(r"(叫|名字)[^，。]{0,3}" + SELF, text) else text
        if len(text) < 4:
            return {"ok": False, "message": "太短了"}
        importance = 1.0 if _clamp(importance, 0, 1) >= 0.75 else 0.5
        fact_key = re.sub(r"\s+", "", str(fact_key or ""))[:30]
        if fact_key and (re.search(r"\d", fact_key) or re.search(r"(內容|内容|相關|相关|其他|的事)$", fact_key)):
            fact_key = ""                                    # 鍵裡不許寫值、不許萬能鍵
        now = _now()
        with self.lock:
            day = datetime.now(TW).strftime("%Y-%m-%d")
            # 很像的舊條目 → 強化，不重記
            for m in self.active():
                same = _norm(m["text"]).strip() == _norm(text).strip()
                if fact_key and m.get("key") == fact_key and not same:
                    continue                                 # 同一件事的新版本 → 下面會取代舊的
                if same or similarity(m["text"], text) >= 0.85:
                    a = self.activation(m, now)
                    m["a0"] = round(a + 0.2 * (1 - a), 4)
                    m["anchor"] = _iso(now)
                    if importance > float(m.get("importance") or 0):
                        m["importance"] = importance
                    self.save()
                    return {"ok": True, "message": "記過了，強化一下", "id": m["id"], "reinforced": True}
            if not manual and self.today_count() >= self.data["policy"]["dailyQuota"]:
                return {"ok": False, "message": "今天記滿了"}
            m = {"id": uuid.uuid4().hex[:10], "text": text, "at": _iso(now), "createdAt": _iso(now),
                 "importance": importance, "tags": [str(t)[:12] for t in (tags or [])][:6],
                 "key": fact_key, "source": source, "a0": 1.0,
                 "category": category or ("stable_profile" if importance >= 1 and fact_key else "event")}
            if emotion is not None:
                m["emotion"] = _clamp(emotion, -1, 1)
            replaced = []
            for o in self.active():
                if fact_key and o.get("key") == fact_key:
                    o["superseded"] = m["id"]
                    replaced.append(o["id"])
                elif supersedes and (similarity(o["text"], supersedes) >= 0.6 or _norm(supersedes) in _norm(o["text"])):
                    o["superseded"] = m["id"]
                    replaced.append(o["id"])
            self.data["memories"].append(m)
            if not manual:
                self.data["daily"][day] = self.today_count() + 1
                for k in sorted(self.data["daily"])[:-30]:
                    self.data["daily"].pop(k, None)
            self.save()
            return {"ok": True, "id": m["id"], "replaced": replaced}

    def absorb(self, reply, emotion=None):
        """從她的回話裡把【记忆|…】拿出來記下，回傳 (乾淨的回話, 記了幾條)。"""
        got = []
        for mm in MEM_TAG_RE.finditer(reply or ""):
            parts = [x.strip() for x in re.split(r"[|｜]", mm.group(1))]
            text = parts[0] if parts else ""
            imp = 0.5
            key = ""
            if len(parts) > 1:
                try:
                    imp = float(parts[1])
                except Exception:
                    key = parts[1]
            if len(parts) > 2 and not key:
                key = parts[2]
            if text:
                r = self.remember(text, importance=imp, fact_key=key, emotion=emotion)
                if r.get("ok"):
                    got.append(text)
        clean = MEM_TAG_RE.sub("", reply or "").strip()
        return clean, got

    def import_items(self, items, source="桌面"):
        """把別處記的條目併進來（保留原本的時間）。回傳 {原id: 新id 或 None}。"""
        out = {}
        for it in items or []:
            r = self.remember(it.get("text", ""), importance=it.get("importance", 0.5), tags=it.get("tags"),
                              fact_key=it.get("key", ""), emotion=it.get("emotion"), source=it.get("source") or source,
                              manual=True, category=it.get("category"))
            nid = r.get("id") if r.get("ok") else None
            if nid and not r.get("reinforced"):
                with self.lock:
                    for m in self.data["memories"]:
                        if m["id"] == nid:
                            for k in ("at", "createdAt"):
                                if it.get(k):
                                    m[k] = it[k]
                    self.save()
            out[str(it.get("id", ""))] = nid
        return out

    def unsynced(self):
        return [m for m in self.active() if not m.get("synced")]

    def mark_synced(self, ids):
        with self.lock:
            ids = set(ids)
            for m in self.data["memories"]:
                if m["id"] in ids:
                    m["synced"] = True
            self.save()

    def forget(self, ident_or_text):
        with self.lock:
            target = None
            for m in self.data["memories"]:
                if m["id"] == ident_or_text:
                    target = m
                    break
            if target is None:
                best = 0.0
                for m in self.active():
                    s = similarity(m["text"], ident_or_text)
                    if _norm(ident_or_text) in _norm(m["text"]):
                        s = max(s, 0.9)
                    if s > best:
                        best, target = s, m
                if best < 0.4:
                    target = None
            if target is None:
                return None
            target["deleted"] = _iso()
            self.save()
            return target

    def restore(self, ident):
        with self.lock:
            for m in self.data["memories"]:
                if m["id"] == ident:
                    m.pop("deleted", None)
                    m.pop("superseded", None)
                    self.save()
                    return m
        return None

    def set_importance(self, ident, imp):
        with self.lock:
            for m in self.data["memories"]:
                if m["id"] == ident:
                    m["importance"] = 1.0 if float(imp) >= 0.75 else 0.5
                    self.save()
                    return m
        return None

    # ---------- 給 LLM 的那一段 ----------
    def prompt_text(self, query):
        picked = self.recall(query)
        p = self.data["policy"]
        left = max(0, p["dailyQuota"] - self.today_count())
        lines = []
        if picked:
            lines.append("【你想起來的事】（記憶，不用唸出來；自然地用，跟現在說的話對不上就別硬提）")
            for m in picked:
                when = rel_time(m.get("at"))
                lines.append("- " + ("（%s）" % when if when else "") + m["text"])
        if left > 0:
            lines.append(
                "【記憶】這一輪如果%s說了值得長期記住的事（重要的話、約定、喜好、身體或心情狀態、你們之間發生的事），"
                "在回話最後加一個【记忆|一句話|重要度|事實鍵】。重要度：1＝不記會出事的（稱呼、約定、生日、禁忌），其他寫 0.5。"
                "事實鍵寫「對象.方面」如 %s.生日、約定.睡覺時間，會變的值才給鍵，鍵裡不寫數字，拿不準就留空。"
                "人稱：你自己寫「我」，他寫「%s」；不要寫今天昨天（系統會記時間）。日常瑣事不用記，一次最多一個，"
                "也不要在台詞裡說「我記住了」。" % (OWNER, OWNER, OWNER))
        return "\n".join(lines)

    # ---------- 記憶星圖 ----------
    def star_map(self):
        now = _now()
        with self.lock:
            mems = list(self.data["memories"])
            groups = {}
            for m in mems:
                g = (m.get("key") or "").split(".")[0] or (m.get("tags") or [""])[0] or ""
                groups.setdefault(g, []).append(m["id"])
            stars = []
            for m in mems:
                h = int(hashlib.md5(m["id"].encode()).hexdigest()[:8], 16)
                created = _parse(m.get("createdAt") or m.get("at")) or now
                age = max(0.0, (now - created) / DAY)
                stars.append({
                    "id": m["id"], "text": m.get("text", ""), "when": rel_time(m.get("at")),
                    "at": m.get("at"), "importance": m.get("importance", 0.5),
                    "fresh": 1.0 if m.get("category") == "stable_profile" else round(self.activation(m, now), 3),
                    "emotion": m.get("emotion"),
                    "key": m.get("key", ""), "tags": m.get("tags", []), "category": m.get("category", "event"),
                    "recalls": m.get("recalls", 0), "source": m.get("source", ""),
                    "deleted": bool(m.get("deleted")), "superseded": bool(m.get("superseded")),
                    "ageDays": round(age, 1), "seed": h % 100000,
                    "group": (m.get("key") or "").split(".")[0] or "",
                })
            recent = set(x["id"] for x in self.last_recall.get("picked", []))
            for s in stars:
                s["lit"] = s["id"] in recent
            return {"stars": stars, "today": self.today_count(), "quota": self.data["policy"]["dailyQuota"],
                    "lastRecall": self.last_recall, "halfLife": self.data["policy"]["baseHalfLifeDays"]}

    # ---------- 指令 ----------
    @staticmethod
    def parse(text):
        t = (text or "").strip()
        if re.fullmatch(r"/?(記憶|记忆|記憶星圖|记忆星图|星圖|星图)", t):
            return "map", ""
        m = re.match(r"^/(記住|记住)\s*(.+)$", t)
        if m:
            return "add", m.group(2).strip()
        m = re.match(r"^/(忘記|忘记)\s*(.+)$", t)
        if m:
            return "forget", m.group(2).strip()
        return None, ""


if __name__ == "__main__":       # 小自測：python fish_memory.py
    import tempfile
    d = tempfile.mkdtemp()
    fm = FishMemory({}, path=os.path.join(d, "t.json"))
    print(fm.remember(f"{_PU}的生日是三月五日", 1, fact_key=f"{_PU}.生日"))
    print(fm.remember(f"{_PU}說他胃不好，不能喝冰的", 0.5))
    print(fm.remember(f"{_PU}最喜歡的遊戲是薩爾達", 0.5))
    print(fm.recall("我胃又痛了"))
    print(fm.prompt_text("下個月是我生日欸"))
