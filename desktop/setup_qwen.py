# -*- coding: utf-8 -*-
"""
千問 Qwen-Image 2.1 模型下載＋檢查（給 ComfyUI 用）  setup_qwen.py

雙擊「安裝出圖工具.bat」會跑這個。它會：
  1. 找你電腦上的 ComfyUI（或讀 settings.txt 的 COMFY_DIR=）
  2. 從 ModelScope 官方（Comfy-Org/Qwen-Image-2.1）下載三個模型檔，約 14GB，可斷點續傳
  3. 每個檔案下載完都比對 SHA256，對不上就刪掉（避免壞檔）

檔名、大小、SHA256 抄自 dsh-qwen-paint（MIT）的 scripts/setup.mjs。
  python setup_qwen.py            檢查＋下載
  python setup_qwen.py --check    只檢查，不下載
"""
from persona import NAME as _PN, USER as _PU, TITLE as _PT, DESC as _PD
import hashlib
import os
import shutil
import sys
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO_BASE = "https://modelscope.cn/models/Comfy-Org/Qwen-Image-2.1/resolve/master/"
MODELS = [
    ("diffusion_models", "qwen_image_2.1_int8_convrot.safetensors", 7256783064,
     "cb74113cb03faecd79611b01fd7fd642f0aa60d6f0b95086abee214d75eaa57d", "出圖主模型"),
    ("text_encoders", "qwen3vl_8b_w4a8.safetensors", 6312105364,
     "7754425e55e7bea2bfde4dde59a4cc236cb44e5ee9c215ea66ef8d47012824eb", "文字編碼器"),
    ("vae", "qwen_image_2.1_vae_bf16.safetensors", 675509688,
     "bb21f7473051e1ac368515dd3f2e15cd44d7a11748ee8823e1ddca3e4876b7c9", "VAE"),
]

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def gb(n):
    return "%.2f GB" % (n / 2 ** 30)


def setting(name):
    p = HERE / "settings.txt"
    if p.exists():
        for line in p.read_text(encoding="utf-8-sig", errors="replace").splitlines():
            line = line.strip()
            if line.startswith(name + "="):
                return line.split("=", 1)[1].strip().strip('"')
    return ""


def looks_like_comfy(d):
    d = Path(d)
    return (d / "main.py").is_file() or (d / "ComfyUI" / "main.py").is_file() or (d / "models" / "checkpoints").is_dir()


def find_comfy():
    home = Path.home()
    cands = [setting("COMFY_DIR"), os.environ.get("COMFYUI_DIR", ""),
             r"D:\ComfyUI", r"C:\ComfyUI", r"D:\ComfyUI_windows_portable", r"C:\ComfyUI_windows_portable",
             str(home / "ComfyUI"), str(home / "Documents" / "ComfyUI"), str(home / "Desktop" / "ComfyUI"),
             str(home / "Desktop" / "ComfyUI_windows_portable"), str(home / "Downloads" / "ComfyUI_windows_portable")]
    for c in cands:
        if c and looks_like_comfy(c):
            d = Path(c)
            if (d / "ComfyUI_windows_portable").is_dir() and not (d / "main.py").exists():
                d = d / "ComfyUI_windows_portable"
            return d
    return None


def models_root(d):
    inner = d / "ComfyUI" / "models"
    return inner if inner.is_dir() else d / "models"


