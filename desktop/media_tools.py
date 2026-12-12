# -*- coding: utf-8 -*-
"""
角色的「出圖／梗圖／撈影片」  media_tools.py

給 stage_ui.py 用（放在同一個資料夾）。做法參考 dsh-qwen-paint：直接用 HTTP 叫本機 ComfyUI
（/prompt → /history → /view），全程 127.0.0.1，不出網、不花錢、不用金鑰。

  * 出圖：「畫一隻在雪地裡的柴犬」「/畫 妳自己在海邊」
  * 梗圖：「做一張梗圖 星期一」→ 她自己想標語、叫 ComfyUI 畫、把字壓上去、存進「梗圖」資料夾
          「來張梗圖」「傳梗圖 加班」→ 從梗圖庫挑一張傳給你；她聊天時也可以自己用 [MEME: 編號] 傳
          你自己把圖片丟進「梗圖」資料夾，她也會收進梗圖庫
  * 撈影片：「撈影片 貓咪」「找一下 lofi 的影片」→ 有 YOUTUBE_API_KEY 就用 YouTube 官方 API 列出前 5 支；沒有就開搜尋頁

settings.txt 可選設定（全部不填也能用）：
    COMFY_URL=               ComfyUI 位址；留空＝自動找 127.0.0.1:8188（便攜版）和 :8000（桌面版）
    COMFY_MODE=auto          auto（預設：有千問就用千問，沒有就用一般模型）／qwen（千問 Qwen-Image 2.1）／
                             checkpoint（一般 SD1.5/SDXL 單檔模型）／workflow（自訂）
    COMFY_CKPT=              checkpoint 檔名；留空＝用 ComfyUI 裡找到的第一個
    COMFY_WORKFLOW=          COMFY_MODE=workflow 時：ComfyUI「匯出（API）」存的 JSON 路徑，
                             裡面用 %PROMPT% %NEGATIVE% %SEED% %WIDTH% %HEIGHT% 當佔位字
    COMFY_SIZE=              基準邊長；留空＝SDXL/千問 1024、SD1.5 512
    COMFY_STEPS=25
    COMFY_CFG=6
    COMFY_SAMPLER=euler_ancestral
    COMFY_SCHEDULER=normal
    COMFY_PREFIX=masterpiece, best quality,
    COMFY_NEGATIVE=          預設已擋 nsfw、裸露、浮水印、畸形手
    COMFY_SELF_TAGS=         「畫妳自己」時描述角色外觀的英文標籤（預設：通用動漫少女；請描述你自己的角色）
    COMFY_TIMEOUT=600        最多等幾秒
    MEME_FONT=               壓字用的字型檔；留空＝微軟正黑體粗體
    VIDEO_SITE=youtube       youtube／bilibili（bilibili 只開搜尋頁）
    YOUTUBE_API_KEY=         YouTube Data API v3 金鑰（選填）
  雲端千問（電腦不用開 ComfyUI；魔搭 ModelScope 免費額度）：
    MODELSCOPE_TOKEN=        魔搭的 Access Token（modelscope.cn → 帳號設定 → 訪問令牌）
    MODELSCOPE_IMAGE_MODEL=Qwen/Qwen-Image
    IMAGE_ORDER=comfy,cloudflare,modelscope   先試哪個
  雲端 FLUX（Cloudflare Workers AI，免費每天約 150 張，只要 Email 註冊）：
    CF_ACCOUNT_ID=           Cloudflare 帳號 ID
    CF_API_TOKEN=            有「Workers AI」權限的 API Token
    CF_IMAGE_MODEL=@cf/black-forest-labs/flux-1-schnell
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import json
import os
import random
import re
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
GEN_DIR = HERE / "生成圖片"
MEME_DIR = HERE / "梗圖"
MEME_INDEX = MEME_DIR / "memes.json"
IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif")

DEFAULT_SELF = "1girl, solo, anime illustration style"   # 你的角色外觀請寫在 persona/look.txt 或 COMFY_SELF_TAGS
WEI_LOOK = "solo, one anime girl, anime illustration style"   # 備用：persona/look.txt 讀不到時
DEFAULT_SELF_ZH = ""   # 中文外觀補充（留空＝只用 persona/look.txt）
DEFAULT_NEG = ("nsfw, nude, naked, cleavage, lowres, bad anatomy, bad hands, extra fingers, missing fingers, "
               "worst quality, low quality, jpeg artifacts, watermark, signature, text, username, blurry")
QWEN_FILES = dict(unet="qwen_image_2.1_int8_convrot.safetensors", clip="qwen3vl_8b_w4a8.safetensors",
                  vae="qwen_image_2.1_vae_bf16.safetensors")


class MediaError(Exception):
    pass


def _flag(v, default=True):
    v = (v or "").strip().lower()
    if not v:
        return default
    return v not in ("0", "false", "off", "no")


def _num(v, d, cast=int):
    try:
        return cast(str(v).strip())
    except Exception:
        return d


def _http(url, body=None, timeout=30, raw=False):
    data = None
    headers = {}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            b = r.read()
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "replace")[:600]
        except Exception:
            pass
        raise MediaError("ComfyUI 回 HTTP %s：%s" % (e.code, detail))
    except Exception as e:
        raise MediaError("連不上 ComfyUI（%s）：%s" % (url.split("/", 3)[2] if "//" in url else url, e))
    return b if raw else json.loads(b.decode("utf-8"))


# ----------------------------------------------------------------------------
# ComfyUI
# ----------------------------------------------------------------------------
class Comfy:
    def __init__(self, cfg):
        self.cfg = cfg
        u = (cfg.get("COMFY_URL") or "").strip().rstrip("/")
        self.candidates = [u] if u else ["http://127.0.0.1:8188", "http://127.0.0.1:8000"]
        self.url = None
        self.want_mode = (cfg.get("COMFY_MODE") or "auto").strip().lower()
        self.mode = self.want_mode if self.want_mode != "auto" else "qwen"
        self.timeout = _num(cfg.get("COMFY_TIMEOUT"), 600)
        self.client_id = "dafeiyu-" + secrets.token_hex(4)

    def find(self):
        for u in ([self.url] if self.url else []) + self.candidates:
            try:
                _http(u + "/system_stats", timeout=4)
                self.url = u
                if self.want_mode == "auto":
                    self.mode = self.detect_mode()
                return u
            except MediaError:
                continue
        self.url = None
        return None

    def detect_mode(self):
        """auto：ComfyUI 裡有千問節點和千問模型就用千問，否則用一般 checkpoint 模型。"""
        unets = self._choices("UNETLoader", "unet_name")
        want = self.cfg.get("QWEN_UNET") or QWEN_FILES["unet"]
        try:
            has_node = "TextEncodeQwenImage21" in _http(self.url + "/object_info/TextEncodeQwenImage21", timeout=15)
        except Exception:
            has_node = False
        if has_node and want in unets:
            return "qwen"
        if self._choices("CheckpointLoaderSimple", "ckpt_name"):
            return "checkpoint"
        return "qwen"

    def status(self):
        u = self.find()
        if not u:
            return {"online": False}
        info = {"online": True, "url": u, "mode": self.mode}
        try:
            st = _http(u + "/system_stats", timeout=4)
            dev = (st.get("devices") or [{}])[0]
            info["gpu"] = dev.get("name", "")
            info["vram_gb"] = round((dev.get("vram_total") or 0) / 2 ** 30, 1)
        except Exception:
            pass
        return info

    def _choices(self, node, field):
        try:
            oi = _http(self.url + "/object_info/" + node, timeout=15)
            v = oi[node]["input"]["required"][field][0]
            return list(v) if isinstance(v, list) else []
        except Exception:
            return []

    def checkpoint(self):
        want = (self.cfg.get("COMFY_CKPT") or "").strip()
        have = self._choices("CheckpointLoaderSimple", "ckpt_name")
        if want:
            if have and want not in have:
                hit = [h for h in have if want.lower() in h.lower()]
                if not hit:
                    raise MediaError("ComfyUI 裡找不到模型 %s（目前有：%s）" % (want, "、".join(have[:6]) or "沒有"))
                return hit[0]
            return want
        if not have:
            raise MediaError("ComfyUI 的 models\\checkpoints 資料夾裡沒有任何模型，先放一個 .safetensors 進去再重開 ComfyUI。")
        return have[0]

    @staticmethod
    def is_sd15(name):
        n = name.lower()
        return any(k in n for k in ("sd15", "sd1.5", "sd_1.5", "v1-5", "1.5", "sd-1"))

    def base_size(self, ckpt=""):
        s = _num(self.cfg.get("COMFY_SIZE"), 0)
        if s:
            return s
        return 512 if (self.mode == "checkpoint" and self.is_sd15(ckpt)) else 1024

    @staticmethod
    def dims(base, shape):
        r32 = lambda v: max(64, int(round(v / 32.0)) * 32)
        if shape == "portrait":
            return r32(base * 0.8125), r32(base * 1.1875)
        if shape == "landscape":
            return r32(base * 1.1875), r32(base * 0.8125)
        return r32(base), r32(base)

    def build(self, prompt, negative, shape, seed):
        c = self.cfg
        if self.mode == "workflow":
            p = Path((c.get("COMFY_WORKFLOW") or "").strip().strip('"'))
            if not p.is_absolute():
                p = HERE / p
            if not p.is_file():
                raise MediaError("COMFY_WORKFLOW 指的檔案不存在：%s" % p)
            wf = json.loads(p.read_text(encoding="utf-8-sig"))
            w, h = self.dims(self.base_size(), shape)
            subs = {"%PROMPT%": prompt, "%NEGATIVE%": negative, "%SEED%": seed, "%WIDTH%": w, "%HEIGHT%": h}

            def walk(o):
                if isinstance(o, dict):
                    return {k: walk(v) for k, v in o.items()}
                if isinstance(o, list):
                    return [walk(v) for v in o]
                if isinstance(o, str):
                    if o in subs:
                        return subs[o]
                    for k, v in subs.items():
                        if isinstance(v, str):
                            o = o.replace(k, v)
                return o
            return walk(wf)
        if self.mode == "qwen":
            w, h = self.dims(self.base_size(), shape)
            return {
                "1": {"class_type": "UNETLoader", "inputs": {"unet_name": c.get("QWEN_UNET") or QWEN_FILES["unet"], "weight_dtype": "default"}},
                "2": {"class_type": "CLIPLoader", "inputs": {"clip_name": c.get("QWEN_CLIP") or QWEN_FILES["clip"], "type": "qwen_image", "device": "default"}},
                "3": {"class_type": "VAELoader", "inputs": {"vae_name": c.get("QWEN_VAE") or QWEN_FILES["vae"]}},
                "5": {"class_type": "TextEncodeQwenImage21", "inputs": {"clip": ["2", 0], "prompt": prompt, "negative_prompt": "", "resolution": 1024}},
                "6": {"class_type": "EmptyLatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
                "7": {"class_type": "QwenImage21Cache", "inputs": {"model": ["1", 0], "device": "auto", "dtype": "default"}},
                "8": {"class_type": "KSampler", "inputs": {"model": ["7", 0], "seed": seed, "steps": _num(c.get("COMFY_STEPS"), 25),
                                                         "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple",
                                                         "positive": ["5", 0], "negative": ["5", 1], "latent_image": ["6", 0], "denoise": 1.0}},
                "9": {"class_type": "VAEDecode", "inputs": {"samples": ["8", 0], "vae": ["3", 0]}},
                "10": {"class_type": "SaveImage", "inputs": {"images": ["9", 0], "filename_prefix": "dafeiyu"}},
            }
        ckpt = self.checkpoint()
        w, h = self.dims(self.base_size(ckpt), shape)
        return {
            "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
            "2": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": prompt}},
            "3": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["1", 1], "text": negative}},
            "4": {"class_type": "EmptyLatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
            "5": {"class_type": "KSampler", "inputs": {
                "model": ["1", 0], "positive": ["2", 0], "negative": ["3", 0], "latent_image": ["4", 0],
                "seed": seed, "steps": _num(c.get("COMFY_STEPS"), 25), "cfg": _num(c.get("COMFY_CFG"), 6.0, float),
                "sampler_name": (c.get("COMFY_SAMPLER") or "euler_ancestral").strip(),
                "scheduler": (c.get("COMFY_SCHEDULER") or "normal").strip(), "denoise": 1.0}},
            "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
            "7": {"class_type": "SaveImage", "inputs": {"images": ["6", 0], "filename_prefix": "dafeiyu"}},
        }

    def draw(self, prompt, negative="", shape="square", seed=None, on_tick=None):
        """回傳 PNG bytes。"""
        if not self.find():
            raise MediaError("找不到 ComfyUI（試過 %s）。請先開 ComfyUI，等它跑完再叫我畫。" % "、".join(self.candidates))
        seed = int(seed if seed is not None else random.randint(1, 2 ** 31 - 1))
        wf = self.build(prompt, negative, shape, seed)
        r = _http(self.url + "/prompt", {"prompt": wf, "client_id": self.client_id}, timeout=60)
        if r.get("error"):
            err = r["error"].get("message") if isinstance(r["error"], dict) else str(r["error"])
            raise MediaError("ComfyUI 不接受這個流程：%s %s" % (err, json.dumps(r.get("node_errors") or {}, ensure_ascii=False)[:300]))
        pid = r.get("prompt_id")
        if not pid:
            raise MediaError("ComfyUI 沒回任務編號")
        t0 = time.time()
        while True:
            if time.time() - t0 > self.timeout:
                raise MediaError("等太久了（%d 秒），ComfyUI 可能卡住或顯存不夠。" % self.timeout)
            time.sleep(1.2)
            try:
                hist = _http(self.url + "/history/" + urllib.parse.quote(pid), timeout=30)
            except MediaError:
                continue
            ent = hist.get(pid)
            if not ent:
                if on_tick:
                    on_tick(int(time.time() - t0))
                continue
            st = ent.get("status") or {}
            for m in st.get("messages") or []:
                if isinstance(m, list) and m and m[0] == "execution_error":
                    d = m[1] if len(m) > 1 and isinstance(m[1], dict) else {}
                    raise MediaError("ComfyUI 執行失敗：%s" % (d.get("exception_message") or d)[:300])
            for out in (ent.get("outputs") or {}).values():
                for img in out.get("images") or []:
                    if img.get("filename"):
                        q = urllib.parse.urlencode({"filename": img["filename"], "subfolder": img.get("subfolder", ""),
                                                    "type": img.get("type", "output")})
                        return _http(self.url + "/view?" + q, timeout=60, raw=True)
            if st.get("status_str") == "success" or st.get("completed"):
                raise MediaError("ComfyUI 跑完了但沒有輸出圖片（流程裡要有 SaveImage）")


# ----------------------------------------------------------------------------
# 雲端千問（ModelScope 魔搭 API-Inference，免費額度；電腦不用開 ComfyUI）
# ----------------------------------------------------------------------------
class CloudQwen:
    BASE = "https://api-inference.modelscope.cn/v1/"

    def __init__(self, cfg):
        self.token = (cfg.get("MODELSCOPE_TOKEN") or "").strip()
        self.model = (cfg.get("MODELSCOPE_IMAGE_MODEL") or "Qwen/Qwen-Image").strip()
        self.timeout = _num(cfg.get("COMFY_TIMEOUT"), 600)

    def enabled(self):
        return bool(self.token)

    def _req(self, path, body=None, extra=None, raw=False):
        h = {"Authorization": "Bearer " + self.token}
        if body is not None:
            h["Content-Type"] = "application/json"
        h.update(extra or {})
        url = path if path.startswith("http") else self.BASE + path
        req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8") if body is not None else None,
                                     headers=h, method="POST" if body is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                b = r.read()
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", "replace")[:300]
            except Exception:
                pass
            if e.code in (401, 403):
                raise MediaError("魔搭拒絕了金鑰（HTTP %s）：MODELSCOPE_TOKEN 錯了，或帳號還沒綁阿里雲。%s" % (e.code, detail))
            if e.code == 429:
                raise MediaError("魔搭今天的免費額度用完了（HTTP 429），明天再畫。")
            raise MediaError("魔搭回 HTTP %s：%s" % (e.code, detail))
        except Exception as e:
            raise MediaError("連不上魔搭：%s" % e)
        return b if raw else json.loads(b.decode("utf-8"))

    def draw(self, prompt, negative="", shape="square", seed=None, on_tick=None):
        size = {"portrait": "928x1664", "landscape": "1664x928"}.get(shape, "1328x1328")
        r = self._req("images/generations", {"model": self.model, "prompt": prompt[:2000], "size": size},
                      {"X-ModelScope-Async-Mode": "true"})
        tid = r.get("task_id")
        if not tid:
            raise MediaError("魔搭沒回任務編號：%s" % json.dumps(r, ensure_ascii=False)[:200])
        t0 = time.time()
        while time.time() - t0 < self.timeout:
            time.sleep(4)
            try:
                st = self._req("tasks/" + urllib.parse.quote(str(tid)), extra={"X-ModelScope-Task-Type": "image_generation"})
            except MediaError as e:
                if "額度" in str(e) or "金鑰" in str(e):
                    raise
                continue
            status = str(st.get("task_status") or "").upper()
            if status in ("SUCCEED", "SUCCESS", "SUCCEEDED"):
                imgs = st.get("output_images") or []
                if not imgs:
                    raise MediaError("魔搭說畫好了但沒有圖片")
                return _download(imgs[0])
            if status in ("FAILED", "FAIL", "CANCELED"):
                raise MediaError("魔搭畫圖失敗：%s" % json.dumps(st, ensure_ascii=False)[:200])
            if on_tick:
                on_tick(int(time.time() - t0))
        raise MediaError("魔搭等太久了（%d 秒）" % self.timeout)


class CloudflareFlux:
    """Cloudflare Workers AI（免費每天 10,000 neurons，flux-1-schnell 一張約 60，大約一天 150 張）。
    只要 Email 註冊，不用手機、不用信用卡。"""
    API = "https://api.cloudflare.com/client/v4/"

    def __init__(self, cfg):
        self.account = (cfg.get("CF_ACCOUNT_ID") or "").strip()
        self.token = (cfg.get("CF_API_TOKEN") or "").strip()
        self.model = (cfg.get("CF_IMAGE_MODEL") or "@cf/black-forest-labs/flux-1-schnell").strip()
        self.steps = max(1, min(8, _num(cfg.get("CF_STEPS"), 4)))

    def enabled(self):
        return bool(self.account and self.token)

    def draw(self, prompt, negative="", shape="square", seed=None, on_tick=None):
        import base64
        url = self.API + "accounts/%s/ai/run/%s" % (
            urllib.parse.quote(self.account), self.model)
        body = {"prompt": prompt[:2000], "steps": self.steps}
        if seed is not None:
            body["seed"] = int(seed)
        if shape != "square" and "flux-1-schnell" not in self.model:
            body.update({"portrait": {"width": 768, "height": 1024}, "landscape": {"width": 1024, "height": 768}}[shape])
        req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), method="POST",
                                     headers={"Authorization": "Bearer " + self.token, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                raw = r.read()
                ctype = r.headers.get("Content-Type", "")
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", "replace")[:300]
            except Exception:
                pass
            if e.code in (401, 403):
                raise MediaError("Cloudflare 拒絕了金鑰（HTTP %s）：檢查 CF_ACCOUNT_ID、CF_API_TOKEN（要有 Workers AI 權限）。" % e.code)
            if e.code == 429 or "neurons" in detail.lower():
                raise MediaError("Cloudflare 今天的免費額度用完了，明天（台灣早上 8 點）再畫。")
            raise MediaError("Cloudflare 回 HTTP %s：%s" % (e.code, detail))
        except Exception as e:
            raise MediaError("連不上 Cloudflare：%s" % e)
        if ctype.startswith("image/"):
            return raw
        try:
            j = json.loads(raw.decode("utf-8"))
            return base64.b64decode(j["result"]["image"])
        except Exception:
            raise MediaError("Cloudflare 回了看不懂的東西：%s" % raw[:200])


def _download(url):
    if not url.startswith("https://"):
        raise MediaError("圖片網址怪怪的")
    req = urllib.request.Request(url, headers={"User-Agent": "dafeiyu/1.0"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return r.read(25 * 2 ** 20)


# ----------------------------------------------------------------------------
# 梗圖庫
# ----------------------------------------------------------------------------
def _find_font(cfg):
    cands = [(cfg.get("MEME_FONT") or "").strip(),
             r"C:\Windows\Fonts\msjhbd.ttc", r"C:\Windows\Fonts\msjh.ttc", r"C:\Windows\Fonts\msyhbd.ttc",
             "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
             "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"]
    for c in cands:
        if c and os.path.isfile(c):
            return c
    return None


def caption_image(png, text, cfg):
    """把標語壓在圖片下方（白字黑邊）。沒裝 Pillow 就原圖回傳、第二個值 False。"""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:
        return png, False
    import io
    im = Image.open(io.BytesIO(png)).convert("RGB")
    W, H = im.size
    font_path = _find_font(cfg)
    size = max(18, W // 12)
    font = ImageFont.truetype(font_path, size) if font_path else ImageFont.load_default()
    d = ImageDraw.Draw(im)
    lines, cur = [], ""
    for ch in text:
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        if d.textlength(cur + ch, font=font) > W * 0.92 and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    lines = lines[:3]
    sw = max(2, size // 12)
    y = H - int(size * 1.25) * len(lines) - H // 30
    for ln in lines:
        tw = d.textlength(ln, font=font)
        d.text(((W - tw) / 2, y), ln, font=font, fill="white", stroke_width=sw, stroke_fill="black")
        y += int(size * 1.25)
    out = io.BytesIO()
    im.save(out, "PNG")
    return out.getvalue(), True


class MemeBank:
    def __init__(self):
        self.lock = threading.Lock()
        MEME_DIR.mkdir(exist_ok=True)

    def _load(self):
        try:
            data = json.loads(MEME_INDEX.read_text(encoding="utf-8"))
            return data if isinstance(data, list) else []
        except Exception:
            return []

    def _save(self, items):
        tmp = MEME_INDEX.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, MEME_INDEX)

    def _next_id(self, items):
        n = 0
        for it in items:
            m = re.fullmatch(r"m(\d+)", str(it.get("id", "")))
            if m:
                n = max(n, int(m.group(1)))
        return "m%d" % (n + 1)

    def all(self):
        """讀索引，順便把你自己丟進資料夾的新圖收進來、把被刪掉的圖拿掉。"""
        with self.lock:
            items = [it for it in self._load() if (MEME_DIR / str(it.get("file", ""))).is_file()]
            known = {it["file"] for it in items}
            changed = len(items) != len(self._load())
            for p in sorted(MEME_DIR.iterdir()):
                if p.suffix.lower() in IMG_EXT and p.name not in known:
                    items.append(dict(id=self._next_id(items), file=p.name, caption=p.stem, tags=[p.stem],
                                      created=datetime.now().isoformat(timespec="seconds"), by="你放的"))
                    changed = True
            if changed:
                self._save(items)
            return items

    def add(self, png, caption, tags, prompt="", by=f"{_PN}"):
        with self.lock:
            items = self._load()
            mid = self._next_id(items)
            name = "%s_%s.png" % (mid, re.sub(r'[\\/:*?"<>|\s]+', "", caption)[:16] or "meme")
            (MEME_DIR / name).write_bytes(png)
            it = dict(id=mid, file=name, caption=caption, tags=[t for t in tags if t][:8], prompt=prompt,
                      created=datetime.now().isoformat(timespec="seconds"), by=by)
            items.append(it)
            self._save(items)
            return it

    def get(self, key):
        key = (key or "").strip()
        if not key:
            return None
        items = self.all()
        for it in items:
            if it["id"].lower() == key.lower() or it["file"] == key:
                return it
        return self.pick(key, items, random_ok=False)

    def pick(self, query="", items=None, random_ok=True):
        items = self.all() if items is None else items
        if not items:
            return None
        q = (query or "").strip()
        if q:
            def score(it):
                hay = it.get("caption", "") + " " + " ".join(it.get("tags") or [])
                return sum(1 for ch in set(q) if ch in hay and not ch.isspace())
            best = max(items, key=score)
            if score(best) >= max(1, min(2, len(set(q)))):
                return best
            if not random_ok:
                return None
        return random.choice(items)

    def hint(self, limit=32):
        items = self.all()
        if not items:
            return ""
        if len(items) > limit:                       # 太多就每次隨機抽一批，全部都有機會被用到
            items = random.sample(items, limit)
        lst = "\n".join("- %s：%s（%s）" % (it["id"], it.get("caption", "")[:30],
                                          "、".join(str(t) for t in (it.get("tags") or [])[:3]))
                         for it in items)
        return (f"【貼圖】這一句可以傳一張貼圖。圖裡的女生就是妳自己，圖上寫的「用户」就是{_PU}。"
                "先看說明，挑一張跟妳現在的情緒、這句話的氣氛對得上的，在回話最後加 [MEME: 編號]（編號是每行最前面那串），"
                "一次最多一張；都對不上就不傳。可用的：\n" + lst)


# ----------------------------------------------------------------------------
# 撈影片
# ----------------------------------------------------------------------------
def search_videos(query, cfg, n=5):
    """撈影片。YouTube：有 YOUTUBE_API_KEY 就用官方 YouTube Data API 列出影片；沒有就只給搜尋頁連結。
    B 站：B 站用戶協議禁止未經許可的自動化存取，所以只給搜尋頁連結，由你自己用瀏覽器打開。"""
    site = (cfg.get("VIDEO_SITE") or "youtube").strip().lower()
    if site.startswith("bili"):
        return [], "https://search.bilibili.com/all?keyword=" + urllib.parse.quote(query)
    page = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(query)
    key = (cfg.get("YOUTUBE_API_KEY") or "").strip()
    if not key:
        return [], page
    try:
        import yt_api
        rows = yt_api.search(query, n, key=key)
    except Exception as e:
        print("[撈影片失敗] %s" % str(e)[:200])
        return [], page
    return [dict(title=e["title"], url=e["url"], channel=e["channel"], duration="", thumb=e["thumb"])
            for e in rows], None


# ----------------------------------------------------------------------------
# 看懂使用者的要求
# ----------------------------------------------------------------------------
_LEAD = rf"^(?:{_PN}|小{_PN})?[，,、 ]*(?:那|欸|誒)?[，,、 ]*(?:妳|你)?(?:可以|能不能|能)?(?:幫我|給我|替我|請|再|來|去)?"
RX_MAKE_MEME = re.compile(_LEAD + r"(?:做|生成|產生|生|畫|弄|製作)(?:一|幾)?[張個幅]?(?:新的)?(?:的)?(?:梗圖|貼圖|表情包)[：:，, ]*(.*)$")
RX_SEND_MEME = re.compile(_LEAD + r"(?:傳|發|丟|來|給|貼)(?:一|幾)?[張個]?(?:妳的|你的)?(?:梗圖|貼圖|表情包)[：:，, ]*(.*)$")
RX_DRAW = re.compile(_LEAD + r"(?:畫|繪|生成|產生|生)(?:一|幾)?[張幅個隻]?(?:圖片|照片|插畫|圖)?[：:，, ]*(.+)$")
RX_VIDEO = re.compile(_LEAD + r"(?:撈|找|搜|搜尋|查)(?:一下|一些|幾支|點)?[：:，, ]*(.*?)(?:的|相關的?)?(?:影片|視頻|video)[：:，, ]*(.*)$", re.I)
SELF_RE = re.compile(rf"妳自己|你自己|自拍|{_PN}|本人|^(?:妳|你)(?!喜歡|想要|覺得|說|知道|看過)")

def load_look():
    """角色外觀：讀 persona/look.txt（# 開頭是說明），沒有就用內建的。"""
    import persona as _persona
    return _persona.look_text() or WEI_LOOK


