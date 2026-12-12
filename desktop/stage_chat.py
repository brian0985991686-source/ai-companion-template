# -*- coding: utf-8 -*-
"""
桌寵聊天橋接  stage_chat.py

流程：你在這個視窗打字 → 依 settings.txt 的順序輪流問各家 LLM →
      把回覆拆成「動作區塊【情绪|害羞】」和「台詞」→ 用 HTTP 推給 Demo.exe。

只用 Python 標準函式庫，不需要 pip install。需要 Python 3.8 以上。

用法：
    python stage_chat.py                 正常聊天（Demo.exe 沒開會自動幫你開）
    python stage_chat.py --list-models   列出每一家可用的模型名稱
    python stage_chat.py --diagnose      逐家逐模型測試，找出 400/503 的原因
    python stage_chat.py --probe         三種送法各演一次，找出「只有嘴巴動、身體不動」的原因
    python stage_chat.py --say "【情绪|害羞】哼，才沒有等你"   不經過 LLM，直接測試連線
    python stage_chat.py --caps          印出 Demo.exe 回報的能力表（排錯用）
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


# ----------------------------------------------------------------------------
# 設定檔
# ----------------------------------------------------------------------------
def read_text(path):
    return Path(path).read_text(encoding="utf-8-sig", errors="replace")


def load_settings():
    cfg = {}
    p = HERE / "settings.txt"
    if not p.exists():
        return cfg
    for line in read_text(p).splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        cfg[k.strip()] = v.strip()
    return cfg


def load_persona():
    """本機備援用的人設（雲端模式用 Render 上那份）：persona/persona.txt。"""
    import persona as _persona
    return _persona.persona_text()


# ----------------------------------------------------------------------------
# 動作詞表（照 Stage 的 web/src/stage/agent/intent.js、semantics.js 整理）
# 區塊內必須是「簡體」且在詞表內，所以送出前會先做繁→簡和驗證。
# ----------------------------------------------------------------------------
VERBS = {
    "姿势": "pose", "手势": "gesture", "动作": "act", "情绪": "emotion",
    "手": "hand", "表情": "expression", "看": "look", "换裙": "skirt",
    "尾巴": "tail", "转身": "sway", "说": "say", "停": "stop",
}
VERB_ALIAS = {}
for _zh, _en in VERBS.items():
    VERB_ALIAS[_zh] = _zh
    VERB_ALIAS[_en] = _zh

EMOTIONS = "傲娇 害羞 生气 撒娇 惊讶 得意 委屈 嫌弃 好奇 困倦 慌乱 心动".split()
# Exp3/ 裡適合「演」的表情（尾巴開關、裙子切換、體型之類的功能型表情不給 LLM）
EXPRESSIONS = "兔牙 屑屑眼 ＞＜ 加载 流冷汗 流泪 爱心眼 圈圈眼 黑框眼镜 单片眼镜 脸红 黑脸 钢盆".split()
ACTS = "捂嘴偷笑 托腮 挥手打招呼 杂鱼晃手 扭腰 护胸防御".split()

GRAMMAR = """\
【動作指令】可以在台詞前面夾 1～2 個動作區塊，格式【動詞|參數】。區塊裡的字一律用「簡體」、照下表一字不差地寫，不要自創詞。
區塊以外的文字才是你說出口的話（繁體）。只有真的有情緒變化時才加區塊，平淡的一句話不用加。
【情绪|名字】  名字只能是：{emotions}
【表情|名字】  名字只能是：{exprs}
【动作|名字】  名字只能是：{acts}
【看|目标】    鼠标 / 上 / 下 / 左 / 右 / 正前
範例：【情绪|害羞】哼、才不是特地等你回來的啦。
範例：【表情|兔牙】【动作|挥手打招呼】早安～今天也要加油喔。""".format(
    emotions=" / ".join(EMOTIONS), exprs=" / ".join(EXPRESSIONS), acts=" / ".join(ACTS)
)

# 繁→簡：只收會出現在區塊裡的字
_T2S = dict(zip(
    "緒動勢換轉說氣驚訝棄亂載單鏡淚愛豎關開長傾臉紅嬌認護禦舉揮雜魚側睏體",
    "绪动势换转说气惊讶弃乱载单镜泪爱竖关开长倾脸红娇认护御举挥杂鱼侧困体",
))


def to_simplified(s):
    return "".join(_T2S.get(c, c) for c in s)


BLOCK_RE = re.compile(r"【([^】]*)】|\[\[([^\]]*)\]\]")


def parse_reply(raw):
    """把 LLM 回覆拆成 (台詞, [合法區塊原文], [被丟掉的區塊])。"""
    raw = str(raw or "")
    text, last = "", 0
    good, bad = [], []
    for m in BLOCK_RE.finditer(raw):
        text += raw[last:m.start()]
        last = m.end()
        body = to_simplified((m.group(1) or m.group(2) or "").strip())
        if not body:
            continue
        parts = [p.strip() for p in body.split("|")]
        verb = VERB_ALIAS.get(parts[0]) or VERB_ALIAS.get(parts[0].lower())
        if not verb:
            bad.append(body)
            continue
        parts[0] = verb
        good.append("|".join(parts))
    text += raw[last:]
    # 去掉 LLM 偶爾混進來的 Markdown 符號
    text = re.sub(r"[*_`#>~]+", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text, good[:3], bad


# ----------------------------------------------------------------------------
# 跟 Demo.exe 講話
# ----------------------------------------------------------------------------
class StageError(Exception):
    pass


class Stage:
    def __init__(self, stage_dir=None):
        self.stage_dir = Path(stage_dir) if stage_dir else self._guess_dir()
        self.ep = None
        # 本機連線不要走系統代理
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    # -- 找 exe / endpoint ----------------------------------------------------
    def _guess_dir(self):
        for d in [HERE] + sorted(HERE.glob("live2d-stage-native*")):
            if (d / "Demo.exe").exists():
                return d
        return HERE

    def _endpoint_files(self):
        home = Path(os.environ.get("USERPROFILE") or Path.home())
        root = home / ".dsh"
        cands = [root / "live2d" / "endpoint.json",
                 root / "live2d-native" / "endpoint.json",
                 root / "endpoint.json"]
        found = [c for c in cands if c.exists()]
        return sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)

    def _ping(self, ep):
        try:
            self._req(ep, "GET", "/api/version", timeout=2)
            return True
        except Exception:
            return False

    def refresh(self):
        for f in self._endpoint_files():
            try:
                ep = json.loads(read_text(f))
            except Exception:
                continue
            if ep.get("port") and self._ping(ep):
                self.ep = ep
                return True
        self.ep = None
        return False

    def connect(self, launch=True, wait=45):
        if self.refresh():
            return True
        exe = self.stage_dir / "Demo.exe"
        if not launch:
            return False
        if not exe.exists():
            raise StageError(
                "找不到 Demo.exe（找過：%s）。請把它和這支程式放同一個資料夾，"
                "或在 settings.txt 的 STAGE_DIR 填 Demo.exe 所在資料夾。" % self.stage_dir)
        print("正在啟動 Demo.exe …", end="", flush=True)
        subprocess.Popen([str(exe)], cwd=str(self.stage_dir))
        t0 = time.time()
        while time.time() - t0 < wait:
            time.sleep(1)
            print(".", end="", flush=True)
            if self.refresh():
                print(" 好了")
                return True
        print()
        raise StageError(
            "等了 %d 秒還是連不上。常見原因：Resources\\<模型名>\\ 沒放模型"
            "（Demo.exe 會彈窗說找不到模型後直接退出），請先跑 setup_model.bat。" % wait)

    # -- HTTP -----------------------------------------------------------------
    def _req(self, ep, method, path, body=None, timeout=5):
        url = "http://127.0.0.1:%d%s" % (int(ep["port"]), path)
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"x-stage-token": str(ep.get("token", ""))}
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        with self._opener.open(req, timeout=timeout) as r:
            raw = r.read().decode("utf-8", "replace")
        try:
            return json.loads(raw)
        except Exception:
            return {"raw": raw}

    def call(self, method, path, body=None):
        if not self.ep and not self.refresh():
            raise StageError("連不上 Demo.exe（它沒在跑？）")
        try:
            return self._req(self.ep, method, path, body)
        except urllib.error.HTTPError as e:
            if e.code != 401:
                raise StageError("Demo.exe 回 HTTP %d：%s" % (e.code, path))
        except Exception:
            pass
        # token 換了或 exe 重開：重新讀 endpoint.json 再試一次
        if not self.refresh():
            raise StageError("連不上 Demo.exe（它可能被關掉了）")
        try:
            return self._req(self.ep, "POST" if body is not None else method, path, body)
        except Exception as e:
            raise StageError("呼叫 %s 失敗：%s" % (path, e))

    def action(self, kind, **fields):
        body = dict(kind=kind, **fields)
        r = self.call("POST", "/api/action", body)
        # 底層對「欄位要不要包一層 action」沒有文件；平的被拒就用包起來的再試一次
        if isinstance(r, dict) and r.get("accepted") is False and "kind" in str(r.get("error", "")):
            r = self.call("POST", "/api/action", {"action": body})
        return r

    def say(self, text):
        return self.action("say", text=text, priority="NORMAL")

    def intent(self, blocks):
        return self.action("intent", text="".join("【%s】" % b for b in blocks))


# ----------------------------------------------------------------------------
# LLM 供應商
# ----------------------------------------------------------------------------
class LLMError(Exception):
    def __init__(self, status, msg):
        super().__init__("HTTP %s: %s" % (status, msg))
        self.status = status


def http_json(url, body=None, headers=None, timeout=40):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    h = {"Content-Type": "application/json", "User-Agent": "dafeiyu-stage-chat/1.0"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        detail = e.read()[:300].decode("utf-8", "replace").replace("\n", " ")
        raise LLMError(e.code, detail)
    except Exception as e:
        raise LLMError(0, str(e))


OPENAI_BASES = {
    "groq": "https://api.groq.com/openai/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "mistral": "https://api.mistral.ai/v1",
    "nvidia": "https://integrate.api.nvidia.com/v1",
}
GEMINI_BASE = "https://generativelanguage.googleapis.com/v1beta"
KNOWN = ["gemini", "groq", "openrouter", "mistral", "nvidia"]


THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


def tidy_turns(turns):
    """送給 LLM 前整理對話：第一則一定是 user、相鄰同角色合併（Gemini/Mistral 都會拒絕違反的格式）。"""
    out = []
    for t in turns:
        if not t.get("content"):
            continue
        if out and out[-1]["role"] == t["role"]:
            out[-1]["content"] += "\n" + t["content"]
        else:
            out.append({"role": t["role"], "content": t["content"]})
    while out and out[0]["role"] != "user":
        out.pop(0)
    return out


def chat_gemini(key, model, system, history):
    contents = [{"role": "user" if m["role"] == "user" else "model",
                 "parts": [{"text": m["content"]}]} for m in tidy_turns(history)]
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.9, "maxOutputTokens": 1000},
    }
    r = http_json("%s/models/%s:generateContent" % (GEMINI_BASE, model), body,
                  {"x-goog-api-key": key})
    try:
        parts = r["candidates"][0]["content"]["parts"]
        return THINK_RE.sub("", "".join(p.get("text", "") for p in parts)).strip()
    except Exception:
        raise LLMError(200, "Gemini 沒有回內容（可能被安全過濾）：%s" % str(r)[:200])


def chat_openai(base, key, model, system, history, name=""):
    max_tokens = 400
    body = {
        "model": model,
        "messages": [{"role": "system", "content": system}] + tidy_turns(history),
        "temperature": 0.9,
    }
    extra = {}
    if name == "groq" and model.startswith("openai/gpt-oss"):
        body["reasoning_effort"] = "low"          # 推理型模型會先花 token 思考
        max_tokens += 512
    if name == "openrouter":
        body["reasoning"] = {"effort": "low", "exclude": True}
        max_tokens += 512
        extra["X-Title"] = "Dafeiyu Stage"
    body["max_tokens"] = max_tokens
    h = {"Authorization": "Bearer " + key}
    h.update(extra)
    r = http_json(base + "/chat/completions", body, h)
    try:
        content = r["choices"][0]["message"]["content"]
        if isinstance(content, list):
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        return THINK_RE.sub("", content or "").strip()
    except Exception:
        raise LLMError(200, "回應格式不對：%s" % str(r)[:200])


def list_models_for(name, key):
    if name == "gemini":
        r = http_json(GEMINI_BASE + "/models?pageSize=200", headers={"x-goog-api-key": key})
        return sorted(
            m["name"].split("/", 1)[-1] for m in r.get("models", [])
            if "generateContent" in m.get("supportedGenerationMethods", []))
    r = http_json(OPENAI_BASES[name] + "/models", headers={"Authorization": "Bearer " + key})
    return sorted(m["id"] for m in r.get("data", []))


# 設定檔 *_MODEL 留空時用這些預設（逗號分隔 = 前一個失敗才換下一個）。
# 名稱我無法在這裡查證，不存在的會自動跳過；用 list_models.bat 可查實際名稱。
DEFAULT_MODELS = {
    "gemini": "gemini-3.5-flash-lite,gemini-3.1-flash-lite,gemini-3.6-flash,gemini-3.8-flash",
    "groq": "openai/gpt-oss-120b,llama-3.3-70b-versatile",
    "openrouter": "openrouter/free",
    "mistral": "mistral-small-latest",
    "nvidia": "nvidia/llama-3.3-nemotron-super-49b-v1",
}


KEY_LIKE = re.compile(r"^(gsk_|sk-|mstrl_|nvapi-|AQ\.|AIza|hf_|xai-)", re.IGNORECASE)
_SECRETS = []


def redact(text):
    """把設定檔裡出現過的金鑰從要印出的文字中遮掉。"""
    text = str(text)
    for k in _SECRETS:
        if k and k in text:
            text = text.replace(k, "***")
        if k and k.lower() in text.lower():
            text = re.sub(re.escape(k), "***", text, flags=re.IGNORECASE)
    return text


def split_models(s):
    out = []
    for m in (s or "").split(","):
        m = m.strip()
        if not m:
            continue
        if KEY_LIKE.match(m) or len(m) > 80:
            print("[警告] *_MODEL 欄位看起來被填成了金鑰，已忽略（請把 *_MODEL= 留空）。")
            continue
        out.append(m)
    return out


class Brain:
    """依 ORDER 輪流問各家；每家依模型清單輪流試；每家可有多把金鑰（第二個帳號）。

    金鑰規則（預設）：
      * 主金鑰 401/403（被拒）→ 換備用金鑰，被拒的那把休息 15 分鐘。
      * 主金鑰 429（額度滿）→ 不換帳號，改試下一個模型/下一家。
    把 settings.txt 的 ROTATE_ON_QUOTA=1 打開後，429 也會換備用金鑰（等於疊用兩個帳號的額度，
    各家條款可能不允許，請自行判斷風險）。"""

    def __init__(self, cfg):
        order = [x.strip().lower() for x in (cfg.get("ORDER") or "").split(",") if x.strip()]
        self.order = [o for o in order if o in KNOWN] or list(KNOWN)
        self.cfg = cfg
        self.rotate = (cfg.get("ROTATE_ON_QUOTA", "0").strip().lower() in ("1", "true", "yes", "on"))
        self.cool = {}
        self.noted = set()

    def _keys(self, name):
        base = name.upper() + "_API_KEY"
        out = [self.cfg.get(base, "")]
        out += [self.cfg.get("%s_%d" % (base, i), "") for i in range(2, 6)]
        return [(i, k) for i, k in enumerate(out) if k]

    def _models(self, name):
        return split_models(self.cfg.get(name.upper() + "_MODEL", "")) or split_models(DEFAULT_MODELS[name])

    def ready(self):
        return [n for n in self.order if self._keys(n)]

    def _hot(self, key):
        return self.cool.get(key, 0) > time.time()

    @staticmethod
    def _call_once(n, key, model, system, history):
        if n == "gemini":
            return chat_gemini(key, model, system, history)
        return chat_openai(OPENAI_BASES[n], key, model, system, history, n)

    def _call_with_retry(self, n, key, model, system, history):
        """500/502/503/504 或逾時是對方暫時忙線：同一個模型等 2 秒再試一次，還是不行才算失敗。"""
        try:
            return self._call_once(n, key, model, system, history)
        except LLMError as e:
            if e.status in (0, 500, 502, 503, 504):
                time.sleep(2)
                return self._call_once(n, key, model, system, history)
            raise

    def ask(self, system, history):
        errors = []
        for n in self.ready():
            keys = [(i, k) for i, k in self._keys(n) if not self._hot(("key", n, i))]
            for model in self._models(n):
                for i, key in keys:
                    slot = i if self.rotate else "*"
                    if self._hot(("key", n, i)) or self._hot((n, model, slot)):
                        continue
                    label = "%s%s/%s" % (n, "#%d" % (i + 1) if i else "", model)
                    try:
                        text = self._call_with_retry(n, key, model, system, history)
                        if text:
                            return label, text
                        errors.append("%s: 空回覆" % label)
                        self.cool[(n, model, slot)] = time.time() + 30
                        break
                    except LLMError as e:
                        errors.append("%s: %s" % (label, e))
                        if e.status in (401, 403):
                            self.cool[("key", n, i)] = time.time() + 900
                            if (n, i) not in self.noted:
                                self.noted.add((n, i))
                                print("[提示] %s 第 %d 把金鑰被拒（%s），改用備用或跳過。" % (n, i + 1, e.status))
                            continue                                 # 換這家的下一把金鑰
                        wait = 600 if e.status in (400, 404) else 45
                        self.cool[(n, model, slot)] = time.time() + wait
                        if e.status == 429 and self.rotate:
                            continue                                 # 額度滿 → 換帳號（已選擇開啟）
                        break                                        # 其餘 → 換下一個模型
        raise LLMError(0, redact("所有供應商都失敗了\n  " + "\n  ".join(errors or ["沒有任何可用的供應商（金鑰都沒填）"])))


# ----------------------------------------------------------------------------
# 指令
# ----------------------------------------------------------------------------
class Remote:
    """連到 Render 上的角色：同一份人設、同一份記憶、同一個對話頻道。"""

    def __init__(self, cfg):
        self.url = (cfg.get("REMOTE_URL") or "").strip().rstrip("/")
        self.token = (cfg.get("REMOTE_TOKEN") or "").strip()
        if self.token:
            _SECRETS.append(self.token)

    def enabled(self):
        return bool(self.url and self.token)

    def problem(self):
        """設定明顯填錯時回傳白話原因，否則回傳 None。"""
        if not (self.url.startswith("http://") or self.url.startswith("https://")):
            return "REMOTE_URL 要以 https:// 開頭，例如 https://你的服務名稱.onrender.com（目前：%s）" % self.url[:40]
        if not self.url.isascii() or " " in self.url:
            return "REMOTE_URL 裡有中文或空格，看起來是把說明文字貼進去了，請換成真正的網址。"
        if not self.token.isascii() or " " in self.token:
            return ("REMOTE_TOKEN 裡有中文或空格，看起來是把說明文字貼進去了。"
                    "請填你在 Render 的 PET_API_TOKEN 那一串（只有英文字母和數字，沒有空格）。")
        return None

    def _h(self):
        return {"Authorization": "Bearer " + self.token}

    def ping(self):
        return http_json(self.url + "/pet/ping", headers=self._h(), timeout=90)

    def ask(self, text):
        body = {"text": text, "extra_system": GRAMMAR}
        for attempt in (1, 2):
            try:
                r = http_json(self.url + "/pet/chat", body, self._h(), timeout=100)
                return str(r.get("reply") or ""), "%s/%s" % (r.get("provider"), r.get("model"))
            except LLMError as e:
                # Render 免費方案閒置會休眠；醒來前會回 502/503 或逾時，等一下再試一次
                if attempt == 1 and e.status in (0, 502, 503, 504):
                    print("  （雲端正在醒來，等 8 秒再試一次…）")
                    time.sleep(8)
                    continue
                raise


def cmd_remote_test(cfg):
    r = Remote(cfg)
    if not r.enabled():
        print("settings.txt 還沒填 REMOTE_URL 和 REMOTE_TOKEN。")
        return 1
    if r.problem():
        print("設定有誤：" + r.problem())
        return 1
    print("連線中（Render 休眠時第一次可能要等 30～60 秒）…")
    try:
        print("回應：", r.ping())
    except LLMError as e:
        print("失敗：%s" % redact(str(e)))
        return 1
    return 0


HINTS = {
    400: "請求被拒絕：通常是模型名稱不對、或對話格式不合（也可能是金鑰無效，Gemini 的金鑰錯誤也會回 400）",
    401: "金鑰無效或沒填對",
    403: "金鑰沒有權限、或被地區/防護擋住",
    404: "模型名稱不存在（或你的帳號用不到）",
    429: "額度用完或太頻繁",
    500: "對方伺服器錯誤", 502: "對方閘道錯誤",
    503: "對方暫時過載（稍後再試通常就好）", 504: "對方逾時",
}


def explain(errors_text):
    seen = []
    for code in re.findall(r"HTTP (\d{3})", errors_text):
        c = int(code)
        if c in HINTS and c not in seen:
            seen.append(c)
    return "\n".join("  %d → %s" % (c, HINTS[c]) for c in seen)


def cmd_diagnose(cfg):
    """每一家、每個模型各送一句極短的測試，印出成功或失敗原因。金鑰不會被印出來。"""
    brain = Brain(cfg)
    if not brain.ready():
        print("settings.txt 裡沒有任何金鑰。")
        return 1
    for n in brain.ready():
        for i, key in brain._keys(n):
            for model in brain._models(n):
                label = "%s%s/%s" % (n, "#%d" % (i + 1) if i else "", model)
                t0 = time.time()
                try:
                    out = (chat_gemini(key, model, "只回一個字。", [{"role": "user", "content": "回我「好」"}])
                           if n == "gemini" else
                           chat_openai(OPENAI_BASES[n], key, model, "只回一個字。",
                                       [{"role": "user", "content": "回我「好」"}], n))
                    print("  OK   %-52s %.1fs  回：%s" % (label, time.time() - t0, (out or "（空）")[:20]))
                except LLMError as e:
                    print("  FAIL %-52s %s" % (label, redact(str(e))[:260]))
    return 0


def cmd_list_models(cfg):
    any_key = False
    for n in KNOWN:
        key = cfg.get(n.upper() + "_API_KEY", "")
        if not key:
            continue
        any_key = True
        print("\n=== %s ===" % n)
        try:
            for m in list_models_for(n, key):
                print("  " + m)
        except LLMError as e:
            print("  失敗：%s" % e)
    if not any_key:
        print("settings.txt 裡還沒有任何金鑰。")


DELIVER_MODE = "whole"   # whole＝整串（區塊＋台詞）一次交給 intent；split＝區塊走 intent、台詞走 say


def compose(text, blocks):
    return "".join("【%s】" % b for b in blocks) + text


def _complain(name, r, echo):
    if echo and isinstance(r, dict) and (r.get("accepted") is False or r.get("ok") is False or r.get("error")):
        print("[%s 被拒] %s" % (name, str(r)[:200]))


def deliver(stage, reply, echo=True, mode=None):
    mode = mode or DELIVER_MODE
    text, blocks, bad = parse_reply(reply)
    if bad and echo:
        print("[略過不認識的區塊] " + " / ".join(bad))
    if mode == "whole" and (blocks or text):
        _complain("intent", stage.action("intent", text=compose(text, blocks)), echo)
        return text, blocks
    if blocks:
        _complain("intent", stage.intent(blocks), echo)
    if text:
        _complain("say", stage.say(text), echo)
    return text, blocks


DIRECT = {"动作": "act", "表情": "expression", "姿势": "pose", "手势": "gesture", "看": "look"}


def deliver_direct(stage, reply):
    """不經 intent，把每個區塊轉成對應的直接指令（act / expression / pose …）。"""
    text, blocks, _ = parse_reply(reply)
    for b in blocks:
        parts = b.split("|")
        kind = DIRECT.get(parts[0])
        if kind and len(parts) > 1:
            print("   direct %s %s -> %s" % (kind, parts[1], str(stage.action(kind, name=parts[1]))[:120]))
        else:
            print("   （%s 沒有對應的直接指令，略過）" % b)
    if text:
        print("   say -> %s" % str(stage.say(text))[:120])


def stage_state(stage):
    try:
        r = stage.call("GET", "/api/state")
        if isinstance(r, dict) and isinstance(r.get("snapshot"), dict):
            r = r["snapshot"]
        keys = ("action", "pose", "bubble", "bubbleLocked", "agent", "idle")
        return {k: r.get(k) for k in keys if isinstance(r, dict) and k in r} or r
    except Exception as e:
        return "（讀不到狀態：%s）" % e


def cmd_probe(cfg, text, no_launch):
    """用三種送法各演一次，並印出她身上的狀態，用來找出為什麼身體沒動。"""
    stage = Stage(cfg.get("STAGE_DIR") or None)
    stage.connect(launch=not no_launch)
    sample = text or "【动作|挥手打招呼】【情绪|傲娇】在啦在啦！找我有什麼事嗎？"
    print("測試句：%s\n請看著桌面上的她，每一輪約 8 秒。\n" % sample)
    print("待機狀態：", stage_state(stage), "\n")
    rounds = [
        ("A 整串一次交給 intent", lambda: deliver(stage, sample, mode="whole")),
        ("B 區塊 intent ＋ 台詞 say（舊做法）", lambda: deliver(stage, sample, mode="split")),
        ("C 直接指令 act/expression ＋ say", lambda: deliver_direct(stage, sample)),
    ]
    for title, fn in rounds:
        print("=== %s ===" % title)
        fn()
        for wait in (0.6, 2.0):
            time.sleep(wait)
            print("   狀態 +%.1fs：%s" % (wait, stage_state(stage)))
        time.sleep(6)
        print()
    print("看完請告訴我：A、B、C 哪一輪她的身體有做動作？")


def cmd_chat(cfg, no_launch):
    stage = Stage(cfg.get("STAGE_DIR") or None)
    brain = Brain(cfg)
    remote = Remote(cfg)
    if not brain.ready() and not remote.enabled():
        print("還沒有可用的 LLM：請在 settings.txt 至少填一家的金鑰（*_API_KEY），")
        print(f"或填 REMOTE_URL / REMOTE_TOKEN 連到雲端的{_PT}。")
        print("模型名稱可以留空，會用內建預設；想換再用 list_models.bat 查。")
        return 1
    try:
        stage.connect(launch=not no_launch)
    except StageError as e:
        print("[錯誤] %s" % e)
        return 1

    system = load_persona() + "\n\n" + GRAMMAR
    history = []
    print("已連上她了。直接打字就能聊，/quit 離開，/clear 清掉對話記憶。\n")
    while True:
        try:
            line = input("你> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not line:
            continue
        if line in ("/quit", "/exit", "/q"):
            return 0
        if line == "/clear":
            history.clear()
            print("（對話記憶已清空）")
            continue
        if remote.enabled() and remote.problem():
            print("[雲端設定有誤] " + remote.problem())
        elif remote.enabled():
            try:
                reply, who = remote.ask(line)
                print("  (雲端 %s) %s" % (who, reply))
                if reply:
                    try:
                        deliver(stage, reply)
                    except StageError as e:
                        print("[推給她失敗] %s" % e)
                        stage.refresh()
                continue
            except LLMError as e:
                print("[雲端沒回應] %s" % redact(str(e))[:200])
                if not brain.ready():
                    continue
                print("  改用本機 LLM（這一句不會進共用記憶）")
        history.append({"role": "user", "content": line})
        try:
            who, reply = brain.ask(system, history[-14:])
        except LLMError as e:
            history.pop()
            print("[LLM 失敗] %s" % e)
            tip = explain(str(e))
            if tip:
                print(tip)
            print("  （想看是哪一家哪個模型的問題：雙擊 diagnose.bat）")
            continue
        history.append({"role": "assistant", "content": reply})
        del history[:-14]
        print("  (%s) %s" % (who, reply))
        try:
            deliver(stage, reply)
        except StageError as e:
            print("[推給她失敗] %s" % e)
            if stage.refresh():
                print("（已重新連上，下一句會再試）")


def cmd_say(cfg, text, no_launch):
    stage = Stage(cfg.get("STAGE_DIR") or None)
    stage.connect(launch=not no_launch)
    print("endpoint:", {k: v for k, v in stage.ep.items() if k != "token"})
    t, blocks = deliver(stage, text)
    print("blocks=%s say=%r mode=%s" % (blocks, t, DELIVER_MODE))
    time.sleep(1.5)
    print("狀態：", stage_state(stage))


def cmd_caps(cfg):
    stage = Stage(cfg.get("STAGE_DIR") or None)
    stage.connect(launch=False)
    caps = stage.call("GET", "/api/capabilities")
    if not isinstance(caps, dict):
        print(caps)
        return
    for k, v in caps.items():
        if isinstance(v, list):
            names = []
            for x in v[:14]:
                names.append(str(x.get("name") or x.get("id") or x) if isinstance(x, dict) else str(x))
            more = " …" if len(v) > 14 else ""
            print("%-12s %3d 項  %s%s" % (k, len(v), "、".join(names) if k not in ("params", "parts") else "（略）", more))
        else:
            print("%-12s %s" % (k, json.dumps(v, ensure_ascii=False)[:300]))


def main():
    ap = argparse.ArgumentParser(description="桌寵聊天橋接")
    ap.add_argument("--list-models", action="store_true")
    ap.add_argument("--remote-test", action="store_true", help=f"測試和 Render 上的{_PT}連不連得上（不會寫入記憶）")
    ap.add_argument("--diagnose", action="store_true", help="逐家逐模型測試，找出 400/503 的原因")
    ap.add_argument("--say", metavar="TEXT")
    ap.add_argument("--probe", nargs="?", const="", metavar="TEXT", help="三種送法各演一次，找出身體沒動的原因")
    ap.add_argument("--caps", action="store_true")
    ap.add_argument("--no-launch", action="store_true", help="不要自動啟動 Demo.exe")
    a = ap.parse_args()
    cfg = load_settings()
    global DELIVER_MODE
    DELIVER_MODE = "split" if cfg.get("DELIVER_MODE", "whole").strip().lower() == "split" else "whole"
    for n in KNOWN:
        for suffix in ("", "_2", "_3", "_4", "_5"):
            v = cfg.get(n.upper() + "_API_KEY" + suffix, "")
            if v:
                _SECRETS.append(v)
    try:
        if a.list_models:
            return cmd_list_models(cfg)
        if a.diagnose:
            return cmd_diagnose(cfg)
        if a.remote_test:
            return cmd_remote_test(cfg)
        if a.probe is not None:
            return cmd_probe(cfg, a.probe, a.no_launch)
        if a.say is not None:
            return cmd_say(cfg, a.say, a.no_launch)
        if a.caps:
            return cmd_caps(cfg)
        return cmd_chat(cfg, a.no_launch)
    except StageError as e:
        print("[錯誤] %s" % e)
        return 1


if __name__ == "__main__":
    sys.exit(main() or 0)
