"""
AI Router：Gemini（主要）→ Groq（第一備援）→ OpenRouter（第二備援）。

- 所有服務商收到的是同一份 ChatRequest（同樣的人設、記憶、聊天歷史、自身行為），
  所以切換服務商不會造成記憶中斷。
- 免費模型白名單 + 零付費保護：不在白名單的模型一律拒絕。
- 一次請求只會成功一次，不會因為切換而重複回覆。
- 嚴格限制重試：每個模型每輪最多一次、最多 MAX_ROUNDS 輪、總時間上限。
"""
import asyncio
import json
import time
from dataclasses import dataclass, replace
from typing import Optional

import config as C
from text_utils import strip_think


# ---------------- 資料結構 ----------------
@dataclass
class ChatRequest:
    system: str
    turns: list                      # [{"role": "user"|"assistant", "content": str}]
    image: Optional[tuple] = None    # (bytes, mime)
    max_tokens: int = 300
    temperature: float = 0.9


@dataclass
class RouterResult:
    text: str
    provider: str
    model: str


class ProviderError(Exception):
    def __init__(self, message, status=None, auth=False):
        super().__init__(message)
        self.status = status
        self.auth = auth


class AllProvidersFailed(Exception):
    def __init__(self, last_error):
        super().__init__(f"all providers failed: {str(last_error)[:150]}")
        self.last_error = last_error


# ---------------- 免費模型保護 ----------------
def free_model_allowed(provider, model, extra=C.EXTRA_FREE_MODELS):
    if provider == "openrouter":
        # 這條規則不能被環境變數繞過
        return model == "openrouter/free" or model.endswith(":free")
    return model in C.FREE_MODELS.get(provider, set()) or model in extra


def filter_models(provider, requested, extra=C.EXTRA_FREE_MODELS):
    ok, rejected = [], []
    for m in requested:
        (ok if free_model_allowed(provider, m, extra) else rejected).append(m)
    if rejected:
        print(f"⚠️ 零付費保護：{provider} 拒絕不在免費白名單的模型 {rejected}")
    return ok


def is_zero_price(pricing):
    keys = ("prompt", "completion", "request", "image", "web_search", "internal_reasoning")
    try:
        return all(float(pricing[k]) == 0 for k in keys if pricing.get(k) is not None)
    except (TypeError, ValueError):
        return False


def is_auth_error(status, message=""):
    if status == 401:
        return True
    return status == 403 and "key" in str(message).lower()


def merge_turns(turns):
    """相鄰同角色訊息合併（部分 OpenAI 相容端點要求角色交錯）。"""
    out = []
    for t in turns:
        if out and out[-1]["role"] == t["role"]:
            out[-1]["content"] += "\n" + t["content"]
        else:
            out.append({"role": t["role"], "content": t["content"]})
    return out


# ---------------- 服務商 ----------------
class Provider:
    name = "base"
    supports_images = False

    def __init__(self, models):
        self.models = list(models)

    async def generate(self, model, req):
        raise NotImplementedError


class GeminiProvider(Provider):
    name = "gemini"
    supports_images = True

    def __init__(self, api_key, models):
        super().__init__(models)
        self.api_key = api_key
        self._client = None

    def _get_client(self):
        if self._client is None:
            from google import genai
            self._client = genai.Client(api_key=self.api_key)
        return self._client

    async def generate(self, model, req):
        from google.genai import types

        contents = []
        last = len(req.turns) - 1
        for i, t in enumerate(req.turns):
            role = "user" if t["role"] == "user" else "model"
            parts = [{"text": t["content"]}]
            if req.image and i == last and t["role"] == "user":
                parts = [types.Part.from_bytes(data=req.image[0], mime_type=req.image[1]),
                         {"text": t["content"]}]
            contents.append({"role": role, "parts": parts})
        cfg = types.GenerateContentConfig(
            system_instruction=req.system,
            max_output_tokens=req.max_tokens,
            temperature=req.temperature,
        )
        try:
            resp = await self._get_client().aio.models.generate_content(
                model=model, contents=contents, config=cfg
            )
        except Exception as e:
            status = getattr(e, "code", None) or getattr(e, "status_code", None)
            status = status if isinstance(status, int) else None
            raise ProviderError(f"gemini {model}: {str(e)[:150]}", status=status,
                                auth=is_auth_error(status, str(e))) from e
        return resp.text


