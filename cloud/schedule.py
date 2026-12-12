"""
📋 我的日程（Excel 上傳）  schedule.py ── 使用者把課表／平常作息／接下來的計畫填進 Excel 上傳，
角色就知道他「現在大概在幹嘛、今天還有什麼、最近有什麼計畫」，聊天時會自然提到（例如「你不是在上課嗎」）。

怎麼上傳：
  手機：右上 📅 → 最下面「📋 我的日程」→ 下載範本 → 填好 → 上傳（重新上傳＝整份取代；也可以清除）
  Discord：把填好的 .xlsx 直接丟到聊天頻道（只有你傳的才算）；`!日程` 看她讀到什麼、`!日程範本` 拿範本、`!清除日程`

Excel 格式（範本裡有範例和說明）：
  「每週固定」：星期｜開始｜結束｜在做什麼｜地點｜備註
      星期可以寫：一、週三、星期五、六日、一~五、一,三,五、平日、週末、每天
      提前通知：空白＝名字有「課」的開始前 10 分鐘叫你去上課；數字＝提前幾分鐘；否＝不通知
  「單次計畫」：日期｜開始｜結束｜在做什麼｜地點｜備註｜提醒我
      提醒我：空白＝不提醒；「是」＝準時提醒；數字＝提前幾分鐘提醒（會放進 📅 行事曆）

存在哪：跟行事曆一樣存在 memory 的 kv（SQLite，會跟著備份到 Discord），Render 重開不會不見。
系統提示只放一小段（現在／今天接下來／最近的計畫），不會把整張表塞進去。

可調的環境變數（不加就用預設）：
  SCHEDULE=0              整個關掉
  SCHEDULE_REMIND_MAX=20  一次上傳最多幫你加幾個提醒到行事曆
  SCHEDULE_CLASS=0        關掉「上課前通知」
  SCHEDULE_CLASS_LEAD=10  上課前幾分鐘通知（Excel「提前通知」欄沒寫數字時用這個）
  SCHEDULE_CLASS_WORDS=課 名字含這些字才算上課（逗號分隔，例如 課,補習,社團）
  SCHEDULE_CLASS_AI=0     通知不用 AI 講，只用台詞表（省額度）
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import hmac
import io
import json
import os
import re
import time
from datetime import date, datetime, timedelta, timezone
from datetime import time as dtime

TW = timezone(timedelta(hours=8))
KV = "sched_data"
KV_SENT = "sched_class_sent"
KV_ALERTS = "sched_alerts"
WEEK = "一二三四五六日"
MAX_ROWS = 300


def _on(v):
    return str(v).strip().lower() not in ("0", "false", "off", "no", "")


def now_tw():
    return datetime.now(TW)


# ---------- 讀格子 ----------
def _s(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return re.sub(r"\s+", " ", str(v)).strip()


_CN_H = {"一": 1, "二": 2, "兩": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9, "十": 10,
         "十一": 11, "十二": 12}


def parse_time(v):
    """格子裡的時間 → 'HH:MM' 或 None。接受 Excel 時間、8:10、08：10、0810、8點、下午3點半、15。"""
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return "%02d:%02d" % (v.hour, v.minute)
    if isinstance(v, dtime):
        return "%02d:%02d" % (v.hour, v.minute)
    if isinstance(v, timedelta):
        m = int(v.total_seconds() // 60) % 1440
        return "%02d:%02d" % divmod(m, 60)
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if 0 <= v < 1:                                  # Excel 把時間存成「一天的幾分之幾」
            m = int(round(v * 1440)) % 1440
            return "%02d:%02d" % divmod(m, 60)
        if 0 <= v <= 24 and float(v).is_integer():     # 只打一個數字＝整點
            return "%02d:00" % (int(v) % 24)
        if 100 <= v <= 2400 and float(v).is_integer():  # 0810、1530
            h, m = divmod(int(v), 100)
            if h <= 24 and m < 60:
                return "%02d:%02d" % (h % 24, m)
        return None
    t = _s(v).replace("：", ":").replace(" ", "")
    part = ""
    m = re.match(r"^(早上|上午|中午|下午|傍晚|晚上|半夜|凌晨)", t)
    if m:
        part, t = m.group(1), t[m.end():]
    h = mi = None
    m = re.match(r"^(\d{1,2}):(\d{2})(?::\d{2})?$", t)
    if m:
        h, mi = int(m.group(1)), int(m.group(2))
    else:
        m = re.match(r"^(\d{3,4})$", t)
        if m:
            h, mi = divmod(int(m.group(1)), 100)
        else:
            m = re.match(r"^(\d{1,2}|十[一二]?|[一二兩三四五六七八九])[點点時时](半|(\d{1,2})分?)?$", t)
            if m:
                raw = m.group(1)
                h = int(raw) if raw.isdigit() else _CN_H.get(raw)
                mi = 30 if m.group(2) == "半" else int(m.group(3) or 0)
            elif re.match(r"^\d{1,2}$", t):
                h, mi = int(t), 0
    if h is None or mi is None or h > 24 or mi > 59:
        return None
    if part in ("下午", "傍晚", "晚上") and h < 12:
        h += 12
    elif part == "中午" and h < 6:
        h += 12
    elif part in ("半夜", "凌晨") and h == 12:
        h = 0
    return "%02d:%02d" % (h % 24, mi)


def parse_date(v, today=None):
    """格子裡的日期 → date 或 None。接受 Excel 日期、2026/12/25、2026-12-25、12/25、12月25日。"""
    today = today or now_tw().date()
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)) and not isinstance(v, bool) and 30000 < v < 80000:   # Excel 序號
        return date(1899, 12, 30) + timedelta(days=int(v))
    t = _s(v)
    m = re.match(r"^(\d{4})\s*[-/.年]\s*(\d{1,2})\s*[-/.月]\s*(\d{1,2})", t)
    try:
        if m:
            return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        m = re.match(r"^(\d{1,2})\s*[-/.月]\s*(\d{1,2})", t)
        if m:
            d = date(today.year, int(m.group(1)), int(m.group(2)))
            if d < today - timedelta(days=60):          # 寫 1/5 而現在是 12 月 → 明年
                d = d.replace(year=today.year + 1)
            return d
    except ValueError:
        return None
    return None


_WD = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6, "七": 6,
       "1": 0, "2": 1, "3": 2, "4": 3, "5": 4, "6": 5, "7": 6, "0": 6}
_WD_EN = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


def parse_days(v):
    """星期格 → [0..6]（0＝週一）。接受 一、週三、星期五、六日、一~五、一,三,五、平日、週末、每天、Mon。"""
    t = _s(v).lower()
    if not t:
        return []
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        n = int(v)
        return [(n - 1) % 7] if 0 <= n <= 7 else []
    if any(k in t for k in ("每天", "每日", "天天", "全部", "all", "daily")):
        return list(range(7))
    if any(k in t for k in ("平日", "週間", "周間", "上學日", "工作日", "weekday")):
        return [0, 1, 2, 3, 4]
    if any(k in t for k in ("週末", "周末", "假日", "weekend")):
        return [5, 6]
    for en, i in _WD_EN.items():
        t = t.replace(en, "一二三四五六日"[i])
    t = re.sub(r"(星期|禮拜|礼拜|週|周|[a-z]+)", "", t)
    t = t.replace("到", "~").replace("至", "~").replace("～", "~").replace("-", "~").replace("–", "~")
    out = []
    m = re.match(r"^([一二三四五六日天七1-7])~([一二三四五六日天七1-7])$", t.replace(" ", ""))
    if m:
        a, b = _WD[m.group(1)], _WD[m.group(2)]
        i = a
        while True:
            out.append(i)
            if i == b or len(out) > 7:
                break
            i = (i + 1) % 7
        return out
    for c in t:
        if c in _WD and _WD[c] not in out:
            out.append(_WD[c])
    return out


def _mins(hm):
    h, m = hm.split(":")
    return int(h) * 60 + int(m)


def _reminder_flag(v):
    """提醒我格 → None（不提醒）或提前幾分鐘（0＝準時）。"""
    t = _s(v)
    if not t or t in ("否", "不", "不用", "no", "n", "x", "X", "0否"):
        return None
    if re.match(r"^\d+(\.0)?$", t):
        return max(0, min(1440, int(float(t))))
    m = re.search(r"(\d+)\s*(分|min)", t)
    if m:
        return max(0, min(1440, int(m.group(1))))
    m = re.search(r"(\d+)\s*(小時|小时|hr|h)", t)
    if m:
        return max(0, min(1440, int(m.group(1)) * 60))
    if t in ("是", "要", "好", "y", "yes", "v", "V", "✓", "✔", "O", "o", "○", "準時", "准时", "1是"):
        return 0
    return 0


def _notify_flag(v):
    """「提前通知」格 → "auto"（空白：名字有「課」才通知）、None（不要）、或提前幾分鐘。"""
    t = _s(v)
    if not t:
        return "auto"
    if t in ("否", "不", "不用", "不要", "no", "n", "x", "X"):
        return None
    if t in ("是", "要", "好", "y", "yes", "v", "V", "✓", "✔", "O", "o", "○"):
        return "default"
    m = re.search(r"(\d+)", t)
    if m:
        n = int(m.group(1))
        return None if n <= 0 else min(180, n)
    return "auto"


def class_lead_default():
    try:
        return max(1, min(180, int(float(os.getenv("SCHEDULE_CLASS_LEAD", "10") or 10))))
    except ValueError:
        return 10


def _is_class(what):
    words = [w for w in re.split(r"[,，、\s]+", os.getenv("SCHEDULE_CLASS_WORDS", "課,课") or "") if w]
    w = str(what or "")
    if any(b in w for b in ("下課", "下课", "課後", "课后", "課輔")):
        return False
    return any(k in w for k in words)


def notify_lead(x):
    """這一列要不要上課前通知：回傳提前幾分鐘，或 None。舊資料沒有 notify 欄也當 auto。"""
    f = x.get("notify", "auto")
    if f is None:
        return None
    if f == "default":
        return class_lead_default()
    if f == "auto":
        return class_lead_default() if _is_class(x.get("what")) else None
    try:
        return int(f)
    except (TypeError, ValueError):
        return None


CLASS_LINES = [
    "{o}，再{m}分鐘就要{t}了，快去。",
    "喂，{t}快開始了，還有{m}分鐘，別遲到。",
    "{m}分鐘後{t}，東西收一收出發。",
    "要{t}了喔，{m}分鐘。不准遲到。",
]


# ---------- 解析整份 Excel ----------
WEEKLY_KEYS = {"day": ("星期", "週幾", "周几", "weekday", "day"),
               "start": ("開始", "开始", "start", "從", "起"),
               "end": ("結束", "结束", "end", "到", "迄"),
               "what": ("在做什麼", "做什麼", "活動", "內容", "事情", "課", "activity", "title", "what"),
               "where": ("地點", "地点", "在哪", "where", "place"),
               "note": ("備註", "备注", "說明", "note", "notes"),
               "notify": ("提前通知", "通知", "notify")}
ONCE_KEYS = dict(WEEKLY_KEYS, date=("日期", "date", "哪天"), remind=("提醒", "remind"))


def _header_map(row, keys):
    hm = {}
    for i, cell in enumerate(row):
        t = _s(cell).lower()
        if not t:
            continue
        for k, words in keys.items():
            if k not in hm and any(w.lower() in t for w in words):
                hm[k] = i
                break
    return hm


def parse_xlsx(data, today=None):
    """回傳 (schedule_dict, warnings)。schedule_dict = {"weekly": [...], "once": [...]}；讀不了就丟 ValueError。"""
    try:
        import openpyxl
    except ImportError:
        raise ValueError("伺服器還沒裝 openpyxl（requirements.txt 要加 openpyxl，再重新部署）")
    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    except Exception:
        raise ValueError("這不是 Excel（.xlsx）檔，或檔案壞了。舊的 .xls 請另存成 .xlsx 再傳")
    today = today or now_tw().date()
    weekly, once, warns = [], [], []
    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True, max_row=MAX_ROWS + 10))
        hdr_i, kind, hm = None, None, {}
        for i, r in enumerate(rows[:8]):
            joined = " ".join(_s(c) for c in (r or []))
            if "日期" in joined or re.search(r"\bdate\b", joined, re.I):
                hdr_i, kind, hm = i, "once", _header_map(r, ONCE_KEYS)
                break
            if "星期" in joined or "週幾" in joined or re.search(r"\bweekday\b", joined, re.I):
                hdr_i, kind, hm = i, "weekly", _header_map(r, WEEKLY_KEYS)
                break
        if kind is None or "what" not in hm or "start" not in hm:
            continue                                   # 說明頁之類的，跳過

        def cell(r, k):
            i = hm.get(k)
            return r[i] if i is not None and i < len(r) else None

        for n, r in enumerate(rows[hdr_i + 1:], hdr_i + 2):
            if not r or all(_s(c) == "" for c in r):
                continue
            what = _s(cell(r, "what"))[:60]
            if not what:
                continue
            where = _s(cell(r, "where"))[:40]
            note = _s(cell(r, "note"))[:80]
            start = parse_time(cell(r, "start"))
            end = parse_time(cell(r, "end"))
            raw_start = _s(cell(r, "start"))
            if start is None:
                if raw_start:
                    warns.append("「%s」第 %d 列：開始時間「%s」看不懂，跳過" % (ws.title, n, raw_start))
                else:
                    warns.append("「%s」第 %d 列：%s 沒寫開始時間，跳過" % (ws.title, n, what))
                continue
            if end is not None and end == start:
                end = None
            if kind == "weekly":
                days = parse_days(cell(r, "day"))
                if not days:
                    warns.append("「%s」第 %d 列：星期「%s」看不懂，跳過" % (ws.title, n, _s(cell(r, "day"))))
                    continue
                weekly.append({"days": sorted(days), "start": start, "end": end, "what": what,
                               "where": where, "note": note, "notify": _notify_flag(cell(r, "notify"))})
            else:
                d = parse_date(cell(r, "date"), today)
                if d is None:
                    warns.append("「%s」第 %d 列：日期「%s」看不懂，跳過" % (ws.title, n, _s(cell(r, "date"))))
                    continue
                once.append({"date": d.isoformat(), "start": start, "end": end, "what": what,
                             "where": where, "note": note, "remind": _reminder_flag(cell(r, "remind"))})
    try:
        wb.close()
    except Exception:
        pass
    weekly = weekly[:MAX_ROWS]
    once = sorted(once, key=lambda x: (x["date"], x["start"]))[:MAX_ROWS]
    if not weekly and not once:
        raise ValueError("讀不到任何一列。請用範本：第一列是標題（星期／日期、開始、結束、在做什麼），下面一列一件事")
    return {"weekly": weekly, "once": once}, warns[:20]


# ---------- 範本 ----------
def build_template():
    """產生範本 .xlsx（bytes）：說明／每週固定／單次計畫 三頁，含範例。"""
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = openpyxl.Workbook()
    head_fill = PatternFill("solid", fgColor="1F4E79")
    head_font = Font(bold=True, color="FFFFFF", size=12)
    ex_font = Font(color="1F1F1F")

    ws = wb.active
    ws.title = "說明"
    lines = [
        (f"📋 {_PN}的日程表（填好上傳，她就知道你平常在幹嘛）", True),
        ("", False),
        ("1. 「每週固定」：每週都一樣的事，例如課表、補習、社團、打工、睡覺時間。", False),
        ("   星期可以寫：一、週三、星期五、一~五、一,三,五、六日、平日、週末、每天。", False),
        ("   跨過半夜的（例如睡覺 23:30 → 07:00）直接照寫就好。", False),
        ("2. 「單次計畫」：某一天才有的事，例如考試、聚餐、看醫生、出去玩。", False),
        ("   日期寫 2026/12/25 或 12/25 都可以。", False),
        ("   「提醒我」那格：空白＝不提醒；寫「是」＝時間到提醒；寫數字＝提前幾分鐘提醒（例如 30）。", False),
        ("   有寫提醒的會自動放進 📅 行事曆，沒寫的她只是知道，不會吵你。", False),
        ("3. 「每週固定」最後一欄「提前通知」：空白＝名字有「課」的（上課、數學課…）開始前 10 分鐘叫你去上課；", False),
        ("   寫數字＝提前幾分鐘通知（例如補習寫 15）；寫「否」＝這件不要通知。每堂只通知一次，不會一直催。", False),
        ("4. 時間寫 8:10、08:10、下午3點、15:30 都可以。結束時間不知道可以空著。", False),
        ("5. 範例那幾列是示範，改成你自己的（或整列刪掉）。標題那一列不要改、不要刪。", False),
        ("6. 上傳：手機右上 📅 → 最下面「📋 我的日程」→ 上傳；或直接把檔案丟到 Discord 聊天頻道。", False),
        ("   重新上傳＝整份換掉（不會疊加）。不想讓她知道了就按「清除」，或 Discord 打 !清除日程。", False),
        ("7. 她只會在聊天時自然提到（例如「你不是在上課嗎」），不會把整張表念給你聽。", False),
        ("", False),
        ("檔案要存成 .xlsx（Excel、Google 試算表下載成 .xlsx、Numbers 匯出成 Excel 都可以）。", False),
    ]
    for i, (t, bold) in enumerate(lines, 1):
        c = ws.cell(row=i, column=1, value=t)
        c.font = Font(bold=bold, size=14 if bold else 12)
    ws.column_dimensions["A"].width = 110

    def sheet(title, headers, widths, rows, notes_row=None):
        s = wb.create_sheet(title)
        for j, (h, w) in enumerate(zip(headers, widths), 1):
            c = s.cell(row=1, column=j, value=h)
            c.fill, c.font = head_fill, head_font
            c.alignment = Alignment(horizontal="center", vertical="center")
            s.column_dimensions[c.column_letter].width = w
        s.row_dimensions[1].height = 24
        s.freeze_panes = "A2"
        for i, r in enumerate(rows, 2):
            for j, v in enumerate(r, 1):
                c = s.cell(row=i, column=j, value=v)
                c.font = ex_font
                if j <= 3:
                    c.alignment = Alignment(horizontal="center")
                if isinstance(v, dtime):
                    c.number_format = "hh:mm"
                elif isinstance(v, date):
                    c.number_format = "yyyy/mm/dd"
        for col in range(2, 4):                        # 開始、結束欄：空白列也套時間格式
            for i in range(len(rows) + 2, 200):
                s.cell(row=i, column=col).number_format = "hh:mm"
        return s

    t = lambda h, m=0: dtime(h, m)
    weekly_rows = [
        ("一~五", t(7, 30), t(8, 0), "出門上學", "", ""),
        ("一~五", t(8, 10), t(12, 0), "上課", "學校", ""),
        ("一~五", t(12, 0), t(13, 0), "午餐＋午休", "學校", ""),
        ("一~五", t(13, 10), t(17, 0), "上課", "學校", "週三下午是社團"),
        ("二,四", t(18, 30), t(21, 0), "補習", "補習班", "數學"),
        ("六", t(10, 0), t(12, 0), "打球", "公園", "看天氣"),
        ("每天", t(23, 30), t(7, 0), "睡覺", "家裡", "叫我早點睡"),
    ]
    weekly_rows = [r + (n,) for r, n in zip(weekly_rows, ("", "", "", "", 15, "", ""))]
    s = sheet("每週固定", ["星期", "開始", "結束", "在做什麼", "地點", "備註", "提前通知"],
              [12, 10, 10, 26, 16, 30, 12], weekly_rows)
    dv3 = DataValidation(type="list", allow_blank=True, showErrorMessage=False, formula1='"5,10,15,20,30,否"')
    s.add_data_validation(dv3)
    dv3.add("G2:G200")
    dv = DataValidation(type="list", allow_blank=True, showErrorMessage=False,
                        formula1='"一,二,三,四,五,六,日,一~五,六日,每天"')
    s.add_data_validation(dv)
    dv.add("A2:A200")

    today = now_tw().date()
    once_rows = [
        (today + timedelta(days=3), t(10, 0), t(12, 0), "期末考 數學", "學校", "前一天要複習", 60),
        (today + timedelta(days=6), t(18, 0), None, "跟朋友吃飯", "火鍋店", "", "是"),
        (today + timedelta(days=10), t(14, 30), t(15, 30), "看牙醫", "牙醫診所", "", ""),
    ]
    s = sheet("單次計畫", ["日期", "開始", "結束", "在做什麼", "地點", "備註", "提醒我"],
              [14, 10, 10, 26, 16, 30, 12], once_rows)
    for i in range(len(once_rows) + 2, 200):
        s.cell(row=i, column=1).number_format = "yyyy/mm/dd"
    dv2 = DataValidation(type="list", allow_blank=True, showErrorMessage=False, formula1='"是,10,30,60,1440"')
    s.add_data_validation(dv2)
    dv2.add("G2:G200")
    wb.active = 1
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------- 主體 ----------
def _days_text(days):
    days = sorted(days)
    if days == list(range(7)):
        return "每天"
    if days == [0, 1, 2, 3, 4]:
        return "週一到五"
    if days == [5, 6]:
        return "週末"
    return "週" + "".join(WEEK[d] for d in days)


def _span(x):
    return x["start"] + ("–" + x["end"] if x.get("end") else "")


def _label(x):
    return x["what"] + ("（%s）" % x["where"] if x.get("where") else "")


class Schedule:
    """service.schedule = Schedule(service, memory, ready, owner_name, channel_id)"""

    def __init__(self, service, memory, ready, owner_name=f"{_PU}", channel_id=None):
        self.service = service
        self.channel_id = channel_id
        self.memory = memory
        self.ready = ready
        self.owner_name = owner_name
        self.on = _on(os.getenv("SCHEDULE", "1") or "1")
        self.class_on = _on(os.getenv("SCHEDULE_CLASS", "1") or "1")
        self.deliver = None            # bot.py 接上：async deliver(text) → 傳到 Discord

    # ---------- 存取 ----------
    def data(self):
        try:
            v = json.loads(self.memory.kv_get(KV, "") or "null")
            return v if isinstance(v, dict) else None
        except Exception:
            return None

    def _save(self, v):
        self.memory.kv_set(KV, json.dumps(v, ensure_ascii=False, separators=(",", ":")) if v else "")

    # ---------- 上傳／清除 ----------
    def upload(self, raw, filename="日程.xlsx"):
        """回傳 (ok, 訊息, 摘要dict)。整份取代舊的。"""
        if not raw:
            return False, "檔案是空的", None
        if len(raw) > 5 * 1024 * 1024:
            return False, "檔案太大了（超過 5MB），日程表不會這麼大吧？", None
        try:
            sched, warns = parse_xlsx(raw)
        except ValueError as e:
            return False, str(e), None
        removed = self._clear_reminders()
        added = self._add_reminders(sched["once"])
        sched.update(filename=str(filename or "")[:80], uploaded=time.time(), warnings=warns,
                     reminder_ids=added)
        self._save(sched)
        msg = "讀到每週固定 %d 件、單次計畫 %d 件" % (len(sched["weekly"]), len(sched["once"]))
        if added:
            msg += "，幫你加了 %d 個提醒到 📅 行事曆" % len(added)
        if removed:
            msg += "（舊日程加的 %d 個還沒到的提醒已收掉）" % removed
        if warns:
            msg += "。有 %d 列看不懂被跳過" % len(warns)
        return True, msg, self.snapshot()

    def clear(self):
        removed = self._clear_reminders()
        self._save(None)
        return "日程清掉了" + ("，順便收掉 %d 個它加的提醒" % removed if removed else "")

    def _rem(self):
        return getattr(self.service, "reminders", None)

    def _add_reminders(self, once):
        rem = self._rem()
        if rem is None or not getattr(rem, "on", False):
            return []
        try:
            cap = max(0, int(os.getenv("SCHEDULE_REMIND_MAX", "20") or 20))
        except ValueError:
            cap = 20
        now = now_tw()
        ids = []
        for x in once:
            if x.get("remind") is None or len(ids) >= cap:
                continue
            due = datetime.strptime(x["date"] + " " + x["start"], "%Y-%m-%d %H:%M").replace(tzinfo=TW)
            if due <= now:
                continue                                   # 過去的不加，不然會一上傳就被催
            note = "（日程表）" + " ".join(p for p in (x.get("where"), x.get("note")) if p)
            try:
                item, _ = rem.add(x["what"], due, note=note, lead=x["remind"], source="schedule")
            except Exception as e:
                print(f"[日程] 加提醒失敗：{str(e)[:100]}")
                item = None
            if item:
                ids.append(item["id"])
        return ids

    def _clear_reminders(self):
        """收掉上一份日程加的、還沒提醒過的提醒（已經提醒過或你改過的就留著）。"""
        rem = self._rem()
        old = self.data() or {}
        ids = set(old.get("reminder_ids") or [])
        if rem is None or not ids:
            return 0
        try:
            items = rem.items()
            n = 0
            for x in items:
                if (x.get("id") in ids and x.get("source") == "schedule" and x.get("status") == "open"
                        and not x.get("nags")):
                    x["status"] = "deleted"
                    x["prev_status"] = "open"
                    x["closed_at"] = time.time()
                    n += 1
            if n:
                rem._save(items)
            return n
        except Exception as e:
            print(f"[日程] 收提醒失敗：{str(e)[:100]}")
            return 0

    # ---------- 算「現在／今天／接下來」 ----------
    def _day_items(self, d, sched):
        """某一天的所有事（每週固定＋單次），依開始時間排。單次計畫標 once=True。"""
        out = []
        for x in sched.get("weekly", []):
            if d.weekday() in x["days"]:
                out.append(dict(x, once=False))
        for x in sched.get("once", []):
            if x["date"] == d.isoformat():
                out.append(dict(x, once=True))
        out.sort(key=lambda x: (x["start"], not x["once"]))
        return out

    def _windows(self, d, sched):
        """(開始datetime, 結束datetime或None, item)；跨夜的結束算到隔天。"""
        out = []
        for x in self._day_items(d, sched):
            s = datetime.combine(d, dtime(*map(int, x["start"].split(":"))), tzinfo=TW)
            e = None
            if x.get("end"):
                e = datetime.combine(d, dtime(*map(int, x["end"].split(":"))), tzinfo=TW)
                if e <= s:
                    e += timedelta(days=1)
            out.append((s, e, x))
        return out

    def status(self, now=None):
        """回傳 dict：now（正在做的，可能多件）、next（今天接下來）、upcoming（之後的單次計畫）。"""
        now = now or now_tw()
        sched = self.data()
        if not sched:
            return None
        cur, nxt = [], []
        today = now.date()
        wins = self._windows(today - timedelta(days=1), sched) + self._windows(today, sched)
        # 沒寫結束時間的：算到下一件開始（最多 2 小時）
        wins.sort(key=lambda w: w[0])
        for i, (s, e, x) in enumerate(wins):
            if e is None:
                later = [w[0] for w in wins[i + 1:] if w[0] > s]
                e = min([s + timedelta(hours=2)] + later)
            if s <= now < e:
                cur.append((s, e, x))
            elif s > now and s.date() == today:
                nxt.append((s, e, x))
        # 單次計畫蓋過同時段的每週固定（例如那天考試，就不是一般上課）
        if any(w[2]["once"] for w in cur):
            cur = [w for w in cur if w[2]["once"]]
        upcoming = []
        for x in sched.get("once", []):
            d = date.fromisoformat(x["date"])
            if today < d <= today + timedelta(days=7):
                upcoming.append(x)
        tomorrow = self._day_items(today + timedelta(days=1), sched)
        return {"now": cur, "next": nxt, "upcoming": upcoming[:4], "tomorrow": tomorrow}

    def prompt_text(self):
        if not self.on or not self.ready():
            return ""
        now = now_tw()
        st = self.status(now)
        if not st:
            return ""
        o = self.owner_name
        parts = []
        if st["now"]:
            parts.append("現在 %s 照日程他應該在：%s" % (
                now.strftime("%H:%M"),
                "、".join("%s（%s–%s）%s" % (_label(x), s.strftime("%H:%M"), e.strftime("%H:%M"),
                                              "，備註：" + x["note"] if x.get("note") else "")
                         for s, e, x in st["now"][:2])))
        else:
            parts.append("現在 %s 日程上沒排事（空檔）" % now.strftime("%H:%M"))
        if st["next"]:
            parts.append("今天接下來：" + "、".join("%s %s" % (s.strftime("%H:%M"), _label(x))
                                                 for s, e, x in st["next"][:4]))
        elif now.hour >= 17 and st["tomorrow"]:
            tmr = [y for y in st["tomorrow"] if "睡" not in y["what"]][:3]
            if tmr:
                parts.append("明天：" + "、".join("%s %s" % (x["start"], _label(x)) for x in tmr))
        if st["upcoming"]:
            today = now.date()
            parts.append("最近的計畫：" + "、".join(
                "%s %s %s" % (self._rel_day(date.fromisoformat(x["date"]), today), x["start"], _label(x))
                for x in st["upcoming"]))
        return ("【%s的日程（他自己上傳的課表／作息／計畫）】%s。"
                "這是他平常的安排，不一定每次都照做。聊天時可以自然帶到（例如他該在上課卻在跟妳聊天、"
                "快到補習時間了、最近有考試），但不要每句都提、不要把行程表念出來；他說今天不一樣就以他說的為準。"
                % (o, "；".join(parts)))

    @staticmethod
    def _rel_day(d, today):
        n = (d - today).days
        if n == 1:
            return "明天"
        if n == 2:
            return "後天"
        return "%d/%d（%s）" % (d.month, d.day, WEEK[d.weekday()])

    # ---------- 上課前通知（每分鐘由 bot.py 的 reminder_loop 呼叫） ----------
    def _class_due(self, now):
        sched = self.data()
        if not sched:
            return []
        out = []
        for x in sched.get("weekly", []):
            if now.weekday() not in x["days"]:
                continue
            lead = notify_lead(x)
            if not lead:
                continue
            s = datetime.combine(now.date(), dtime(*map(int, x["start"].split(":"))), tzinfo=TW)
            if s - timedelta(minutes=lead) <= now < s:
                out.append((x, s, lead))
        # 那天有單次計畫蓋過（例如考試、請假）就不叫
        once_today = [o for o in sched.get("once", []) if o["date"] == now.date().isoformat()]
        if once_today:
            def covered(s):
                for o in once_today:
                    a = datetime.combine(now.date(), dtime(*map(int, o["start"].split(":"))), tzinfo=TW)
                    b = (datetime.combine(now.date(), dtime(*map(int, o["end"].split(":"))), tzinfo=TW)
                         if o.get("end") else a + timedelta(hours=1))
                    if a <= s < b:
                        return True
                return False
            out = [w for w in out if not covered(w[1])]
        return out

    async def _class_line(self, x, mins):
        o, t = self.owner_name, x["what"]
        where = x.get("where") or ""
        if _on(os.getenv("SCHEDULE_CLASS_AI", "1") or "1") and getattr(self.service, "quick", None):
            prompt = ("（這是系統通知，不是%s打的字）照%s的日程，再 %d 分鐘就要開始「%s」%s%s。"
                      "用妳自己的個性跟他說一句話叫他準備去，一定要講到「%s」和還有幾分鐘。"
                      "25 個字以內，只寫說出口的話，不要括號、不要動作描寫、不要表情符號。"
                      % (o, o, mins, t, "（在%s）" % where if where else "",
                         "，備註：" + x["note"] if x.get("note") else "", t))
            try:
                import asyncio
                line = await asyncio.wait_for(self.service.quick(prompt, max_tokens=80, include_events=False), 25)
                line = (line or "").strip().strip("「」\"").split("\n")[0][:70]
                if line:
                    return line
            except Exception as e:
                print("[日程] 上課通知 AI 台詞失敗，改用台詞表：%s" % str(e)[:80])
        import random
        return random.choice(CLASS_LINES).format(o=o, t=t, m=mins)

    async def tick(self):
        """時間到「上課前 N 分鐘」就通知一次（網頁跳出來＋Discord）。同一堂只講一次，不會催。"""
        if not (self.on and self.class_on) or not self.ready():
            return
        now = now_tw()
        due = self._class_due(now)
        if not due:
            return
        try:
            sent = json.loads(self.memory.kv_get(KV_SENT, "") or "[]")
        except Exception:
            sent = []
        due = [w for w in due if "%s|%s|%s" % (now.date().isoformat(), w[0]["start"], w[0]["what"]) not in sent]
        if not due:
            return
        for x, s, lead in due:                      # 先記下來，就算後面傳失敗也不會每分鐘重傳
            sent.append("%s|%s|%s" % (now.date().isoformat(), x["start"], x["what"]))
        self.memory.kv_set(KV_SENT, json.dumps(sent[-60:], ensure_ascii=False))
        x, s, lead = due[0]
        mins = max(1, int(round((s - now).total_seconds() / 60)))
        text = await self._class_line(x, mins)
        if len(due) > 1:
            text += "（還有：%s）" % "、".join(w[0]["what"] for w in due[1:])
        alerts = self._alerts()
        alerts.append({"at": time.time(), "line": text, "what": x["what"], "start": x["start"]})
        self.memory.kv_set(KV_ALERTS, json.dumps(alerts[-10:], ensure_ascii=False))
        try:
            self.memory.add_message(self.channel_id, "assistant",
                "%s\n[你照日程提醒%s %s 要%s]" % (text, self.owner_name, x["start"], x["what"]))
        except Exception as e:
            print("[日程] 寫聊天紀錄失敗：%s" % str(e)[:100])
        if self.deliver is not None:
            try:
                await self.deliver(text)
            except Exception as e:
                print("[日程] 傳到 Discord 失敗：%s" % str(e)[:120])
        print("[日程] 上課通知：%s" % text[:60])

    def _alerts(self):
        try:
            v = json.loads(self.memory.kv_get(KV_ALERTS, "") or "[]")
            return v if isinstance(v, list) else []
        except Exception:
            return []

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
                print(f"[日程] 組提示失敗：{str(e)[:100]}")
                extra = ""
            return base + ("\n\n" + extra if extra else "")
        svc._system = _system

    # ---------- 給面板／Discord ----------
    def snapshot(self):
        sched = self.data()
        if not sched:
            return {"has": False}
        now = now_tw()
        st = self.status(now) or {}
        weekly = [{"days": _days_text(x["days"]), "time": _span(x), "what": x["what"], "where": x.get("where", ""),
                   "note": x.get("note", ""), "notify": notify_lead(x) if self.class_on else None}
                  for x in sched.get("weekly", [])]
        today = now.date()
        once = [{"date": x["date"], "day": self._rel_day(date.fromisoformat(x["date"]), today)
                 if date.fromisoformat(x["date"]) != today else "今天",
                 "time": _span(x), "what": x["what"], "where": x.get("where", ""), "note": x.get("note", ""),
                 "remind": x.get("remind"), "past": x["date"] < today.isoformat()}
                for x in sched.get("once", [])]
        return {
            "has": True, "filename": sched.get("filename", ""),
            "uploaded": datetime.fromtimestamp(sched.get("uploaded", 0), TW).strftime("%m/%d %H:%M"),
            "warnings": sched.get("warnings", []), "weekly": weekly, "once": once,
            "now": ["%s（%s–%s）" % (_label(x), s.strftime("%H:%M"), e.strftime("%H:%M")) for s, e, x in st.get("now", [])],
            "next": ["%s %s" % (s.strftime("%H:%M"), _label(x)) for s, e, x in st.get("next", [])][:5],
            "reminders": len(sched.get("reminder_ids") or []),
            "alerts": self._alerts()[-3:], "server_time": time.time(),
        }

    def summary_text(self):
        snap = self.snapshot()
        if not snap.get("has"):
            return ("還沒有日程。打 `!日程範本` 拿 Excel 範本，填好直接把檔案丟進來就好。")
        out = ["📋 日程（%s 上傳，%s）" % (snap["uploaded"], snap["filename"] or "Excel")]
        out.append("現在：" + ("、".join(snap["now"]) if snap["now"] else "空檔"))
        if snap["next"]:
            out.append("今天接下來：" + "、".join(snap["next"]))
        out.append("每週固定 %d 件、單次計畫 %d 件" % (len(snap["weekly"]), len(snap["once"])))
        fut = [x for x in snap["once"] if not x["past"]][:5]
        for x in fut:
            out.append("・%s %s %s%s" % (x["day"], x["time"], x["what"], " ⏰" if x["remind"] is not None else ""))
        out.append("\n重新丟一份＝整份換掉；`!清除日程` 清掉。")
        return "\n".join(out)

    async def handle_discord(self, message, content, owner_id=None):
        """Discord：丟 .xlsx、!日程、!日程範本、!清除日程。處理了就回 True。"""
        if not self.on:
            return False
        t = (content or "").strip()
        xlsx = [a for a in (message.attachments or []) if a.filename.lower().endswith((".xlsx", ".xlsm"))]
        is_cmd = re.match(r"^[!！](日程|清除日程|日程範本|日程范本)\s*$", t)
        if not xlsx and not is_cmd:
            return False
        if owner_id and message.author.id != owner_id:
            return bool(is_cmd)                        # 別人丟的 Excel 不理、指令也不給用
        if not self.ready():
            await message.reply("我還在醒來，等 30 秒再傳一次。", mention_author=False)
            return True
        if xlsx:
            att = xlsx[0]
            try:
                raw = await att.read()
            except Exception as e:
                await message.reply("檔案下載失敗，再傳一次：%s" % str(e)[:80], mention_author=False)
                return True
            ok, msg, snap = self.upload(raw, att.filename)
            if not ok:
                await message.reply("讀不了這份日程：" + msg, mention_author=False)
                return True
            reply = "收到你的日程了。" + msg + "。\n" + self.summary_text().split("\n每週")[0]
            warns = (snap or {}).get("warnings") or []
            if warns:
                reply += "\n跳過的：\n" + "\n".join("・" + w for w in warns[:6])
            await message.reply(reply[:1900], mention_author=False)
            return True
        cmd = is_cmd.group(1)
        if cmd == "日程":
            await message.reply(self.summary_text()[:1900], mention_author=False)
        elif cmd == "清除日程":
            await message.reply(self.clear() + "。我就當作不知道你平常在幹嘛了。", mention_author=False)
        else:
            import discord
            f = discord.File(io.BytesIO(build_template()), filename=f"{_PN}_日程範本.xlsx")
            await message.reply("範本給你。照「說明」那頁填，填好直接把檔案丟回來。", file=f, mention_author=False)
        return True


# ---------- HTTP 入口 ----------
def register(app, sch):
    """GET/POST/DELETE /api/schedule（手機）、GET /api/schedule/template（下載範本）、GET /pet/schedule（桌面）。"""
    from aiohttp import web
    web_token = os.getenv("WEB_ACCESS_TOKEN", "").strip()
    pet_token = os.getenv("PET_API_TOKEN", "").strip()

    def _tok(request):
        a = request.headers.get("Authorization", "")
        if a.lower().startswith("bearer "):
            return a[7:].strip()
        return (request.headers.get("X-Token") or request.cookies.get("whale_auth") or "").strip()

    def ok(request):
        t = _tok(request).encode()
        return ((len(web_token) >= 16 and hmac.compare_digest(t, web_token.encode())) or
                (len(pet_token) >= 16 and hmac.compare_digest(t, pet_token.encode())))

    def guard(request):
        if not ok(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not sch.on:
            return web.json_response({"error": "日程功能關著（SCHEDULE=0）"}, status=503)
        if not sch.ready():
            return web.json_response({"error": "還在醒來，等 10～30 秒"}, status=503)
        return None

    async def get_s(request):
        return guard(request) or web.json_response(sch.snapshot())

    async def post_s(request):
        bad = guard(request)
        if bad:
            return bad
        ctype = request.content_type or ""
        name = "日程.xlsx"
        if ctype.startswith("multipart/"):
            raw = b""
            reader = await request.multipart()
            async for part in reader:
                if part.filename:
                    name = part.filename
                    raw = await part.read(decode=False)
                    break
        else:
            raw = await request.read()
            try:
                from urllib.parse import unquote
                name = unquote(request.headers.get("X-Filename", "") or name)
            except Exception:
                pass
        good, msg, snap = sch.upload(raw, name)
        if not good:
            return web.json_response({"error": msg}, status=400)
        return web.json_response({"ok": True, "message": msg, **(snap or {})})

    async def del_s(request):
        bad = guard(request)
        if bad:
            return bad
        return web.json_response({"ok": True, "message": sch.clear(), "has": False})

    async def template(request):
        if not ok(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        return web.Response(
            body=build_template(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": "attachment; filename=\"schedule.xlsx\"; "
                                            "filename*=UTF-8''%E8%94%9A_%E6%97%A5%E7%A8%8B%E7%AF%84%E6%9C%AC.xlsx",
                     "Cache-Control": "no-store"})

    app.router.add_get("/api/schedule", get_s)
    app.router.add_post("/api/schedule", post_s)
    app.router.add_delete("/api/schedule", del_s)
    app.router.add_get("/api/schedule/template", template)
    app.router.add_get("/pet/schedule", get_s)
    print("日程上傳入口已啟用：/api/schedule、/api/schedule/template")
