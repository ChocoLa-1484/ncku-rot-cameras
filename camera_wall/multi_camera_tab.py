"""32 機牆主畫面：rows×cols 格線純預覽（無錄影）。

每一行最左邊一個 checkbox，一次開 / 關該行 8 台相機的預覽連線。
"""
from PyQt5.QtWidgets import (
    QWidget, QGridLayout, QGraphicsView, QGraphicsScene, QLabel, QFrame,
    QVBoxLayout, QHBoxLayout, QCheckBox, QSizePolicy,
)
from PyQt5.QtCore import Qt, QTimer, QSize
from PyQt5.QtGui import QFont
from utils.stream_thread import StreamThread
from utils.ui_utils import fit_grid_cell_size, grid_minimum_size_hint

# health_timer：偵測 worker 死掉並自動重連。同一支連續重連失敗這麼多次就放棄，
# 直到使用者把該行取消再勾選才歸零。
HEALTH_CHECK_INTERVAL_MS = 15000
MAX_RECONNECT_ATTEMPTS   = 3
# 依序連線的間隔：一次連 32 台會同時撞 RTSP handshake
STARTUP_INTERVAL_MS      = 300
CELL_MIN_W               = 112


class MultiCameraTab(QWidget):
    def __init__(self, camera_ips, camera_names, rows, cols,
                 preview_size=None, ui_fps=15):
        super().__init__()
        self.rows, self.cols = rows, cols
        self.preview_size = preview_size
        self.ui_fps = ui_fps
        self.camera_sources = list(camera_ips)
        self.camera_names = list(camera_names)
        n = len(self.camera_sources)

        self.scenes, self.views, self.threads = [], [], []
        self.row_checkboxes = []
        self.pending_cameras = []
        self._reconnect_fails = [0] * n

        self.layout = QVBoxLayout(self)

        # ── 上方狀態列 ─────────────────────────────────────────────────
        top = QHBoxLayout()
        self.status_label = QLabel()
        self.status_label.setFont(QFont("Segoe UI", 14))
        top.addWidget(self.status_label)
        top.addStretch(1)
        self.top_hbox = top
        self.layout.addLayout(top)
        self.layout.addStretch(1)

        # ── 攝影機格線：第 0 欄是每行的開關，第 1..cols 欄是畫面 ─────────
        grid_container = QHBoxLayout()
        grid_container.addStretch(1)
        self.grid = QGridLayout()
        self.grid.setContentsMargins(10, 8, 10, 8)
        self.grid.setHorizontalSpacing(6)
        self.grid.setVerticalSpacing(4)
        self.grid.setAlignment(Qt.AlignCenter)
        grid_container.addLayout(self.grid)
        grid_container.addStretch(1)
        self.layout.addLayout(grid_container)
        self.layout.addStretch(1)

        for r in range(rows):
            row_idx = [r * cols + c for c in range(cols) if r * cols + c < n]
            chk = QCheckBox(f"第{r + 1}行")
            chk.setFont(QFont("Segoe UI", 14, QFont.Bold))
            chk.setChecked(True)
            chk.setEnabled(bool(row_idx))
            if row_idx:
                chk.setToolTip("開 / 關這一行：" + "、".join(self.camera_names[i] for i in row_idx))
            chk.toggled.connect(lambda on, rr=r: self._on_row_toggle(rr, on))
            self.grid.addWidget(chk, r, 0, alignment=Qt.AlignCenter)
            self.row_checkboxes.append(chk)

            for c in range(cols):
                idx = r * cols + c
                # S 型排列：偶數行（第 1、3 行）左到右，奇數行（第 2、4 行）右到左
                col = c if r % 2 == 0 else cols - 1 - c
                self.grid.addWidget(self._build_cell(idx, n), r, col + 1, alignment=Qt.AlignCenter)
                if idx < n:
                    self.pending_cameras.append(idx)

        self.startup_timer = QTimer(self)
        self.startup_timer.timeout.connect(self._start_next_camera)
        self.startup_timer.start(STARTUP_INTERVAL_MS)

        self.health_timer = QTimer(self)
        self.health_timer.setInterval(HEALTH_CHECK_INTERVAL_MS)
        self.health_timer.timeout.connect(self._restart_dead_threads)
        self.health_timer.start()

        self._refresh_status()

    def _build_cell(self, idx: int, n: int) -> QWidget:
        scene = QGraphicsScene(self)
        view = QGraphicsView(self)
        view.setScene(scene)
        view.setFixedSize(220, 124)   # 初始值，resizeEvent 會依視窗大小重算
        view.setStyleSheet("background-color: black; border: 1px solid #666;")
        view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        view.setFrameShape(QFrame.NoFrame)
        view.setInteractive(False)
        scene.setSceneRect(0, 0, view.width(), view.height())

        label = QLabel(self.camera_names[idx] if idx < n else "No Camera", self)
        label.setFont(QFont("Segoe UI", 14, QFont.Bold))
        # 格子縮小時標籤不要撐寬該欄，寧可文字被裁掉
        label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        if idx < n:
            label.setToolTip(f"{self.camera_names[idx]}  IP: {self.camera_sources[idx]}")

        cell = QWidget(self)
        vbox = QVBoxLayout(cell)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(1)
        vbox.addWidget(view)
        vbox.addWidget(label)

        self.scenes.append(scene)
        self.views.append(view)
        self.threads.append(None)
        return cell

    # ── 每行開關 ───────────────────────────────────────────────────────
    def _row_of(self, idx: int) -> int:
        return idx // self.cols

    def _row_enabled(self, idx: int) -> bool:
        return self.row_checkboxes[self._row_of(idx)].isChecked()

    def _on_row_toggle(self, row: int, on: bool):
        for c in range(self.cols):
            idx = row * self.cols + c
            if idx >= len(self.camera_sources):
                break
            if on:
                self._reconnect_fails[idx] = 0   # 重新勾選 → 允許 health_timer 再重試
                self._connect_camera(idx)
            else:
                self._disconnect_camera(idx)
        self._refresh_status()

    def _refresh_status(self):
        n_rows = sum(1 for ck in self.row_checkboxes if ck.isChecked() and ck.isEnabled())
        n_cams = sum(1 for i in range(len(self.camera_sources)) if self._row_enabled(i))
        self.status_label.setText(f"顯示中：{n_rows}/{len(self.row_checkboxes)} 行，"
                                  f"{n_cams}/{len(self.camera_sources)} 台")

    def _connect_camera(self, idx: int):
        if self.threads[idx] is not None and self.threads[idx].isRunning():
            return
        self.scenes[idx].clear()
        if idx not in self.pending_cameras:
            self.pending_cameras.append(idx)
        if not self.startup_timer.isActive():
            self.startup_timer.start(STARTUP_INTERVAL_MS)

    def _disconnect_camera(self, idx: int):
        if idx in self.pending_cameras:
            self.pending_cameras.remove(idx)
        th = self.threads[idx]
        if th is not None:
            # 必須等 run() 真正退出再放掉最後一個 ref，否則
            # "QThread: Destroyed while thread is still running" → 整支程式 crash。
            self.threads[idx] = None
            try:
                th.stop()
                th.wait(1500)
            except Exception:
                pass
        self._show_text(idx, "已關閉", Qt.gray)

    def _show_text(self, idx: int, text: str, color, reason: str = ""):
        scene, view = self.scenes[idx], self.views[idx]
        scene.clear()
        txt = scene.addText(text)
        txt.setDefaultTextColor(color)
        txt.setFont(QFont("Arial", 10, QFont.Bold))
        if reason:
            txt.setPos(4, 4)
            why = scene.addText(reason)
            why.setDefaultTextColor(Qt.yellow)
            why.setFont(QFont("Arial", 8))
            why.setTextWidth(max(60, view.width() - 8))
            why.setPos(4, 26)
        else:
            r = txt.boundingRect()
            txt.setPos(max(0, (view.width() - r.width()) / 2),
                       max(0, (view.height() - r.height()) / 2))

    # ── 串流 ───────────────────────────────────────────────────────────
    def _new_thread(self, idx: int) -> StreamThread:
        kw = {"ui_fps": self.ui_fps}
        if self.preview_size:
            kw["preview_size"] = self.preview_size
        else:
            kw["use_substream"] = True
        th = StreamThread(self.scenes[idx], self.views[idx],
                          camera_ip=self.camera_sources[idx],
                          camera_name=self.camera_names[idx], **kw)
        self.threads[idx] = th
        th.start()
        return th

    def _start_next_camera(self):
        if not self.pending_cameras:
            self.startup_timer.stop()
            return
        idx = self.pending_cameras.pop(0)
        if not self._row_enabled(idx):   # 排隊中途該行被關掉
            return
        self._new_thread(idx)

    def _restart_dead_threads(self):
        for i, t in enumerate(self.threads):
            if t is None or i >= len(self.camera_sources):
                continue
            if t.isRunning():
                self._reconnect_fails[i] = 0
                continue
            if not self._row_enabled(i):
                continue
            name = self.camera_names[i]
            if self._reconnect_fails[i] >= MAX_RECONNECT_ATTEMPTS:
                if self._reconnect_fails[i] == MAX_RECONNECT_ATTEMPTS:
                    self._reconnect_fails[i] += 1   # 只印一次
                    why = getattr(t, "last_error", None) or "原因不明"
                    print(f"[{name}] 連續重連失敗 {MAX_RECONNECT_ATTEMPTS} 次，停止重試。"
                          f"原因：{why}。排除後把該行取消再勾選。")
                    self._show_text(i, "連線失敗，停止重試", Qt.red, why)
                continue
            self._reconnect_fails[i] += 1
            print(f"[{name}] health_timer 重連中…（第 {self._reconnect_fails[i]}/{MAX_RECONNECT_ATTEMPTS} 次）")
            self._new_thread(i)

    # ── 視窗縮放時格子等比縮放（16:9）────────────────────────────────
    def resizeEvent(self, event):
        super().resizeEvent(event)
        cell_w, cell_h = fit_grid_cell_size(self, self.views, rows=self.rows, cols=self.cols,
                                            min_w=CELL_MIN_W)
        for view, scene in zip(self.views, self.scenes):
            if view.width() != cell_w or view.height() != cell_h:
                view.setFixedSize(cell_w, cell_h)
                scene.setSceneRect(0, 0, cell_w, cell_h)

    def minimumSizeHint(self):
        # 不讓 setFixedSize 的格子把視窗最小尺寸撐大
        hint = grid_minimum_size_hint(self, self.views, rows=self.rows, cols=self.cols,
                                      min_w=CELL_MIN_W)
        m = QWidget.layout(self).contentsMargins()
        top_w = self.top_hbox.minimumSize().width() + m.left() + m.right()
        return QSize(max(hint.width(), top_w), hint.height())

    # ── 清理 ───────────────────────────────────────────────────────────
    def closeEvent(self, event):
        self.startup_timer.stop()
        self.health_timer.stop()
        # 先全部 stop()（內部會 join worker process），再 wait() 確認 run() 退出
        for t in self.threads:
            if t:
                try: t.stop()
                except Exception: pass
        for t in self.threads:
            if t:
                try: t.wait(1500)
                except Exception: pass
        if event: event.accept()

    def close(self):
        self.closeEvent(None)
