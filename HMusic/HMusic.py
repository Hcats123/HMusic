from pathlib import Path
import random, os, sys

os.environ["QT_LOGGING_RULES"] = "qt.multimedia*=false;*.debug=false"
os.environ["AV_LOG_LEVEL"] = "quiet"

import numpy as np

from PySide6.QtCore import (
    Qt, QTimer, QUrl, Signal, QEvent, QPoint, QRectF, QObject,
)
from PySide6.QtGui import (
    QAction, QActionGroup, QColor, QGuiApplication, QIcon, QPainter,
    QPainterPath, QPalette, QPen, QPixmap,
)
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
# --- 新增: 用于音频设备管理 ---
from PySide6.QtMultimedia import QMediaDevices, QAudioDevice

try:
    from PySide6.QtMultimedia import QAudioFormat
except ImportError:
    QAudioFormat = None

try:
    from PySide6.QtMultimedia import QAudioBufferOutput
except ImportError:
    QAudioBufferOutput = None

from PySide6.QtWidgets import (
    QAbstractButton, QApplication, QFileDialog, QHBoxLayout, QLabel,
    QMainWindow, QMenu, QMessageBox, QSizePolicy, QSlider,
    QSystemTrayIcon, QVBoxLayout, QWidget, QWidgetAction,
)

AUDIO_EXTENSIONS = (".mp3", ".wav", ".ogg", ".flac", ".m4a", ".aac", ".opus")
LOOP_MODE_ORDER = ("list", "single", "shuffle", "none")
LOOP_MODE_TEXT = {
    "single": "单曲循环", "list": "列表循环",
    "shuffle": "随机播放", "none": "不循环",
}


