"""下載 ffmpeg.exe、ffprobe.exe、go2rtc.exe 到專案根目錄（start.bat 啟動前會自動呼叫）。

每個 exe 都釘了 SHA256：檔案已存在且內容相符就跳過；缺檔或內容不同（例如 DEPS 升版了）才下載。
平常啟動只會對三個檔案算一次 hash（約 0.2 秒），不會連網。
下載失敗只印警告：start.bat 仍會啟動程式，沿用現有的檔案（ffmpeg / ffprobe 還能退回用 PATH 上的）。

    python download_deps.py           # 補齊缺少的、更新版本不對的
    python download_deps.py --force   # 全部重新下載覆蓋

升版：改 DEPS 的 url 和 files（zip 內路徑、檔名、exe 的 SHA256），並同步改 README 的版本與網址。
SHA256 可以用 PowerShell 的 Get-FileHash 算，大小寫都可以。
只用標準函式庫，還沒裝 requirements.txt 也能跑。
"""
import argparse
import hashlib
import os
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.abspath(__file__))

DEPS = [
    {
        "name": "FFmpeg 8.1.1 essentials（gyan.dev）",
        "url": "https://github.com/GyanD/codexffmpeg/releases/download/8.1.1/ffmpeg-8.1.1-essentials_build.zip",
        # (zip 內路徑, 專案根目錄的檔名, 該 exe 的 SHA256)
        "files": [
            ("ffmpeg-8.1.1-essentials_build/bin/ffmpeg.exe", "ffmpeg.exe",
             "228d7a8556258de907fdb55f36850078ebc7680b84ec30d84ea02e99bec1d1eb"),
            ("ffmpeg-8.1.1-essentials_build/bin/ffprobe.exe", "ffprobe.exe",
             "0fde260f5abd35c9cafd96f594cc76365a780c1b73a90e35b6a3409ea1db1bf0"),
        ],
        # 根目錄沒有時，程式會改用 PATH 上的（utils/stream_thread.py、utils/camera_check.py）
        "path_fallback": True,
    },
    {
        "name": "go2rtc 1.9.14",
        "url": "https://github.com/AlexxIT/go2rtc/releases/download/v1.9.14/go2rtc_win64.zip",
        "files": [
            ("go2rtc.exe", "go2rtc.exe",
             "923d57252e8139a69c52e4acc1e399a640244a8ef457fd9b7267a25847d68f8c"),
        ],
        "path_fallback": False,
    },
]


class DepsError(Exception):
    """原因已知的失敗，訊息直接給使用者看。"""


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def _why_install(name: str, want: str, force: bool):
    """回傳要下載的原因；不用下載回 None。"""
    path = os.path.join(ROOT, name)
    if not os.path.isfile(path):
        return "缺少"
    if force:
        return "--force"
    if _sha256(path) != want.lower():
        return "版本與 download_deps.py 指定的不同"
    return None


def _in_use(path: str) -> bool:
    """Windows 不能寫入執行中的 exe：開不了寫入模式就當作被佔用。"""
    try:
        with open(path, "r+b"):
            return False
    except FileNotFoundError:
        return False
    except PermissionError:
        return True


def _remove_quietly(path: str) -> None:
    try:
        os.remove(path)
    except OSError:
        pass


def _download(url: str, dest: str) -> None:
    """下載到 dest 並顯示進度。會吃 HTTP(S)_PROXY 環境變數。"""
    with urllib.request.urlopen(url, timeout=30) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while chunk := r.read(1 << 20):
            f.write(chunk)
            done += len(chunk)
            if total:
                print(f"\r  {done / total:6.1%}  {done >> 20}/{total >> 20} MB", end="", flush=True)
    print()


def _install(dep: dict, todo: list) -> None:
    """下載 dep 的 zip，把 todo 裡的 exe 解壓、驗證 SHA256 後換上。"""
    busy = [name for _, name, _ in todo if _in_use(os.path.join(ROOT, name))]
    if busy:
        raise DepsError(f"{'、'.join(busy)} 正在執行（App 還開著，或上次當掉留下的程序），"
                        f"無法更新；關掉後再執行一次")
    print(f"[deps] 下載 {dep['name']} ...\n  {dep['url']}")
    staged = []   # (暫存檔, 目的檔)
    # ignore_cleanup_errors：防毒軟體可能還在掃剛下載的 zip，刪不掉就留給系統清
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        zpath = os.path.join(tmp, "dl.zip")
        _download(dep["url"], zpath)
        try:
            # 先全部解壓到暫存檔並驗證，都沒問題才一起換上，避免 ffmpeg / ffprobe 只換一半
            with zipfile.ZipFile(zpath) as z:
                for member, name, want in todo:
                    # 暫存檔名不重複：同時跑兩個 start.bat 也不會寫到同一個檔
                    fd, part = tempfile.mkstemp(dir=ROOT, prefix=f".{name}.", suffix=".part")
                    staged.append((part, os.path.join(ROOT, name)))
                    h = hashlib.sha256()
                    with os.fdopen(fd, "wb") as out, z.open(member) as src:
                        while chunk := src.read(1 << 20):
                            out.write(chunk)
                            h.update(chunk)
                    if h.hexdigest() != want.lower():
                        raise DepsError(f"{name} 的 SHA256 不符（下載的檔案損毀，或來源被換掉）\n"
                                        f"  預期 {want.lower()}\n  實際 {h.hexdigest()}")
            for part, dest in staged:
                os.replace(part, dest)
                print(f"  -> {os.path.basename(dest)}")
        finally:
            for part, _ in staged:
                _remove_quietly(part)   # 已換上的暫存檔不存在，忽略


def _explain(e: Exception) -> str:
    if isinstance(e, DepsError):
        return str(e)
    if isinstance(e, urllib.error.HTTPError):
        return f"{e}\n  下載網址可能失效，請檢查 download_deps.py 的 url"
    if isinstance(e, (urllib.error.URLError, TimeoutError, ConnectionError)):
        return f"{e}\n  連不到下載網址：請檢查網路，或用 HTTPS_PROXY 環境變數設定 proxy"
    if isinstance(e, PermissionError):
        return f"{e}\n  沒有寫入權限，或檔案正被其他程式使用"
    return f"{type(e).__name__}: {e}"


def _fallback_note(name: str, path_fallback: bool) -> str:
    """安裝失敗後，程式實際會用到哪個檔案。"""
    if os.path.isfile(os.path.join(ROOT, name)):
        return "先沿用專案根目錄現有的檔案（版本可能不同）"
    found = shutil.which(name) if path_fallback else None
    if found:
        return f"程式會改用 PATH 上的 {found}（版本可能不同）"
    return "找不到可用的檔案，程式無法正常運作"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="下載 ffmpeg.exe / ffprobe.exe / go2rtc.exe 到專案根目錄")
    ap.add_argument("--force", action="store_true", help="已存在也重新下載並覆蓋")
    args = ap.parse_args(argv)

    ok = True
    for dep in DEPS:
        todo = []
        for member, name, want in dep["files"]:
            why = _why_install(name, want, args.force)
            if why:
                print(f"[deps] {name}：{why}")
                todo.append((member, name, want))
        if not todo:
            continue
        try:
            _install(dep, todo)
        except Exception as e:
            ok = False
            print(f"[deps] {dep['name']} 安裝失敗：{_explain(e)}", file=sys.stderr)
            for _, name, _ in todo:
                print(f"  {name}：{_fallback_note(name, dep['path_fallback'])}", file=sys.stderr)
    if not ok:
        print(f"[deps] 也可以照 README「需要的外部檔案」手動下載，放到 {ROOT}", file=sys.stderr)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
