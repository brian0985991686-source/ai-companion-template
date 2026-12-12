# -*- coding: utf-8 -*-
"""
摸她 → 她說話，並記進共用聊天紀錄   touch_bridge.py

Demo.exe 在你摸她、點她的時候，會把事件寫進 %USERPROFILE%\\.dsh\\live2d\\feedback.jsonl，
也會在本機 API 的 /api/feedback 回報（裡面有 region＝摸到的部位、gesture＝點或摸）。
這裡盯著那個檔案（讀不到就改問 API），收到之後：
  * 雲端模式：送到 Render 的 /pet/touch，讓她用自己的個性回一句具體的話，
    並在共用聊天紀錄記一筆「（在電腦上碰了一下妳的左手）」＋她的回話（跟手機版一樣）。
  * 本機模式：用 settings.txt 的 LLM 回一句，只記在這個視窗。
  * 連續亂點不會每下都叫 LLM：同一次觸碰會合併，之後 8 秒內不再回（Demo.exe 自己的表情反應照常）。

settings.txt：
    TOUCH_CHAT=1          0＝摸她時不叫 LLM 說話（Demo.exe 自己的反應照常）
    TOUCH_COOLDOWN=8      幾秒內只回一次
    TOUCH_DEBUG=0         1＝把 Demo.exe 回報的原始事件印在黑視窗（找問題用）
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import glob
import json
import os
import random
import re
import threading
import time

import stage_chat as sc

PART = {"头": "頭", "额头": "額頭", "左脸": "臉頰", "右脸": "臉頰", "胸": "胸口", "腰": "腰", "裙摆": "裙擺",
        "腿": "腿", "脚": "腳", "左手": "左手", "右手": "右手", "尾巴": "尾巴", "胯": "大腿根附近（很敏感、不該亂碰的地方）",
        "长裙": "長裙"}
EMO = {"头": ["害羞", "撒娇"], "胸": ["生气", "害羞"], "胯": ["生气", "慌乱"], "裙摆": ["害羞", "生气"],
       "左手": ["害羞", "撒娇"], "右手": ["害羞", "撒娇"], "尾巴": ["慌乱", "害羞"]}
PET_WORDS = ("pet", "stroke", "drag", "rub", "tickle", "摸")


def _on(v, d="1"):
    return str(v if v is not None else d).strip().lower() not in ("0", "false", "off", "no")


def touch_prompt(part, pet, where="電腦"):
    return (f"（這不是{_PU}打的字）{_PU}剛剛在%s畫面上%s妳的%s。用妳自己的個性回一句話：要具體、跟被碰的地方和當下的感覺有關"
            "（例如手會說到他的手溫、手指；頭會說到頭髮、被摸頭的心情），可以接著你們最近聊的事，"
            "不要空泛的『好癢』『別碰』就結束。25 個字以內，只寫說出口的話，不要括號、不要動作描寫、不要表情符號。"
            % (where, "來回摸了摸" if pet else "輕輕點了一下", part))


def pick_touch(item):
    """從一筆 Demo.exe 回報裡拿出 (部位簡體名, 是不是摸)。不是觸碰就回 None。"""
    if not isinstance(item, dict):
        return None
    region = str(item.get("region") or "").strip()
    if not region or region in ("none", "miss", "null"):
        return None
    t = str(item.get("type") or "").lower()
    if t.startswith("action-"):
        return None
    g = str(item.get("gesture") or item.get("kind") or "").lower()
    if g in ("down", "drag"):                 # 按下、拖曳本身不算，等放開（tap／pet）
        return None
    key = region if region in PART else next((k for k in PART if k in region), None)
    if key is None:
        return None
    return key, any(w in g for w in PET_WORDS)


class TouchBridge:
    def __init__(self, extras, cfg):
        self.x = extras
        self.app = extras.app
        self.on = _on(cfg.get("TOUCH_CHAT"))
        self.debug = _on(cfg.get("TOUCH_DEBUG"), "0")
        try:
            self.cool = max(3.0, float(cfg.get("TOUCH_COOLDOWN") or 8))
        except Exception:
            self.cool = 8.0
        self.last = 0.0
        self.pending = []
        self.lock = threading.Lock()
        self.source = ""

    def start(self):
        if self.on:
            threading.Thread(target=self._watch, daemon=True).start()

    # ---------- 讀 Demo.exe 的回報 ----------
    def _files(self):
        home = os.environ.get("USERPROFILE") or os.path.expanduser("~")
        cands = [os.path.join(home, ".dsh", "live2d", "feedback.jsonl")]
        cands += glob.glob(os.path.join(home, ".dsh", "live2d*", "feedback.jsonl"))
        try:
            for f in self.app.stage._endpoint_files():
                cands.append(os.path.join(os.path.dirname(str(f)), "feedback.jsonl"))
        except Exception:
            pass
        seen, out = set(), []
        for c in cands:
            if c not in seen and os.path.exists(c):
                seen.add(c)
                out.append(c)
        return out

    def _watch(self):
        pos = {}
        http_since = None
        http_ok = True
        while True:
            time.sleep(0.8)
            got = []
            files = self._files()
            for f in files:
                try:
                    size = os.path.getsize(f)
                    if f not in pos or size < pos[f]:
                        pos[f] = size                  # 第一次看到：從尾巴開始，不重播舊的
                        continue
                    if size == pos[f]:
                        continue
                    with open(f, "rb") as fh:
                        fh.seek(pos[f])
                        chunk = fh.read(size - pos[f])
                    pos[f] = size
                    for line in chunk.decode("utf-8", "replace").splitlines():
                        try:
                            got.append(json.loads(line))
                        except Exception:
                            pass
                    self.source = "檔案 " + f
                except Exception:
                    pass
            if not files and http_ok and self.app.stage.ep:
                try:
                    path = "/api/feedback" + ("?since=%s" % http_since if http_since is not None else "")
                    r = self.app.stage._req(self.app.stage.ep, "GET", path, timeout=3)
                    items = r.get("feedback") or r.get("items") or r.get("events") or [] if isinstance(r, dict) else r
                    seq = r.get("seq") if isinstance(r, dict) else None
                    if http_since is not None and isinstance(items, list):
                        got += items
                    if seq is not None:
                        http_since = seq
                    elif http_since is None:
                        http_since = 0
                    self.source = "API /api/feedback"
                except Exception as e:
                    if "404" in str(e):
                        http_ok = False
                        print("[觸碰] 這版 Demo.exe 沒有回報觸碰的接口，摸她時聊天這邊不會知道。")
            for it in got:
                if self.debug:
                    print("[觸碰] Demo.exe 回報：%s" % json.dumps(it, ensure_ascii=False)[:200])
                t = pick_touch(it)
                if t:
                    with self.lock:
                        self.pending.append(t)
            self._maybe_fire()

    # ---------- 她回話 ----------
    def _maybe_fire(self):
        with self.lock:
            if not self.pending:
                return
            if time.time() - self.last < self.cool:
                self.pending = []                      # 冷卻中：交給 Demo.exe 自己的反應
                return
            region = self.pending[-1][0]
            pet = any(p for _, p in self.pending)
            self.pending = []
            self.last = time.time()
        threading.Thread(target=self._reply, args=(region, pet), daemon=True).start()

    def _reply(self, region, pet):
        app = self.app
        part = PART[region]
        short = part.split("（")[0]
        said = "（在電腦上%s妳的%s）" % ("摸了摸" if pet else "碰了一下", short)
        line = None
        try:
            if self.x.remote_ok():
                r = sc.http_json(app.remote.url + "/pet/touch", {"part": region, "kind": "pet" if pet else "tap"},
                                 app.remote._h(), timeout=60)
                line = r.get("line")
            elif app.brain.ready():
                system = sc.load_persona() + "\n\n" + app.base_grammar
                hist = [h for h in app.history[-8:]] + [{"role": "user", "content": touch_prompt(part, pet)}]
                if hist[0]["role"] != "user":
                    hist = hist[1:]
                _who, line = app.brain.ask(system, hist)
        except Exception as e:
            print("[觸碰] 她想回話但沒成功：%s" % sc.redact(str(e))[:120])
        line = re.sub(r"【[^】]*】|\[[^\]]*\]", "", line or "").strip().strip("「」\"").split("\n")[0][:60]
        if not line:
            return
        app.last_active = time.time()
        app.miss_streak = 0
        app.history.append({"role": "user", "content": said})
        app.history.append({"role": "assistant", "content": line})
        del app.history[:-14]
        emo = random.choice(EMO.get(region, ["害羞", "撒娇", "得意"]))
        app.to_stage("【情绪|%s】%s" % (emo, line))
        app.push_event("say", text=line, lines=[line], spoken=line, tag="👆 " + said.strip("（）"), staged=True)
        print("[觸碰] %s → %s" % (said, line))