class IconButton(QAbstractButton):
    """使用 QPainter 自绘图标的按钮，自动跟随系统深浅主题。"""

    def __init__(self, icon_name: str, parent=None, size: int = 40,
                 checkable: bool = False, tooltip: str | None = None):
        super().__init__(parent)
        self.icon_name = icon_name
        self.volume = 100
        self.loop_mode = "list"
        self._hover = False

        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

        if checkable:
            self.setCheckable(True)
        if tooltip:
            self.setToolTip(tooltip)

    def setIconName(self, name: str):
        self.icon_name = name
        self.update()

    def setVolume(self, value: int):
        self.volume = max(0, min(100, int(value)))
        self.update()

    def setLoopMode(self, mode: str):
        self.loop_mode = mode
        self.update()

    def enterEvent(self, event):
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        self.update()
        super().leaveEvent(event)

    def changeEvent(self, event):
        if event.type() in (
            QEvent.Type.PaletteChange,
            QEvent.Type.ApplicationPaletteChange,
            QEvent.Type.StyleChange,
        ):
            self.update()
        super().changeEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        palette = self.palette()
        fg_role = QPalette.ColorRole.WindowText
        fg = (palette.color(fg_role) if self.isEnabled()
              else palette.color(QPalette.ColorGroup.Disabled, fg_role))
        accent = palette.color(QPalette.ColorRole.Highlight)

        if self._hover or self.isDown():
            bg = QColor(accent)
            bg.setAlpha(80 if self.isDown() else 32)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(bg)
            painter.drawRect(self.rect().adjusted(2, 2, -2, -2))

        painter.save()
        painter.translate(self.rect().center())
        scale = min(self.width(), self.height()) / 44.0
        painter.scale(scale, scale)

        handler = getattr(self, f"_draw_{self.icon_name}", None)
        if handler is not None:
            handler(painter, fg)

        painter.restore()
        painter.end()

    def _draw_play(self, p, fg):
        path = QPainterPath()
        path.moveTo(-5, -9)
        path.lineTo(-5, 9)
        path.lineTo(9, 0)
        path.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fg)
        p.drawPath(path)

    def _draw_pause(self, p, fg):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fg)
        p.drawRoundedRect(QRectF(-7, -8, 5, 16), 2, 2)
        p.drawRoundedRect(QRectF(2, -8, 5, 16), 2, 2)

    def _draw_prev(self, p, fg):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fg)
        p.drawRoundedRect(QRectF(-10, -8, 3, 16), 1.5, 1.5)
        path = QPainterPath()
        path.moveTo(7, -8)
        path.lineTo(7, 8)
        path.lineTo(-4, 0)
        path.closeSubpath()
        p.drawPath(path)

    def _draw_next(self, p, fg):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fg)
        p.drawRoundedRect(QRectF(7, -8, 3, 16), 1.5, 1.5)
        path = QPainterPath()
        path.moveTo(-7, -8)
        path.lineTo(-7, 8)
        path.lineTo(4, 0)
        path.closeSubpath()
        p.drawPath(path)

    def _draw_loop(self, p, fg):
        pen = QPen(fg, 2.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

        if self.loop_mode == "shuffle":
            path1 = QPainterPath()
            path1.moveTo(-10, 4)
            path1.cubicTo(-4, 4, 2, -4, 8, -4)
            p.drawPath(path1)
            p.drawLine(8, -4, 4.5, -6.5)
            p.drawLine(8, -4, 5.5, -0.5)

            path2 = QPainterPath()
            path2.moveTo(-10, -4)
            path2.cubicTo(-4, -4, 2, 4, 8, 4)
            p.drawPath(path2)
            p.drawLine(8, 4, 4.5, 6.5)
            p.drawLine(8, 4, 5.5, 0.5)
            return

        if self.loop_mode == "single":
            rect = QRectF(-8.5, -8.5, 17, 17)
            p.drawArc(rect, 175 * 16, -145 * 16)
            p.drawLine(7.0, -4.8, 4.0, -7.5)
            p.drawLine(7.0, -4.8, 3.3, -2.0)

            cx, cy, r = 5.0, 5.0, 5.2
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fg)
            p.drawEllipse(QRectF(cx - r, cy - r, r * 2, r * 2))

            font = p.font()
            font.setPixelSize(9)
            font.setBold(True)
            p.setFont(font)
            p.setPen(self.palette().color(QPalette.ColorRole.Window))
            p.drawText(QRectF(cx - r, cy - r, r * 2, r * 2),
                       Qt.AlignmentFlag.AlignCenter, "1")
            return

        rect = QRectF(-8, -8, 16, 16)
        p.drawArc(rect, 165 * 16, -135 * 16)
        p.drawLine(6.9, -4.0, 4.0, -6.4)
        p.drawLine(6.9, -4.0, 3.6, -1.2)
        p.drawArc(rect, -15 * 16, -135 * 16)
        p.drawLine(-6.9, 4.0, -4.0, 6.4)
        p.drawLine(-6.9, 4.0, -3.6, 1.2)

        if self.loop_mode == "none":
            p.drawLine(-9.5, -9.5, 9.5, 9.5)

    def _draw_speed(self, p, fg):
        pen = QPen(fg, 2.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

        rect = QRectF(-10, -8, 20, 20)
        p.drawArc(rect, 30 * 16, 120 * 16)
        p.drawLine(0, -8, 0, -4.5)
        p.drawLine(-8.5, -2.0, -6.0, -1.2)
        p.drawLine(8.5, -2.0, 6.0, -1.2)
        p.drawLine(0, 4, 5.5, -5.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fg)
        p.drawEllipse(QRectF(-1.8, 2.2, 3.6, 3.6))

    def _draw_pin(self, p, fg):
        p.save()
        if not self.isChecked():
            p.rotate(45)
        path = QPainterPath()
        path.moveTo(-4.5, -11)
        path.lineTo(4.5, -11)
        path.lineTo(4.5, -6.5)
        path.lineTo(10.5, -1.5)
        path.lineTo(3.2, -1.5)
        path.lineTo(3.2, 11)
        path.lineTo(-3.2, 11)
        path.lineTo(-3.2, -1.5)
        path.lineTo(-10.5, -1.5)
        path.lineTo(-4.5, -6.5)
        path.closeSubpath()
        pen = QPen(fg, 2.7)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(path)
        p.restore()

    def _draw_volume(self, p, fg):
        path = QPainterPath()
        path.moveTo(-10, -3.2)
        path.lineTo(-5.5, -3.2)
        path.lineTo(0.5, -8.0)
        path.lineTo(0.5, 8.0)
        path.lineTo(-5.5, 3.2)
        path.lineTo(-10, 3.2)
        path.closeSubpath()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fg)
        p.drawPath(path)

        pen = QPen(fg, 2.1)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

        if self.volume <= 0:
            p.drawLine(3.0, -4.5, 9.0, 4.5)
            p.drawLine(3.0, 4.5, 9.0, -4.5)
            return

        cx = 0.5
        waves = 1 if self.volume < 34 else 2 if self.volume < 67 else 3
        radii = [(4.0, 4.6), (6.6, 7.2), (9.2, 9.6)]
        for rx, ry in radii[:waves]:
            rect = QRectF(cx - rx, -ry, rx * 2, ry * 2)
            p.drawArc(rect, -52 * 16, 104 * 16)

    def _draw_tray(self, p, fg):
        pen = QPen(fg, 2.8)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawLine(11.5, -11.5, 11.5, 11.5)
        p.drawLine(-11.5, 11.5, 11.5, 11.5)
        p.drawLine(-10.5, -10.5, 4.5, 4.5)
        p.drawLine(4.5, -3.5, 4.5, 4.5)
        p.drawLine(-3.5, 4.5, 4.5, 4.5)