class OpenAICompatProvider(Provider):
    """Groq 與 OpenRouter 都是 OpenAI 相容格式。"""
    url = ""
    headroom = 0  # 推理型模型要多留一些 token 給思考

    def __init__(self, api_key, models, extra_headers=None):
        super().__init__(models)
        self.api_key = api_key
        self.extra_headers = extra_headers or {}

    def _payload(self, model, req):
        return {
            "model": model,
            "messages": [{"role": "system", "content": req.system}] + merge_turns(req.turns),
            "max_tokens": req.max_tokens + self.headroom,
            "temperature": req.temperature,
        }

    @staticmethod
    def _parse(name, body):
        try:
            data = json.loads(body)
        except ValueError as e:
            raise ProviderError(f"{name}: invalid json") from e
        if isinstance(data, dict) and data.get("error"):
            err = data["error"]
            code = err.get("code") if isinstance(err, dict) else None
            raise ProviderError(f"{name}: {str(err)[:150]}",
                                status=code if isinstance(code, int) else None)
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as e:
            raise ProviderError(f"{name}: unexpected response shape") from e
        if isinstance(content, list):
            content = "".join(p.get("text", "") for p in content if isinstance(p, dict))
        text = strip_think(content or "")
        if not text:
            raise ProviderError(f"{name}: empty response")
        return text

    async def generate(self, model, req):
        import aiohttp

        headers = {"Authorization": f"Bearer {self.api_key}",
                   "Content-Type": "application/json", **self.extra_headers}
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.url, json=self._payload(model, req), headers=headers,
                    timeout=aiohttp.ClientTimeout(total=C.REQUEST_TIMEOUT),
                ) as r:
                    status, body = r.status, await r.text()
        except asyncio.TimeoutError:
            raise
        except Exception as e:
            raise ProviderError(f"{self.name} network: {str(e)[:100]}") from e
        if status != 200:
            raise ProviderError(f"{self.name} {status}: {body[:150]}", status=status,
                                auth=is_auth_error(status, body))
        return self._parse(self.name, body)


class GroqProvider(OpenAICompatProvider):
    name = "groq"
    url = "https://api.groq.com/openai/v1/chat/completions"

    def _payload(self, model, req):
        p = super()._payload(model, req)
        if model.startswith("openai/gpt-oss"):
            p["reasoning_effort"] = "low"
            p["max_tokens"] += 512
        return p


class OpenRouterProvider(OpenAICompatProvider):
    name = "openrouter"
    url = "https://openrouter.ai/api/v1/chat/completions"
    headroom = 512
    MODELS_URL = "https://openrouter.ai/api/v1/models"
    FREE_TTL = 6 * 3600

    def __init__(self, api_key, models):
        super().__init__(api_key, models, extra_headers={"X-Title": "AI Companion"})
        self.free_ids = None          # None = 還沒查到，退回只用 ":free" 後綴規則
        self._checked_at = 0.0

    def _payload(self, model, req):
        p = super()._payload(model, req)
        p["reasoning"] = {"effort": "low", "exclude": True}
        return p

    async def _ensure_free_ids(self):
        if time.time() - self._checked_at < self.FREE_TTL:
            return
        try:
            import aiohttp
            async with aiohttp.ClientSession() as session:
                async with session.get(self.MODELS_URL,
                                       timeout=aiohttp.ClientTimeout(total=10)) as r:
                    data = await r.json()
            self.free_ids = {m["id"] for m in data.get("data", [])
                             if is_zero_price(m.get("pricing", {}))}
            self._checked_at = time.time()
        except Exception as e:
            print(f"OpenRouter 模型價格查詢失敗（改用 :free 規則）：{str(e)[:80]}")
            self._checked_at = time.time() - self.FREE_TTL + 600  # 10 分鐘後再查

    async def generate(self, model, req):
        if not free_model_allowed("openrouter", model):
            raise ProviderError(f"refused: {model} is not a free model")
        await self._ensure_free_ids()
        if model != "openrouter/free" and self.free_ids is not None and model not in self.free_ids:
            raise ProviderError(f"refused: {model} is not currently priced at 0")
        return await super().generate(model, req)


class MistralProvider(OpenAICompatProvider):
    name = "mistral"
    url = "https://api.mistral.ai/v1/chat/completions"


class NvidiaProvider(OpenAICompatProvider):
    name = "nvidia"
    url = "https://integrate.api.nvidia.com/v1/chat/completions"


