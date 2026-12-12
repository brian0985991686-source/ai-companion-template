# -*- coding: utf-8 -*-
"""
匯入舊對話到記憶星圖   import_memory.py   （雙擊「匯入舊對話.bat」）

把以前的對話濃縮成一條條記憶（跟 dsh-fish-memory 的「從舊檔案提煉」同一個做法），
以後她靠記憶想起來，不用每次把一大串聊天紀錄塞給 LLM，比較省 token。

讀哪些：
  1. Discord 頻道裡的全部舊訊息（透過 Render 的 /pet/history；settings.txt 要有 REMOTE_URL／REMOTE_TOKEN）
  2. Render 資料庫裡的日記
  3. 「匯入記憶」資料夾裡你自己放的檔案：.txt .md .log .json .csv（DiscordChatExporter 匯出的 JSON 也可以）

怎麼記：
  * 用 settings.txt 的免費 LLM，一天（或一段）一次，整理出「值得長期記住的事」，最多 8 條。
  * 每條記的是「那件事發生的日期」，所以會照遺忘曲線淡掉；生日、約定、稱呼、禁忌這種標成重要，淡得很慢、
    最容易被想起來。很像的會合併，不會重複。
  * 有雲端就寫進雲端那一份（桌面、Discord、iPhone 共用），沒有就寫進這台電腦的 fish_memory.json。
  * 做到哪裡記在 import_progress.json，中途關掉，下次雙擊會接著做，不會重做。

參數：
  --試跑        只整理前 2 段給你看，不寫進記憶
  --只要檔案    不讀 Discord／日記，只讀「匯入記憶」資料夾
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import csv
import hashlib
import io
import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import stage_chat as sc        # noqa: E402
import fish_memory as fm       # noqa: E402

TW = timezone(timedelta(hours=8))
FOLDER = HERE / "匯入記憶"
CACHE = FOLDER / "_discord_快取.json"
PROGRESS = HERE / "import_progress.json"
CHUNK = 3500
PAUSE = 4

SYSTEM = f"""你是記憶整理助手，替「{_PN}」（{_PT}）整理她和「{_PU}」的舊對話。
把下面這段對話裡「值得長期記住的事」整理成記憶，只輸出 JSON 陣列，不要別的字：
[{{"text":"一句話","importance":0.5,"key":"","emotion":0,"date":""}}]

規則：
- 用{_PN}的口吻：{_PN}自己寫「我」，{_PU}寫「{_PU}」，其他人寫名字（不要把別人寫成{_PU}）。
- 只記長期有價值的：{_PU}的喜好與討厭、身體狀況、家人朋友寵物、學校工作、重要的事件、你們的約定和承諾、稱呼、特別的回憶、{_PU}說過的重要的話。
  不記：打招呼、閒聊、天氣、吃了什麼這種流水帳、機器人的系統訊息、我（{_PN}）自己說的客套話。
