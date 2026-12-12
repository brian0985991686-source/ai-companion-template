# -*- coding: utf-8 -*-
"""
部署時準備「不能放進公開 GitHub 倉庫」的檔案   setup_assets.py

Render 的 Build Command 設成：
    pip install -r requirements.txt && python setup_assets.py

它會做兩件事（都只在 Render 的機器上，不會進你的 GitHub）：
  1. 下載 Live2D Cubism Core（live2dcubismcore.min.js）到 webapp/vendor/
     ── 這是 Live2D 公司的專有授權檔案，不能放進開源倉庫。執行這一步代表你自己同意
        Live2D Proprietary Software License Agreement：
        https://www.live2d.com/eula/live2d-proprietary-software-license-agreement_en.html
     設 LIVE2D_ACCEPT_LICENSE=1 才會下載（沒設就跳過，網頁版沒有 Live2D，但聊天照常）。
  2. （可選）設了 MODEL_ZIP_URL 就把你的 Live2D 模型 zip 下載解壓到 webapp/models/
     ── 模型請放在只有你拿得到的地方（例如私人雲端硬碟的直連網址），不要放公開倉庫。
        MODEL_ZIP_URL 是網址，等同密碼，請設在 Render 的環境變數，不要寫進程式。
"""
import io
import os
import sys
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
CORE_URL = "https://cubism.live2d.com/sdk-web/cubismcore/live2dcubismcore.min.js"
CORE_OUT = os.path.join(HERE, "webapp", "vendor", "live2dcubismcore.min.js")
MODELS_DIR = os.path.join(HERE, "webapp", "models")


def fetch(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": "ai-companion-template/1.0 (setup_assets)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def core():
    if os.path.isfile(CORE_OUT) and os.path.getsize(CORE_OUT) > 1000:
        print("Cubism Core：已經有了")
        return
    if os.getenv("LIVE2D_ACCEPT_LICENSE", "").strip() != "1":
        print("Cubism Core：跳過（要網頁版 Live2D，請先讀 Live2D 授權條款，同意後在 Render 設 LIVE2D_ACCEPT_LICENSE=1）")
        return
    try:
        data = fetch(CORE_URL)
        if len(data) < 1000:
            raise RuntimeError("檔案太小")
        os.makedirs(os.path.dirname(CORE_OUT), exist_ok=True)
        with open(CORE_OUT, "wb") as f:
            f.write(data)
        print(f"Cubism Core：下載完成（{len(data)} bytes）")
    except Exception as e:
        print(f"⚠️ Cubism Core 下載失敗：{e}。請到 https://www.live2d.com/en/sdk/download/web/ 手動下載。")


def model():
    url = os.getenv("MODEL_ZIP_URL", "").strip()
    if not url:
        print("Live2D 模型：沒設 MODEL_ZIP_URL，跳過（模型也可以放在你的私人倉庫 webapp/models/）")
        return
    try:
        data = fetch(url, timeout=300)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            root = os.path.realpath(MODELS_DIR)
            n = 0
            for info in z.infolist():
                name = info.filename
                if not (info.flag_bits & 0x800):
                    try:
                        name = name.encode("cp437").decode("utf-8")
                    except Exception:
                        pass
                out = os.path.realpath(os.path.join(root, name))
                if not out.startswith(root + os.sep):
                    continue                      # 防止 zip 裡有 ../ 跑出資料夾
                if info.is_dir():
                    os.makedirs(out, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(out), exist_ok=True)
                with open(out, "wb") as f:
                    f.write(z.read(info))
                n += 1
        print(f"Live2D 模型：解壓 {n} 個檔案到 webapp/models/")
    except Exception as e:
        print(f"⚠️ Live2D 模型下載失敗：{str(e)[:200]}")


if __name__ == "__main__":
    core()
    model()
    sys.exit(0)
