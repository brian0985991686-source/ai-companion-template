"""
📅 行事曆提醒（雲端）  reminders.py ── 使用者在手機側拉面板或 Discord 記下要做的事，時間到了角色會提醒，
沒按「完成」她就隔一段時間再催一次，直到做完為止。

存在哪：跟新聞、一天生活一樣存在 memory 的 kv（SQLite，會跟著備份到 Discord），Render 重開不會不見。
省額度：第一次提醒（和第 4、7…次）才叫 AI 用她的語氣講一句，其他次用台詞表；一次最多傳一則訊息。

可調的環境變數（不加就用預設）：
  REMINDERS=0          整個關掉
  REMIND_GAP=30        沒完成時，前兩次催的間隔（分鐘）；之後 60、120 分鐘催一次
  REMIND_MAX=8         同一件事一天最多催幾次
  REMIND_QUIET=0-8     台灣時間這段不「再催」（第一次到點的提醒還是會傳，因為那是你自己設的時間）
  REMIND_MENTION=0     Discord 提醒時不要 @你（預設會 @）
  REMIND_CHANNEL_ID=   傳到別的頻道（預設聊天頻道）
  REMIND_AI=0          完全不用 AI，只用台詞表
  REMIND_DM=0          不要私訊你，改回只在聊天頻道 @你（預設：私訊你，手機一定會跳；聊天頻道也留一則不 @ 的）

⏰ 鬧鐘（也存在同一份清單，只是會「一直響」）：
  ALARM_GAP=2          沒理她的話，隔幾分鐘再叫一次
  ALARM_RINGS=8        最多叫幾次（之後就放棄，算「沒叫醒」）
  ALARM_SNOOZE=10      按 💤 賴床幾分鐘
  鬧鐘不管半夜安靜時段，你設幾點就幾點叫。

診斷：Discord 打 `!提醒狀態` 看提醒有沒有在跑、上次傳送有沒有失敗；`!測試提醒` 馬上傳一則試試看手機會不會響。
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import asyncio
import hmac
import json
import os
import random
import re
import time
import uuid
from datetime import datetime, timedelta, timezone

TW = timezone(timedelta(hours=8))
KV_ITEMS = "rem_items"
KV_ALERTS = "rem_alerts"
KV_MSGMAP = "rem_msgmap"
KV_LAST = "rem_last_send"
WEEK = "一二三四五六日"
REPEAT_NAME = {"none": "", "daily": "每天", "weekly": "每週", "monthly": "每月"}

FIRST_LINES = [
    "{o}，時間到了：{t}。現在去做。",
    "喂，{t}，該做了喔。",
    "提醒你：{t}。別裝沒看到。",
    "{t}的時間到了，去吧。",
]
NAG_LINES = [
    "{t}，做了沒？做完記得跟我說。",
    "我又來了。{t}，還沒好吧？",
    "{o}，{t}還掛著欸。",
    "不要以為我會忘記，{t}。",
    "{t}……你該不會又拖了吧。",
    "我會一直問到你做完喔。{t}。",
]
LATE_LINES = [
    "{t}已經拖了{late}了，認真的？",
    "{late}了欸，{t}到底要不要做。",
    "我數著呢，{t}過了{late}。快點。",
]
EARLY_LINES = [
    "{o}，再{lead}就要{t}了，先準備一下。",
    "提早跟你說：{lead}後是{t}。",
]
DONE_LINES = ["好，{t}劃掉了。乖。", "做完了？算你厲害。", "嗯，{t}完成。下一件。", "這才對嘛。"]
SNOOZE_LINES = ["好啦，{m}分鐘後再叫你。", "給你{m}分鐘，到時候別再拖。", "行，{m}分鐘。我記著。"]
ALARM_LINES = [
    "{o}！{t}！起來了！",
    "⏰ {t}的時間到了，快起來！",
    "喂——{o}——{t}！別再睡了！",
]
ALARM_AGAIN_LINES = [
    "{o}，起床！！第 {n} 次了！",
    "我還在叫你喔，{t}！快點！",
    "再不起來我就一直吵你。{t}！",
    "{o}——！！醒醒！（第 {n} 次）",
    "你是不是又按掉繼續睡了？{t}！",
]
ALARM_GIVEUP_LINES = ["叫了你 {n} 次都不理我……{t}我就不管了喔。", "好啦，你繼續睡吧。（{t}叫了 {n} 次沒人理）"]
ALARM_ADD_LINES = ["好，{when}叫你：{t}。不起來我會一直叫。", "鬧鐘設好了，{when}。{t}。", "收到，{when}我會吵醒你。"]
ADD_LINES = ["記下了，{when}會叫你：{t}。", "好，{when}提醒你{t}。", "收到。{when}，{t}。我不會忘的。"]


def _env(k, d):
    v = os.getenv(k, "").strip()
    return v if v else d


def _on(v):
    return str(v).strip().lower() not in ("0", "false", "off", "no", "")


def _quiet_range():
    m = re.match(r"^\s*(\d{1,2})\s*-\s*(\d{1,2})\s*$", _env("REMIND_QUIET", "0-8"))
    return (int(m.group(1)), int(m.group(2))) if m else (0, 8)


def _in_quiet(h):
    a, b = _quiet_range()
    if a == b:
        return False
    return a <= h < b if a < b else (h >= a or h < b)


def now_tw():
    return datetime.now(TW)


def fmt_due(dt, now=None):
    """給人看的時間：今天 15:00／明天 09:00／12/25（四）18:30"""
    now = now or now_tw()
    d = (dt.date() - now.date()).days
    hm = dt.strftime("%H:%M")
    if d == 0:
        return "今天 " + hm
    if d == 1:
        return "明天 " + hm
    if d == 2:
        return "後天 " + hm
    if d == -1:
        return "昨天 " + hm
    return "%d/%d（%s）%s" % (dt.month, dt.day, WEEK[dt.weekday()], hm)


def fmt_span(minutes):
    minutes = int(max(0, minutes))
    if minutes < 60:
        return "%d分鐘" % max(1, minutes)
    h, m = divmod(minutes, 60)
    if h < 24:
        return "%d小時" % h + ("%d分" % m if m and h < 3 else "")
    return "%d天" % (h // 24)


def parse_due(s):
    """'2026-12-25T18:30' 或 '2026-12-25 18:30'（台灣時間）→ aware datetime"""
    s = str(s or "").strip().replace("T", " ")[:16]
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=TW)
    except ValueError:
        return None


def due_str(dt):
    return dt.astimezone(TW).strftime("%Y-%m-%d %H:%M")


# ---------- 自然語言時間（Discord「!提醒 明天下午3點 交報告」、聊天「提醒我…」） ----------
_CN = {"零": 0, "〇": 0, "一": 1, "二": 2, "兩": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7,
       "八": 8, "九": 9, "十": 10}


def _cn_num(s):
    s = str(s or "").strip()
    if not s:
        return None
    if s.isdigit():
        return int(s)
    if all(c in _CN for c in s):
        if s == "十":
            return 10
        if s.startswith("十"):
            return 10 + _CN.get(s[1:2], 0)
        if "十" in s:
            a, _, b = s.partition("十")
            return _CN.get(a, 0) * 10 + (_CN.get(b, 0) if b else 0)
        return _CN.get(s)
    return None


_NUM = r"(\d{1,2}|[零〇一二兩两三四五六七八九十]{1,3})"
_RE_REL = re.compile(r"(\d+|[一二兩两三四五六七八九十半]+)\s*(個)?\s*(分鐘|分钟|分|小時|小时|鐘頭|钟头|天)\s*(後|后|之後|以後)")
_RE_ISO = re.compile(r"(\d{4})\s*[-/年.]\s*(\d{1,2})\s*[-/月.]\s*(\d{1,2})\s*[日號号]?")
_RE_MD = re.compile(r"(?<!\d)(\d{1,2})\s*[/月]\s*(\d{1,2})\s*[日號号]?")
_RE_WEEK = re.compile(r"(下下|下個?|這個?|这个?|本)?\s*(?:週|周|星期|禮拜|礼拜)\s*([一二三四五六日天])")
_RE_DAYW = re.compile(r"(今天|今日|今晚|明天|明日|明早|明晚|後天|后天|大後天|大后天)")
_RE_PART = r"(早上|上午|中午|下午|傍晚|晚上|半夜|凌晨|今晚|明早|明晚)?\s*"
_RE_HM = re.compile(_RE_PART + r"(\d{1,2})\s*[:：]\s*(\d{2})")
_RE_HCN = re.compile(_RE_PART + _NUM + r"\s*[點点時时](?:\s*(半|整|" + r"\d{1,2}|[一二三四五六七八九十]{1,3})\s*分?)?")


def _apply_part(h, part):
    if part in ("下午", "傍晚", "晚上", "今晚", "明晚") and h < 12:
        return h + 12
    if part == "中午" and h < 6:
        return h + 12
    if part in ("半夜", "凌晨") and h == 12:
        return 0
    return h


def parse_when(text, now=None):
    """從一句話抓出時間。回傳 (datetime 或 None, 去掉時間後剩下的事情文字)。"""
    now = now or now_tw()
    t = str(text or "")
    rest = t
    m = _RE_REL.search(t)
    if m:
        raw = m.group(1)
        n = 0.5 if raw == "半" else (_cn_num(raw.replace("半", "")) or 0) + (0.5 if raw.endswith("半") and len(raw) > 1 else 0)
        if raw.isdigit():
            n = int(raw)
        unit = m.group(3)
        if unit.startswith("分"):
            dt = now + timedelta(minutes=n)
        elif unit == "天":
            dt = now + timedelta(days=n)
        else:
            dt = now + timedelta(hours=n)
        rest = (t[:m.start()] + t[m.end():])
        return dt.replace(second=0, microsecond=0), _clean_rest(rest)

    day = None
    part_hint = None
    m = _RE_ISO.search(rest)
    if m:
        try:
            day = datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), tzinfo=TW).date()
        except ValueError:
            day = None
        rest = rest[:m.start()] + rest[m.end():]
    if day is None:
        m = _RE_MD.search(rest)
        if m and not re.match(r"\s*[:：點点]", rest[m.end():]):
            try:
                cand = datetime(now.year, int(m.group(1)), int(m.group(2)), tzinfo=TW).date()
                if cand < now.date() - timedelta(days=1):
                    cand = cand.replace(year=now.year + 1)
                day = cand
                rest = rest[:m.start()] + rest[m.end():]
            except ValueError:
                pass
    if day is None:
        m = _RE_DAYW.search(rest)
        if m:
            w = m.group(1)
            off = {"今天": 0, "今日": 0, "今晚": 0, "明天": 1, "明日": 1, "明早": 1, "明晚": 1,
                   "後天": 2, "后天": 2, "大後天": 3, "大后天": 3}[w]
            day = (now + timedelta(days=off)).date()
            if w in ("今晚", "明晚"):
                part_hint = "晚上"
            elif w == "明早":
                part_hint = "早上"
            rest = rest[:m.start()] + rest[m.end():]
    if day is None:
        m = _RE_WEEK.search(rest)
        if m:
            target = "一二三四五六日".find(m.group(2)) if m.group(2) != "天" else 6
            pre = m.group(1) or ""
            if pre.startswith("下下"):
                delta = 7 - now.weekday() + target + 7
            elif pre.startswith("下"):
                delta = 7 - now.weekday() + target
            else:
                delta = (target - now.weekday()) % 7
            day = (now + timedelta(days=delta)).date()
            rest = rest[:m.start()] + rest[m.end():]

    hh = mm = None
    m = _RE_HM.search(rest)
    if m:
        hh, mm = int(m.group(2)), int(m.group(3))
        hh = _apply_part(hh, m.group(1) or part_hint)
        rest = rest[:m.start()] + rest[m.end():]
    else:
        m = _RE_HCN.search(rest)
        if m:
            hh = _cn_num(m.group(2))
            tail = m.group(3)
            mm = 30 if tail == "半" else 0 if tail in (None, "整") else (_cn_num(tail) or 0)
            if hh is not None:
                hh = _apply_part(hh, m.group(1) or part_hint)
            rest = rest[:m.start()] + rest[m.end():]
        else:
            m = re.search(r"(早上|上午|中午|下午|傍晚|晚上)", rest)
            if m:
                hh, mm = {"早上": 9, "上午": 10, "中午": 12, "下午": 15, "傍晚": 18, "晚上": 20}[m.group(1)], 0
                rest = rest[:m.start()] + rest[m.end():]
    if hh is not None and not (0 <= hh <= 23 and 0 <= (mm or 0) <= 59):
        return None, _clean_rest(text)

    if day is None and hh is None:
        return None, _clean_rest(text)
    if hh is None:
        hh, mm = (20, 0) if part_hint == "晚上" else (9, 0)
    dt = datetime(now.year, now.month, now.day, hh, mm or 0, tzinfo=TW)
    if day is not None:
        dt = dt.replace(year=day.year, month=day.month, day=day.day)
    elif dt <= now:
        dt += timedelta(days=1)                # 只說幾點、已經過了 → 明天
    return dt, _clean_rest(rest)


def _clean_rest(s):
    s = re.sub(r"^[\s,，、:：要去的在]+|[\s,，。.!！~～]+$", "", str(s or ""))
    s = re.sub(r"^(提醒我|叫我|記得|记得)\s*", "", s)
    s = re.sub(r"^[\s,，、要去的在]+", "", s)
    return s.strip()[:80]


class Reminders:
    """service.reminders = Reminders(service, memory, ready, channel_id, owner_name)"""

    def __init__(self, service, memory, ready, channel_id=None, owner_name=f"{_PU}"):
        self.service = service
        self.memory = memory
        self.ready = ready
        self.channel_id = channel_id
        self.owner_name = owner_name
        self.on = _on(_env("REMINDERS", "1"))
        self.deliver = None            # bot.py 接上：async deliver(text, ids, alarm=False) → Message／[Message] 或 None
        self.status = {}               # !提醒狀態 用：last_tick、last_sent、last_error
        self._lock = asyncio.Lock()

    # ---------- 存取 ----------
    def _get(self, key, default):
        try:
            v = json.loads(self.memory.kv_get(key, "") or "null")
            return v if v is not None else default
        except Exception:
            return default

    def _set(self, key, val):
        self.memory.kv_set(key, json.dumps(val, ensure_ascii=False, separators=(",", ":")))

    def items(self):
        return self._get(KV_ITEMS, [])

    def _save(self, items):
        cut = time.time() - 14 * 86400        # 完成／刪除超過 14 天的清掉
        keep = [x for x in items if x.get("status") == "open" or float(x.get("closed_at") or time.time()) > cut]
        self._set(KV_ITEMS, keep[-300:])

    def _find(self, items, ident):
        ident = str(ident or "")
        for x in items:
            if x["id"] == ident:
                return x
        return None

    # ---------- 新增／修改 ----------
    def add(self, title, due, note="", lead=0, repeat="none", source="web", alarm=False):
        title = re.sub(r"\s+", " ", str(title or "")).strip()[:80]
        if not title:
            return None, "要做什麼還沒寫"
        dt = due if isinstance(due, datetime) else parse_due(due)
        if dt is None:
            return None, "時間看不懂"
        repeat = repeat if repeat in REPEAT_NAME else "none"
        item = {
            "id": uuid.uuid4().hex[:10], "title": title, "note": str(note or "").strip()[:200],
            "due": due_str(dt), "lead": max(0, min(1440, int(lead or 0))), "repeat": repeat,
            "status": "open", "created": time.time(), "nags": 0, "nags_day": "", "nags_today": 0,
            "last_nag": 0, "snooze_until": 0, "early_sent": False, "source": source,
            "alarm": bool(alarm),
        }
        items = self.items()
        items.append(item)
        self._save(items)
        return item, None

    def op(self, data):
        """手機面板的動作：add / edit / done / undo / snooze / delete / restore。回傳 (ok, 訊息, item)"""
        op = str(data.get("op") or "")
        if op == "add":
            alarm = _on(data.get("alarm") or "")
            item, err = self.add(data.get("title") or ("起床" if alarm else ""), data.get("due"), data.get("note", ""),
                                 0 if alarm else data.get("lead", 0), data.get("repeat", "none"), alarm=alarm)
            if not item:
                return False, err, None
            lines = ALARM_ADD_LINES if alarm else ADD_LINES
            return True, random.choice(lines).format(t=item["title"], when=fmt_due(parse_due(item["due"]))), item
        items = self.items()
        x = self._find(items, data.get("id"))
        if x is None:
            return False, "找不到這件事（可能已經清掉了）", None
        msg = "好了"
        if op == "edit":
            if data.get("title"):
                x["title"] = str(data["title"]).strip()[:80]
            if "note" in data:
                x["note"] = str(data.get("note") or "").strip()[:200]
            if data.get("due"):
                dt = parse_due(data["due"])
                if dt is None:
                    return False, "時間看不懂", None
                x["due"] = due_str(dt)
                x.update(nags=0, last_nag=0, snooze_until=0, early_sent=False)
            if "lead" in data:
                x["lead"] = max(0, min(1440, int(data.get("lead") or 0)))
            if data.get("repeat") in REPEAT_NAME:
                x["repeat"] = data["repeat"]
            if "alarm" in data:
                x["alarm"] = _on(data.get("alarm") or "")
            msg = "改好了"
        elif op == "done":
            msg = self._done(items, x)
        elif op == "undo":                       # 完成按錯了 → 回到待辦
            if x.get("status") == "done":
                x["status"] = "open"
                x["closed_at"] = 0
                nxt = self._find(items, x.get("next_id"))
                if nxt is not None and nxt.get("status") == "open" and not nxt.get("nags"):
                    items.remove(nxt)            # 重複事項：剛剛自動排的下一次也收回
                x.pop("next_id", None)
            msg = "好，放回待辦了"
        elif op == "snooze":
            dflt = int(_env("ALARM_SNOOZE", "10")) if x.get("alarm") else 30
            m = max(1 if x.get("alarm") else 5, min(24 * 60, int(data.get("minutes") or dflt)))
            x["snooze_until"] = time.time() + m * 60
            msg = random.choice(SNOOZE_LINES).format(m=m)
        elif op == "delete":
            x["status"] = "deleted"
            x["prev_status"] = x.get("prev_status") or "open"
            x["closed_at"] = time.time()
            msg = "刪掉了（可以復原）"
        elif op == "restore":
            if x.get("status") == "deleted":
                x["status"] = "open" if x.get("prev_status", "open") == "open" else x["prev_status"]
            msg = "復原了"
        else:
            return False, "bad op", None
        self._save(items)
        return True, msg, x

    def _done(self, items, x):
        if x.get("status") != "open":
            return "這件早就處理好了"
        x["status"] = "done"
        x["closed_at"] = time.time()
        self._roll(items, x)
        if x.get("alarm"):
            return random.choice(["醒了？很好。", "算你起得來。", "好，鬧鐘關掉了。"])
        self._remember_done(x)
        return random.choice(DONE_LINES).format(t=x["title"])

    def _roll(self, items, x):
        """重複事項（含每天的鬧鐘）：自動排下一次。"""
        rep = x.get("repeat", "none")
        if rep != "none":
            dt = parse_due(x["due"])
            step = {"daily": timedelta(days=1), "weekly": timedelta(days=7)}.get(rep)
            nxt = dt
            while nxt <= now_tw():
                if rep == "monthly":
                    mo = nxt.month % 12 + 1
                    yr = nxt.year + (1 if mo == 1 else 0)
                    day = min(nxt.day, 28)
                    nxt = nxt.replace(year=yr, month=mo, day=day)
                else:
                    nxt = nxt + step
            new = dict(x, id=uuid.uuid4().hex[:10], due=due_str(nxt), status="open", created=time.time(),
                       nags=0, last_nag=0, snooze_until=0, early_sent=False, closed_at=0)
            new.pop("next_id", None)
            items.append(new)
            x["next_id"] = new["id"]

    def _remember_done(self, x):
        try:
            self.memory.add_message(self.channel_id, "user", "（我把「%s」做完了，在行事曆打勾了）" % x["title"])
        except Exception:
            pass

    # ---------- 提醒 ----------
    def _open_sorted(self, items=None):
        items = self.items() if items is None else items
        return sorted([x for x in items if x.get("status") == "open"], key=lambda x: x["due"])

    def _gap_min(self, nags):
        base = max(5, int(_env("REMIND_GAP", "30")))
        return base if nags < 3 else base * 2 if nags < 5 else base * 4

    def _due_now(self, now):
        """這一輪要講的：(item, kind) kind = early / first / nag"""
        ts = now.timestamp()
        today = now.strftime("%Y-%m-%d")
        cap = int(_env("REMIND_MAX", "8"))
        out = []
        for x in self._open_sorted():
            dt = parse_due(x["due"])
            if dt is None:
                continue
            if x.get("snooze_until") and ts < float(x["snooze_until"]):
                continue
            if x.get("lead") and not x.get("early_sent") and not x.get("nags") and \
                    dt - timedelta(minutes=x["lead"]) <= now < dt:
                out.append((x, "early"))
                continue
            if now < dt:
                continue
            if x.get("alarm"):                      # ⏰ 鬧鐘：不管安靜時段，沒理就每幾分鐘叫一次
                if now - dt > timedelta(hours=3) and not x.get("nags"):
                    out.append((x, "alarm_missed"))  # 關機漏掉太久的鬧鐘：說一聲就好
                    continue
                if not x.get("nags"):
                    out.append((x, "alarm"))
                    continue
                gap = max(1, int(_env("ALARM_GAP", "2"))) * 60
                snoozed_end = float(x.get("snooze_until") or 0)
                if snoozed_end > float(x.get("last_nag") or 0):
                    out.append((x, "alarm_again"))   # 賴床時間到了 → 馬上叫
                elif ts - float(x.get("last_nag") or 0) >= gap:
                    rings = int(_env("ALARM_RINGS", "8"))
                    out.append((x, "alarm_giveup" if x["nags"] >= rings else "alarm_again"))
                continue
            if not x.get("nags"):
                if now - dt > timedelta(hours=12):        # 關機很久漏掉的：改成一般的催，不算「準時」
                    if not _in_quiet(now.hour):
                        out.append((x, "nag"))
                    continue
                out.append((x, "first"))
                continue
            if _in_quiet(now.hour):
                continue
            nt = x["nags_today"] if x.get("nags_day") == today else 0
            if nt >= cap:
                continue
            snoozed_end = float(x.get("snooze_until") or 0)
            since = ts - max(float(x.get("last_nag") or 0), snoozed_end)
            if snoozed_end and snoozed_end > float(x.get("last_nag") or 0):
                since = 10 ** 9                      # 延後時間到了 → 馬上講
            if since >= self._gap_min(x["nags"]) * 60:
                out.append((x, "nag"))
        return out

    async def _line(self, x, kind, now):
        o = self.owner_name
        t = x["title"]
        dt = parse_due(x["due"])
        late_min = (now - dt).total_seconds() / 60 if dt else 0
        if kind == "alarm_missed":
            return "⏰ %s的鬧鐘（%s）我那時候沒能叫你，抱歉……你有起來吧？" % (t, x["due"][11:])
        if kind == "alarm_giveup":
            return random.choice(ALARM_GIVEUP_LINES).format(o=o, t=t, n=x.get("nags", 0))
        if kind == "alarm_again":
            return "⏰ " + random.choice(ALARM_AGAIN_LINES).format(o=o, t=t, n=x.get("nags", 0) + 1)
        if kind == "alarm":
            if _on(_env("REMIND_AI", "1")) and getattr(self.service, "quick", None):
                prompt = ("（這是系統鬧鐘，不是%s打的字）%s請妳在 %s 叫他：「%s」%s。現在時間到了。"
                          "用妳自己的個性大聲叫他起來／去做，20 個字以內，只寫說出口的話，不要括號、不要動作描寫。"
                          % (o, o, x["due"][11:], t, ("（備註：%s）" % x["note"]) if x.get("note") else ""))
                try:
                    line = await asyncio.wait_for(self.service.quick(prompt, max_tokens=60, include_events=False), 6)   # 鬧鐘不能等 AI 太久
                    line = (line or "").strip().strip("「」\"").split("\n")[0][:60]
                    if line:
                        return "⏰ " + line
                except Exception as e:
                    print("[鬧鐘] AI 台詞失敗，改用台詞表：%s" % str(e)[:80])
            return "⏰ " + random.choice(ALARM_LINES).format(o=o, t=t)
        if kind == "early":
            return random.choice(EARLY_LINES).format(o=o, t=t, lead=fmt_span(x.get("lead", 0)))
        use_ai = _on(_env("REMIND_AI", "1")) and (kind == "first" or x.get("nags", 0) % 3 == 0)
        if use_ai and getattr(self.service, "quick", None):
            if kind == "first":
                ask = "時間到了"
            else:
                ask = "已經過了%s還沒做完，這是你第 %d 次催他" % (fmt_span(late_min), x.get("nags", 0) + 1)
            prompt = ("（這是系統提醒，不是%s打的字）%s之前請妳提醒他：「%s」%s。現在%s。"
                      "用妳自己的個性跟他說一句話提醒他，一定要講到這件事，可以有點不耐煩但要讓他真的去做。"
                      "25 個字以內，只寫說出口的話，不要括號、不要動作描寫、不要表情符號。"
                      % (o, o, t, ("（備註：%s）" % x["note"]) if x.get("note") else "", ask))
            try:
                line = await asyncio.wait_for(self.service.quick(prompt, max_tokens=80, include_events=False), 25)
                line = (line or "").strip().strip("「」\"").split("\n")[0][:70]
                if line:
                    return line if t[:2] in line else "%s（%s）" % (line, t)
            except Exception as e:
                print("[提醒] AI 台詞失敗，改用台詞表：%s" % str(e)[:80])
        if kind == "first":
            return random.choice(FIRST_LINES).format(o=o, t=t)
        if late_min >= 120:
            return random.choice(LATE_LINES).format(o=o, t=t, late=fmt_span(late_min))
        return random.choice(NAG_LINES).format(o=o, t=t)

    async def tick(self):
        """每分鐘：到點的提醒、沒完成的再催。一輪最多傳一則（好幾件就合在一起）。"""
        if not self.on or not self.ready():
            return
        self.status["last_tick"] = time.time()
        async with self._lock:
            now = now_tw()
            due = self._due_now(now)
            if not due:
                return
            # 再催的訊息至少隔 10 分鐘；準時提醒不受限
            if all(k == "nag" for _, k in due) and time.time() - float(self._get(KV_LAST, 0) or 0) < 600:
                return
            due = due[:4]
            lines = []
            for x, kind in due:
                lines.append(await self._line(x, kind, now))
            items = self.items()
            today = now.strftime("%Y-%m-%d")
            ids = []
            for x, kind in due:
                y = self._find(items, x["id"])
                if y is None:
                    continue
                ids.append(y["id"])
                if kind == "early":
                    y["early_sent"] = True
                    continue
                if kind in ("alarm_giveup", "alarm_missed"):   # 鬧鐘放棄了：收起來，每天的排下一次
                    y["status"] = "missed"
                    y["closed_at"] = time.time()
                    self._roll(items, y)
                    continue
                y["nags"] = int(y.get("nags", 0)) + 1
                y["last_nag"] = time.time()
                if y.get("nags_day") != today:
                    y["nags_day"], y["nags_today"] = today, 0
                y["nags_today"] = int(y.get("nags_today", 0)) + 1
            self._save(items)
            self._set(KV_LAST, time.time())
            text = "\n".join(lines)
            # 手機網頁：開著的話會跳出來（附「完成／延後」按鈕）
            alerts = self._get(KV_ALERTS, [])
            alerts.append({"at": time.time(), "ids": ids, "line": text,
                           "titles": [x["title"] for x, _ in due],
                           "alarm": any(k.startswith("alarm") for _, k in due)})
            self._set(KV_ALERTS, alerts[-20:])
            # 聊天紀錄：她知道自己催過你（網頁、桌面、Discord 都看得到）
            try:
                self.memory.add_message(self.channel_id, "assistant",
                                        "%s\n[你在提醒%s做：%s]" % (text, self.owner_name,
                                                               "、".join(x["title"] for x, _ in due)))
            except Exception as e:
                print("[提醒] 寫聊天紀錄失敗：%s" % str(e)[:100])
            alarm = any(k.startswith("alarm") for _, k in due)
            final = all(k in ("alarm_giveup", "alarm_missed") for _, k in due)
            hint = ("" if final else
                    "\n-# 按 ✅ 我醒了／關掉，💤 賴床 %s 分鐘" % _env("ALARM_SNOOZE", "10") if alarm else
                    "\n-# 按 ✅ 完成，💤 延後 30 分鐘（手機網頁 📅 也可以）")
            await self._send(text + hint, [] if final else ids, alarm=alarm)
            print("[提醒] %s" % text[:60])

    async def _send(self, text, ids, alarm=False):
        """傳到 Discord，記下哪則訊息對應哪幾件（按 ✅💤 用）。失敗會記在 !提醒狀態。"""
        if self.deliver is None:
            self.status["last_error"] = (time.time(), "Discord 還沒接上（機器人還沒登入完成）")
            return False
        try:
            sent = await self.deliver(text, ids, alarm=alarm)
        except Exception as e:
            self.status["last_error"] = (time.time(), str(e)[:200])
            print("[提醒] 傳到 Discord 失敗：%s" % str(e)[:120])
            return False
        msgs = [m for m in (sent if isinstance(sent, (list, tuple)) else [sent]) if m is not None]
        if not msgs:
            self.status["last_error"] = (time.time(), "找不到可以傳的頻道，也私訊不到你")
            return False
        self.status["last_sent"] = (time.time(), text[:60])
        if ids:
            mp = self._get(KV_MSGMAP, {})
            for m in msgs:
                mp[str(m.id)] = ids
            self._set(KV_MSGMAP, dict(list(mp.items())[-80:]))
        return True

    def alarm_feed(self, new_only=True, hours=36):
        """給 iPhone 捷徑「同步角色的鬧鐘」用：接下來 N 小時內的鬧鐘。
        new_only：只給還沒同步過的（同一個鬧鐘、同一個時間只給一次，免得手機上一直重複建立）。"""
        now = now_tw()
        synced = self._get("alarm_synced", {}) or {}
        out = []
        for x in self._open_sorted():
            if not x.get("alarm"):
                continue
            dt = parse_due(x["due"])
            if dt is None or dt <= now or dt - now > timedelta(hours=hours):
                continue
            tag = "%s@%s" % (x["id"], x["due"])
            if new_only and synced.get(tag):
                continue
            synced[tag] = int(time.time())
            out.append({"id": x["id"], "hm": dt.strftime("%H:%M"), "due": x["due"], "title": x["title"]})
        if new_only and out:
            cut = time.time() - 3 * 86400
            self._set("alarm_synced", {k: v for k, v in synced.items() if v >= cut})
        return out

    def on_user_active(self):
        """使用者在 Discord／網頁說話了：正在響的鬧鐘就當作他醒了，自動關掉。回傳關掉的標題或 None。"""
        if not self.on or not self.ready():
            return None
        try:
            items = self.items()
            now = now_tw()
            hit = []
            for x in items:
                if x.get("status") == "open" and x.get("alarm") and x.get("nags"):
                    dt = parse_due(x["due"])
                    if dt and dt <= now:
                        self._done(items, x)
                        hit.append(x["title"])
            if hit:
                self._save(items)
                return "、".join(hit)
        except Exception as e:
            print("[鬧鐘] 自動關掉失敗：%s" % str(e)[:100])
        return None

    def status_text(self):
        st = self.status
        now = time.time()

        def ago(t):
            return "%s前" % fmt_span((now - t) / 60) if t else "從來沒有"
        rows = self._open_sorted()
        nxt = rows[0] if rows else None
        lines = [
            "📅 提醒狀態",
            "・功能：%s" % ("開著" if self.on else "關著（REMINDERS=0）"),
            "・每分鐘檢查：%s（上次 %s）" % ("正常" if st.get("last_tick") and now - st["last_tick"] < 180 else
                                         "⚠️ 沒在跑", ago(st.get("last_tick"))),
            "・Discord 傳送：%s" % ("已接上" if self.deliver else "⚠️ 還沒接上"),
            "・私訊你：%s" % ("會（REMIND_DM=0 可以關）" if _on(_env("REMIND_DM", "1")) else "不會，只在頻道 @你"),
            "・上次成功傳出：%s" % (("%s「%s」" % (ago(st["last_sent"][0]), st["last_sent"][1]))
                               if st.get("last_sent") else "這次開機後還沒有"),
        ]
        if st.get("last_error"):
            lines.append("・⚠️ 上次失敗：%s，%s" % (ago(st["last_error"][0]), st["last_error"][1]))
        lines.append("・下一件：%s" % (("%s %s%s" % (fmt_due(parse_due(nxt["due"])), "⏰ " if nxt.get("alarm") else "",
                                                 nxt["title"])) if nxt else "沒有"))
        lines.append("・現在台灣時間：%s" % now_tw().strftime("%m/%d %H:%M"))
        return "\n".join(lines)

    # ---------- Discord 反應：✅ 完成、💤 延後 ----------
    def on_reaction(self, message_id, emoji):
        ids = self._get(KV_MSGMAP, {}).get(str(message_id))
        if not ids:
            return None
        e = str(emoji)
        out = []
        for i in ids:
            if e in ("✅", "☑️", "✔️", "👍"):
                ok, msg, _ = self.op({"op": "done", "id": i})
            elif e in ("💤", "⏰", "😴"):
                ok, msg, _ = self.op({"op": "snooze", "id": i})
            else:
                return None
            if ok:
                out.append(msg)
        return out[0] if out else None

    # ---------- 系統提示：她知道你有哪些事還沒做 ----------
    def prompt_text(self):
        if not self.on or not self.ready():
            return ""
        now = now_tw()
        rows = []
        for x in self._open_sorted()[:6]:
            dt = parse_due(x["due"])
            if dt is None:
                continue
            tag = ("已經過了%s、提醒過 %d 次" % (fmt_span((now - dt).total_seconds() / 60), x.get("nags", 0))
                   if dt <= now else fmt_due(dt, now))
            rows.append("「%s」（%s）" % (x["title"], tag))
        if not rows:
            return ""
        return ("【%s的待辦（他在行事曆記的）】%s。聊天時可以順口問進度，但不要每句都催；"
                "他說做完了就叫他在手機 📅 按完成，或在 Discord 那則提醒按 ✅。" % (self.owner_name, "；".join(rows)))

    def install(self):
        if not self.on:
            return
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

    # ---------- 給面板 ----------
    def snapshot(self):
        now = now_tw()
        items = self.items()
        out = []
        for x in items:
            if x.get("status") == "deleted" and float(x.get("closed_at") or 0) < time.time() - 86400:
                continue
            dt = parse_due(x["due"])
            y = {k: x.get(k) for k in ("id", "title", "note", "due", "lead", "repeat", "status", "nags",
                                       "snooze_until", "closed_at", "alarm")}
            if y["status"] == "missed":               # 沒叫醒的鬧鐘：清單上放在「完成」那區
                y["status"], y["missed"] = "done", True
            y["due_text"] = fmt_due(dt, now) if dt else x["due"]
            y["overdue"] = bool(dt and dt <= now and x.get("status") == "open")
            y["snoozed"] = float(x.get("snooze_until") or 0) > time.time()
            out.append(y)
        out.sort(key=lambda y: (y["status"] != "open", y["due"] if y["status"] == "open" else -float(y.get("closed_at") or 0)))
        return {"now": now.strftime("%Y-%m-%d %H:%M"), "items": out,
                "alerts": self._get(KV_ALERTS, [])[-5:], "server_time": time.time()}

    def list_text(self):
        rows = self._open_sorted()
        if not rows:
            return "沒有待辦，你今天很乾淨。\n用法：`!提醒 明天下午3點 交報告`"
        now = now_tw()
        out = []
        for i, x in enumerate(rows[:15], 1):
            dt = parse_due(x["due"])
            mark = "⏰" if x.get("alarm") else "❗" if dt and dt <= now else "🗓️"
            rep = REPEAT_NAME.get(x.get("repeat", "none"), "")
            out.append("%d. %s %s　%s%s" % (i, mark, fmt_due(dt, now) if dt else x["due"], x["title"],
                                            "（%s）" % rep if rep else ""))
        return ("\n".join(out) + "\n\n`!完成 1`　`!延後 1 30`（分鐘）　`!刪提醒 1`　⏰＝鬧鐘")

    # ---------- 聊天「提醒我明天三點交報告」 ----------
    def parse_chat(self, text):
        """回傳 (item, 回覆) 或 (None, None)。只認明確的『提醒我…』，抓不到時間就不攔。"""
        if not self.on or not self.ready():
            return None, None
        t = str(text or "").strip()
        alarm_item, alarm_reply = self._parse_alarm(t)
        if alarm_item:
            return alarm_item, alarm_reply
        m = re.match(r"^(?:[!！/]提醒\s*|(?:幫我|帮我|請|请)?(?:提醒我|提醒一下|記得叫我|记得叫我)\s*)(.+)$", t)
        if not m:
            return None, None
        dt, what = parse_when(m.group(1))
        if dt is None or not what:
            return None, None
        item, err = self.add(what, dt, source="chat")
        if not item:
            return None, None
        return item, random.choice(ADD_LINES).format(t=item["title"], when=fmt_due(dt))

    def _parse_alarm(self, t):
        """「!鬧鐘 明天7:30」「設鬧鐘 7點」「明天早上7點叫我起床」「每天7點叫我起床」→ 鬧鐘"""
        m = re.match(r"^(?:[!！/]鬧鐘|[!！/]闹钟|(?:幫我|帮我|請|请)?(?:設|设|定|訂|开|開)(?:個|个|一個|一个)?(?:鬧鐘|闹钟))\s*(.+)$", t)
        if m:
            body = m.group(1)
        else:
            m = re.match(r"^(?:幫我|帮我|請|请)?(.+?)(?:叫我起床|叫醒我|把我叫醒|叫我起來|叫我起来)\s*(.*)$", t)
            if not m:
                return None, None
            body = (m.group(1) + " " + (m.group(2) or "起床")).strip()
        repeat = "none"
        if re.search(r"每天|每日|天天", body):
            repeat = "daily"
            body = re.sub(r"每天|每日|天天", "", body)
        if not re.search(r"\d|[一二兩两三四五六七八九十半]\s*(?:點|点|個|个|分|小時|小时)", body):
            return None, None                      # 沒講到幾點就不設（避免聊天隨口說說被當成鬧鐘）
        dt, what = parse_when(body)
        if dt is None:
            return None, None
        what = re.sub(r"^(?:叫我|叫醒我)", "", what or "").strip() or "起床"
        item, err = self.add(what, dt, repeat=repeat, source="chat", alarm=True)
        if not item:
            return None, None
        return item, random.choice(ALARM_ADD_LINES).format(t=item["title"], when=("每天 " + dt.strftime("%H:%M"))
                                                           if repeat == "daily" else fmt_due(dt))

    def alarm_list_text(self):
        rows = [x for x in self._open_sorted() if x.get("alarm")]
        if not rows:
            return "沒有鬧鐘。\n設法：`!鬧鐘 明天7:30`、`!鬧鐘 每天7點 起床`，或直接說「明天早上7點叫我起床」"
        now = now_tw()
        out = ["%d. ⏰ %s　%s%s" % (i, fmt_due(parse_due(x["due"]), now), x["title"],
                                   "（每天）" if x.get("repeat") == "daily" else "") for i, x in enumerate(rows, 1)]
        return "\n".join(out) + "\n\n`!關鬧鐘 1`＝刪掉第 1 個"

    async def handle_discord(self, message, content, owner_id=None):
        t = (content or "").strip()
        if not self.on or not t:
            return False
        if owner_id and message.author.id != owner_id and re.match(r"^[!！](提醒|行事曆|待辦|完成|延後|刪提醒|鬧鐘|關鬧鐘|測試提醒)", t):
            return True
        if t in ("!提醒狀態", "！提醒狀態"):
            await message.reply(self.status_text()[:1900], mention_author=False)
            return True
        if not self.ready():
            return False
        if t in ("!測試提醒", "！測試提醒"):
            ok = await self._send("🔔 測試提醒：%s，這則有跳通知到你手機嗎？沒有的話看「先看這個」的手機設定。" % self.owner_name,
                                  [], alarm=False)
            if not ok:
                await message.reply("⚠️ 傳不出去：%s" % (self.status.get("last_error") or (0, "不知道"))[1],
                                    mention_author=False)
            return True
        if t in ("!鬧鐘", "！鬧鐘", "!闹钟"):
            await message.reply(self.alarm_list_text()[:1900], mention_author=False)
            return True
        m = re.match(r"^[!！](?:關鬧鐘|关闹钟|刪鬧鐘|删闹钟)\s*(\d+)?", t)
        if m:
            rows = [x for x in self._open_sorted() if x.get("alarm")]
            n = int(m.group(1) or 1)
            if not (1 <= n <= len(rows)):
                await message.reply("沒有第 %d 個鬧鐘。打 `!鬧鐘` 看清單。" % n, mention_author=False)
                return True
            self.op({"op": "delete", "id": rows[n - 1]["id"]})
            await message.reply("⏰ %s 的鬧鐘關掉了。" % fmt_due(parse_due(rows[n - 1]["due"])), mention_author=False)
            return True
        if t in ("!行事曆", "!待辦", "!提醒", "！行事曆", "！待辦"):
            await message.reply(self.list_text()[:1900], mention_author=False)
            return True
        m = re.match(r"^[!！](完成|延後|刪提醒|删提醒)\s*(\d+)?\s*(\d+)?", t)
        if m:
            rows = self._open_sorted()
            n = int(m.group(2) or 1)
            if not (1 <= n <= len(rows)):
                await message.reply("沒有第 %d 件。打 `!待辦` 看清單。" % n, mention_author=False)
                return True
            x = rows[n - 1]
            op = {"完成": "done", "延後": "snooze"}.get(m.group(1), "delete")
            ok, msg, _ = self.op({"op": op, "id": x["id"], "minutes": int(m.group(3) or 30)})
            await message.reply(msg if op != "delete" else "「%s」刪掉了。" % x["title"], mention_author=False)
            return True
        item, reply = self.parse_chat(t)
        if item:
            await message.reply(reply, mention_author=False)
            try:
                self.memory.add_message(self.channel_id, "user", t, user_id=owner_id or None)
                self.memory.add_message(self.channel_id, "assistant", reply)
            except Exception:
                pass
            return True
        if re.match(r"^[!！](鬧鐘|闹钟)", t):
            await message.reply("時間看不懂欸。這樣打：`!鬧鐘 明天7:30`、`!鬧鐘 每天7點 起床`、`!鬧鐘 20分鐘後`",
                                mention_author=False)
            return True
        if re.match(r"^[!！]提醒", t):
            await message.reply("時間看不懂欸。這樣打：`!提醒 明天下午3點 交報告`、`!提醒 30分鐘後 關瓦斯`、"
                                "`!提醒 12/25 18:00 聖誕聚餐`", mention_author=False)
            return True
        return False


# ---------- HTTP 入口 ----------
def register(app, rem):
    """GET/POST /api/reminders（手機）、GET /pet/reminders（桌面）。"""
    from aiohttp import web
    web_token = os.getenv("WEB_ACCESS_TOKEN", "").strip()
    pet_token = os.getenv("PET_API_TOKEN", "").strip()

    def _tok(request):
        a = request.headers.get("Authorization", "")
        if a.lower().startswith("bearer "):
            return a[7:].strip()
        return (request.headers.get("X-Token") or request.cookies.get("whale_auth") or "").strip()

    def ok_web(request):
        return len(web_token) >= 16 and hmac.compare_digest(_tok(request).encode(), web_token.encode())

    def ok_pet(request):
        return len(pet_token) >= 16 and hmac.compare_digest(_tok(request).encode(), pet_token.encode())

    async def get_rem(request):
        if not (ok_web(request) or ok_pet(request)):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not rem.on:
            return web.json_response({"error": "行事曆關著（REMINDERS=0）"}, status=503)
        if not rem.ready():
            return web.json_response({"error": "還在醒來，等 10～30 秒"}, status=503)
        return web.json_response(rem.snapshot())

    async def post_rem(request):
        if not (ok_web(request) or ok_pet(request)):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not rem.on or not rem.ready():
            return web.json_response({"error": "還在醒來，等 10～30 秒"}, status=503)
        try:
            data = await request.json()
        except Exception:
            return web.json_response({"error": "bad json"}, status=400)
        if data.get("op") == "parse":           # 手機輸入框打「明天下午3點交報告」→ 幫忙填時間
            dt, what = parse_when(str(data.get("text") or ""))
            return web.json_response({"due": due_str(dt) if dt else None, "title": what})
        ok, msg, item = rem.op(data)
        if not ok:
            return web.json_response({"error": msg}, status=400)
        return web.json_response({"ok": True, "message": msg, "item": item, **rem.snapshot()})

    app.router.add_get("/api/reminders", get_rem)
    app.router.add_post("/api/reminders", post_rem)
    app.router.add_get("/pet/reminders", get_rem)
    app.router.add_post("/pet/reminders", post_rem)
    print("行事曆提醒入口已啟用：/api/reminders、/pet/reminders")