- 一條只裝一件事，一句話說清楚，保留具體的名字、數字、原話；不要評論、不要空話。
- 正文不要寫「今天／昨天／剛才」，時間放 date（事情發生的日期 YYYY-MM-DD；看不出來就留空）。生日、紀念日本身不是 date。
- importance 只能是 1 或 0.5：1＝不記會出事的（稱呼和忌諱、約定承諾、身體禁忌過敏、生日紀念日、第一次）；其他都是 0.5。
- key（事實鍵）：會變的值才給，寫「對象.方面」如 {_PU}.學校、約定.睡覺時間；鍵裡不寫數字；拿不準留空。
- emotion：這件事對你們的情緒 -1（很難過）～1（很開心），平淡是 0。
- 最多 8 條；整段都沒有值得記的，就輸出 []。"""


def log(s):
    print(s, flush=True)


# ---------------- 讀來源 ----------------
def day_of(ts):
    return datetime.fromtimestamp(ts, TW).strftime("%Y-%m-%d")


def chunks_from_messages(msgs, label):
    """[{who,text,ts}] → 依日期分段，每段不超過 CHUNK 字。"""
    by_day = {}
    for m in sorted(msgs, key=lambda x: x["ts"]):
        by_day.setdefault(day_of(m["ts"]), []).append(m)
    out = []
    for day, ms in sorted(by_day.items()):
        buf = ""
        for m in ms:
            line = "%s %s：%s\n" % (datetime.fromtimestamp(m["ts"], TW).strftime("%H:%M"), m["who"], m["text"])
            if len(buf) + len(line) > CHUNK and buf:
                out.append({"label": "%s %s" % (label, day), "date": day, "text": buf})
                buf = ""
            buf += line
        if buf.strip():
            out.append({"label": "%s %s" % (label, day), "date": day, "text": buf})
    return out


def fetch_discord(remote):
    if CACHE.exists():
        try:
            data = json.loads(CACHE.read_text("utf-8"))
            if data.get("done"):
                log("Discord 舊訊息：用上次抓好的 %d 則（要重抓就刪掉 匯入記憶\\_discord_快取.json）" % len(data["messages"]))
                return data["messages"]
        except Exception:
            pass
    log("從 Discord 往回讀舊訊息（Render 在睡的話第一次要等 30～60 秒）…")
    msgs, before = [], 0
    while True:
        url = remote.url + "/pet/history?limit=100" + ("&before=%s" % before if before else "")
        try:
            r = sc.http_json(url, None, remote._h(), timeout=120)
        except sc.LLMError as e:
            if e.status == 404:
                log("  Render 上的 bot.py 還是舊版（沒有 /pet/history），先跳過 Discord。")
                return []
            raise
        if r.get("error"):
            log("  讀不到：%s" % r["error"])
            break
        page = r.get("messages") or []
        msgs += page
        if not page or not r.get("next"):
            break
        before = r["next"]
        if len(msgs) % 1000 < 100:
            log("  已讀 %d 則…" % len(msgs))
        time.sleep(1)
    FOLDER.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps({"done": True, "messages": msgs}, ensure_ascii=False), "utf-8")
    log("  共 %d 則" % len(msgs))
    return msgs


def fetch_diaries(remote):
    try:
        r = sc.http_json(remote.url + "/pet/history?diary=1", None, remote._h(), timeout=120)
    except sc.LLMError as e:
        log("  日記讀不到（%s），跳過" % sc.redact(str(e))[:80])
        return []
    out = []
    for d in r.get("diaries") or []:
        out.append({"label": "日記 %s" % d["day"], "date": d["day"], "text": f"（這是{_PN}自己寫的日記）\n" + d["content"][:CHUNK]})
    log("日記：%d 篇" % len(out))
    return out


def parse_ts(s):
    s = str(s or "").strip()
    for fmt in (None, "%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M", "%Y-%m-%d %H:%M", "%d-%b-%y %I:%M %p", "%Y-%m-%d"):
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00")) if fmt is None else datetime.strptime(s, fmt)
            if d.tzinfo is None:
                d = d.replace(tzinfo=TW)
            return d.timestamp()
        except Exception:
            continue
    return None


def who_of(name):
    n = str(name or "")
    if re.search(rf"鯨魚|{_PN}|whale|bot|大肥魚|大肥鱼", n, re.I):
        return f"{_PN}"
    return f"{_PU}" if not n or re.search(rf"{_PU}|林|owner", n, re.I) else n[:12]


def chunks_from_file(f):
    name = f.name
    raw = f.read_bytes()
    for enc in ("utf-8-sig", "utf-16", "cp950", "gb18030"):
        try:
            text = raw.decode(enc)
            break
        except Exception:
            continue
    else:
        log("  %s：看不懂的編碼，跳過" % name)
        return []
    if f.suffix.lower() == ".json":
        try:
            data = json.loads(text)
            items = data.get("messages") if isinstance(data, dict) else data
            msgs = []
            for m in items or []:
                if not isinstance(m, dict):
                    continue
                author = m.get("author")
                if isinstance(author, dict):
                    author = author.get("nickname") or author.get("name")
                ts = parse_ts(m.get("timestamp") or m.get("time") or m.get("date"))
                t = str(m.get("content") or m.get("text") or "").strip()
                if t and ts:
                    msgs.append({"who": who_of(author or m.get("role")), "text": t[:1500], "ts": ts})
            if msgs:
                return chunks_from_messages(msgs, name)
        except Exception:
            pass
    if f.suffix.lower() == ".csv":
        try:
            rows = list(csv.DictReader(io.StringIO(text)))
            msgs = []
            for r in rows:
                ts = parse_ts(r.get("Date") or r.get("timestamp") or r.get("時間"))
                t = (r.get("Content") or r.get("content") or r.get("內容") or "").strip()
                if t and ts:
                    msgs.append({"who": who_of(r.get("Author") or r.get("author") or r.get("誰")), "text": t, "ts": ts})
            if msgs:
                return chunks_from_messages(msgs, name)
        except Exception:
            pass
    # 純文字：依空行切段，湊滿 CHUNK 字一段；段落裡寫了日期就當那段的日期
    out, buf = [], ""
    for para in re.split(r"\n\s*\n", text):
        if len(buf) + len(para) > CHUNK and buf:
            out.append(buf)
            buf = ""
        buf += para.strip()[:CHUNK] + "\n\n"
    if buf.strip():
        out.append(buf)
    res = []
    for i, t in enumerate(out):
        m = re.search(r"(20\d\d)[-/.年](\d{1,2})[-/.月](\d{1,2})", t)
        date = "%s-%02d-%02d" % (m.group(1), int(m.group(2)), int(m.group(3))) if m else ""
        res.append({"label": "%s 第%d段" % (name, i + 1), "date": date, "text": t})
    return res


# ---------------- 整理 ----------------
def parse_items(out):
    s = str(out or "")
    a, b = s.find("["), s.rfind("]")
    if a < 0 or b <= a:
        return []
    try:
        arr = json.loads(s[a:b + 1])
    except Exception:
        try:
            arr = json.loads(re.sub(r",\s*([\]}])", r"\1", s[a:b + 1]))
        except Exception:
            return None
    items = []
    for it in arr if isinstance(arr, list) else []:
        if not isinstance(it, dict):
            continue
        t = re.sub(r"\s+", " ", str(it.get("text") or "")).strip()
        if len(t) < 4:
            continue
        items.append({"text": t[:200], "importance": 1 if str(it.get("importance")).strip() in ("1", "1.0") else 0.5,
                      "key": str(it.get("key") or "")[:30], "emotion": fm._clamp(it.get("emotion") or 0, -1, 1),
                      "date": str(it.get("date") or "")})
    return items[:8]


def to_at(date, fallback):
    for d in (date, fallback):
        if re.fullmatch(r"20\d\d-\d\d-\d\d", d or ""):
            return d + "T12:00:00+08:00"
    return ""


def digest(brain, chunk):
    for attempt in range(4):
        try:
            _who, out = brain.ask(SYSTEM, [{"role": "user", "content": "【%s】\n%s" % (chunk["label"], chunk["text"])}])
            items = parse_items(out)
            if items is not None:
                return items
            log("  LLM 回的格式看不懂，再試一次…")
        except sc.LLMError as e:
            wait = 60 if "429" in str(e) else 15
            log("  LLM 暫時不行（%s），等 %d 秒…" % (sc.redact(str(e))[:80], wait))
            time.sleep(wait)
    return None


def main():
    dry = "--試跑" in sys.argv
    files_only = "--只要檔案" in sys.argv
    cfg = sc.load_settings()
    brain = sc.Brain(cfg)
    if not brain.ready():
        log("settings.txt 沒有可用的 LLM 金鑰，沒辦法整理。")
        return 1
    remote = sc.Remote(cfg)
    cloud = remote.enabled() and not remote.problem()
    FOLDER.mkdir(exist_ok=True)

    chunks = []
    if cloud and not files_only:
        try:
            chunks += chunks_from_messages(fetch_discord(remote), "Discord")
            chunks += fetch_diaries(remote)
        except Exception as e:
            log("Discord／日記讀不到（%s），先只做檔案" % sc.redact(str(e))[:120])
    for f in sorted(FOLDER.iterdir()):
        if f.is_file() and not f.name.startswith("_") and f.suffix.lower() in (".txt", ".md", ".log", ".json", ".csv", ".markdown"):
            got = chunks_from_file(f)
            log("檔案 %s：%d 段" % (f.name, len(got)))
            chunks += got
    if not chunks:
        log("沒有東西可以匯入。把舊對話檔案放進「匯入記憶」資料夾，或在 settings.txt 填 REMOTE_URL 讀 Discord。")
        return 0

    done = {}
    if PROGRESS.exists():
        try:
            done = json.loads(PROGRESS.read_text("utf-8"))
        except Exception:
            done = {}
    todo = [c for c in chunks if hashlib.sha1(c["text"].encode("utf-8")).hexdigest()[:16] not in done]
    log("")
    log("共 %d 段，已經做過 %d 段，這次要做 %d 段（大約 %d 分鐘；中途可以關掉，下次接著做）"
        % (len(chunks), len(chunks) - len(todo), len(todo), max(1, len(todo) * (PAUSE + 6) // 60)))
    log("寫到：%s" % ("雲端（桌面、Discord、iPhone 共用）" if cloud else "這台電腦的 fish_memory.json"))
    if dry:
        todo = todo[:2]
        log("（試跑：只做 2 段，不寫進記憶）")
    local = None if cloud else fm.FishMemory(cfg)
    total = 0
    for i, c in enumerate(todo, 1):
        log("")
        log("[%d/%d] %s" % (i, len(todo), c["label"]))
        items = digest(brain, c)
        if items is None:
            log("  這段一直失敗，先跳過（下次會再試）")
            continue
        for it in items:
            log("  %s %s%s" % ("⭐" if it["importance"] >= 1 else "・", it["text"], ("（%s）" % it["key"]) if it["key"] else ""))
        if not dry and items:
            send = []
            for n, it in enumerate(items):
                at = to_at(it["date"], c.get("date", ""))
                send.append({"id": "%s-%d" % (i, n), "text": it["text"], "importance": it["importance"], "key": it["key"],
                             "emotion": it["emotion"] or None, "at": at, "createdAt": at,
                             "category": "stable_profile" if it["importance"] >= 1 and it["key"] else None,
                             "source": "匯入：" + c["label"][:14]})
            try:
                if cloud:
                    r = sc.http_json(remote.url + "/pet/memory", {"op": "import", "items": send}, remote._h(), timeout=120)
                    if not r.get("ok"):
                        raise sc.LLMError(0, r.get("error", "雲端沒收"))
                else:
                    local.import_items(send, source="匯入")
            except Exception as e:
                log("  寫不進去（%s），這段下次再試" % sc.redact(str(e))[:100])
                continue
            total += len(send)
        if not dry:
            done[hashlib.sha1(c["text"].encode("utf-8")).hexdigest()[:16]] = c["label"]
            PROGRESS.write_text(json.dumps(done, ensure_ascii=False, indent=0), "utf-8")
        time.sleep(PAUSE)
    log("")
    log("完成：這次記了 %d 條（很像的會自動合併）。打開聊天視窗按 ⭐ 就看得到。" % total)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n停了。下次雙擊會從這裡接著做。")
