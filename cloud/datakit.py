"""
📊 用量面板＋💾 一鍵備份還原  datakit.py

📊 用量
  * 每一次叫 AI（聊天、日記、主動傳話、遊戲…全部）都記下來：哪一家、哪個模型、成功或失敗、大約用了多少 token。
    token 是用字數估的（中文大約一個字一個 token），不是服務商的帳單數字，但看趨勢很夠用。
  * 被服務商擋下來「額度用完」（429／quota／RESOURCE_EXHAUSTED）也會記，這是最準的「快沒了」訊號。
  * 手機 ☰ →「用量」看今天和最近 7 天。
  * 快用完時她會先跟你說（每種提醒一天最多一次，用台詞不花 AI）：
      - 第一個服務商（通常是 Gemini）今天的請求數到了上限的 70%（USAGE_WARN）：先預告；
      - 到 90%（USAGE_SAVE）：自動進「省額度模式」，把名字有 lite／mini／small 的便宜模型排到前面，
        貴的模型（例如寫日記用的大模型）排到最後，盡量撐到明天；
      - 某個模型今天已經被擋「額度用完」2 次：今天剩下的時間把它排到最後，不再每次先去撞一下、白等。
      - 隔天（台灣時間 0 點）自動恢復原本的順序。
  * 上限用環境變數設（免費額度每家、每個模型不一樣，也常改，請照你自己 AI Studio／Groq 後台看到的填）：
      USAGE_LIMITS=gemini=1000,groq=1000      每家一天大約幾次（預設 gemini 1000、其他不設）
      USAGE_WARN=70                           到幾 % 先預告
      USAGE_SAVE=90                           到幾 % 自動換便宜模型（0 = 不要自動換）
  * 只存最近 14 天，每天一筆（資料庫 kv）。

💾 備份還原
  * 手機 ☰ →「備份還原」→「下載備份」：整個資料庫（聊天、記憶星圖、日記、記帳、遊戲戰績、行事曆、好感度…全部）
    壓成一個 .db.gz 檔存到手機。
  * 「從檔案還原」：選之前下載的檔案，打「還原」確認後蓋掉現在的資料。
    還原前會先在伺服器記憶體留一份「還原前」的，10 分鐘內按「撤銷還原」可以回去（重開機就沒了）。
    還原完會馬上把新資料傳一份到 Discord 備份頻道，之後重新部署也會從這份開始。
  * 檔案裡有全部聊天紀錄，請自己保管好，不要傳給別人。
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import gzip
import os
import re
import sqlite3
import tempfile
import time
from datetime import datetime, timedelta, timezone

from ks_common import Store

TW = timezone(timedelta(hours=8))
KV = "usage_log"
QUOTA_RE = re.compile(r"429|quota|RESOURCE_EXHAUSTED|rate.?limit|exceeded", re.I)
CJK_RE = re.compile(r"[　-鿿＀-￯]")
WARN_LINES = {
    "near": "跟你說一下，我今天在{p}的額度快用完了（{n}/{lim} 次）。等一下如果我反應變慢、變笨，是在換備用的腦袋，不是不理你。",
    "hit": "{p}今天說我用太多了，先換備用的腦袋跟你聊。如果怪怪的，明天就會好。",
    "save": "我今天{p}的額度剩不多了（{n}/{lim} 次），先換成省電的腦袋撐到明天。回得比較簡單不是敷衍你喔。",
}
CHEAP_RE = re.compile(r"lite|(?<!ge)mini|small|nano|-8b", re.I)   # 注意 gemini 裡面也有 mini


def _pct(name, default):
    try:
        return int(float(os.getenv(name, str(default)) or default))
    except ValueError:
        return default


def est_tokens(text):
    t = str(text or "")
    cjk = len(CJK_RE.findall(t))
    return cjk + max(0, len(t) - cjk) // 4


def _limits():
    out = {"gemini": 1000}
    raw = os.getenv("USAGE_LIMITS", "").strip()
    if raw:
        out = {}
        for part in raw.split(","):
            if "=" in part:
                k, v = part.split("=", 1)
                try:
                    out[k.strip().lower()] = int(float(v))
                except ValueError:
                    pass
    return out


class Usage:
    """service.usage = Usage(service, memory, ready, channel_id)；wrap(router, "chat") 接上每個 router。"""

    def __init__(self, service, memory, ready, channel_id=None):
        self.service, self.memory, self.ready, self.channel_id = service, memory, ready, channel_id
        self.db = Store(memory)
        self.on = str(os.getenv("USAGE", "1")).strip() != "0"
        self._mem = None                  # 還沒 ready 時先記在記憶體
        self._primary = None
        self._dirty = 0
        self._provs = {}                  # 服務商名字 → [provider 物件]（chat、diary 各一個）
        self._orig = {}                   # id(provider) → 原本的模型順序
        self.saving = {}                  # 今天哪幾家進了省額度模式

    def _day(self):
        return datetime.now(TW).strftime("%Y-%m-%d")

    def _log(self):
        if self._mem is None:
            if not self.ready():                       # 還原備份前：先記在旁邊，醒來再合進去
                self._pre = getattr(self, "_pre", None) or {}
                return self._pre
            v = self.db.get(KV, {})
            self._mem = v if isinstance(v, dict) else {}
            for day, d in (getattr(self, "_pre", None) or {}).items():
                t = self._mem.setdefault(day, {"m": {}, "p": {}, "warn": ""})
                for k, v2 in d.get("m", {}).items():
                    cur = t["m"].setdefault(k, [0, 0, 0, 0, 0])
                    t["m"][k] = [a + b for a, b in zip(cur, v2)]
                for k, n in d.get("p", {}).items():
                    t["p"][k] = t["p"].get(k, 0) + n
            self._pre = None
        return self._mem

    def _flush(self, force=False):
        if not self.ready():
            return
        self._dirty += 1
        if force or self._dirty >= 5:
            log = self._log()
            for d in sorted(log)[:-14]:
                log.pop(d, None)
            self.db.set(KV, log)
            self._dirty = 0

    def record(self, purpose, provider, model, ok, tin=0, tout=0, err=""):
        if not self.on:
            return
        log = self._log()
        d = log.setdefault(self._day(), {"m": {}, "p": {}, "warn": ""})
        key = "%s/%s" % (provider, model)
        m = d["m"].setdefault(key, [0, 0, 0, 0, 0])       # 成功, 失敗, 額度擋, 輸入 token, 輸出 token
        if ok:
            m[0] += 1
            m[3] += int(tin)
            m[4] += int(tout)
        else:
            m[1] += 1
            if QUOTA_RE.search(err or ""):
                m[2] += 1
        pp = d["p"].setdefault(purpose, 0)
        d["p"][purpose] = pp + (1 if ok else 0)
        self._flush()
        self._reorder(d)
        if provider == self._primary:
            self._maybe_warn(d, provider)

    def wrap(self, router, purpose="chat"):
        """包住 router 裡每一家服務商的 generate（不改 ai_router.py）。"""
        if router is None or getattr(router, "_usage_wrapped", False):
            return router
        router._usage_wrapped = True
        if purpose == "chat" and router.providers:
            self._primary = router.providers[0].name
        for prov in router.providers:
            self._provs.setdefault(prov.name, []).append(prov)
            self._orig[id(prov)] = list(prov.models)
            orig = prov.generate

            async def gen(model, req, _orig=orig, _name=prov.name):
                tin = est_tokens(req.system) + sum(est_tokens(t.get("content")) for t in req.turns)
                try:
                    text = await _orig(model, req)
                except BaseException as e:
                    if not isinstance(e, Exception):        # 取消之類的不算
                        raise
                    self.record(purpose, _name, model, False, err="%s %s" % (getattr(e, "status", ""), e))
                    raise
                self.record(purpose, _name, model, True, tin, est_tokens(text))
                return text
            prov.generate = gen
        return router

    # ---------- 省額度模式：快用完就把便宜的模型排前面 ----------
    def _reorder(self, d):
        lims = _limits()
        save_pct = _pct("USAGE_SAVE", 90)
        for name, provs in self._provs.items():
            mine = {k.split("/", 1)[1]: v for k, v in d["m"].items() if k.startswith(name + "/")}
            n = sum(v[0] for v in mine.values())
            lim = lims.get(name)
            saving = bool(save_pct and lim and n >= lim * save_pct / 100)
            blocked = {m for m, v in mine.items() if v[2] >= 2}
            if saving != bool(self.saving.get(name)):
                print("[用量] %s 今天 %d/%s 次，%s" % (name, n, lim, "進入省額度模式（便宜模型優先）" if saving else "恢復原本模型順序"))
            self.saving[name] = saving
            for prov in provs:
                order = list(self._orig.get(id(prov), prov.models))
                if saving:
                    order.sort(key=lambda m: 0 if CHEAP_RE.search(m) else 1)
                order = [m for m in order if m not in blocked] + [m for m in order if m in blocked]
                if order and order != prov.models:
                    prov.models = order

    # ---------- 快用完：她先講 ----------
    def _maybe_warn(self, d, provider):
        done = d.setdefault("warns", [d["warn"]] if d.get("warn") else [])
        lim = _limits().get(provider)
        n = sum(v[0] for k, v in d["m"].items() if k.startswith(provider + "/"))
        hit = sum(v[2] for k, v in d["m"].items() if k.startswith(provider + "/"))
        pct = _pct("USAGE_WARN", 70)
        kind = ""
        if hit >= 3 and "hit" not in done:
            kind = "hit"
        elif self.saving.get(provider) and "save" not in done and "hit" not in done:
            kind = "save"
        elif lim and n >= lim * pct / 100 and not done:
            kind = "near"
        if not kind or not self.ready():
            return
        h = datetime.now(TW).hour
        if not (8 <= h < 24):
            return
        done.append(kind)
        d["warn"] = kind
        self._flush(force=True)
        name = {"gemini": "Gemini", "groq": "Groq", "openrouter": "OpenRouter"}.get(provider, provider)
        text = WARN_LINES[kind].format(p=name, n=n, lim=lim or "?")
        import asyncio
        from ks_common import tell_owner
        try:
            asyncio.get_running_loop().create_task(
                tell_owner(self.service, self.memory, self.channel_id, text, "usage"))
        except RuntimeError:
            pass

    def snapshot(self):
        log = self._log()
        today = self._day()
        lims = _limits()

        def summarize(d):
            prov = {}
            for k, v in (d or {}).get("m", {}).items():
                p = k.split("/", 1)[0]
                x = prov.setdefault(p, {"ok": 0, "fail": 0, "quota": 0, "tin": 0, "tout": 0, "models": []})
                x["ok"] += v[0]; x["fail"] += v[1]; x["quota"] += v[2]; x["tin"] += v[3]; x["tout"] += v[4]
                x["models"].append({"model": k.split("/", 1)[1], "ok": v[0], "fail": v[1], "quota": v[2]})
            for p, x in prov.items():
                x["limit"] = lims.get(p)
            return prov
        days = []
        for i in range(6, -1, -1):
            d = (datetime.now(TW) - timedelta(days=i)).strftime("%Y-%m-%d")
            pv = summarize(log.get(d))
            days.append({"day": d, "ok": sum(x["ok"] for x in pv.values()),
                         "tokens": sum(x["tin"] + x["tout"] for x in pv.values())})
        t = log.get(today) or {}
        return {"day": today, "providers": summarize(t), "purposes": t.get("p", {}), "warned": t.get("warn", ""),
                "primary": self._primary, "week": days, "warn_pct": _pct("USAGE_WARN", 70),
                "save_pct": _pct("USAGE_SAVE", 90), "saving": [k for k, v in self.saving.items() if v],
                "order": {k: (v[0].models if v else []) for k, v in self._provs.items()}}


# ---------------- 💾 備份還原 ----------------
def check_backup(data):
    """確認是我們的資料庫備份：gzip → SQLite → 有 messages、kv 表。回 (ok, 說明)。"""
    try:
        raw = gzip.decompress(data)
    except Exception:
        return False, "不是 .gz 備份檔"
    if not raw.startswith(b"SQLite format 3\x00"):
        return False, "檔案裡不是資料庫"
    fd, tmp = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    try:
        with open(tmp, "wb") as f:
            f.write(raw)
        con = sqlite3.connect(tmp)
        try:
            names = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {"messages", "kv"} <= names:
                return False, f"這不是{_PN}的資料庫（少了 messages／kv）"
            n = con.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
            k = con.execute("SELECT COUNT(*) FROM kv").fetchone()[0]
            ok = con.execute("PRAGMA integrity_check").fetchone()[0]
            if ok != "ok":
                return False, "檔案壞掉了（%s）" % ok
        finally:
            con.close()
    finally:
        os.remove(tmp)
    return True, "%d 則聊天、%d 筆其他資料" % (n, k)


def register(app, service, memory, usage):
    from aiohttp import web
    from ks_common import web_ok
    undo = {"data": None, "at": 0}

    def ok(request):
        return len(os.getenv("WEB_ACCESS_TOKEN", "").strip()) >= 16 and web_ok(request)

    async def get_usage(request):
        if not ok(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        return web.json_response(usage.snapshot())

    async def get_backup(request):
        if not ok(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not usage.ready():
            return web.json_response({"error": "她還在醒來，資料還沒還原好"}, status=503)
        usage._flush(force=True)
        data = memory.export_gz()
        name = "wei-backup-%s.db.gz" % datetime.now(TW).strftime("%Y%m%d-%H%M")
        return web.Response(body=data, content_type="application/gzip",
                            headers={"Content-Disposition": 'attachment; filename="%s"' % name,
                                     "Cache-Control": "no-store"})

    async def _push_discord():
        fn = getattr(service, "backup_now", None)
        if fn is None:
            memory.dirty = True
            return False
        try:
            await fn()
            return True
        except Exception as e:
            print("[備份] 傳到 Discord 失敗：%s" % str(e)[:100])
            memory.dirty = True
            return False

    async def post_restore(request):
        if not ok(request):
            return web.json_response({"error": "unauthorized"}, status=401)
        if not usage.ready():
            return web.json_response({"error": "她還在醒來"}, status=503)
        if request.query.get("undo"):
            if not undo["data"] or time.time() - undo["at"] > 600:
                return web.json_response({"error": "沒有可以撤銷的還原（超過 10 分鐘或重開機過）"}, status=400)
            memory.import_gz(undo["data"])
            undo["data"] = None
            usage._mem = None
            pushed = await _push_discord()
            return web.json_response({"ok": True, "msg": "已經回到還原前的樣子", "pushed": pushed})
        try:
            reader = await request.multipart()
            field = await reader.next()
            while field is not None and field.name != "file":
                field = await reader.next()
            if field is None:
                return web.json_response({"error": "沒有收到檔案"}, status=400)
            data = await field.read(decode=False)
        except Exception as e:
            return web.json_response({"error": "讀檔失敗：%s" % str(e)[:80]}, status=400)
        if len(data) > 60 * 1024 * 1024:
            return web.json_response({"error": "檔案太大"}, status=400)
        good, msg = check_backup(data)
        if not good:
            return web.json_response({"error": msg}, status=400)
        if request.query.get("check"):
            return web.json_response({"ok": True, "msg": msg})
        undo["data"], undo["at"] = memory.export_gz(), time.time()
        memory.import_gz(data)
        usage._mem = None
        pushed = await _push_discord()
        print("[備份] 從手機還原：%s" % msg)
        return web.json_response({"ok": True, "msg": "還原好了：" + msg, "pushed": pushed})

    app.router.add_get("/api/usage", get_usage)
    app.router.add_get("/api/backup", get_backup)
    app.router.add_post("/api/backup/restore", post_restore)
    print("用量面板、備份還原已啟用：/api/usage、/api/backup")