class SeekSlider(QSlider):
    seek_requested = Signal(int)

    def __init__(self, parent=None):
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.setRange(0, 100)
        self.setSingleStep(1)
        self.setPageStep(10)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._dragging = False

    def is_dragging(self) -> bool:
        return self._dragging

    def _seek(self, event):
        if self.width() <= 0:
            return
        ratio = max(0.0, min(1.0, event.position().x() / self.width()))
        value = round(ratio * 100)
        self.setValue(value)
        self.seek_requested.emit(value)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self._seek(event)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._dragging and event.buttons() & Qt.MouseButton.LeftButton:
            self._seek(event)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._dragging:
            self._dragging = False
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        event.ignore()


class WaveformBackground(QWidget):
    def __init__(self, parent=None, n_bars: int = 64):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.n_bars = n_bars
        self._levels = [0.0] * n_bars
        self._target = [0.0] * n_bars
        self._timer = QTimer(self)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._animate)
        self._timer.start()

    def set_levels(self, levels):
        if not levels:
            self._target = [0.0] * self.n_bars
            return
        if len(levels) == self.n_bars:
            self._target = list(levels)
        else:
            src = np.linspace(0.0, 1.0, len(levels))
            dst = np.linspace(0.0, 1.0, self.n_bars)
            self._target = np.interp(dst, src, levels).tolist()

    def _animate(self):
        changed = False
        for i in range(self.n_bars):
            t = self._target[i]
            c = self._levels[i]
            if t > c:
                self._levels[i] = t
                changed = True
            else:
                nv = c * 0.88 + t * 0.12
                if abs(nv - c) > 1e-4:
                    self._levels[i] = nv
                    changed = True
                else:
                    self._levels[i] = t
        if changed:
            self.update()

    def paintEvent(self, event):
        if not any(self._levels):
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        palette = self.palette()
        accent = palette.color(QPalette.ColorRole.Highlight)
        if not accent.isValid() or accent.alpha() == 0:
            accent = QColor("#3b82f6")

        w, h = self.width(), self.height()
        if w <= 0 or h <= 0:
            painter.end()
            return

        slot = w / self.n_bars
        bar_w = max(1.5, slot * 0.6)
        bottom_margin = 8
        max_h = h - bottom_margin * 2

        for i, level in enumerate(self._levels):
            level = max(0.0, min(1.0, level))
            if level < 0.01:
                continue
            bar_h = max(1.0, level * max_h)
            x = i * slot + (slot - bar_w) / 2
            y = h - bottom_margin - bar_h
            color = QColor(accent)
            color.setAlpha(int(60 + level * 160))
            painter.fillRect(QRectF(x, y, bar_w, bar_h), color)
        painter.end()


