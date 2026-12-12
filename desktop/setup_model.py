# -*- coding: utf-8 -*-
"""
把「已解壓」的 Live2D 模型（預設找 大肥鱼.model3.json，可用 STAGE_MODEL 改）整理到 Demo.exe 要的位置：
    <Demo.exe 資料夾>/Resources/大肥鱼/大肥鱼.model3.json ...

它會自己往下找含有「大肥鱼.model3.json」的資料夾（不管你解壓到哪、資料夾名稱多長），
只複製執行時要用的檔案，不碰 131MB 的 PSD。
找不到解壓的資料夾時，才會去找 zip 檔。

用法：  python setup_model.py            （自動找）
        python setup_model.py 路徑        （指定解壓資料夾或 zip）
"""
import os
import shutil
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
# 模型名稱＝model3.json 的主檔名（也是 Resources 底下的資料夾名）。
# 預設是 Live2D Stage 調校用的參考模型名；換別的模型：先設環境變數 STAGE_MODEL=<你的模型名> 再執行。
NAME = os.getenv("STAGE_MODEL", "").strip() or "大肥鱼"
MODEL_JSON = NAME + ".model3.json"
SKIP_SUFFIX = (".vtube.json", ".vbridger")
SKIP_NAMES = {"items_pinned_to_model.json", NAME + ".png"}
SKIP_DIRS = {"psd", "web", "audio", "__pycache__", "FrameworkShaders", "SampleShaders"}


def find_stage_dir():
    for d in [HERE] + sorted(HERE.glob("live2d-stage-native*")):
        if (d / "Demo.exe").exists():
            return d
    return HERE


def find_extracted(roots, dest, max_depth=5):
    """在 roots 底下找含 大肥鱼.model3.json 的資料夾（跳過目的地本身）。"""
    seen = set()
    for root in roots:
        root = Path(root)
        if not root.is_dir() or root in seen:
            continue
        seen.add(root)
        base_depth = len(root.parts)
        for cur, dirs, files in os.walk(root):
            cur = Path(cur)
            if len(cur.parts) - base_depth >= max_depth:
                dirs[:] = []
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            if MODEL_JSON in files and cur.resolve() != dest.resolve():
                return cur
    return None


def keep(rel_parts):
    base = rel_parts[-1]
    if base in SKIP_NAMES or base.endswith(SKIP_SUFFIX):
        return False
    return not any(p in SKIP_DIRS for p in rel_parts[:-1])


def copy_tree(src, dest):
    n = 0
    for cur, dirs, files in os.walk(src):
        cur = Path(cur)
        rel_dir = cur.relative_to(src)
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            parts = rel_dir.parts + (f,)
            if not keep(parts):
                continue
            out = dest.joinpath(*parts)
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(cur / f, out)
            n += 1
    return n


def entry_name(i):
    if i.flag_bits & 0x800:
        return i.filename
    try:
        return i.filename.encode("cp437").decode("utf-8")
    except Exception:
        return i.filename


def extract_zip(zp, dest):
    n = 0
    with zipfile.ZipFile(zp) as z:
        for i in z.infolist():
            name = entry_name(i)
            if i.is_dir() or MODEL_JSON not in "".join(entry_name(x) for x in z.infolist() if x.filename.endswith("json")):
                continue
            # 以 model3.json 所在的資料夾當根
            root = next(entry_name(x).rsplit("/", 1)[0] + "/" for x in z.infolist()
                        if entry_name(x).endswith("/" + MODEL_JSON) or entry_name(x) == MODEL_JSON)
            if not name.startswith(root):
                continue
            parts = tuple(name[len(root):].split("/"))
            if not keep(parts):
                continue
            out = dest.joinpath(*parts)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(z.read(i))
            n += 1
    return n


def main():
    stage = find_stage_dir()
    dest = stage / "Resources" / NAME

    if (dest / MODEL_JSON).exists():
        print("已經設定好了：%s" % dest)
        print("直接雙擊 test_connection.bat 就可以了。")
        return 0

    arg = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    dest.mkdir(parents=True, exist_ok=True)

    n = 0
    if arg and arg.is_file() and arg.suffix.lower() == ".zip":
        n = extract_zip(arg, dest)
    else:
        roots = [arg] if arg else [stage, HERE, stage.parent]
        src = find_extracted(roots, dest)
        if src:
            print("找到解壓好的模型：%s" % src)
            n = copy_tree(src, dest)
        else:
            zips = sorted(stage.glob("DeepSeek*.zip")) + sorted(HERE.glob("DeepSeek*.zip"))
            if zips:
                print("沒找到解壓的資料夾，改用 zip：%s" % zips[0])
                n = extract_zip(zips[0], dest)

    if (dest / MODEL_JSON).exists():
        print("完成：複製 %d 個檔案 → %s" % (n, dest))
        return 0
    print("失敗：找不到「%s」。" % MODEL_JSON)
    print("請確認模型已經解壓，且在 %s 底下（或用 setup_model.bat 後面加上資料夾路徑）。" % stage)
    return 1


if __name__ == "__main__":
    sys.exit(main())
