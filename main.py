"""32 機總覽：獨立視窗，4 列 × 8 欄同時預覽 32 台攝影機（純顯示，無錄影）。
每行最左邊的 checkbox 可一次開 / 關該行 8 台。

啟動：start.bat，或在本資料夾執行 python main.py

- 32 台帳密都一樣，從本資料夾的 config.ini 讀。
- IP 前三段相同（IP_PREFIX），最後一段見 IP_LAST（.1~.20、.35~.46，共 32 台）。
- 名稱必須跟 go2rtc.yaml 的 stream 名一致（go2rtc 模式下連 rtsp://127.0.0.1:8554/<名稱>）：
  .1~.20 = Rot01~Rot20、.35~.46 = Rot21~Rot32（改名要連 go2rtc.yaml 一起改）。
- 畫面排列是 S 型：第 1、3 行左到右，第 2、4 行右到左。

注意：不要跟原本的 PTZ 錄影 App 同時開，兩邊都會啟動 go2rtc（同一個 port 8554）。
"""
import sys
import os
import multiprocessing as mp

IP_PREFIX = "10.30.3."
IP_LAST   = list(range(1, 21)) + list(range(35, 47))   # .1~.20、.35~.46
COUNT     = len(IP_LAST)   # 32
COLS      = 8              # 每行 8 隻

# 格子小，預覽縮到 320×180、15fps 就夠，省 pipe 頻寬與 CPU
PREVIEW_SIZE = (320, 180)
UI_FPS       = 15


def camera_name(n: int) -> str:
    """IP 最後一段 → 相機名稱（要跟 go2rtc.yaml 的 stream 名一致）。"""
    if 1 <= n <= 20:
        return f"Rot{n:02d}"      # .1~.20  → Rot01~Rot20
    if 35 <= n <= 46:
        return f"Rot{n - 14:02d}" # .35~.46 → Rot21~Rot32
    return f"Cam{n:02d}"


def _run():
    from PyQt5.QtWidgets import QApplication, QMainWindow
    from PyQt5.QtGui import QIcon

    from camera_wall.multi_camera_tab import MultiCameraTab
    from utils.icons_utils import resource_path
    from utils.stream_thread import maybe_start_go2rtc, stop_go2rtc

    class CameraWall(QMainWindow):
        def __init__(self):
            super().__init__()
            self.setWindowTitle(f"{COUNT} 機總覽")
            self.setWindowIcon(QIcon(resource_path("./icons/video-camera.png")))

            self._go2rtc_proc = maybe_start_go2rtc()
            if self._go2rtc_proc is not None:
                import time
                time.sleep(1.0)   # 等 go2rtc 綁好 RTSP port 再連

            ips   = [f"{IP_PREFIX}{n}" for n in IP_LAST]
            names = [camera_name(n) for n in IP_LAST]

            self.wall = MultiCameraTab(
                camera_ips=ips, camera_names=names,
                rows=(COUNT + COLS - 1) // COLS, cols=COLS,
                preview_size=PREVIEW_SIZE, ui_fps=UI_FPS,
            )
            self.setCentralWidget(self.wall)

        def closeEvent(self, event):
            self.wall.close()
            stop_go2rtc(self._go2rtc_proc)
            super().closeEvent(event)

    app = QApplication(sys.argv)
    _warn_if_credentials_unset()
    window = CameraWall()
    window.setMinimumSize(960, 540)
    window.showMaximized()
    sys.exit(app.exec_())


def _setup_utf8_console():
    """終端機中文 log 不亂碼：主控台字碼頁切 UTF-8，stdout/stderr 也用 UTF-8；
    PYTHONIOENCODING 讓 multiprocessing 的相機 worker 行程也繼承。"""
    os.environ["PYTHONIOENCODING"] = "utf-8"
    if sys.platform == "win32":
        try:
            import ctypes, atexit
            k32 = ctypes.windll.kernel32
            old_cp = k32.GetConsoleOutputCP()
            if old_cp and old_cp != 65001 and k32.SetConsoleOutputCP(65001):
                atexit.register(k32.SetConsoleOutputCP, old_cp)
        except Exception:
            pass
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _warn_if_credentials_unset():
    """config.ini 沒填帳密時直接跳視窗講清楚，免得以為是網路問題。"""
    from PyQt5.QtWidgets import QMessageBox
    from utils.app_config import get_camera_credentials
    from utils.camera_check import credentials_look_unset
    user, pwd = get_camera_credentials()
    if credentials_look_unset(user, pwd):
        print("[config] ⚠ 相機帳密未設定（config.ini 不存在或仍是範本值）")
        QMessageBox.warning(
            None, "相機帳密未設定",
            "config.ini 不存在，或帳密仍是範本值（your_camera_user / your_camera_password）。\n\n"
            "請在本資料夾把 config.example.ini 複製成 config.ini，填入相機帳密後重新啟動。")


def _chdir_to_app_dir():
    """icons/、ffmpeg.exe、go2rtc.exe 都是相對工作目錄找的 → 切到本檔所在資料夾。"""
    if not getattr(sys, "frozen", False):
        os.chdir(os.path.dirname(os.path.abspath(__file__)))


if __name__ == "__main__":
    _chdir_to_app_dir()
    _setup_utf8_console()
    os.environ.setdefault("OPENCV_VIDEOIO_TIMEOUT_MSEC", "5000")
    mp.freeze_support()
    _run()
