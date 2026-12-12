"""📒📔📱 小本本／回憶相簿／桌面小工具 共用的小工具（存取、登入檢查、主動傳訊息、背景迴圈）。"""
import asyncio
import hmac
import json
import os
import time
from datetime import datetime, timedelta

# 台灣時間（Render 主機是 UTC）
os.environ.setdefault("TZ", "Asia/Taipei")
try:
    time.tzset()
except AttributeError:
    pass


def now():
    return datetime.now()


def env_on(name, default="1"):
    return str(os.getenv(name, default)).strip().lower() not in ("0", "false", "off", "no")


class Store:
    """memory.py 的 kv 表（會跟著原本的備份存到 Discord）。"""

    def __init__(self, memory):
        self.memory = memory

    def get(self, key, default):
        try:
            v = json.loads(self.memory.kv_get(key, "") or "null")
            return default if v is None else v
        except Exception:
            return default

    def set(self, key, val):
        self.memory.kv_set(key, json.dumps(val, ensure_ascii=False, separators=(",", ":")))


def _tok(request):
    a = request.headers.get("Authorization", "")
    if a.lower().startswith("bearer "):
        return a[7:].strip()
    return (request.headers.get("X-Token") or request.query.get("token")
            or request.cookies.get("whale_auth") or "").strip()


def web_ok(request):
    """跟 web_app.py 一樣：沒設 WEB_ACCESS_TOKEN 就不用密碼；有設就要對。"""
    tok = os.getenv("WEB_ACCESS_TOKEN", "").strip()
    if not tok:
        return True
    return hmac.compare_digest(_tok(request).encode(), tok.encode())


async def tell_owner(service, memory, channel_id, text, kind):
    """她主動講一句：Discord（跟已讀不回同一個頻道）＋手機跳出來＋寫進聊天紀錄讓她記得。"""
    try:
        memory.add_message(channel_id, "assistant", text[:600])
    except Exception as e:
        print("[%s] 寫聊天紀錄失敗：%s" % (kind, str(e)[:100]))
    nudge = getattr(service, "nudge", None)
    if nudge is None:
        return
    try:
        if hasattr(nudge, "_feed_add"):
            nudge._feed_add(text, kind)           # 手機網頁跳出來（不算「已讀不回」）
    except Exception:
        pass
    try:
        if getattr(nudge, "deliver", None):
            await nudge.deliver(text)
    except Exception as e:
        print("[%s] Discord 傳送失敗：%s" % (kind, str(e)[:100]))


_LOOPS = set()     # 🐛 背景工作要留著參照，不然 asyncio 可能把它回收掉，提醒就默默停了


def start_loop(fn, every=600, name="背景"):
    """install() 在 start_web_server 裡呼叫，那時事件迴圈已經在跑。"""
    async def run():
        await asyncio.sleep(90)
        while True:
            try:
                await fn()
            except Exception as e:
                print("[%s] 背景工作失敗：%s" % (name, str(e)[:150]))
            await asyncio.sleep(every)
    try:
        t = asyncio.get_running_loop().create_task(run())
    except RuntimeError:
        return None
    _LOOPS.add(t)
    t.add_done_callback(_LOOPS.discard)
    return t


def week_start(d):
    """那一週的星期一（date）。"""
    d = d.date() if isinstance(d, datetime) else d
    return d - timedelta(days=d.weekday())