# ---------------- Router ----------------
class AIRouter:
    def __init__(self, providers, cooldown=C.MODEL_COOLDOWN_SEC, timeout=C.REQUEST_TIMEOUT,
                 max_rounds=C.MAX_ROUNDS, budget=C.TOTAL_BUDGET, round_pause=C.ROUND_PAUSE_SEC,
                 clock=time.monotonic, sleep=asyncio.sleep):
        self.providers = [p for p in providers if p.models]
        self.cooldown, self.timeout = cooldown, timeout
        self.max_rounds, self.budget, self.round_pause = max_rounds, budget, round_pause
        self.clock, self.sleep = clock, sleep
        self.model_blocked = {}
        self.provider_blocked = {}

    def available(self):
        return bool(self.providers)

    def _candidates(self, now):
        cands = [(p, m) for p in self.providers
                 if self.provider_blocked.get(p.name, 0) <= now for m in p.models]
        if not cands:  # 全部服務商都被停用時，仍照原順序試一遍
            cands = [(p, m) for p in self.providers for m in p.models]
        ready = [c for c in cands if self.model_blocked.get((c[0].name, c[1]), 0) <= now]
        return ready + [c for c in cands if c not in ready]

    @staticmethod
    def _adapt(req, provider):
        if req.image is None or provider.supports_images:
            return req
        turns = [dict(t) for t in req.turns]
        if turns and turns[-1]["role"] == "user":
            turns[-1]["content"] += "\n（對方傳了一張圖片，但你現在看不到內容，請自然地請他說明一下。）"
        return replace(req, turns=turns, image=None)

    async def generate(self, req):
        start = self.clock()
        last = None
        primary = None
        for rnd in range(self.max_rounds):
            for prov, model in self._candidates(self.clock()):
                if primary is None:
                    primary = (prov.name, model)
                if last is not None and self.clock() - start > self.budget:
                    raise AllProvidersFailed(last)
                # 這次請求中途才被停用的服務商（例如金鑰錯誤），剩下的模型不用再試
                if self.provider_blocked.get(prov.name, 0) > self.clock() and last is not None:
                    continue
                try:
                    text = await asyncio.wait_for(
                        prov.generate(model, self._adapt(req, prov)), timeout=self.timeout
                    )
                    text = (text or "").strip()
                    if not text:
                        raise ProviderError("empty response")
                    if (prov.name, model) != primary:
                        print(f"目前使用備援：{prov.name}/{model}")
                    return RouterResult(text, prov.name, model)
                except Exception as e:  # CancelledError 不會被攔截
                    last = e
                    self.model_blocked[(prov.name, model)] = self.clock() + self.cooldown
                    if isinstance(e, ProviderError) and e.auth:
                        self.provider_blocked[prov.name] = self.clock() + C.AUTH_BLOCK_SEC
                    print(f"⚠️ {prov.name}/{model} 失敗：{str(e)[:100]}，換下一個")
            if rnd < self.max_rounds - 1:
                await self.sleep(self.round_pause)
        raise AllProvidersFailed(last or ProviderError("no provider configured"))


# ---------------- 組裝 ----------------
def has_any_provider():
    return bool(C.GEMINI_API_KEY or C.GEMINI_API_KEY_DIARY or C.GROQ_API_KEY
                or C.OPENROUTER_API_KEY or C.MISTRAL_API_KEY or C.NVIDIA_API_KEY)


def _make_provider(name, purpose):
    """依名稱建立服務商。沒有金鑰、或沒有任何通過免費白名單的模型，就回傳 None（自動略過）。"""
    if name == "gemini":
        key = C.GEMINI_API_KEY_DIARY if purpose == "diary" else C.GEMINI_API_KEY
        models = C.GEMINI_DIARY_MODELS if purpose == "diary" else C.GEMINI_CHAT_MODELS
        cls = GeminiProvider
    elif name == "groq":
        key, models, cls = C.GROQ_API_KEY, C.GROQ_MODELS, GroqProvider
    elif name == "openrouter":
        key, models, cls = C.OPENROUTER_API_KEY, C.OPENROUTER_MODELS, OpenRouterProvider
    elif name == "mistral":
        key, models, cls = C.MISTRAL_API_KEY, C.MISTRAL_MODELS, MistralProvider
    elif name == "nvidia":
        key, models, cls = C.NVIDIA_API_KEY, C.NVIDIA_MODELS, NvidiaProvider
    else:
        print(f"⚠️ 不認識的服務商名稱：{name}（可用：gemini、groq、openrouter、mistral、nvidia）")
        return None
    if not key:
        return None
    allowed = filter_models(name, models)
    return cls(key, allowed) if allowed else None


def _build(order, purpose):
    providers = []
    for name in order:
        p = _make_provider(name.strip().lower(), purpose)
        if p:
            providers.append(p)
    return AIRouter(providers)


def build_routers():
    """回傳 (對話 router, 日記 router)。順序由 CHAT_PROVIDER_ORDER / DIARY_PROVIDER_ORDER 決定。"""
    return _build(C.CHAT_PROVIDER_ORDER, "chat"), _build(C.DIARY_PROVIDER_ORDER, "diary")