class AudioAnalyzer(QObject):
    levels_ready = Signal(list)

    def __init__(self, n_bars: int = 64, parent=None):
        super().__init__(parent)
        self.n_bars = n_bars
        self._buffer_output = None
        if QAudioBufferOutput is not None:
            self._buffer_output = QAudioBufferOutput(self)
            self._buffer_output.audioBufferReceived.connect(self._on_buffer)

    def attach_to_player(self, player):
        if self._buffer_output is not None:
            try:
                player.setAudioBufferOutput(self._buffer_output)
            except Exception:
                pass

    def _on_buffer(self, buffer):
        try:
            fmt = buffer.format()
            sr = int(fmt.sampleRate())
            channels = int(fmt.channelCount())
            raw = buffer.data()
            if raw is None:
                return

            if QAudioFormat is not None:
                sf = fmt.sampleFormat()
                if sf == QAudioFormat.SampleFormat.Int16:
                    data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
                elif sf == QAudioFormat.SampleFormat.Int32:
                    data = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
                elif sf == QAudioFormat.SampleFormat.Float:
                    data = np.frombuffer(raw, dtype=np.float32).copy()
                elif sf == QAudioFormat.SampleFormat.UInt8:
                    data = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
                else:
                    return
            else:
                data = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0

            if data.size == 0:
                return

            if channels > 1:
                usable = (len(data) // channels) * channels
                data = data[:usable].reshape(-1, channels).mean(axis=1)

            if len(data) < 16:
                return

            window = np.hanning(len(data))
            spectrum = np.abs(np.fft.rfft(data * window))
            spectrum = spectrum * 2.0 / len(data)
            freqs = np.fft.rfftfreq(len(data), d=1.0 / sr)

            f_min = 40.0
            f_max = min(16000.0, sr / 2.0)
            if f_max <= f_min:
                return

            edges = np.logspace(np.log10(f_min), np.log10(f_max), self.n_bars + 1)
            levels = np.zeros(self.n_bars, dtype=np.float32)
            for i in range(self.n_bars):
                mask = (freqs >= edges[i]) & (freqs < edges[i + 1])
                if np.any(mask):
                    levels[i] = float(np.max(spectrum[mask]))
                else:
                    center = 0.5 * (edges[i] + edges[i + 1])
                    idx = int(np.argmin(np.abs(freqs - center)))
                    levels[i] = float(spectrum[idx])

            levels = np.sqrt(np.clip(levels * 2.0, 0.0, 1.0))
            self.levels_ready.emit(levels.tolist())
        except Exception:
            pass


class HMusicWindow(QMainWindow):
    def __init__(self, initial_file: str | None = None):
        super().__init__()
        self.file_path: str | None = None
        self.file_list: list[str] = []
        self.stays_on_top = False
        self.loop_mode = "list"
        self.playback_rate = 1.0

        self.list_menu = None
        self.volume_menu: QMenu | None = None
        self.speed_menu: QMenu | None = None
        self._speed_actions: dict[float, QAction] = {}

        # --- 新增: 设备菜单与设备管理器 ---
        self.device_menu: QMenu | None = None
        self.media_devices: QMediaDevices | None = None

        self.tray_icon: QSystemTrayIcon | None = None
        self.tray_menu: QMenu | None = None
        self.tray_show_action: QAction | None = None
        self.tray_play_action: QAction | None = None
        self.tray_prev_action: QAction | None = None
        self.tray_next_action: QAction | None = None
        self.tray_quit_action: QAction | None = None

        self._icon_buttons: list[IconButton] = []
        self._tray_hint_shown = False
        self._last_progress_tooltip_value = -1

        self.setWindowTitle("HMusic")
        self.resize(400, 100)
        self.setMinimumSize(640, 150)
        self.setWindowIcon(self.make_text_icon("🎵"))

        self.player = QMediaPlayer(self)
        self.audio_output = QAudioOutput(self)
        self.player.setAudioOutput(self.audio_output)

        self.audio_analyzer = AudioAnalyzer(n_bars=64, parent=self)
        self.audio_analyzer.attach_to_player(self.player)

        self._create_controls()
        self.audio_analyzer.levels_ready.connect(self.waveform.set_levels)

        self._create_menu()
        self._create_volume_menu()
        self._create_speed_menu()
        self._create_tray()
        self._connect_signals()
        self._setup_theme_listener()

        self.update_timer = QTimer(self)
        self.update_timer.setInterval(200)
        self.update_timer.timeout.connect(self.update_progress)
        self.update_timer.start()

        self.update_playback_ui(self.player.playbackState())
        self.update_loop_button_ui()
        self.update_navigation_tooltips()
        self.update_tray_menu()
        self.update_time_label(0, 0)

        if initial_file:
            self.load_file(initial_file, autoplay=True)

    @staticmethod
    def make_text_icon(text: str) -> QIcon:
        pixmap = QPixmap(20, 20)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.drawText(0, 0, 20, 20, Qt.AlignmentFlag.AlignCenter, text)
        painter.end()
        return QIcon(pixmap)

    @staticmethod
    def format_time(ms: int) -> str:
        if ms < 0:
            ms = 0
        total_seconds = ms // 1000
        hours, remainder = divmod(total_seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        if hours > 0:
            return f"{hours}:{minutes:02d}:{seconds:02d}"
        return f"{minutes:02d}:{seconds:02d}"

    def update_time_label(self, position_ms: int, duration_ms: int):
        position_ms = max(0, position_ms)
        duration_ms = max(0, duration_ms)
        pos_str = self.format_time(position_ms)
        dur_str = self.format_time(duration_ms)
        self.time_label.setText(f"{pos_str}/{dur_str}")
        self.time_label.setToolTip(f"当前时间：{pos_str}，总时长：{dur_str}")

    def make_tray_icon(self) -> QIcon:
        pixmap = QPixmap(64, 64)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        palette = self.palette()
        accent = palette.color(QPalette.ColorRole.Highlight)
        if not accent.isValid() or accent.alpha() == 0:
            accent = QColor("#3b82f6")

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(accent)
        painter.drawRect(QRectF(4, 4, 56, 56))

        contrast = (QColor(Qt.GlobalColor.white)
                    if accent.lightness() < 160
                    else QColor(Qt.GlobalColor.black))

        painter.setBrush(contrast)
        painter.drawEllipse(QRectF(18, 40, 12, 9))
        painter.drawEllipse(QRectF(36, 35, 12, 9))

        pen = QPen(contrast, 4)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawLine(29, 43, 29, 20)
        painter.drawLine(47, 38, 47, 15)
        painter.drawLine(29, 20, 47, 15)

        painter.end()
        return QIcon(pixmap)

    def _create_controls(self):
        central = QWidget(self)
        self.setCentralWidget(central)

        self.waveform = WaveformBackground(central, n_bars=64)
        self.waveform.setGeometry(central.rect())
        self.waveform.lower()

        self.progress = SeekSlider(self)
        self.progress.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.progress.setMinimumHeight(24)
        self.progress.setToolTip("播放进度：0%")

        self.time_label = QLabel("00:00/00:00", self)
        self.time_label.setAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.time_label.setSizePolicy(
            QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.time_label.setToolTip("当前时间：00:00，总时长：00:00")

        self.play_button = IconButton("play", self, tooltip="播放")
        self.last_button = IconButton("prev", self, tooltip="上一首")
        self.next_button = IconButton("next", self, tooltip="下一首")
        self.loop_button = IconButton("loop", self, tooltip="循环模式：列表循环")
        self.speed_button = IconButton("speed", self, tooltip="播放速度：1.0x")
        self.volume_button = IconButton("volume", self, tooltip="音量：100%")
        self.pin_button = IconButton("pin", self, checkable=True, tooltip="窗口置顶")
        self.tray_button = IconButton("tray", self, tooltip="隐藏到系统托盘")

        self._icon_buttons = [
            self.play_button, self.last_button, self.next_button,
            self.loop_button, self.speed_button, self.volume_button,
            self.pin_button, self.tray_button,
        ]

        controls_layout = QHBoxLayout()
        controls_layout.setContentsMargins(0, 0, 0, 0)
        controls_layout.setSpacing(10)

        controls_layout.addWidget(self.last_button)
        controls_layout.addWidget(self.play_button)
        controls_layout.addWidget(self.next_button)
        controls_layout.addWidget(self.loop_button)
        controls_layout.addWidget(self.time_label, 0, Qt.AlignmentFlag.AlignVCenter)
        controls_layout.addStretch(1)
        controls_layout.addWidget(self.speed_button)
        controls_layout.addWidget(self.volume_button)
        controls_layout.addWidget(self.pin_button)
        controls_layout.addWidget(self.tray_button)

        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(25, 15, 25, 15)
        main_layout.setSpacing(12)
        main_layout.addStretch(1)
        main_layout.addWidget(self.progress)
        main_layout.addLayout(controls_layout, 1)

        self.waveform.lower()

    def _create_menu(self):
        """创建菜单栏：文件 / 列表 / 设备。"""
        file_menu = self.menuBar().addMenu("文件")
        open_action = QAction("打开文件", self)
        open_action.triggered.connect(self.open_file)
        file_menu.addAction(open_action)
        exit_action = QAction("退出", self)
        exit_action.triggered.connect(self.quit_application)
        file_menu.addAction(exit_action)

        self.list_menu = self.menuBar().addMenu("列表")
        self.list_menu.aboutToShow.connect(self.refresh_file_list_menu)
        self.refresh_file_list_menu()

        # --- 新增: 设备菜单 ---
        self._create_device_menu()

    # --- 新增: 创建设备菜单 ---
    def _create_device_menu(self):
        """创建“设备”菜单，用于选择音频输出设备。"""
        self.device_menu = self.menuBar().addMenu("设备")
        self.device_menu.aboutToShow.connect(self.refresh_device_menu)
        self.refresh_device_menu()

    # --- 新增: 刷新设备菜单 ---
    def refresh_device_menu(self):
        """动态填充设备菜单，标记当前选中的输出设备。"""
        menu = self.device_menu
        if menu is None:
            return
        menu.clear()

        current_device = self.audio_output.device()

        # 1. 系统默认
        default_action = QAction("系统默认", self)
        default_action.setCheckable(True)
        default_action.setChecked(current_device.isNull())
        default_action.triggered.connect(lambda: self._set_audio_device(None))
        menu.addAction(default_action)

        menu.addSeparator()

        # 2. 枚举所有可用输出设备
        devices = QMediaDevices.audioOutputs()
        if not devices:
            empty_action = QAction("(无可用设备)", self)
            empty_action.setEnabled(False)
            menu.addAction(empty_action)
            return

        current_id = None if current_device.isNull() else current_device.id()
        for device in devices:
            action = QAction(device.description(), self)
            action.setCheckable(True)
            action.setChecked(current_id is not None and device.id() == current_id)
            # 用默认参数捕获 device，避免闭包陷阱
            action.triggered.connect(
                lambda checked=False, d=device: self._set_audio_device(d))
            menu.addAction(action)

    # --- 新增: 切换输出设备 ---
    def _set_audio_device(self, device: QAudioDevice | None):
        """切换 QAudioOutput 的输出设备。device=None 表示系统默认。"""
        if device is None:
            self.audio_output.setDevice(QAudioDevice())
        else:
            self.audio_output.setDevice(device)

    def _create_volume_menu(self):
        self.volume_menu = QMenu(self)
        container = QWidget(self.volume_menu)
        layout = QHBoxLayout(container)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(8)

        self.volume_slider = QSlider(Qt.Orientation.Horizontal, container)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(100)
        self.volume_slider.setFixedWidth(160)
        self.volume_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.volume_slider.setToolTip("音量：100%")

        self.volume_value_label = QLabel("100", container)
        self.volume_value_label.setMinimumWidth(36)
        self.volume_value_label.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.volume_value_label.setToolTip("当前音量：100%")

        layout.addWidget(self.volume_slider)
        layout.addWidget(self.volume_value_label)

        action = QWidgetAction(self.volume_menu)
        action.setDefaultWidget(container)
        self.volume_menu.addAction(action)

    def _create_speed_menu(self):
        self.speed_menu = QMenu(self)
        group = QActionGroup(self)
        group.setExclusive(True)
        for rate in (0.5, 0.75, 1.0, 1.25, 1.5, 2.0):
            action = QAction(f"{rate:g}x", self)
            action.setCheckable(True)
            action.setChecked(rate == self.playback_rate)
            action.triggered.connect(lambda _, r=rate: self.set_playback_rate(r))
            group.addAction(action)
            self.speed_menu.addAction(action)
            self._speed_actions[rate] = action

    def _create_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_icon = None
            self.tray_button.setToolTip("最小化窗口")
            return

        self.tray_icon = QSystemTrayIcon(self)
        self.tray_icon.setIcon(self.make_tray_icon())
        self.tray_icon.setToolTip("HMusic")

        tray_menu = QMenu(self)

        self.tray_show_action = QAction("隐藏窗口", self)
        self.tray_show_action.triggered.connect(self.toggle_window_visibility)

        self.tray_play_action = QAction("播放", self)
        self.tray_play_action.triggered.connect(self.toggle_playback)

        self.tray_prev_action = QAction("上一首", self)
        self.tray_prev_action.triggered.connect(self.previous_music)

        self.tray_next_action = QAction("下一首", self)
        self.tray_next_action.triggered.connect(self.next_music)

        self.tray_quit_action = QAction("退出", self)
        self.tray_quit_action.triggered.connect(self.quit_application)

        tray_menu.addAction(self.tray_show_action)
        tray_menu.addSeparator()
        tray_menu.addAction(self.tray_play_action)
        tray_menu.addAction(self.tray_prev_action)
        tray_menu.addAction(self.tray_next_action)
        tray_menu.addSeparator()
        tray_menu.addAction(self.tray_quit_action)
        tray_menu.aboutToShow.connect(self.update_tray_menu)

        self.tray_menu = tray_menu
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.activated.connect(self.on_tray_activated)
        self.tray_icon.show()

    def _connect_signals(self):
        self.play_button.clicked.connect(self.toggle_playback)
        self.last_button.clicked.connect(self.previous_music)
        self.next_button.clicked.connect(self.next_music)
        self.loop_button.clicked.connect(self.cycle_loop_mode)
        self.speed_button.clicked.connect(self.show_speed_menu)
        self.volume_button.clicked.connect(self.show_volume_menu)
        self.volume_slider.valueChanged.connect(self.change_volume)
        self.pin_button.clicked.connect(self.toggle_stays_on_top)
        self.tray_button.clicked.connect(self.hide_to_tray)
        self.progress.seek_requested.connect(self.seek_progress)

        self.player.errorOccurred.connect(self.show_player_error)
        self.player.playbackStateChanged.connect(self.update_playback_ui)
        self.player.mediaStatusChanged.connect(self.on_media_status_changed)
        self.player.durationChanged.connect(self.on_duration_changed)

        self.change_volume(self.volume_slider.value())
        self.set_playback_rate(self.playback_rate)

        # --- 新增: 监听系统音频设备热插拔 ---
        self.media_devices = QMediaDevices(self)
        self.media_devices.audioOutputsChanged.connect(self.refresh_device_menu)

    def _setup_theme_listener(self):
        try:
            hints = QGuiApplication.styleHints()
            signal = getattr(hints, "colorSchemeChanged", None)
            if signal is not None:
                signal.connect(self._on_color_scheme_changed)
        except Exception:
            pass

    def _on_color_scheme_changed(self, *args):
        self._refresh_theme_dependent()

    def _refresh_theme_dependent(self):
        for button in self._icon_buttons:
            button.update()
        self.time_label.update()
        if self.tray_icon is not None:
            self.tray_icon.setIcon(self.make_tray_icon())
        if hasattr(self, "waveform") and self.waveform is not None:
            self.waveform.update()
        self.update()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (
            QEvent.Type.PaletteChange,
            QEvent.Type.ApplicationPaletteChange,
            QEvent.Type.StyleChange,
        ):
            self._refresh_theme_dependent()
        elif event.type() == QEvent.Type.WindowStateChange:
            self.update_tray_menu()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "waveform") and self.waveform is not None:
            central = self.centralWidget()
            if central is not None:
                self.waveform.setGeometry(central.rect())
                self.waveform.lower()

    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self, "waveform") and self.waveform is not None:
            central = self.centralWidget()
            if central is not None:
                self.waveform.setGeometry(central.rect())
                self.waveform.lower()
        self.update_tray_menu()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.update_tray_menu()

    def show_volume_menu(self):
        if self.volume_menu is None:
            return
        if self.volume_menu.isVisible():
            self.volume_menu.hide()
            return
        pos = self.volume_button.mapToGlobal(QPoint(0, self.volume_button.height()))
        self.volume_menu.popup(pos)

    def show_speed_menu(self):
        if self.speed_menu is None:
            return
        if self.speed_menu.isVisible():
            self.speed_menu.hide()
            return
        pos = self.speed_button.mapToGlobal(QPoint(0, self.speed_button.height()))
        self.speed_menu.popup(pos)

    def refresh_file_list(self):
        if not self.file_path:
            self.file_list = []
        else:
            directory = Path(self.file_path).parent
            self.file_list = [
                str(item.resolve())
                for item in sorted(directory.iterdir(),
                                   key=lambda path: path.name.lower())
                if item.is_file() and item.suffix.lower() in AUDIO_EXTENSIONS
            ]
        if self.list_menu is not None:
            self.refresh_file_list_menu()

    def refresh_file_list_menu(self):
        menu = self.list_menu
        if menu is None:
            return
        menu.clear()
        if not self.file_list:
            empty_action = QAction("(无音频文件)", self)
            empty_action.setEnabled(False)
            menu.addAction(empty_action)
            return

        for file_path in self.file_list:
            name = Path(file_path).name
            is_current = file_path == self.file_path
            action = QAction(
                f"▶  {name}" if is_current else f"     {name}", self)
            if is_current:
                font = action.font()
                font.setBold(True)
                action.setFont(font)
            action.setToolTip(file_path)
            action.triggered.connect(lambda _, p=file_path: self.load_file(p))
            menu.addAction(action)

    def load_file(self, file_path: str, autoplay: bool = True) -> bool:
        path = Path(file_path).expanduser()
        if not path.is_file():
            QMessageBox.critical(self, "错误", "无法加载音频文件！")
            return False

        resolved_path = path.resolve()
        self.player.stop()
        self.file_path = str(resolved_path)
        self.refresh_file_list()
        self.player.setSource(QUrl.fromLocalFile(str(resolved_path)))
        self.player.setPlaybackRate(self.playback_rate)

        if autoplay:
            self.player.play()
        else:
            self.update_playback_ui(self.player.playbackState())

        self.setWindowTitle(f"HMusic - {resolved_path.stem}")
        self.progress.setValue(0)
        self.progress.setToolTip("播放进度：0%")
        self._last_progress_tooltip_value = 0
        self.update_time_label(0, self.player.duration())

        if self.tray_icon is not None:
            self.tray_icon.setToolTip(f"HMusic - {resolved_path.stem}")

        self.update_navigation_tooltips()
        self.update_playback_ui(self.player.playbackState())
        self.update_tray_menu()
        return True

    def on_duration_changed(self, duration: int):
        self.update_time_label(self.player.position(), duration)

    def update_playback_ui(self, state):
        is_playing = state == QMediaPlayer.PlaybackState.PlayingState
        self.play_button.setIconName("pause" if is_playing else "play")
        self.play_button.setToolTip("暂停" if is_playing else "播放")
        if self.tray_play_action is not None:
            self.tray_play_action.setText("暂停" if is_playing else "播放")
        self.update_tray_menu()

    def update_loop_button_ui(self):
        self.loop_button.setLoopMode(self.loop_mode)
        self.loop_button.setToolTip(f"循环模式：{LOOP_MODE_TEXT[self.loop_mode]}")

    def cycle_loop_mode(self):
        idx = LOOP_MODE_ORDER.index(self.loop_mode)
        self.loop_mode = LOOP_MODE_ORDER[(idx + 1) % len(LOOP_MODE_ORDER)]
        self.update_loop_button_ui()

    def set_playback_rate(self, rate: float):
        self.playback_rate = float(rate)
        self.player.setPlaybackRate(self.playback_rate)
        self.speed_button.setToolTip(f"播放速度：{self.playback_rate:g}x")
        for r, action in self._speed_actions.items():
            action.setChecked(abs(r - self.playback_rate) < 1e-6)

    def on_media_status_changed(self, status):
        if status != QMediaPlayer.MediaStatus.EndOfMedia:
            return
        if self.loop_mode == "single":
            self.player.setPosition(0)
            self.player.play()
        elif self.loop_mode == "list":
            file_path = self.get_adjacent_file(1)
            if file_path:
                self.load_file(file_path, autoplay=True)
        elif self.loop_mode == "shuffle":
            file_path = self.get_random_file()
            if file_path:
                self.load_file(file_path, autoplay=True)
        else:
            self.player.stop()
            self.update_playback_ui(self.player.playbackState())
            self.update_tray_menu()

    def _file_stem(self, offset: int) -> str | None:
        path = self.get_adjacent_file(offset)
        return Path(path).stem if path else None

    def _set_nav_text(self, action_or_button, label: str, offset: int):
        stem = self._file_stem(offset)
        action_or_button.setToolTip(f"{label}：{stem}" if stem else label)

    def update_navigation_tooltips(self):
        for button, label, offset in (
            (self.last_button, "上一首", -1),
            (self.next_button, "下一首", 1),
        ):
            stem = self._file_stem(offset)
            button.setToolTip(f"{label}：{stem}" if stem else label)

    def update_tray_menu(self):
        if self.tray_menu is None:
            return
        if self.tray_show_action is not None:
            self.tray_show_action.setText(
                "隐藏窗口"
                if self.isVisible() and not self.isMinimized()
                else "显示窗口"
            )
        is_playing = (self.player.playbackState()
                      == QMediaPlayer.PlaybackState.PlayingState)
        if self.tray_play_action is not None:
            self.tray_play_action.setText("暂停" if is_playing else "播放")
        for action, label, offset in (
            (self.tray_prev_action, "上一首", -1),
            (self.tray_next_action, "下一首", 1),
        ):
            if action is not None:
                stem = self._file_stem(offset)
                action.setText(f"{label}：{stem}" if stem else label)

    def toggle_playback(self):
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def get_adjacent_file(self, offset: int) -> str | None:
        if not self.file_path or not self.file_list:
            return None
        try:
            index = self.file_list.index(self.file_path)
        except ValueError:
            return None
        return self.file_list[(index + offset) % len(self.file_list)]

    def get_random_file(self) -> str | None:
        if not self.file_list:
            return None
        if len(self.file_list) == 1:
            return self.file_list[0]
        candidates = [path for path in self.file_list if path != self.file_path]
        return random.choice(candidates) if candidates else self.file_list[0]

    def previous_music(self):
        file_path = self.get_adjacent_file(-1)
        if file_path:
            self.load_file(file_path)

    def next_music(self):
        file_path = self.get_adjacent_file(1)
        if file_path:
            self.load_file(file_path)

    def open_file(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择音频文件", str(Path.home()),
            "音频文件 (*.mp3 *.wav *.ogg *.flac *.m4a *.aac *.opus);;所有文件 (*)")
        if file_path:
            self.load_file(file_path)

    def update_progress(self):
        duration = self.player.duration()
        position = self.player.position()
        self.update_time_label(position, duration)
        if self.progress.is_dragging():
            return
        if duration > 0:
            value = int(position * 100 / duration)
            self.progress.setValue(value)
            if value != self._last_progress_tooltip_value:
                self.progress.setToolTip(f"播放进度：{value}%")
                self._last_progress_tooltip_value = value

    def seek_progress(self, percent: int):
        duration = self.player.duration()
        if duration > 0:
            position = duration * percent // 100
            self.player.setPosition(position)
            self.update_time_label(position, duration)
        self.progress.setToolTip(f"播放进度：{percent}%")
        self._last_progress_tooltip_value = percent

    def change_volume(self, value: int):
        self.audio_output.setVolume(value / 100.0)
        self.volume_button.setVolume(value)
        self.volume_button.setToolTip(
            "已静音" if value <= 0 else f"音量：{value}%")
        self.volume_slider.setToolTip(f"音量：{value}%")
        self.volume_value_label.setText(str(value))
        self.volume_value_label.setToolTip(f"当前音量：{value}%")

    def toggle_stays_on_top(self, checked=None):
        self.stays_on_top = (
            bool(checked) if checked is not None else not self.stays_on_top)
        geometry = self.geometry()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self.stays_on_top)
        self.pin_button.setToolTip(
            "取消置顶" if self.stays_on_top else "窗口置顶")
        self.setGeometry(geometry)
        self.show()
        self.pin_button.update()
        self.update_tray_menu()

    def hide_to_tray(self):
        if self.tray_icon is not None and self.tray_icon.isVisible():
            self.hide()
            if not self._tray_hint_shown:
                self._tray_hint_shown = True
            self.update_tray_menu()
        else:
            self.showMinimized()
            self.update_tray_menu()

    def toggle_window_visibility(self):
        if self.isVisible() and not self.isMinimized():
            self.hide()
        else:
            self.showNormal()
            self.raise_()
            self.activateWindow()
        self.update_tray_menu()

    def on_tray_activated(self, reason):
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.toggle_window_visibility()

    def quit_application(self):
        self.player.stop()
        if self.tray_icon is not None:
            self.tray_icon.hide()
        QApplication.quit()

    def closeEvent(self, event):
        self.quit_application()
        event.accept()

    def show_player_error(self, error, error_string: str):
        if error != QMediaPlayer.Error.NoError:
            QMessageBox.critical(
                self, "错误", error_string or "无法加载或播放音频文件！")


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(True)
    initial_file = sys.argv[1] if len(sys.argv) >= 2 else None
    window = HMusicWindow(initial_file)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()