def with_look(prompt):
    """自畫像：外觀一定放最前面，不靠 LLM 記得。"""
    look = load_look()
    return prompt if prompt.startswith(look[:40]) else look + ". " + prompt



def parse_command(text):
    """回傳 (動作, 內容)：draw / meme_make / meme_send / meme_list / video，或 (None, None)。"""
    t = (text or "").strip()
    low = t.lower()
    for cmd, kind in (("/畫", "draw"), ("/draw", "draw"), ("/梗圖庫", "meme_list"), ("/做梗圖", "meme_make"),
                      ("/梗圖", "meme_send"), ("/meme", "meme_send"), ("/影片", "video"), ("/video", "video")):
        if low.startswith(cmd):
            return kind, t[len(cmd):].strip()
    t2 = re.sub(r"(?:好不好|好嗎|可以嗎|嗎|吧|啦|喔|哦|呢)?[。！!？?~～ ]*$", "", t)
    if re.search(r"梗圖庫|有哪些梗圖|梗圖清單", t2):
        return "meme_list", ""
    m = RX_MAKE_MEME.match(t2)
    if m:
        return "meme_make", m.group(1).strip()
    m = RX_SEND_MEME.match(t2)
    if m:
        return "meme_send", m.group(1).strip()
    m = RX_VIDEO.match(t2)
    if m:
        q = (m.group(1) + " " + m.group(2)).strip()
        return ("video", q) if q else (None, None)
    m = RX_DRAW.match(t2)
    if m and len(m.group(1).strip()) >= 1 and not re.match(r"^(?:面|畫|圖|好|完|筆|家|出|錯|太|得|的|了|過)", m.group(1)):
        return "draw", m.group(1).strip()
    return None, None


