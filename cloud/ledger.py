"""
📒 理財小本本：跟她說「今天花了 120 吃飯」她就幫你記帳，月初傳一張上個月的小統計。

  * 聊天時（Discord、手機網頁都可以）講到花錢／收入，規則判斷（不花 AI）直接記下來，
    她那一句回話會順口確認「記好了」，不會多問一次 AI。
  * 「昨天買衣服 890」「午餐 85」「搭計程車花了兩百五」「領薪水 32000」都認得；
    「剛剛那筆記錯了」「刪掉上一筆」會刪掉最後一筆。
  * 問她「這個月花了多少」「今天花多少」，她會照帳本回答。
  * 每月 1 號早上 10 點後，她會在 Discord 私訊＋手機傳上個月的月報（總額、分類、跟前一個月比、她的語氣講一兩句，
    一個月只花一次 AI），並附一份那個月的帳本 Excel。Render 那天在睡覺／剛部署的話，10 號前醒來都會補傳。
  * 聊天說「把這個月的帳本給我」「上個月記帳檔案」，她會把 Excel 私訊給你（不多花 AI）。
  * 手機 ☰ →「理財小本本」：每月總額、分類長條、逐筆明細、手動新增／刪除、⬇️ 下載 Excel、📨 傳月報到 Discord。

Render 環境變數（都可以不加）：
  LEDGER=0          整個關掉
  LEDGER_MONTHLY=0  月初不要主動傳統計
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import asyncio
import io
import re
import sys
import time
import uuid
from datetime import date, datetime, timedelta

from ks_common import Store, env_on, now, start_loop, web_ok

KV_ITEMS = "ledger_items"
KV_SENT = "ledger_month_sent"

CATS = [
    # (分類, emoji, 關鍵字)
    ("飲食", "🍚", r"吃|飯|餐|早餐|午餐|晚餐|宵夜|飲料|咖啡|奶茶|手搖|零食|便當|麵|火鍋|燒烤|麥當勞|肯德基|超商|點心|甜點|水果|外送|雞排|鹹酥雞|滷味|早午餐|拉麵|壽司|牛排|披薩"),
    ("交通", "🚌", r"車|捷運|公車|加油|油錢|高鐵|台鐵|火車|計程車|uber|Uber|機票|停車|悠遊卡|一卡通|客運|機車|單車|YouBike|ubike"),
    ("娛樂", "🎮", r"電影|遊戲|課金|儲值|唱歌|KTV|ktv|演唱會|門票|Steam|steam|switch|Switch|抽卡|轉蛋|娃娃機|桌遊|網咖|訂閱|Netflix|netflix"),
    ("購物", "🛍️", r"衣服|褲子|鞋|包包|網購|蝦皮|淘寶|momo|飾品|化妝|保養|耳機|手機殼|周邊|模型|公仔|3C|電腦"),
    ("生活", "🏠", r"房租|水費|電費|水電|瓦斯|電話費|網路費|月租|日用|衛生紙|洗髮|洗衣|剪頭髮|理髮|生活用品|家用"),
    ("學習", "📚", r"書|課本|補習|學費|講義|文具|筆|課程|考試費|報名費|影印"),
    ("醫療", "💊", r"看醫生|掛號|藥|診所|醫院|牙醫|健保"),
    ("人情", "🎁", r"禮物|紅包|請客|請他|請她|份子|生日|送給"),
]
CAT_EMOJI = {c: e for c, e, _ in CATS}
CAT_EMOJI.update({"收入": "💰", "其他": "📦"})
CAT_NAMES = [c for c, _, _ in CATS] + ["其他"]

_CN_D = {"零": 0, "〇": 0, "一": 1, "二": 2, "兩": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}
_CN_U = {"十": 10, "百": 100, "千": 1000}
_CN = "零〇一二兩两三四五六七八九十百千萬万"

_OUT = r"花了|花掉|花|買了|買|付了|付|繳了|繳|刷了|刷卡|記帳|記一筆|支出|請客|課金|儲值|訂了|點了|叫了外送"
_IN = r"賺了|賺|收入|領了|領到|薪水|零用錢|收到|入帳|中獎|獎金|打工費"
_NOT_MONEY = r"\s*(?:分(?!錢)|點|歲|公斤|斤|kg|次|個|天|小時|分鐘|秒|%|％|樓|號|頁|題|集|章|局|關|級|cm|公分|公里|km|度|杯|碗|份|件|張|本|顆|隻|台|部|年|月|週|周|人)"
_UNIT = r"元|塊錢|塊|块|圓|nt|NT|\$"
_DEL = re.compile(r"(?:刪掉|刪除|取消|撤回|不要記)(?:剛剛|剛才|上一|最後一|那)?(?:那)?筆|(?:剛剛|剛才|上一)筆?(?:那筆)?(?:記錯|不算|不要記|錯了)")
_FILE = re.compile(r"(?:帳本|記帳|小本本|花費|開銷|月報).{0,8}(?:檔案|檔|excel|Excel|EXCEL|xlsx|表格|報表|試算表|月報)"
                   r"|(?:傳|給|寄|發).{0,4}(?:帳本|記帳|月報|報表)|(?:帳本|月報|報表).{0,4}(?:給我|傳給我|寄給我|發給我|傳來)|^月報$")
_ASK = re.compile(r"(今天|昨天|這週|這禮拜|本週|這個月|本月|上個月|這月|最近)?.{0,6}(花了多少|花多少|共花|總共花|開銷多少|支出多少|花了幾|用了多少錢)|小本本|帳本|記帳本")


def cn_to_int(s):
    """一百二→120、兩百五→250、三千→3000、一萬二→12000、十五→15。看不懂回傳 None。"""
    s = s.replace("万", "萬")
    if not s or any(ch not in _CN for ch in s):
        return None
    total, section, num, last, zero = 0, 0, None, 1, False
    for ch in s:
        if ch in ("零", "〇") and num is None:
            zero = True
            continue
        if ch in _CN_D:
            num = _CN_D[ch] if num is None else num * 10 + _CN_D[ch]
        elif ch in _CN_U:
            section += (1 if num is None else num) * _CN_U[ch]
            num, last = None, _CN_U[ch]
        elif ch == "萬":
            total += (section + (num or 0)) * 10000
            section, num, last = 0, None, 10000
    if num is not None:
        section += num * (last // 10) if last >= 100 and num < 10 and not zero else num   # 一百二＝120、一百零五＝105
    v = total + section
    return v or None


def _amount(text):
    """找出金額（回傳 (數字, 開始, 結束)）。阿拉伯數字優先；中文數字要跟著「元／塊」或在「花了」後面。"""
    for m in re.finditer(r"(\d{1,3}(?:,\d{3})+|\d+(?:\.\d+)?)\s*(萬|千|k|K)?", text):
        tail = text[m.end():]
        if re.match(_NOT_MONEY, tail) and not re.match(r"\s*(?:" + _UNIT + ")", tail):
            continue
        head = text[max(0, m.start() - 1):m.start()]
        if head in (":", "：", "/") or re.match(r"\s*[:：/]\d", tail):          # 時間、日期
            continue
        v = float(m.group(1).replace(",", ""))
        unit = m.group(2)
        if unit == "萬":
            v *= 10000
        elif unit in ("千", "k", "K"):
            v *= 1000
        if 0 < v < 10_000_000:
            return int(round(v)), m.start(), m.end()
    for m in re.finditer("[%s]{1,8}" % _CN, text):
        tail = text[m.end():]
        before = text[max(0, m.start() - 3):m.start()]
        if re.match(r"\s*(?:" + _UNIT + ")", tail) or re.search(r"(?:花了|花掉|付了|繳了|花)$", before):
            v = cn_to_int(m.group(0))
            if v and v >= 1 and (v >= 10 or re.match(r"\s*(?:" + _UNIT + ")", tail)):
                return v, m.start(), m.end()
    return None


def _category(text, income):
    if income:
        return "收入"
    for c, _, pat in CATS:
        if re.search(pat, text):
            return c
    return "其他"


def _note(text, a, b):
    t = text[:a] + " " + text[b:]
    t = re.sub(r"今天|今日|昨天|昨日|前天|剛剛|剛才|我|有|總共|一共|大概|差不多|左右|的錢|然後|結果|又|也|就|還|啦|了|喔|哦|耶|欸|呢|吧|啊|呀|～|~|！|!|。|，|,|、", " ", t)
    t = re.sub(r"(?:" + _UNIT + ")", " ", t)
    t = re.sub(r"花了|花掉|花|買了|買|付了|付|繳了|繳|刷了|刷卡|記帳|記一筆|支出|訂了|點了|賺了|賺|收入|領了|領到|領|收到|入帳", " ", t)
    t = re.sub(r"\s+", " ", t).strip(" ：:-")
    return t[:30]


def parse(text):
    """一句話 → {"amt", "cat", "note", "kind", "days_ago"}；不是記帳回傳 None。不花 AI。"""
    t = str(text or "").strip()
    if not t or len(t) > 60 or "\n" in t:
        return None
    if re.search(r"提醒|鬧鐘|叫我|[?？]|嗎|多少|幾塊|幾元|要不要|好不好|如果|假如|想買|要買|打算|應該|會不會|值得|貴不貴|便宜嗎", t):
        return None
    got = _amount(t)
    if not got:
        return None
    amt, a, b = got
    income = bool(re.search(_IN, t))
    out = bool(re.search(_OUT, t))
    has_unit = bool(re.search(r"\d\s*(?:" + _UNIT + ")|(?:" + _UNIT + r")\s*\d|[%s](?:%s)" % (_CN, _UNIT), t))
    cat = _category(t, income)
    if not (income or out):
        # 「午餐 85」「咖啡65元」：沒有動詞，就要很短、而且看得出是什麼東西或有寫元
        short = re.fullmatch(r"\D{1,10}\s*[\d,.]+\s*(?:萬|千)?(?:%s)?" % _UNIT, t)
        if not ((cat != "其他" and (has_unit and len(t) <= 30 or short)) or (has_unit and len(t) <= 10)):
            return None
    days = 1 if re.search(r"昨天|昨日|昨晚", t) else 2 if "前天" in t else 0
    note = _note(t, a, b) or cat
    return {"amt": amt, "cat": cat, "note": note, "kind": "in" if income else "out", "days_ago": days}


def fmt(n):
    return "{:,}".format(int(n))


def _bot_main():
    """bot.py（用 python bot.py 跑起來的那個）：拿它的 Discord 機器人和 alert_owner，不用改 bot.py。"""
    for name in ("__main__", "bot"):
        m = sys.modules.get(name)
        if m is not None and hasattr(m, "alert_owner") and hasattr(m, "bot") and hasattr(m, "C"):
            return m
    return None


async def _send_file(channel_id, data, fname, caption=""):
    """Excel 檔：私訊給他；私訊不行就丟在聊天頻道。"""
    m = _bot_main()
    if m is None or not data:
        return False
    import discord
    try:
        if m.C.OWNER_ID:
            user = m.bot.get_user(m.C.OWNER_ID) or await m.bot.fetch_user(m.C.OWNER_ID)
            await user.send(caption[:1990] or None, file=discord.File(io.BytesIO(data), filename=fname))
            return True
    except Exception as e:
        print("[小本本] 私訊 Excel 失敗，改傳頻道：%s" % str(e)[:120])
    try:
        ch = await m.get_channel_safe(channel_id)
        if ch is not None:
            await ch.send(caption[:1990] or None, file=discord.File(io.BytesIO(data), filename=fname))
            return True
    except Exception as e:
        print("[小本本] 頻道傳 Excel 也失敗：%s" % str(e)[:120])
    return False


async def _deliver(service, memory, channel_id, text, data, fname):
    """月報：Discord 私訊（手機會跳）＋頻道留一則＋手機網頁跳出來＋寫進聊天紀錄；Excel 私訊。"""
    try:
        memory.add_message(channel_id, "assistant", text[:600])
    except Exception as e:
        print("[小本本] 寫聊天紀錄失敗：%s" % str(e)[:100])
    nudge = getattr(service, "nudge", None)
    try:
        if nudge is not None and hasattr(nudge, "_feed_add"):
            nudge._feed_add(text, "ledger_month")
    except Exception:
        pass
    m = _bot_main()
    try:
        if m is not None:
            await m.alert_owner(text, with_buttons=False, kind="chat")
        elif nudge is not None and getattr(nudge, "deliver", None):
            await nudge.deliver(text)
    except Exception as e:
        print("[小本本] 月報傳送失敗：%s" % str(e)[:120])
    return await _send_file(channel_id, data, fname) if data else False


def _ask_month(t):
    """「上個月」「11月」「這個月」→ YYYY-MM。"""
    n = now()
    cur = n.strftime("%Y-%m")
    if re.search(r"上個?月|上月", t):
        return Ledger.prev_month(cur)
    mm = re.search(r"(\d{1,2}|十一|十二|[一二三四五六七八九十])\s*月", t)
    if mm:
        v = mm.group(1)
        v = int(v) if v.isdigit() else cn_to_int(v)
        if v and 1 <= v <= 12:
            y = n.year if v <= n.month else n.year - 1
            return "%04d-%02d" % (y, v)
    return cur


class Ledger:
    """service.ledger = Ledger(service, memory, ready, channel_id, owner_name)"""

    def __init__(self, service, memory, ready, channel_id, owner_name=f"{_PU}"):
        self.service, self.memory, self.ready = service, memory, ready
        self.channel_id, self.owner = channel_id, owner_name
        self.on = env_on("LEDGER")
        self.monthly = env_on("LEDGER_MONTHLY")
        self.db = Store(memory)
        self._note = None          # 這一輪要給她看的「剛記好了」
        self._done = {}            # pending_id → 已處理（AI 失敗重試時不會記兩次）

    # ---------- 帳本 ----------
    def items(self):
        return self.db.get(KV_ITEMS, [])

    def add(self, amt, cat="其他", note="", kind="out", day=None, source="chat"):
        amt = int(amt)
        if amt <= 0 or amt >= 10_000_000:
            return None
        cat = cat if cat in CAT_EMOJI else "其他"
        day = day or now().strftime("%Y-%m-%d")
        x = {"id": uuid.uuid4().hex[:8], "day": day, "at": time.time(), "amt": amt, "cat": cat,
             "note": str(note or cat).strip()[:30], "kind": "in" if kind == "in" else "out", "src": source}
        items = self.items()
        items.append(x)
        self.db.set(KV_ITEMS, items[-3000:])
        return x

    def delete(self, ident=None):
        items = self.items()
        if not items:
            return None
        if ident:
            hit = next((x for x in items if x["id"] == ident), None)
        else:
            hit = max(items, key=lambda x: x.get("at", 0))
        if hit:
            items.remove(hit)
            self.db.set(KV_ITEMS, items)
        return hit

    def sums(self, start, end):
        """[start, end) 這段日期（YYYY-MM-DD 字串）的統計。"""
        rows = [x for x in self.items() if start <= x["day"] < end]
        out = [x for x in rows if x["kind"] == "out"]
        by = {}
        for x in out:
            by[x["cat"]] = by.get(x["cat"], 0) + x["amt"]
        days = {}
        for x in out:
            days[x["day"]] = days.get(x["day"], 0) + x["amt"]
        top_day = max(days.items(), key=lambda kv: kv[1]) if days else None
        return {"out": sum(x["amt"] for x in out), "in": sum(x["amt"] for x in rows if x["kind"] == "in"),
                "n": len(rows), "by": sorted(by.items(), key=lambda kv: -kv[1]), "top_day": top_day,
                "biggest": max(out, key=lambda x: x["amt"]) if out else None, "rows": rows}

    @staticmethod
    def month_range(ym):
        y, m = int(ym[:4]), int(ym[5:7])
        ny, nm = (y + 1, 1) if m == 12 else (y, m + 1)
        return "%04d-%02d-01" % (y, m), "%04d-%02d-01" % (ny, nm)

    @staticmethod
    def prev_month(ym):
        y, m = int(ym[:4]), int(ym[5:7])
        return "%04d-%02d" % ((y - 1, 12) if m == 1 else (y, m - 1))

    def month_stats(self, ym):
        """月報要的全部數字：這個月＋上個月、各分類跟上個月比。"""
        s = self.sums(*self.month_range(ym))
        pym = self.prev_month(ym)
        pst, pen = self.month_range(pym)
        st, en = self.month_range(ym)
        n = now()
        pmon = int(pym[5:7])
        s["partial"] = st <= n.strftime("%Y-%m-%d") < en
        if s["partial"]:                           # 這個月還沒過完：平均只算到今天，跟上個月「同一段日子」比
            ndays = n.day
            cut = min(pen, (date.fromisoformat(pst) + timedelta(days=ndays)).isoformat())
            p = self.sums(pst, cut)
            s["prev_label"] = "%d 月同期" % pmon
        else:
            ndays = (date.fromisoformat(en) - date.fromisoformat(st)).days
            p = self.sums(pst, pen)
            s["prev_label"] = "%d 月" % pmon
        s["prev_days"] = (date.fromisoformat(pen) - date.fromisoformat(pst)).days if not s["partial"] else ndays
        pby = dict(p["by"])
        s["prev"] = p
        s["prev_ym"] = pym
        s["days"] = ndays
        s["avg"] = round(s["out"] / max(1, ndays))
        s["cmp"] = [(c, v, pby.get(c, 0)) for c, v in s["by"]] + \
                   [(c, 0, v) for c, v in p["by"] if c not in dict(s["by"])]
        return s

    def today_out(self):
        d = now().strftime("%Y-%m-%d")
        return sum(x["amt"] for x in self.items() if x["day"] == d and x["kind"] == "out")

    def brief(self):
        """給她看的一行：今天／這週／這個月。"""
        n = now()
        d = n.strftime("%Y-%m-%d")
        ws = (n - timedelta(days=n.weekday())).strftime("%Y-%m-%d")
        ms = n.strftime("%Y-%m-01")
        m = self.sums(ms, "9999")
        lm_s, lm_e = self.month_range((n.replace(day=1) - timedelta(days=1)).strftime("%Y-%m"))
        lm = self.sums(lm_s, lm_e)
        s = "今天花 %s、這週 %s、這個月 %s 元" % (fmt(self.sums(d, "9999")["out"]), fmt(self.sums(ws, "9999")["out"]), fmt(m["out"]))
        if m["by"]:
            s += "（%s）" % "、".join("%s %s" % (c, fmt(v)) for c, v in m["by"][:4])
        if m["in"]:
            s += "，這個月收入 %s" % fmt(m["in"])
        if lm["out"]:
            s += "；上個月總共花 %s" % fmt(lm["out"])
        return s

    # ---------- 聊天 ----------
    def on_text(self, text):
        """回傳要附在系統提示的一段（記好了／刪掉了／帳本），不是記帳就 None。"""
        t = str(text or "").strip()
        who = self.owner
        if _DEL.search(t) and len(t) <= 20:
            x = self.delete()
            if not x:
                return None
            return ("【小本本】%s要你刪掉剛剛那筆，你已經刪了：%s %s 元（%s）。回話時簡單說刪掉了。現在%s。"
                    % (who, x["cat"], fmt(x["amt"]), x["note"], self.brief()))
        if _FILE.search(t) and len(t) <= 30:
            ym = _ask_month(t)
            s = self.sums(*self.month_range(ym))
            mon = int(ym[5:7])
            if not s["n"]:
                return "【小本本】%s想要 %d 月的帳本檔案，可是那個月一筆都沒記到，跟他說沒東西可以給。現在%s。" % (who, mon, self.brief())
            self._bg(self._send_month_file(ym))
            return ("【小本本】%s想要 %d 月的帳本檔案，你已經把 Excel（月報、明細、每天三頁）私訊給他了，"
                    "回話時說一聲傳了、可以順口講一句那個月花錢的感想，不要列數字清單。那個月總共花 %s 元。"
                    % (who, mon, fmt(s["out"])))
        p = parse(t)
        if p:
            day = (now() - timedelta(days=p["days_ago"])).strftime("%Y-%m-%d")
            x = self.add(p["amt"], p["cat"], p["note"], p["kind"], day)
            if not x:
                return None
            what = "%s收入 %s 元（%s）" % ("", fmt(x["amt"]), x["note"]) if x["kind"] == "in" else \
                "%s %s 元（%s）" % (x["cat"], fmt(x["amt"]), x["note"])
            when = {0: "", 1: "昨天的", 2: "前天的"}[p["days_ago"]]
            return ("【小本本】%s剛說的這筆你已經幫他記進理財小本本了：%s%s。現在%s。"
                    "回話時自然確認一下記好了（可以順口關心或小小吐槽花錢，例如吃太貴、又課金），一兩句就好，不要列清單、不要重複所有數字。"
                    "記錯的話他可以說「剛剛那筆記錯了」。"
                    % (who, when, what, self.brief()))
        if _ASK.search(t) and len(t) <= 30:
            return ("【小本本】%s在問花了多少錢，照帳本回答（只講他問的那段時間，數字要對，不要亂編）：%s。"
                    "沒記到的你不會知道，可以提醒他花錢時跟你說一聲。" % (who, self.brief()))
        return None

    def _bg(self, coro):
        try:
            t = asyncio.get_running_loop().create_task(coro)
            self._tasks = getattr(self, "_tasks", set())
            self._tasks.add(t)
            t.add_done_callback(self._tasks.discard)
        except RuntimeError:
            coro.close()

    async def _send_month_file(self, ym):
        await asyncio.sleep(2)           # 讓她那句回話先到
        data = self.export_xlsx(ym)
        if not await _send_file(self.channel_id, data, f"{_PN}的小本本_%s年%d月.xlsx" % (ym[:4], int(ym[5:7])),
                                "📎 %d 月的帳本" % int(ym[5:7])):
            print("[小本本] 帳本檔案沒傳出去（網頁 ☰ 理財小本本 可以下載）")

    def install(self):
        if not self.on:
            return
        svc = self.service
        orig_system, orig_answer = svc._system, svc.answer

        def _system(*a, **k):
            base = orig_system(*a, **k)
            return base + ("\n\n" + self._note if self._note else "")
        svc._system = _system

        async def answer(pending_id, *a, **k):
            note = None
            if self.ready():
                try:
                    if pending_id in self._done:
                        note = self._done[pending_id]
                    else:
                        row = self.memory.get_pending(pending_id)
                        if row is not None:
                            note = self.on_text(row["content"])
                            self._done[pending_id] = note
                            if len(self._done) > 50:
                                self._done.pop(next(iter(self._done)))
                except Exception as e:
                    print("[小本本] 判斷失敗：%s" % str(e)[:120])
            self._note = note
            try:
                return await orig_answer(pending_id, *a, **k)
            finally:
                self._note = None
        svc.answer = answer
        if self.monthly:
            start_loop(self.tick, 900, "小本本")

    # ---------- 月初月報 ----------
    async def tick(self):
        if not self.ready():
            return
        n = now()
        # 1 號 10 點後傳；Render 睡著／那幾天剛好在部署的話，10 號前醒來補傳
        if n.day > 10 or (n.day == 1 and n.hour < 10):
            return
        last = self.prev_month(n.strftime("%Y-%m"))
        if self.db.get(KV_SENT, "") >= last:
            return
        st, en = self.month_range(last)
        if not any(x["day"] < en for x in self.items()):
            self.db.set(KV_SENT, last)             # 那時還沒開始記帳：不用報
            return
        self.db.set(KV_SENT, last)                 # 先記起來，傳失敗也不會一直重傳洗版
        await self.send_report(last)

    async def send_report(self, ym, manual=False):
        """傳月報：一段話（Discord 私訊＋頻道＋手機）＋ Excel 檔（私訊）。回傳 (有沒有傳出檔案, 文字)。"""
        s = self.month_stats(ym)
        text = await self.month_text(ym, s, manual)
        data = self.export_xlsx(ym, s) if s["n"] else None
        fname = f"{_PN}的小本本_%s年%d月.xlsx" % (ym[:4], int(ym[5:7]))
        sent = await _deliver(self.service, self.memory, self.channel_id, text, data, fname)
        return sent, text

    async def month_text(self, ym, s, manual=False):
        mon = int(ym[5:7])
        pl = s["prev_label"]
        p = s["prev"]
        if not s["n"]:
            return "📒 %d 月的小本本一筆都沒有記到耶。這個月花錢記得跟我說，下個月才有東西報給你。" % mon
        lines = ["📒 %d 月記帳月報" % mon + ("（到 %d/%d 為止）" % (now().month, now().day)
                                         if ym == now().strftime("%Y-%m") else "")]
        t = "💸 總共花了 %s 元" % fmt(s["out"])
        if p["out"]:
            d = s["out"] - p["out"]
            t += "（比 %s%s %s，%+d%%）" % (pl, "多" if d >= 0 else "少", fmt(abs(d)), round(d * 100 / p["out"])) if d \
                else "（跟 %s一模一樣）" % pl
        lines.append(t)
        if s["in"]:
            lines.append("💰 收入 %s 元・結餘 %s 元" % (fmt(s["in"]), ("-" if s["in"] < s["out"] else "") + fmt(abs(s["in"] - s["out"]))))
        lines.append("🧾 記了 %d 筆，平均一天 %s 元" % (s["n"], fmt(s["avg"])))
        if s["cmp"]:
            parts = []
            for c, v, pv in [r for r in s["cmp"] if r[1]][:6]:
                x = "%s%s %s" % (CAT_EMOJI.get(c, ""), c, fmt(v))
                if p["out"] and v != pv:
                    x += "（%s%s）" % ("+" if v > pv else "-", fmt(abs(v - pv)))
                parts.append(x)
            lines.append("📊 " + "、".join(parts))
        t = []
        if s["top_day"]:
            t.append("花最多的一天 %s（%s 元）" % (s["top_day"][0][5:].replace("-", "/"), fmt(s["top_day"][1])))
        if s["biggest"]:
            t.append("最大一筆「%s」%s 元" % (s["biggest"]["note"], fmt(s["biggest"]["amt"])))
        if t:
            lines.append("🔍 " + "，".join(t))
        head = "\n".join(lines)
        line = None
        try:
            q = getattr(self.service, "quick", None)
            if q:
                line = await q("（系統：你幫%s記帳，這是他%d 月的月報：%s\n用你的語氣對他說兩句感想，"
                               "例如跟上個月比哪一類多花了、要不要省一點、或誇他，50 字以內，不要再列一次數字清單。）"
                               % (self.owner, mon, head.replace("\n", "；")),
                               max_tokens=160, include_events=False, chat=False)
        except Exception as e:
            print("[小本本] 月報那句話失敗：%s" % str(e)[:100])
        out = head + ("\n\n" + line.strip() if line and line.strip() else "")
        return out + "\n📎 %d 月的帳本 Excel 私訊給你了；手機 ☰ →「理財小本本」也能下載。" % mon

    # ---------- Excel ----------
    def export_xlsx(self, ym, s=None):
        """那個月的帳本 Excel：月報（含分類長條圖）、明細、每天。"""
        import openpyxl
        from openpyxl.chart import BarChart, Reference
        from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
        s = s or self.month_stats(ym)
        y, mon = int(ym[:4]), int(ym[5:7])
        pl = s["prev_label"]
        p = s["prev"]
        pink, blue = PatternFill("solid", fgColor="FFE3EF"), PatternFill("solid", fgColor="E3EEFF")
        bold, title = Font(bold=True), Font(bold=True, size=16, color="7A3E9D")
        thin = Border(bottom=Side(style="thin", color="DDDDDD"))
        money = '#,##0;-#,##0;0'
        pct = '+0%;-0%;0%'

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "月報"
        ws["A1"] = f"{_PN}的小本本　%d 年 %d 月" % (y, mon)
        ws["A1"].font = title
        ws["A2"] = "產生時間 %s（台灣時間）" % now().strftime("%Y-%m-%d %H:%M")
        ws["A2"].font = Font(size=9, color="888888")
        rows = [("項目", "%d 月" % mon + ("（到今天）" if s["partial"] else ""), pl, "差多少", "變化"),
                ("總支出", s["out"], p["out"]), ("總收入", s["in"], p["in"]),
                ("結餘", s["in"] - s["out"], p["in"] - p["out"]), ("筆數", s["n"], p["n"]),
                ("平均一天花", s["avg"], round(p["out"] / max(1, s["prev_days"])))]
        r0 = 4
        for i, row in enumerate(rows):
            r = r0 + i
            for j, v in enumerate(row):
                ws.cell(r, j + 1, v)
            if i == 0:
                for j in range(5):
                    ws.cell(r, j + 1).font = bold
                    ws.cell(r, j + 1).fill = pink
                continue
            ws.cell(r, 4, "=B%d-C%d" % (r, r))
            if row[0] != "結餘":
                ws.cell(r, 5, '=IF(C%d=0,"",(B%d-C%d)/ABS(C%d))' % (r, r, r, r))
            for j in (2, 3, 4):
                ws.cell(r, j).number_format = money
            ws.cell(r, 5).number_format = pct
            ws.cell(r, 1).font = bold
        r = r0 + len(rows) + 1
        ws.cell(r, 1, "分類支出").font = Font(bold=True, size=12)
        r += 1
        hdr = ("分類", "%d 月" % mon, "佔比", pl, "差多少")
        for j, v in enumerate(hdr):
            c = ws.cell(r, j + 1, v)
            c.font, c.fill = bold, blue
        cat_first = r + 1
        cmp_rows = s["cmp"] or [("（沒有支出）", 0, 0)]
        for c, v, pv in cmp_rows:
            r += 1
            ws.cell(r, 1, "%s %s" % (CAT_EMOJI.get(c, ""), c))
            ws.cell(r, 2, v).number_format = money
            ws.cell(r, 3, "=IF($B$%d=0,0,B%d/$B$%d)" % (r0 + 1, r, r0 + 1)).number_format = "0%"
            ws.cell(r, 4, pv).number_format = money
            ws.cell(r, 5, "=B%d-D%d" % (r, r)).number_format = money
        cat_last = r
        r += 2
        if s["top_day"]:
            ws.cell(r, 1, "花最多的一天").font = bold
            ws.cell(r, 2, s["top_day"][0])
            ws.cell(r, 3, s["top_day"][1]).number_format = money
            r += 1
        if s["biggest"]:
            ws.cell(r, 1, "最大一筆").font = bold
            ws.cell(r, 2, s["biggest"]["note"])
            ws.cell(r, 3, s["biggest"]["amt"]).number_format = money
        for col, w in zip("ABCDE", (16, 14, 12, 12, 12)):
            ws.column_dimensions[col].width = w
        if s["cmp"]:
            ch = BarChart()
            ch.type = "bar"
            ch.title = "%d 月 vs %s 分類支出" % (mon, pl)
            ch.style = 10
            ch.add_data(Reference(ws, min_col=2, min_row=cat_first - 1, max_row=cat_last), titles_from_data=True)
            ch.add_data(Reference(ws, min_col=4, min_row=cat_first - 1, max_row=cat_last), titles_from_data=True)
            ch.set_categories(Reference(ws, min_col=1, min_row=cat_first, max_row=cat_last))
            ch.height, ch.width = 7 + 0.4 * len(s["cmp"]), 14
            ws.add_chart(ch, "G4")

        # 明細
        wd = "一二三四五六日"
        d = wb.create_sheet("明細")
        hdr = ("日期", "星期", "分類", "內容", "支出", "收入", "怎麼記的")
        d.append(hdr)
        for j in range(len(hdr)):
            d.cell(1, j + 1).font, d.cell(1, j + 1).fill = bold, pink
        src = {"chat": "聊天", "web": "手機手動"}
        for x in sorted(s["rows"], key=lambda x: (x["day"], x.get("at", 0))):
            try:
                w = wd[date.fromisoformat(x["day"]).weekday()]
            except ValueError:
                w = ""
            out = x["amt"] if x["kind"] == "out" else None
            inc = x["amt"] if x["kind"] == "in" else None
            d.append((x["day"], w, x["cat"], x["note"], out, inc, src.get(x.get("src"), x.get("src") or "")))
        last = d.max_row
        d.append(("合計", "", "", "", "=SUM(E2:E%d)" % max(2, last), "=SUM(F2:F%d)" % max(2, last), ""))
        for j in range(1, 8):
            d.cell(d.max_row, j).font = bold
            d.cell(d.max_row, j).border = Border(top=Side(style="thin"))
        for row in d.iter_rows(min_row=2, min_col=5, max_col=6):
            for c in row:
                c.number_format = money
        for col, w in zip("ABCDEFG", (12, 6, 8, 26, 10, 10, 10)):
            d.column_dimensions[col].width = w
        d.freeze_panes = "A2"
        if last >= 2:
            d.auto_filter.ref = "A1:G%d" % last

        # 每天
        e = wb.create_sheet("每天")
        e.append(("日期", "星期", "支出", "收入", "筆數"))
        for j in range(5):
            e.cell(1, j + 1).font, e.cell(1, j + 1).fill = bold, blue
        st, en = self.month_range(ym)
        dd, end = date.fromisoformat(st), date.fromisoformat(en)
        while dd < end:
            k = dd.isoformat()
            rs = [x for x in s["rows"] if x["day"] == k]
            e.append((k, wd[dd.weekday()], sum(x["amt"] for x in rs if x["kind"] == "out") or None,
                      sum(x["amt"] for x in rs if x["kind"] == "in") or None, len(rs) or None))
            if dd.weekday() >= 5:
                for j in range(1, 3):
                    e.cell(e.max_row, j).font = Font(color="C0507A")
            dd += timedelta(days=1)
        n = e.max_row
        e.append(("合計", "", "=SUM(C2:C%d)" % n, "=SUM(D2:D%d)" % n, "=SUM(E2:E%d)" % n))
        for j in range(1, 6):
            e.cell(e.max_row, j).font = bold
        for row in e.iter_rows(min_row=2, min_col=3, max_col=4):
            for c in row:
                c.number_format = money
        for col, w in zip("ABCDE", (12, 6, 10, 10, 6)):
            e.column_dimensions[col].width = w
        e.freeze_panes = "A2"
        for row in d.iter_rows(min_row=2, max_row=max(2, last)):
            for c in row:
                c.border = thin
        ws.sheet_view.showGridLines = False
        ws["A1"].alignment = Alignment(vertical="center")
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    # ---------- 給面板 ----------
    def snapshot(self, ym=None):
        ym = ym if ym and re.fullmatch(r"\d{4}-\d{2}", ym) else now().strftime("%Y-%m")
        s = self.sums(*self.month_range(ym))
        months = sorted({x["day"][:7] for x in self.items()} | {now().strftime("%Y-%m")})
        return {"on": self.on, "month": ym, "months": months, "out": s["out"], "in": s["in"],
                "by": [{"cat": c, "emoji": CAT_EMOJI.get(c, "📦"), "amt": v} for c, v in s["by"]],
                "top_day": s["top_day"], "today": self.today_out(), "cats": CAT_NAMES + ["收入"],
                "rows": sorted(s["rows"], key=lambda x: (x["day"], x.get("at", 0)), reverse=True)}


def register(app, ledger):
    from aiohttp import web

    async def get(request):
        if not web_ok(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not ledger.on or not ledger.ready():
            return web.json_response({"error": "小本本還沒醒來（或 LEDGER=0）"}, status=503)
        return web.json_response(ledger.snapshot(request.query.get("month")))

    async def post(request):
        if not web_ok(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not ledger.on or not ledger.ready():
            return web.json_response({"error": "小本本還沒醒來"}, status=503)
        try:
            j = await request.json()
        except Exception:
            j = {}
        op = j.get("op")
        if op == "add":
            day = str(j.get("day") or "")
            try:
                day = datetime.strptime(day, "%Y-%m-%d").strftime("%Y-%m-%d") if day else None
            except ValueError:
                day = None
            try:
                amt = int(float(j.get("amt") or 0))
            except (TypeError, ValueError):
                amt = 0
            cat = str(j.get("cat") or "其他")
            x = ledger.add(amt, cat if cat != "收入" else "收入", j.get("note") or "", "in" if cat == "收入" else "out", day, "web")
            if not x:
                return web.json_response({"error": "金額不對"}, status=400)
        elif op == "report":
            ym = str(j.get("month") or "")
            ym = ym if re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", ym) else now().strftime("%Y-%m")
            if time.time() - getattr(ledger, "_last_manual", 0) < 60:
                return web.json_response({"error": "剛剛才傳過，等一分鐘再按"}, status=429)
            ledger._last_manual = time.time()
            sent, _ = await ledger.send_report(ym, manual=True)
            snap = ledger.snapshot(ym)
            snap["reported"] = sent
            return web.json_response(snap)
        elif op == "del":
            if not ledger.delete(str(j.get("id") or "") or "__none__"):
                return web.json_response({"error": "找不到這筆"}, status=404)
        else:
            return web.json_response({"error": "unknown op"}, status=400)
        return web.json_response(ledger.snapshot(j.get("month")))

    async def export(request):
        if not web_ok(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not ledger.on or not ledger.ready():
            return web.json_response({"error": "小本本還沒醒來"}, status=503)
        ym = request.query.get("month") or ""
        ym = ym if re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", ym) else now().strftime("%Y-%m")
        data = await asyncio.get_running_loop().run_in_executor(None, ledger.export_xlsx, ym)
        from urllib.parse import quote
        fname = f"{_PN}的小本本_%s年%d月.xlsx" % (ym[:4], int(ym[5:7]))
        return web.Response(body=data, headers={
            "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "Content-Disposition": "attachment; filename=\"ledger_%s.xlsx\"; filename*=UTF-8''%s" % (ym, quote(fname)),
            "Cache-Control": "no-store"})

    app.router.add_get("/api/ledger/export", export)
    app.router.add_get("/api/ledger", get)
    app.router.add_post("/api/ledger", post)
    print("理財小本本已啟用：/api/ledger")
