# 32 機總覽（camera_wall）

獨立的小程式：一個視窗 4 列 × 8 欄，同時顯示 32 台攝影機（純預覽，沒有錄影功能）。
每行最左邊的「第 N 行」checkbox 可以一次開 / 關該行 8 台。

## 執行
1. `config.example.ini` 複製成 `config.ini`，填入相機帳密（32 台共用）
2. 雙擊 `start.bat`：第一次會自動建立 `.venv`、安裝 `requirements.txt`（需先裝好 Python 3.11+），
   並自動下載 `ffmpeg.exe`、`ffprobe.exe`、`go2rtc.exe`（見下方「需要的外部檔案」）
   - 安裝中斷或失敗，下次執行會自動重裝；改了 `requirements.txt` 也會自動重裝
   - 或自己裝：`pip install -r requirements.txt`、`python download_deps.py` 後 `python main.py`

## 改相機
- IP：`main.py` 最上面的 `IP_PREFIX`、`IP_LAST`（目前 10.30.3.1~20、35~46）
- 名稱：`main.py` 的 `camera_name()`。**改名要同步改 `go2rtc.yaml` 的 stream 名**，不然連不到。

## 需要的外部檔案（不進版控，自動下載）
三個 exe 都要放在專案根目錄（跟 `main.py` 同一層）。`start.bat` 每次啟動前會跑 `download_deps.py`，
用 SHA256 比對三個 exe：缺少或版本不對才下載，都正確就直接略過（不連網）。

- 下載失敗（例如電腦不能上網）只會警告，程式照常啟動，沿用現有的檔案；
  根目錄沒有 ffmpeg / ffprobe 時會改用 PATH 上的
- 強制重新下載：`python download_deps.py --force`（App 要先關掉，執行中的 exe 無法覆蓋）
- 升版：改 `download_deps.py` 裡 `DEPS` 的網址、zip 內路徑和 exe 的 SHA256，再改下表。
  其他電腦 pull 之後下次啟動就會自動換成新版
- 無法連外時，照下表的網址手動下載，放到專案根目錄也可以

| 檔案 | 下載（版本固定，跟 `download_deps.py` 相同） | 版本 |
|---|---|---|
| `ffmpeg.exe`、`ffprobe.exe` | [ffmpeg-8.1.1-essentials_build.zip](https://github.com/GyanD/codexffmpeg/releases/download/8.1.1/ffmpeg-8.1.1-essentials_build.zip)（gyan.dev 的 build），解壓後從 `bin/` 取出這兩個檔 | 8.1.1 essentials |
| `go2rtc.exe` | [go2rtc_win64.zip](https://github.com/AlexxIT/go2rtc/releases/download/v1.9.14/go2rtc_win64.zip)，解壓即得 | 1.9.14 |

確認：在專案資料夾執行 `ffmpeg -version`、`go2rtc -version` 有印出版本即可。

## 注意
不要跟原本的 PTZ 錄影 App 同時開：兩邊都會啟動 go2rtc（port 8554）。

`utils/` 是從主專案複製來的，之後主專案修 bug 不會自動同步過來。`utils/stream_thread.py` 為了方便跟主專案對照，保留原本的錄影程式碼，但本程式不會用到。
`camera_wall/multi_camera_tab.py` 已改寫成純預覽版本，跟主專案的 `ptz_control/multi_camera_tab.py` 不同。