def wants_self(desc):
    return bool(SELF_RE.search(desc or ""))


def guess_shape(desc):
    if re.search(r"直的|直式|直幅|手機桌布|立繪|全身|9:16|2:3|3:4", desc or ""):
        return "portrait"
    if re.search(r"橫的|橫式|橫幅|桌布|風景|16:9|3:2|4:3", desc or ""):
        return "landscape"
    return "square"


def parse_json_obj(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return {}
    try:
        return json.loads(m.group(0))
    except Exception:
        return {}


# ----------------------------------------------------------------------------
# 總管：給 stage_ui.py 用
# ----------------------------------------------------------------------------
class Media:
    def __init__(self, cfg, brain=None):
        self.cfg = cfg
        self.brain = brain
        self.comfy = Comfy(cfg)
        self.cloud = CloudQwen(cfg)
        self.cf = CloudflareFlux(cfg)
        self.order = [x.strip() for x in (cfg.get("IMAGE_ORDER") or "comfy,cloudflare,modelscope").lower().split(",") if x.strip()]
        self.memes = MemeBank()
        self.busy = threading.Lock()
        GEN_DIR.mkdir(exist_ok=True)
        self.self_tags = (cfg.get("COMFY_SELF_TAGS") or DEFAULT_SELF).strip()
        self.prefix = (cfg.get("COMFY_PREFIX") or "masterpiece, best quality,").strip()
        self.negative = (cfg.get("COMFY_NEGATIVE") or DEFAULT_NEG).strip()

    def painter(self):
        """回傳 (畫圖的物件, 說明)；都不能用就回 (None, 原因)。"""
        for name in self.order:
            if name == "comfy" and self.comfy.find():
                return self.comfy, "ComfyUI"
            if name in ("cloudflare", "cf") and self.cf.enabled():
                return self.cf, "Cloudflare"
            if name in ("modelscope", "cloud") and self.cloud.enabled():
                return self.cloud, "雲端千問"
        return None, "ComfyUI 沒開，也沒設定雲端畫圖（settings.txt 填 CF_ACCOUNT_ID 和 CF_API_TOKEN）"

    # 把中文要求變成畫圖提示詞（有本機 LLM 就請它寫，沒有就用原文）
    def write_prompt(self, desc, meme=False, painter=None):
        is_self = wants_self(desc)
        qwen = painter is self.cloud or (painter is self.comfy and self.comfy.mode == "qwen")
        flux = painter is self.cf
        caption = ""
        prompt = ""
        self_desc = (self.cfg.get("COMFY_SELF_ZH") or DEFAULT_SELF_ZH) if qwen else self.self_tags
        if self.brain is not None and getattr(self.brain, "ready", lambda: [])():
            lang = ("用中文寫一段完整的畫面描述（主體、動作、表情、背景、光線、畫風）" if qwen else
                    "write ONE vivid English paragraph (subject, action, expression, background, lighting, "
                    "art style: anime illustration), under 80 words, no text in the image" if flux else
                    "write an English Stable Diffusion prompt as comma-separated danbooru-style tags (max 40 tags)")
            sys_p = ("你是畫圖提示詞助手。只輸出一個 JSON 物件，不要其他文字。\n"
                     "prompt: %s。內容必須是全年齡、不色情、不血腥。\n" % lang)
            if is_self and flux:
                sys_p += f"畫的是「{_PN}」本人；她的外觀會另外加上，你只要寫姿勢、表情、場景、光線。\n"
            elif is_self:
                sys_p += f"畫的是「{_PN}」本人，prompt 一定要包含她的外觀：%s\n" % self_desc
            if meme:
                sys_p += ("這是一張梗圖。另外給 caption：一句 16 個字以內、好笑的繁體中文梗圖標語，"
                          f"口氣是傲嬌的{_PT}「{_PN}」，叫使用者「{_PU}」；也給 tags：3～5 個繁體中文關鍵字陣列。\n"
                          '格式：{"prompt": "...", "caption": "...", "tags": ["..."]}')
            else:
                sys_p += '格式：{"prompt": "..."}'
            try:
                _, out = self.brain.ask(sys_p, [{"role": "user", "content": desc or "隨便一個好笑的日常主題"}])
                j = parse_json_obj(out)
                prompt = str(j.get("prompt") or "").strip()
                caption = str(j.get("caption") or "").strip()
                tags = j.get("tags") if isinstance(j.get("tags"), list) else []
            except Exception as e:
                print("[寫提示詞失敗，改用原文] %s" % str(e)[:120])
                tags = []
        else:
            tags = []
        if not prompt:
            prompt = desc or "a cute whale plushie"
            if is_self:
                prompt = self_desc + ("，" if qwen else ", ") + prompt
        if is_self and flux:
            prompt = with_look(prompt)
        elif is_self and not qwen and "blue hair" not in prompt:
            prompt = self.self_tags + ", " + prompt
        if not qwen and not flux and self.prefix and not prompt.startswith(self.prefix):
            prompt = self.prefix + " " + prompt
        if meme and not caption:
            caption = (desc or f"今天也是被{_PU}氣到的一天")[:16]
        return prompt, caption, [str(t) for t in tags][:6]

    def _save_gen(self, png):
        name = datetime.now().strftime("%Y%m%d-%H%M%S") + "_%s.png" % secrets.token_hex(2)
        (GEN_DIR / name).write_bytes(png)
        return name

    def draw(self, desc, on_tick=None):
        """回傳 dict(url, file, prompt)。"""
        pt, why = self.painter()
        if pt is None:
            raise MediaError(why)
        prompt, _, _ = self.write_prompt(desc, painter=pt)
        png = pt.draw(prompt, self.negative, guess_shape(desc), on_tick=on_tick)
        name = self._save_gen(png)
        return dict(url="/media/gen/" + urllib.parse.quote(name), file=name, prompt=prompt)

    def make_meme(self, topic, on_tick=None):
        pt, why = self.painter()
        if pt is None:
            raise MediaError(why)
        prompt, caption, tags = self.write_prompt(topic, meme=True, painter=pt)
        png = pt.draw(prompt, self.negative, "square", on_tick=on_tick)
        png2, ok = caption_image(png, caption, self.cfg)
        it = self.memes.add(png2, caption, tags or ([topic] if topic else []), prompt=prompt)
        return dict(url="/media/meme/" + urllib.parse.quote(it["file"]), id=it["id"], caption=caption,
                    captioned=ok)

    def save_as_meme(self, gen_file, caption):
        p = GEN_DIR / Path(gen_file).name
        if not p.is_file():
            raise MediaError("找不到這張圖")
        png, _ = caption_image(p.read_bytes(), caption, self.cfg) if caption else (p.read_bytes(), False)
        it = self.memes.add(png, caption or p.stem, [caption] if caption else [], by=f"{_PU}存的")
        return dict(url="/media/meme/" + urllib.parse.quote(it["file"]), id=it["id"], caption=it["caption"])

    def meme_payload(self, it):
        return dict(url="/media/meme/" + urllib.parse.quote(it["file"]), id=it["id"], caption=it.get("caption", ""))

    def file_for(self, kind, name):
        base = GEN_DIR if kind == "gen" else MEME_DIR if kind == "meme" else None
        if base is None:
            return None
        name = Path(urllib.parse.unquote(name)).name
        p = base / name
        if p.suffix.lower() in IMG_EXT and p.is_file():
            return p
        return None