def sha256_of(p):
    h = hashlib.sha256()
    done, size, last = 0, p.stat().st_size, 0
    with open(p, "rb") as f:
        while True:
            b = f.read(8 * 2 ** 20)
            if not b:
                break
            h.update(b)
            done += len(b)
            if time.time() - last > 3:
                last = time.time()
                print("    驗證中 %d%%" % (done * 100 // max(1, size)), flush=True)
    return h.hexdigest()


def download(url, dest, total):
    part = dest.with_name(dest.name + ".part")
    for attempt in range(1, 9):
        have = part.stat().st_size if part.exists() else 0
        if have >= total:
            break
        req = urllib.request.Request(url, headers={"User-Agent": "dafeiyu-setup/1.0", "Range": "bytes=%d-" % have})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                mode = "ab" if (have and r.status == 206) else "wb"
                if mode == "wb":
                    have = 0
                t0, last, got = time.time(), 0, 0
                with open(part, mode) as f:
                    while True:
                        b = r.read(4 * 2 ** 20)
                        if not b:
                            break
                        f.write(b)
                        got += len(b)
                        if time.time() - last > 3:
                            last = time.time()
                            speed = got / max(1, time.time() - t0)
                            print("    %s / %s  （%.1f MB/s）" % (gb(have + got), gb(total), speed / 2 ** 20), flush=True)
        except Exception as e:
            print("    中斷了（%s），%d 秒後接著下…" % (str(e)[:80], 5 * attempt))
            time.sleep(5 * attempt)
    if not part.exists() or part.stat().st_size != total:
        return False
    os.replace(part, dest)
    return True


def main():
    check_only = "--check" in sys.argv
    print("=" * 60)
    print(f" 千問 Qwen-Image 2.1 模型（給{_PN}畫圖用）")
    print("=" * 60)
    comfy = find_comfy()
    if not comfy:
        print("\n✗ 找不到 ComfyUI。")
        print("  1. 先裝 ComfyUI（N 卡：下載 ComfyUI_windows_portable_nvidia.7z，解壓到 D:\\ComfyUI）")
        print("     https://github.com/comfyanonymous/ComfyUI/releases")
        print("  2. 如果放在別的地方，在 settings.txt 加一行  COMFY_DIR=你的ComfyUI資料夾")
        print("  3. 再雙擊一次「安裝出圖工具.bat」")
        return 1
    root = models_root(comfy)
    print("\nComfyUI：%s\n模型資料夾：%s" % (comfy, root))
    need = [(d, n, s, h, note) for d, n, s, h, note in MODELS if not ((root / d / n).is_file() and (root / d / n).stat().st_size == s)]
    for d, n, s, h, note in MODELS:
        ok = (root / d / n).is_file() and (root / d / n).stat().st_size == s
        print("  %s %-44s %s（%s）" % ("✓" if ok else "✗", n, gb(s), note))
    if not need:
        print(f"\n✓ 三個模型都在了。開 ComfyUI，然後在{_PN}的聊天視窗說「畫一隻柴犬」試試看。")
        return 0
    total = sum(s for _, _, s, _, _ in need)
    free = shutil.disk_usage(root if root.exists() else comfy).free
    print("\n還要下載 %s，這顆硬碟剩 %s。" % (gb(total), gb(free)))
    if free < total + 2 * 2 ** 30:
        print("✗ 空間不夠（至少要多留 2GB）。清出空間或把 ComfyUI 搬到別顆硬碟再來。")
        return 1
    if check_only:
        return 0
    ans = input("\n要開始下載嗎？會花一段時間，中途斷了重跑會接著下。(y/N) ").strip().lower()
    if ans not in ("y", "yes"):
        print("已取消。")
        return 0
    for d, n, s, h, note in need:
        dest = root / d / n
        dest.parent.mkdir(parents=True, exist_ok=True)
        print("\n▶ %s（%s，%s）" % (n, note, gb(s)))
        if not download(REPO_BASE + n, dest, s):
            print("✗ 下載沒完成，再雙擊一次會接著下。")
            return 1
        print("    下載完成，驗證 SHA256…")
        if sha256_of(dest) != h:
            dest.unlink()
            print("✗ 檔案驗證失敗，已刪除。再雙擊一次重新下載。")
            return 1
        print("    ✓ 驗證通過")
    print(f"\n✓ 全部完成。重開 ComfyUI，再開{_PN}的聊天視窗，說「畫一隻柴犬」試試看。")
    print("  ⚠ ComfyUI 要夠新才有千問 2.1 的節點；畫圖時如果說找不到 TextEncodeQwenImage21，請先更新 ComfyUI。")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n已中斷，下次重跑會接著下。")
