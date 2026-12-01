# 32 機總覽（camera_wall）

獨立的小程式：一個視窗 4 列 × 8 欄，同時預覽 32 台攝影機（每格可勾選錄影）。

## 執行
1. 安裝套件：`pip install -r requirements.txt`
2. `config.example.ini` 複製成 `config.ini`，填入相機帳密（32 台共用）
3. 雙擊 `start.bat`，或 `python main.py`

## 改相機
- IP：`main.py` 最上面的 `IP_PREFIX`、`IP_LAST`（目前 10.30.3.1~20、35~46）
- 名稱：`main.py` 的 `camera_name()`。**改名要同步改 `go2rtc.yaml` 的 stream 名**，不然連不到。

## 需要的外部檔案（不進版控，手動放在本資料夾）
`ffmpeg.exe`、`ffprobe.exe`、`go2rtc.exe`

## 注意
不要跟原本的 PTZ 錄影 App 同時開：兩邊都會啟動 go2rtc（port 8554）。

`utils/`、`camera_wall/multi_camera_tab.py`（主專案中位於 `ptz_control/`）、`wsdl/` 是從主專案複製來的，之後主專案修 bug 不會自動同步過來。
