"""獨立啟動網頁版 App（本機測試用，不需要 DISCORD_TOKEN）。"""
import asyncio
import os

from aiohttp import web

import config as C
import tts as tts_mod
import web_app
from ai_router import build_routers, has_any_provider
from chat_service import ChatService
from memory import MemoryManager


async def main():
    if not has_any_provider():
        print("錯誤：至少要設定 GEMINI_API_KEY、GROQ_API_KEY、OPENROUTER_API_KEY、MISTRAL_API_KEY、NVIDIA_API_KEY 其中一個！")
        raise SystemExit(1)

    import persona as persona_mod
    persona = persona_mod.persona_text()

    memory = MemoryManager(C.DB_PATH)
    chat_router, _ = build_routers()
    service = ChatService(memory, chat_router, persona)
    tts_settings = tts_mod.load_tts_settings()

    app = web.Application(client_max_size=16 * 1024 * 1024)
    web_app.setup_web_routes(app, service, memory, tts_settings)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", 10000))
    await web.TCPSite(runner, "0.0.0.0", port).start()
    print(f"獨立網頁伺服器已啟動：http://127.0.0.1:{port}")
    await asyncio.Event().wait()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
