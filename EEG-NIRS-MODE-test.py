import sys, socket, struct, threading, time, random, math, json, csv
from datetime import datetime
from dataclasses import dataclass
from collections import deque
from pathlib import Path

import numpy as np
from scipy import signal
from fnirs_oxygen_srs import fNIRSOxygenSRS, BloodOxygenSRS

from PyQt5.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QTextEdit, QSplitter, QStatusBar,
    QCheckBox, QDoubleSpinBox, QSpinBox, QGridLayout,
    QMessageBox, QFileDialog, QScrollArea, QFrame, QStackedWidget,
    QGraphicsDropShadowEffect, QButtonGroup, QSizePolicy, QSlider,
    QComboBox, QLineEdit, QProgressBar
)
from PyQt5.QtCore import QTimer, pyqtSignal, QObject, Qt, QPoint, QRect, QSize
from PyQt5.QtGui import (
    QFont, QColor, QPainter, QPen, QBrush,
    QLinearGradient, QRadialGradient, QPixmap, QPolygon
)

import pyqtgraph as pg

# ══════════════════════════════════════════════════
#  配置
# ══════════════════════════════════════════════════
DISPLAY_SECONDS    = 20
SAMPLE_RATE        = 500
SAMPLES_PER_PACKET = 25      # 每个UDP包含25个样本点 (与单片机 PACKET_RATE_HZ=20 对应 500/20=25)
DISPLAY_POINTS     = DISPLAY_SECONDS * SAMPLE_RATE
UPDATE_INTERVAL    = 50
NUM_CHANNELS       = 8
CHANNEL_OFFSET     = 200.0
FNIRS_DISPLAY_PTS  = 500

# ══════════════════════════════════════════════════
#  调色板
# ══════════════════════════════════════════════════
C = {
    'bg':          '#0f1419',
    'sidebar':     '#151a24',
    'card':        '#1a1f2e',
    'card2':       '#1e2435',
    'border':      '#252b3a',
    'border2':     '#2e3647',
    'cyan':        '#00d4ff',
    'blue':        '#7aa2f7',
    'purple':      '#9d7cd8',
    'green':       '#9ece6a',
    'red':         '#f7768e',
    'orange':      '#ff9e64',
    'yellow':      '#e0af68',
    'txt':         '#c0caf5',
    'txt2':        '#7a819d',
    'txt3':        '#4a5168',
    'nav_active':  '#1e2848',
    'nav_hover':   '#1a2235',
}

# 通道颜色
CH_RAW  = ['#7aa2f7','#00d4ff','#9ece6a','#e0af68','#ff9e64','#f7768e','#9d7cd8','#73daca']
CH_FILT = ['#f7768e','#ff9e64','#e0af68','#9ece6a','#73daca','#00d4ff','#7aa2f7','#9d7cd8']

FNIRS_COLORS = {'n760':(247,118,142),'f760':(255,158,100),'n850':(122,162,247),'f850':(115,218,202)}
ACCEL_COLORS = {'x':(247,118,142),'y':(158,206,106),'z':(122,162,247)}

# ══════════════════════════════════════════════════
#  全局样式 — 字体再放大一轮
# ══════════════════════════════════════════════════
QSS = f"""
* {{
    font-family: 'Segoe UI', 'Microsoft YaHei UI', sans-serif;
    font-size: 17px;
    color: {C['txt']};
}}
QMainWindow, QWidget {{ background: {C['bg']}; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{
    background: transparent; width: 8px; border-radius: 4px;
    margin: 0;
}}
QScrollBar::handle:vertical {{
    background: {C['border2']}; border-radius: 4px; min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{ background: {C['blue']}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}

QLabel {{ background: transparent; }}

/* ── 输入控件 ── */
QDoubleSpinBox, QSpinBox, QLineEdit, QComboBox {{
    background: {C['card2']}; color: {C['txt']};
    border: 1px solid {C['border']}; border-radius: 10px;
    padding: 10px 14px; font-size: 17px;
}}
QDoubleSpinBox:focus, QSpinBox:focus, QLineEdit:focus {{
    border-color: {C['blue']};
    background: {C['card']};
}}
QDoubleSpinBox::up-button, QSpinBox::up-button,
QDoubleSpinBox::down-button, QSpinBox::down-button {{
    background: transparent; border: none; width: 24px;
    border-radius: 4px;
}}
QDoubleSpinBox::up-button:hover, QSpinBox::up-button:hover,
QDoubleSpinBox::down-button:hover, QSpinBox::down-button:hover {{
    background: {C['border']};
}}
QComboBox::drop-down {{ border: none; width: 28px; }}
QComboBox QAbstractItemView {{
    background: {C['card2']}; border: 1px solid {C['border']};
    border-radius: 10px; padding: 8px;
    selection-background-color: {C['nav_active']};
    font-size: 17px;
}}

/* ── 复选框 ── */
QCheckBox {{ color: {C['txt2']}; spacing: 14px; font-size: 17px; }}
QCheckBox::indicator {{
    width: 26px; height: 26px;
    border: 1px solid {C['border2']}; border-radius: 6px;
    background: {C['card2']};
}}
QCheckBox::indicator:checked {{
    background: {C['blue']}; border-color: {C['blue']};
}}
QCheckBox:hover {{ color: {C['txt']}; }}

/* ── 文本框 ── */
QTextEdit {{
    background: {C['bg']}; color: {C['green']};
    border: 1px solid {C['border']}; border-radius: 10px;
    font-family: 'JetBrains Mono', 'Fira Code', 'Consolas', monospace;
    font-size: 16px; padding: 12px;
}}

/* ── 状态栏 ── */
QStatusBar {{
    background: {C['sidebar']}; color: {C['txt2']};
    border: none; font-size: 15px; padding: 8px 16px;
}}

/* ── 滑块 ── */
QSlider::groove:horizontal {{
    height: 8px; background: {C['border']}; border-radius: 4px;
}}
QSlider::handle:horizontal {{
    background: {C['blue']}; width: 22px; height: 22px;
    margin: -7px 0; border-radius: 11px;
    border: 2px solid {C['card2']};
}}
QSlider::handle:horizontal:hover {{
    background: #8aafff;
}}
QSlider::sub-page:horizontal {{ background: {C['blue']}; border-radius: 4px; }}

/* ── 通用按钮 ── */
QPushButton {{
    border-radius: 10px; padding: 12px 26px;
    font-size: 17px; font-weight: 600; border: none;
}}

/* ── QSplitter 全局样式 ── */
QSplitter::handle {{
    background: {C['border']};
    border-radius: 3px;
}}
QSplitter::handle:hover {{
    background: {C['blue']};
}}
QSplitter::handle:horizontal {{
    width: 6px; margin: 0 4px;
}}
QSplitter::handle:vertical {{
    height: 6px; margin: 4px 0;
}}
"""

# ══════════════════════════════════════════════════
#  滤波器
# ══════════════════════════════════════════════════
class _SosFilter:
    def __init__(self, num_ch=8):
        self.filter_enabled = True
        self.num_channels = num_ch
        self.states = [None] * num_ch
        self.coeffs = None

    def _build(self): pass

    def update_params(self, *args):
        self._build()
        self.reset()

    def apply(self, data, ch):
        if not self.filter_enabled or self.coeffs is None:
            return data
        try:
            if self.states[ch] is None:
                zi = signal.sosfilt_zi(self.coeffs)
                out, self.states[ch] = signal.sosfilt(self.coeffs, data, zi=zi * data[0])
            else:
                out, self.states[ch] = signal.sosfilt(self.coeffs, data, zi=self.states[ch])
            return out
        except Exception:
            return data

    def toggle(self, en):
        self.filter_enabled = en
        if not en: self.reset()

    def reset(self): self.states = [None] * self.num_channels


class HighPassFilter(_SosFilter):
    def __init__(self, fc=0.5, fs=500, order=4, num_ch=8):
        super().__init__(num_ch)
        self.fc, self.fs, self.order = fc, fs, order
        self._build()

    def _build(self):
        try:
            self.coeffs = signal.butter(self.order, self.fc/(self.fs/2), 'high', output='sos')
        except: self.coeffs = None

    def update_params(self, fc, order):
        self.fc, self.order = fc, order; super().update_params()


class LowPassFilter(_SosFilter):
    def __init__(self, fc=100.0, fs=500, order=4, num_ch=8):
        super().__init__(num_ch)
        self.fc, self.fs, self.order = fc, fs, order
        self._build()

    def _build(self):
        try:
            self.coeffs = signal.butter(self.order, self.fc/(self.fs/2), 'low', output='sos')
        except: self.coeffs = None

    def update_params(self, fc, order):
        self.fc, self.order = fc, order; super().update_params()


class NotchFilter:
    def __init__(self, freq=50.0, fs=500, q=30, num_ch=8):
        self.freq, self.fs, self.q = freq, fs, q
        self.filter_enabled = True
        self.num_channels = num_ch
        self.states = [None] * num_ch
        self.b = self.a = None
        self._build()

    def _build(self):
        try:
            self.b, self.a = signal.iirnotch(self.freq/(self.fs/2), self.q)
        except: self.b = self.a = None

    def update_params(self, freq, q):
        self.freq, self.q = freq, q; self._build(); self.reset()

    def apply(self, data, ch):
        if not self.filter_enabled or self.b is None: return data
        try:
            if self.states[ch] is None:
                out, self.states[ch] = signal.lfilter(self.b, self.a, data,
                    zi=signal.lfilter_zi(self.b, self.a)*data[0])
            else:
                out, self.states[ch] = signal.lfilter(self.b, self.a, data, zi=self.states[ch])
            return out
        except: return data

    def toggle(self, en):
        self.filter_enabled = en
        if not en: self.reset()

    def reset(self): self.states = [None] * self.num_channels


# ══════════════════════════════════════════════════
#  数据接收器
# ══════════════════════════════════════════════════
class DataReceiver(QObject):
    fnirs_data_received = pyqtSignal(dict)
    status_message      = pyqtSignal(str)
    connection_live     = pyqtSignal(bool)  # 检测到真实数据到达时发射

    def __init__(self, ip='0.0.0.0', port=8888):
        super().__init__()
        self.ip, self.port = ip, port
        self.raw_buf  = [deque(maxlen=DISPLAY_POINTS) for _ in range(NUM_CHANNELS)]
        self.filt_buf = [deque(maxlen=DISPLAY_POINTS) for _ in range(NUM_CHANNELS)]
        self.fnirs_buf = {k: deque(maxlen=FNIRS_DISPLAY_PTS)
                         for k in ['n760','f760','n850','f850','accel_x','accel_y','accel_z','ts']}
        self.packet_count = self.error_count = self.sample_count = self.fnirs_count = 0
        self._pkt_eeg = self._pkt_json = self._pkt_other = 0  # 包类型计数
        self.last_seq = -1
        self.last_sample_count = 0
        self.last_sample_time  = time.time()
        self.current_sr = 0.0
        self.hp = HighPassFilter(); self.lp = LowPassFilter(); self.notch = NotchFilter()
        self.sock = None
        self.running = False
        self.collecting = False
        self.last_data_time = 0.0   # 最后收到有效数据的时间戳 (monotonic)
        self.data_flowing   = False # 是否已检测到真实数据流
        self.esp32_ip       = None  # ESP32 的 IP 地址（从收到的包里提取，用于发命令）
        self.cmd_sock       = None  # 发送命令的 UDP socket
        self.cmd_port       = 8889  # ESP32 命令监听端口

        # ── 实验录制缓冲区（不限长度，保存完整数据）──
        self.recording = False
        self._rec_eeg_start_sample = 0    # 录制开始时的 sample_count
        self._rec_fnirs_start_id = 0      # 录制开始时的 fnirs_count
        self.recording_eeg = []           # [(rel_sec, [8 raw], [8 filt]), ...]
        self.recording_fnirs = []         # [dict, ...]  完整的 fNIRS JSON 数据

    def _crc16(self, data, received):
        crc = 0xFFFF
        for b in data:
            crc ^= b
            for _ in range(8):
                crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
        return crc == received

    def _parse_eeg(self, data):
        try:
            # 帧头帧尾 + 最小长度校验
            if len(data) < 10 or data[0] != 0xA5 or data[-1] != 0x5A:
                return False
            # 校验实际包长 (包头9 + 数据800 + CRC2 + 帧尾1 = 812 字节)
            # 注意: data[1] 是单字节，Arduino 写入 809 会溢出为 41，不能用于校验包长
            expected_len = 9 + SAMPLES_PER_PACKET * NUM_CHANNELS * 4 + 2 + 1
            if len(data) != expected_len:
                return False
            if data[2] != 0x01:
                return False
            seq = struct.unpack('<I', data[3:7])[0]
            if data[7] != (data[1] ^ data[2]):
                return False
            # 数据区前后边界校验
            data_start, data_end = 9, len(data) - 3
            if data_end <= data_start:
                return False
            raw = data[data_start:data_end]
            if not self._crc16(raw, struct.unpack('<H', data[-3:-1])[0]):
                self.error_count += 1
                return False
            vals = struct.unpack(f'<{len(raw)//4}f', raw)
            spp  = len(vals) // NUM_CHANNELS
            if spp != SAMPLES_PER_PACKET:
                return False
            if self.last_seq != -1 and seq != self.last_seq + 1:
                lost = seq - self.last_seq - 1
                if lost > 0:
                    self.status_message.emit(f"EEG丢包: 丢失{lost}包, 当前seq={seq}")
            self.last_seq = seq; self.packet_count += 1
            batches = [[] for _ in range(NUM_CHANNELS)]
            for i in range(spp):
                for ch in range(NUM_CHANNELS):
                    v = vals[i*NUM_CHANNELS+ch]
                    self.raw_buf[ch].append(v); batches[ch].append(v)
                    self.sample_count += 1
            for ch in range(NUM_CHANNELS):
                fd = np.array(batches[ch])
                if self.hp.filter_enabled:    fd = self.hp.apply(fd, ch)
                if self.lp.filter_enabled:    fd = self.lp.apply(fd, ch)
                if self.notch.filter_enabled: fd = self.notch.apply(fd, ch)
                for v in fd: self.filt_buf[ch].append(v)
            self._update_sr()

            # ── 录制模式：逐样本写入 ──
            if self.recording:
                base_sample = (self.sample_count // NUM_CHANNELS) - spp
                for i in range(spp):
                    global_idx = base_sample + i
                    rel_sec = (global_idx - self._rec_eeg_start_sample) / SAMPLE_RATE
                    raw_8 = [batches[ch][i] for ch in range(NUM_CHANNELS)]
                    # 从 filt_buf 取对应值（刚 append 的）
                    filt_8 = [self.filt_buf[ch][-spp + i] if len(self.filt_buf[ch]) >= spp - i
                              else 0.0 for ch in range(NUM_CHANNELS)]
                    self.recording_eeg.append((rel_sec, raw_8, filt_8))
            return True
        except Exception:
            self.error_count += 1
            return False

    def _parse_json(self, s):
        try:
            d = json.loads(s)
            if d.get('type') not in ['fnirs', 'sensor']:
                # 一次性诊断：输出收到的实际JSON内容（前200字符）
                if getattr(self, '_json_diag_done', 0) < 2:
                    self._json_diag_done = getattr(self, '_json_diag_done', 0) + 1
                    preview = s[:200]
                    t = d.get('type', 'N/A')
                    keys = list(d.keys())[:10]
                    self.status_message.emit(
                        f"[诊断] JSON type='{t}' keys={keys} raw={preview}")
                return
            fd = d.get('fnirs', {})  # 无 'fnirs' 键时 fallback 到空字典，而非整个 JSON
            res = {'n760': fd.get('n760', 0), 'f760': fd.get('f760', 0),
                   'n850': fd.get('n850', 0), 'f850': fd.get('f850', 0),
                   'sample_id': d.get('id', 0)}
            res['ts'] = d.get('t', time.time() * 1000)
            for k in ['n760', 'f760', 'n850', 'f850']: self.fnirs_buf[k].append(res[k])
            self.fnirs_buf['ts'].append(res['ts'])
            if 'accel' in d:
                res['accel'] = d['accel']
                for ax in ['x', 'y', 'z']: self.fnirs_buf[f'accel_{ax}'].append(d['accel'].get(ax, 0))

            # 解析情绪数据（校验必要字段）
            if 'emotion' in d:
                em = d['emotion']
                if isinstance(em, dict) and all(k in em for k in ['positive', 'neutral']):
                    res['emotion'] = {
                        'positive': em.get('positive', 0.0),
                        'neutral': em.get('neutral', 0.0),
                    }

            # 解析血氧数据（校准中：calibrated=false, calib_progress；校准后：rSO2等）
            if 'oxygen' in d:
                oxy = d['oxygen']
                if isinstance(oxy, dict) and ('rSO2' in oxy or 'calibrated' in oxy):
                    res['oxygen'] = oxy
                else:
                    # 诊断：收到oxygen但格式不对
                    self.status_message.emit(
                        f"[诊断] oxygen字段格式异常: {type(oxy).__name__} keys={list(oxy.keys()) if isinstance(oxy, dict) else 'N/A'}")
            else:
                # 诊断：JSON里没有oxygen字段（可能是旧版MCU固件）
                if self.fnirs_count == 0:
                    self.status_message.emit(
                        "[诊断] fNIRS数据不含oxygen字段 — MCU固件可能为旧版，需重新烧录")

            self.fnirs_count += 1

            # ── 录制模式：保存完整 fNIRS 数据 ──
            if self.recording:
                rec_rel_id = self.fnirs_count - 1 - self._rec_fnirs_start_id
                rec_rel_sec = rec_rel_id / 10.0  # fNIRS @ 10Hz
                self.recording_fnirs.append({
                    'rel_id': rec_rel_id,
                    'rel_sec': rec_rel_sec,
                    'data': dict(res),  # 拷贝一份
                })

            self.fnirs_data_received.emit(res)

            # 前3个包强制输出诊断
            if self.fnirs_count <= 3:
                oinfo = 'has_oxygen' if 'oxygen' in res else 'no_oxygen'
                self.status_message.emit(
                    f"[诊断] fNIRS包#{self.fnirs_count} OK: {oinfo} "
                    f"n760={res.get('n760',0):.1f} f760={res.get('f760',0):.1f} "
                    f"n850={res.get('n850',0):.1f} f850={res.get('f850',0):.1f}")
        except Exception as e:
            self.status_message.emit(f"[诊断] JSON解析异常: {e}")

    def _update_sr(self):
        now = time.time(); dt = now - self.last_sample_time
        if dt >= 1.0:
            self.current_sr = (self.sample_count - self.last_sample_count) / dt
            self.last_sample_count = self.sample_count; self.last_sample_time = now

    def _loop(self):
        while self.running:
            try:
                data, addr = self.sock.recvfrom(4096)
                if not data:
                    continue
                # 记录 ESP32 的 IP（用于发送命令回去）
                if addr and addr[0] != '127.0.0.1':
                    self.esp32_ip = addr[0]
                # 未采集时仍检测设备是否在发送数据
                if not self.collecting:
                    # 检测 EEG 二进制包（帧头 0xA5 + 帧尾 0x5A）
                    if len(data) >= 3 and data[0] == 0xA5 and data[-1] == 0x5A:
                        t = time.monotonic()
                        self.last_data_time = t
                        if not self.data_flowing:
                            self.data_flowing = True
                            self.connection_live.emit(True)
                    # 同时检测 fNIRS JSON 包（以 '{' 开头）
                    elif len(data) >= 2 and data[0] == 0x7B:  # '{' = 0x7B
                        try:
                            s = data.decode('utf-8')
                            if s.startswith('{'):
                                t = time.monotonic()
                                self.last_data_time = t
                                if not self.data_flowing:
                                    self.data_flowing = True
                                    self.connection_live.emit(True)
                        except:
                            pass
                    continue

                # 采集模式：路由到对应解析器
                if data[0] == 0xA5:
                    self._parse_eeg(data)
                    self._pkt_eeg += 1
                elif data[0] == 0x7B:
                    try:
                        self._parse_json(data.decode('utf-8'))
                        self._pkt_json += 1
                    except:
                        self._pkt_other += 1
                else:
                    self._pkt_other += 1

                # 每秒输出一次包类型统计
                now = time.monotonic()
                if now - getattr(self, '_last_diag_time', 0) >= 3.0:
                    self._last_diag_time = now
                    eeg = self._pkt_eeg
                    jsn = self._pkt_json
                    oth = self._pkt_other
                    if eeg + jsn + oth > 0:
                        self.status_message.emit(
                            f"[诊断] 包统计: EEG={eeg} JSON={jsn} 未知={oth} (3秒累计)")
            except socket.timeout:
                continue
            except:
                pass

    def start(self, ip=None, port=None):
        """只建立UDP连接，数据采集需调用 start_collecting() 开始"""
        if ip: self.ip = ip
        if port: self.port = port
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.sock.bind(('0.0.0.0', self.port))
            self.sock.settimeout(0.5)
            self.running = True
            self.collecting = False   # 默认不采集，等待用户点击"开始采集"
            self.data_flowing = False # 等待真实数据确认
            self.last_data_time = 0.0
            threading.Thread(target=self._loop, daemon=True).start()
            self.status_message.emit(f"UDP 监听 0.0.0.0:{self.port}")
            return True
        except Exception as e:
            self.status_message.emit(f"启动失败: {e}")
            return False

    def start_collecting(self):
        """开始采集数据"""
        self.collecting = True
        self.status_message.emit("开始采集数据")

    def stop_collecting(self):
        """暂停采集，保持UDP连接不断开"""
        self.collecting = False
        self.status_message.emit("已暂停采集（连接保持）")

    def stop(self):
        """完全停止：断开连接并关闭socket"""
        self.running = False
        self.collecting = False
        self.data_flowing = False
        self.last_data_time = 0.0
        if self.sock:
            self.sock.close()
            self.sock = None
        self.status_message.emit("已断开连接")

    def send_command(self, cmd_dict):
        """向 ESP32 发送 UDP 命令（JSON格式）"""
        if not self.esp32_ip:
            self.status_message.emit("[错误] 未知ESP32 IP — 等待数据包后再试")
            return False
        try:
            if self.cmd_sock is None:
                self.cmd_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                self.cmd_sock.settimeout(1.0)
            payload = json.dumps(cmd_dict).encode('utf-8')
            self.cmd_sock.sendto(payload, (self.esp32_ip, self.cmd_port))
            self.status_message.emit(
                f"[CMD] → {self.esp32_ip}:{self.cmd_port} {json.dumps(cmd_dict)}")
            return True
        except Exception as e:
            self.status_message.emit(f"[错误] 发送命令失败: {e}")
            return False

    def send_recalibrate(self):
        """发送重新校准指令（开始基线测量）"""
        return self.send_command({"cmd": "recalibrate"})

    # ── 实验录制（不限长度，保存完整实验数据）──
    def start_recording(self):
        """开始录制：记录当前 EEG/fNIRS 的起始位置"""
        self.recording = True
        self._rec_eeg_start_sample = self.sample_count // NUM_CHANNELS
        self._rec_fnirs_start_id = self.fnirs_count
        self.recording_eeg.clear()
        self.recording_fnirs.clear()

    def stop_recording(self):
        """停止录制"""
        self.recording = False

    def get_recording(self):
        """返回录制数据"""
        return {
            'eeg': list(self.recording_eeg),
            'fnirs': list(self.recording_fnirs),
        }

    def reapply(self):
        for ch in range(NUM_CHANNELS):
            if not self.raw_buf[ch]: continue
            fd = np.array(list(self.raw_buf[ch]))
            self.hp.states[ch] = self.lp.states[ch] = self.notch.states[ch] = None
            if self.hp.filter_enabled:    fd = self.hp.apply(fd, ch)
            if self.lp.filter_enabled:    fd = self.lp.apply(fd, ch)
            if self.notch.filter_enabled: fd = self.notch.apply(fd, ch)
            self.filt_buf[ch].clear()
            for v in fd: self.filt_buf[ch].append(v)

    def eeg_snapshot(self):
        return {'raw':[list(b) for b in self.raw_buf],
                'filtered':[list(b) for b in self.filt_buf],
                'packet_count':self.packet_count, 'error_count':self.error_count,
                'sample_count':self.sample_count, 'sample_rate':self.current_sr}

    def fnirs_snapshot(self):
        return {k: list(self.fnirs_buf[k]) for k in self.fnirs_buf} | {'count':self.fnirs_count}


# ══════════════════════════════════════════════════
#  星空背景
# ══════════════════════════════════════════════════
class StarfieldWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._stars, self._meteors = [], []
        self._ready = False
        t = QTimer(self); t.timeout.connect(self._tick); t.start(50)

    def _init(self):
        w, h = self.width(), self.height()
        if w < 10: return
        self._stars = []
        for n, ba, ms, ts in [(280,.35,2.5,.3),(120,.65,4.0,.6),(50,1.0,6.0,1.0)]:
            for _ in range(n):
                self._stars.append({'x':random.uniform(0,w),'y':random.uniform(0,h),
                    'sz':random.uniform(.4,ms),'ba':ba,'a':random.uniform(.1,ba),
                    'tw':random.uniform(0,math.pi*2),'ts':random.uniform(.02,.08)*ts,
                    'c':random.choice([QColor(210,230,255),QColor(255,255,255),
                                       QColor(190,215,255),QColor(255,238,195)])})
        self._ready = True

    def _spawn_meteor(self):
        w, h = self.width(), self.height()
        ang = random.uniform(math.radians(25), math.radians(55))
        spd = random.uniform(10, 22)
        self._meteors.append({'x':random.uniform(0,w),'y':random.uniform(0,h*.35),
            'vx':math.cos(ang)*spd,'vy':math.sin(ang)*spd,
            'len':random.uniform(200,500),'life':1.0,'decay':random.uniform(.03,.06),
            'w':random.uniform(3.0,6.0)})

    def _tick(self):
        if not self._ready: self._init()
        for s in self._stars:
            s['tw'] += s['ts']; s['a'] = s['ba']*(0.5+0.5*math.sin(s['tw']))
        if random.random() < .045: self._spawn_meteor()
        self._meteors = [m for m in self._meteors if m['life'] > 0]
        for m in self._meteors:
            m['x'] += m['vx']; m['y'] += m['vy']; m['life'] -= m['decay']
        self.update()

    def resizeEvent(self, e): self._ready = False; super().resizeEvent(e)

    def paintEvent(self, _):
        if not self._ready: self._init()
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        g = QRadialGradient(self.width()*.3, self.height()*.2, self.width()*.9)
        g.setColorAt(0, QColor(14,18,40)); g.setColorAt(.6, QColor(8,12,24)); g.setColorAt(1, QColor(3,5,12))
        p.fillRect(self.rect(), QBrush(g))
        for cx,cy,r,col in [(self.width()*.7, self.height()*.15, self.width()*.5, QColor(0,80,160,14)),
                             (self.width()*.1, self.height()*.8, self.width()*.4, QColor(80,0,120,10))]:
            ng = QRadialGradient(cx,cy,r); ng.setColorAt(0,col); ng.setColorAt(1,QColor(0,0,0,0))
            p.fillRect(self.rect(), QBrush(ng))
        p.setPen(Qt.NoPen)
        for s in self._stars:
            c = QColor(s['c']); c.setAlphaF(s['a'])
            p.setBrush(QBrush(c))
            sz = max(1, int(s['sz']))
            p.drawEllipse(int(s['x']-sz/2), int(s['y']-sz/2), sz, sz)
        for m in self._meteors:
            spd = math.sqrt(m['vx']**2+m['vy']**2)
            tx = m['x'] - m['vx']/spd*m['len']; ty = m['y'] - m['vy']/spd*m['len']
            gm = QLinearGradient(tx,ty,m['x'],m['y'])
            gm.setColorAt(0, QColor(255,255,255,0))
            gm.setColorAt(.7, QColor(180,220,255,int(100*m['life'])))
            gm.setColorAt(1, QColor(255,255,255,int(240*m['life'])))
            pen = QPen(QBrush(gm), m['w']); pen.setCapStyle(Qt.RoundCap); p.setPen(pen)
            p.drawLine(int(tx),int(ty),int(m['x']),int(m['y']))
        p.end()


# ══════════════════════════════════════════════════
#  通用UI部件
# ══════════════════════════════════════════════════
def _sep(vertical=False):
    f = QFrame()
    f.setFrameShape(QFrame.VLine if vertical else QFrame.HLine)
    f.setFixedWidth(1) if vertical else f.setFixedHeight(1)
    f.setStyleSheet(f"background:{C['border']}; border:none;")
    return f

def _card(radius=14, color=None):
    w = QWidget()
    bg = color or C['card']
    w.setStyleSheet(f"background:{bg}; border-radius:{radius}px; border:none;")
    shadow = QGraphicsDropShadowEffect(w)
    shadow.setBlurRadius(24)
    shadow.setColor(QColor(0, 0, 0, 50))
    shadow.setOffset(0, 6)
    w.setGraphicsEffect(shadow)
    return w

def _hex2rgb(h):
    h = h.lstrip('#')
    r,g,b = int(h[0:2],16),int(h[2:4],16),int(h[4:6],16)
    return f"{r},{g},{b}"

class NavButton(QPushButton):
    def __init__(self, text, icon_char='', parent=None):
        super().__init__(parent)
        self.icon_char = icon_char
        self.main_text = text
        self.setText(f"  {icon_char}  {text}")
        self.setCheckable(True)
        self.setFixedHeight(52)
        self.setCursor(Qt.PointingHandCursor)
        self._update_style(False)

    def _update_style(self, active):
        if active:
            self.setStyleSheet(f"""
                QPushButton {{
                    background: {C['nav_active']};
                    color: {C['cyan']};
                    border: none; border-radius: 12px;
                    text-align: left; padding-left: 20px;
                    font-size: 17px; font-weight: 600;
                    border-left: 3px solid {C['cyan']};
                }}
            """)
        else:
            self.setStyleSheet(f"""
                QPushButton {{
                    background: transparent;
                    color: {C['txt2']};
                    border: none; border-radius: 12px;
                    text-align: left; padding-left: 20px;
                    font-size: 17px; font-weight: 500;
                }}
                QPushButton:hover {{
                    background: {C['nav_hover']};
                    color: {C['txt']};
                }}
            """)

    def setChecked(self, v):
        super().setChecked(v)
        self._update_style(v)


class ActionButton(QPushButton):
    def __init__(self, text, variant='default', parent=None):
        super().__init__(text, parent)
        self.setCursor(Qt.PointingHandCursor)
        styles = {
            'primary': f"background:{C['blue']}; color:#fff;",
            'danger':  f"background:{C['red']};  color:#fff;",
            'success': f"background:{C['green']}; color:#1a1f35;",
            'default': f"background:{C['card2']}; color:{C['txt']};",
        }
        hover = {
            'primary': f"background:#8aafff;",
            'danger':  f"background:#ff9aaa;",
            'success': f"background:#b0e080;",
            'default': f"background:{C['nav_active']};",
        }
        s = styles.get(variant, styles['default'])
        h = hover.get(variant, hover['default'])
        self.setStyleSheet(f"""
            QPushButton {{ {s} border-radius:10px; padding:12px 26px;
                          font-size:17px; font-weight:600; border:none; }}
            QPushButton:hover {{ {h} }}
            QPushButton:disabled {{ background:{C['card']}; color:{C['txt3']}; }}
            QPushButton:pressed {{ opacity: 0.9; }}
        """)


class StatBox(QWidget):
    def __init__(self, label, value='0', color=None, parent=None):
        super().__init__(parent)
        col = color or C['blue']
        self.setStyleSheet(f"""
            background:{C['card2']}; border-radius:12px;
            border:none;
        """)
        lay = QVBoxLayout(self); lay.setContentsMargins(18,16,18,16); lay.setSpacing(8)
        self.val_lbl = QLabel(value)
        self.val_lbl.setStyleSheet(f"color:{col}; font-size:34px; font-weight:700;")
        self.val_lbl.setAlignment(Qt.AlignCenter)
        lbl = QLabel(label); lbl.setAlignment(Qt.AlignCenter)
        lbl.setStyleSheet(f"color:{C['txt2']}; font-size:15px;")
        lay.addWidget(self.val_lbl); lay.addWidget(lbl)

    def set(self, v): self.val_lbl.setText(str(v))


class SectionTitle(QWidget):
    def __init__(self, title, subtitle='', color=None, parent=None):
        super().__init__(parent)
        col = color or C['cyan']
        lay = QHBoxLayout(self); lay.setContentsMargins(0,8,0,8); lay.setSpacing(14)
        bar = QFrame(); bar.setFixedWidth(5); bar.setMinimumHeight(38)
        bar.setStyleSheet(f"background:{col}; border-radius:3px;")
        lay.addWidget(bar)
        col_v = QVBoxLayout(); col_v.setSpacing(4)
        t = QLabel(title); t.setStyleSheet(f"color:{C['txt']}; font-size:20px; font-weight:700;")
        col_v.addWidget(t)
        if subtitle:
            s = QLabel(subtitle); s.setStyleSheet(f"color:{C['txt2']}; font-size:15px;")
            col_v.addWidget(s)
        lay.addLayout(col_v); lay.addStretch()
        self.setStyleSheet("background:transparent;")


class FilterGroupBox(QWidget):
    def __init__(self, title, color, parent=None):
        super().__init__(parent)
        self.setStyleSheet(f"""
            background:{C['card2']}; border-radius:12px;
            border:none;
        """)
        self._lay = QVBoxLayout(self)
        self._lay.setContentsMargins(18,16,18,16); self._lay.setSpacing(14)
        hdr = QHBoxLayout()
        lbl = QLabel(title); lbl.setStyleSheet(f"color:{color}; font-weight:700; font-size:17px;")
        hdr.addWidget(lbl); hdr.addStretch()
        self.toggle = QCheckBox("启用"); self.toggle.setChecked(True)
        hdr.addWidget(self.toggle)
        self._lay.addLayout(hdr)
        self._lay.addWidget(_sep())

    def add_row(self, label, widget):
        row = QHBoxLayout()
        lbl = QLabel(label); lbl.setStyleSheet(f"color:{C['txt2']}; font-size:16px;")
        lbl.setFixedWidth(140)
        row.addWidget(lbl); row.addWidget(widget)
        self._lay.addLayout(row)


# ══════════════════════════════════════════════════
#  页面：主控制台
# ══════════════════════════════════════════════════
class DashboardPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")
        lay = QVBoxLayout(self); lay.setAlignment(Qt.AlignCenter); lay.setSpacing(28)

        icon = QLabel("🧠"); icon.setAlignment(Qt.AlignCenter)
        icon.setStyleSheet(f"font-size:96px; background:transparent;")
        lay.addWidget(icon)

        title = QLabel("边缘AI脑情绪监测系统")
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet(f"font-size:48px; font-weight:700; color:{C['txt']}; background:transparent; letter-spacing:3px;")
        lay.addWidget(title)

        sub = QLabel("EEG + fNIRS 多模态神经信号采集与实时分析平台")
        sub.setAlignment(Qt.AlignCenter)
        sub.setStyleSheet(f"font-size:20px; color:{C['txt2']}; background:transparent;")
        lay.addWidget(sub)

        lay.addSpacing(20)

        cards = QHBoxLayout(); cards.setSpacing(24)
        feats = [
            ("⚡", "500Hz 采样", "EEG 8通道高精度", C['cyan']),
            ("📡", "实时传输", "UDP / WebSocket", C['blue']),
            ("🔬", "fNIRS 光谱", "760nm / 850nm 双波长", C['purple']),
            ("🛡", "DSP 滤波", "高通 + 低通 + 陷波", C['green']),
        ]
        for ic, t, s, col in feats:
            c = QWidget()
            c.setStyleSheet(f"""
                background:{C['card']}; border-radius:18px;
                border:none;
            """)
            c.setFixedSize(220, 145)
            shadow = QGraphicsDropShadowEffect(c)
            shadow.setBlurRadius(30)
            shadow.setColor(QColor(0, 0, 0, 60))
            shadow.setOffset(0, 8)
            c.setGraphicsEffect(shadow)
            cl = QVBoxLayout(c); cl.setAlignment(Qt.AlignCenter); cl.setSpacing(10)
            il = QLabel(ic); il.setAlignment(Qt.AlignCenter)
            il.setStyleSheet(f"font-size:40px; background:transparent;")
            tl = QLabel(t); tl.setAlignment(Qt.AlignCenter)
            tl.setStyleSheet(f"font-size:18px; font-weight:700; color:{col}; background:transparent;")
            sl = QLabel(s); sl.setAlignment(Qt.AlignCenter)
            sl.setStyleSheet(f"font-size:15px; color:{C['txt2']}; background:transparent;")
            cl.addWidget(il); cl.addWidget(tl); cl.addWidget(sl)
            cards.addWidget(c)
        lay.addLayout(cards)


# ══════════════════════════════════════════════════
#  页面：采集控制（连接和采集分开）
# ══════════════════════════════════════════════════
class AcquisitionPage(QWidget):
    sig_connect       = pyqtSignal(str, int)
    sig_disconnect    = pyqtSignal()
    sig_start_collect = pyqtSignal()
    sig_stop_collect  = pyqtSignal()
    sig_clear         = pyqtSignal()
    sig_save_eeg      = pyqtSignal()
    sig_save_fnirs    = pyqtSignal()
    sig_show_raw      = pyqtSignal(bool)
    sig_show_filtered = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")
        outer = QVBoxLayout(self); outer.setContentsMargins(28,24,28,24); outer.setSpacing(14)

        outer.addWidget(SectionTitle("生物信号采集", "连接设置 · 统计信息 · 数据保存 · 可拖动边框调节大小", C['cyan']))

        v_splitter = QSplitter(Qt.Vertical)
        outer.addWidget(v_splitter, 1)

        # ── 第一行：连接设置 | 波形显示 | 数据导出 ──
        h_splitter1 = QSplitter(Qt.Horizontal)

        conn_card = _card()
        cl = QVBoxLayout(conn_card); cl.setContentsMargins(18,16,18,16); cl.setSpacing(14)
        cl.addWidget(self._section_hdr("🌐 连接设置"))
        addr_row = QHBoxLayout(); addr_row.setSpacing(6)
        addr_lbl = QLabel("地址"); addr_lbl.setStyleSheet(f"color:{C['txt2']}; font-size:17px;")
        self.addr_input = QLineEdit("192.168.137.1")
        self.addr_input.setPlaceholderText("IP 地址")
        port_lbl = QLabel("端口"); port_lbl.setStyleSheet(f"color:{C['txt2']}; font-size:17px;")
        self.port_input = QSpinBox(); self.port_input.setRange(1,65535); self.port_input.setValue(8888)
        self.port_input.setFixedWidth(110)
        addr_row.addWidget(addr_lbl); addr_row.addWidget(self.addr_input)
        addr_row.addWidget(port_lbl); addr_row.addWidget(self.port_input)
        cl.addLayout(addr_row)

        # 状态指示
        status_row = QHBoxLayout(); status_row.setSpacing(12)
        self.dot = QLabel("●"); self.dot.setStyleSheet(f"color:{C['txt3']}; font-size:20px;")
        self.conn_lbl = QLabel("未连接"); self.conn_lbl.setStyleSheet(f"color:{C['txt2']}; font-size:16px;")
        status_row.addWidget(self.dot); status_row.addWidget(self.conn_lbl); status_row.addStretch()
        cl.addLayout(status_row)

        # 采集状态指示
        acq_status_row = QHBoxLayout(); acq_status_row.setSpacing(12)
        self.acq_dot_card = QLabel("●"); self.acq_dot_card.setStyleSheet(f"color:{C['txt3']}; font-size:18px;")
        self.acq_lbl_card = QLabel("等待采集"); self.acq_lbl_card.setStyleSheet(f"color:{C['txt2']}; font-size:15px;")
        acq_status_row.addWidget(self.acq_dot_card); acq_status_row.addWidget(self.acq_lbl_card); acq_status_row.addStretch()
        cl.addLayout(acq_status_row)

        # 按钮行
        btn_row = QHBoxLayout(); btn_row.setSpacing(10)
        self.btn_connect = ActionButton("🔗 连接", 'primary')
        self.btn_connect.clicked.connect(self._on_connect)
        self.btn_start = ActionButton("▶  开始采集", 'success')
        self.btn_start.clicked.connect(self.sig_start_collect)
        self.btn_start.setEnabled(False)
        self.btn_pause = ActionButton("⏸  暂停采集", 'default')
        self.btn_pause.clicked.connect(self.sig_stop_collect)
        self.btn_pause.setEnabled(False)
        self.btn_disconn = ActionButton("⏹  断开", 'danger')
        self.btn_disconn.clicked.connect(self.sig_disconnect)
        self.btn_disconn.setEnabled(False)
        self.btn_clear = ActionButton("🗑  清空", 'default')
        self.btn_clear.clicked.connect(self.sig_clear)
        btn_row.addWidget(self.btn_connect)
        btn_row.addWidget(self.btn_start); btn_row.addWidget(self.btn_pause)
        btn_row.addWidget(self.btn_disconn); btn_row.addWidget(self.btn_clear)
        btn_row.addStretch()
        cl.addLayout(btn_row)

        # ── 基线测量区域 ──
        cl.addWidget(_sep())
        base_hdr = QHBoxLayout()
        base_icon = QLabel("📐"); base_icon.setStyleSheet("font-size:17px; background:transparent;")
        base_title = QLabel("基线测量"); base_title.setStyleSheet(f"color:{C['txt']}; font-size:18px; font-weight:700; background:transparent;")
        self.baseline_status_lbl = QLabel("等待基线测量")
        self.baseline_status_lbl.setStyleSheet(f"color:{C['yellow']}; font-size:16px; font-weight:600; background:transparent;")
        base_hdr.addWidget(base_icon)
        base_hdr.addWidget(base_title)
        base_hdr.addStretch()
        base_hdr.addWidget(self.baseline_status_lbl)
        cl.addLayout(base_hdr)

        # 进度条：用样式化QFrame模拟
        self.baseline_progress_frame = QFrame()
        self.baseline_progress_frame.setFixedHeight(12)
        self.baseline_progress_frame.setStyleSheet(f"background:{C['border']}; border-radius:6px; border:none;")
        progress_inner = QHBoxLayout(self.baseline_progress_frame)
        progress_inner.setContentsMargins(0, 0, 0, 0)
        self.baseline_progress_fill = QFrame()
        self.baseline_progress_fill.setFixedHeight(12)
        self.baseline_progress_fill.setStyleSheet(f"background:{C['yellow']}; border-radius:6px; border:none;")
        self.baseline_progress_fill.setFixedWidth(0)  # 从0开始
        progress_inner.addWidget(self.baseline_progress_fill)
        progress_inner.addStretch()
        cl.addWidget(self.baseline_progress_frame)

        # 百分比标签
        self.baseline_pct_lbl = QLabel("0%")
        self.baseline_pct_lbl.setAlignment(Qt.AlignCenter)
        self.baseline_pct_lbl.setStyleSheet(f"color:{C['txt3']}; font-size:14px; background:transparent;")
        cl.addWidget(self.baseline_pct_lbl)

        # 按钮 + 提示
        baseline_btn_row = QHBoxLayout(); baseline_btn_row.setSpacing(12)
        self.btn_baseline = ActionButton("🔄 开始基线测量", 'primary')
        self.btn_baseline.setEnabled(False)  # 连接后才启用
        baseline_btn_row.addWidget(self.btn_baseline)
        baseline_btn_row.addStretch()
        cl.addLayout(baseline_btn_row)

        hint = QLabel("💡 提示：将设备贴于额头后点击上方按钮，保持静止约10秒")
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color:{C['txt3']}; font-size:14px; background:transparent; padding:4px 0;")
        cl.addWidget(hint)

        cl.addStretch()
        h_splitter1.addWidget(conn_card)

        disp_card = _card()
        dl = QVBoxLayout(disp_card); dl.setContentsMargins(18,16,18,16); dl.setSpacing(14)
        dl.addWidget(self._section_hdr("👁 波形显示"))
        self.cb_raw  = QCheckBox("显示原始信号"); self.cb_raw.setChecked(True)
        self.cb_filt = QCheckBox("显示滤波信号"); self.cb_filt.setChecked(True)
        self.cb_raw.stateChanged.connect(lambda s: self.sig_show_raw.emit(s==Qt.Checked))
        self.cb_filt.stateChanged.connect(lambda s: self.sig_show_filtered.emit(s==Qt.Checked))
        dl.addWidget(self.cb_raw); dl.addWidget(self.cb_filt)
        dl.addStretch()
        h_splitter1.addWidget(disp_card)

        save_card = _card()
        sv = QVBoxLayout(save_card); sv.setContentsMargins(18,16,18,16); sv.setSpacing(14)
        sv.addWidget(self._section_hdr("💾 数据导出"))
        btn_se = ActionButton("保存 EEG 数据", 'default')
        btn_sf = ActionButton("保存 fNIRS 数据", 'default')
        btn_se.clicked.connect(self.sig_save_eeg)
        btn_sf.clicked.connect(self.sig_save_fnirs)
        sv.addWidget(btn_se)
        sv.addWidget(btn_sf)
        sv.addStretch()
        h_splitter1.addWidget(save_card)

        v_splitter.addWidget(h_splitter1)

        # ── 第二行：统计信息 | 系统日志 ──
        h_splitter2 = QSplitter(Qt.Horizontal)

        stat_card = _card()
        sl2 = QVBoxLayout(stat_card); sl2.setContentsMargins(18,16,18,16); sl2.setSpacing(14)
        sl2.addWidget(self._section_hdr("📊 统计信息"))
        grid = QGridLayout(); grid.setSpacing(14)
        self.sb_pkt  = StatBox("EEG包数",  "0",      C['cyan'])
        self.sb_err  = StatBox("CRC错误",  "0",      C['red'])
        self.sb_smp  = StatBox("采样点",   "0",      C['blue'])
        self.sb_sr   = StatBox("采样率",   "--- Hz", C['green'])
        self.sb_fni  = StatBox("fNIRS样本","0",      C['purple'])
        stats = [self.sb_pkt, self.sb_err, self.sb_smp, self.sb_sr, self.sb_fni]
        for i, w in enumerate(stats):
            grid.addWidget(w, i // 3, i % 3)
        sl2.addLayout(grid)
        sl2.addStretch()
        h_splitter2.addWidget(stat_card)

        log_card = _card()
        lc = QVBoxLayout(log_card); lc.setContentsMargins(18,16,18,16); lc.setSpacing(12)
        lc.addWidget(self._section_hdr("📝 系统日志"))
        self.log = QTextEdit(); self.log.setReadOnly(True)
        lc.addWidget(self.log)
        h_splitter2.addWidget(log_card)

        v_splitter.addWidget(h_splitter2)

        v_splitter.setSizes([320, 380])
        h_splitter1.setSizes([380, 320, 320])
        h_splitter2.setSizes([380, 580])

    def _section_hdr(self, text):
        l = QLabel(text)
        l.setStyleSheet(f"font-size:18px; font-weight:700; color:{C['txt']}; background:transparent; padding-bottom:4px;")
        return l

    def _on_connect(self):
        ip = self.addr_input.text().strip() or '0.0.0.0'
        port = self.port_input.value()
        self.sig_connect.emit(ip, port)

    def set_connected(self, on):
        if on:
            self.dot.setStyleSheet(f"color:{C['green']}; font-size:20px;")
            self.conn_lbl.setText("已连接")
            self.btn_connect.setEnabled(False)
            self.btn_start.setEnabled(True)
            self.btn_disconn.setEnabled(True)
        else:
            self.dot.setStyleSheet(f"color:{C['txt3']}; font-size:20px;")
            self.conn_lbl.setText("未连接")
            self.btn_connect.setEnabled(True)
            self.btn_start.setEnabled(False)
            self.btn_pause.setEnabled(False)
            self.btn_disconn.setEnabled(False)
            self.acq_dot_card.setStyleSheet(f"color:{C['txt3']}; font-size:18px;")
            self.acq_lbl_card.setText("等待采集")
            self.set_baseline_enabled(False)
            self.set_baseline_waiting()

    def set_connecting(self):
        """等待设备数据确认中"""
        self.dot.setStyleSheet(f"color:{C['yellow']}; font-size:20px;")
        self.conn_lbl.setText("等待数据...")
        self.btn_connect.setEnabled(False)
        self.btn_start.setEnabled(False)
        self.btn_pause.setEnabled(False)
        self.btn_disconn.setEnabled(True)    # 允许取消
        self.acq_dot_card.setStyleSheet(f"color:{C['txt3']}; font-size:18px;")
        self.acq_lbl_card.setText("等待采集")

    def set_collecting(self, on):
        if on:
            self.acq_dot_card.setStyleSheet(f"color:{C['green']}; font-size:18px;")
            self.acq_lbl_card.setText("采集中")
            self.btn_start.setEnabled(False)
            self.btn_pause.setEnabled(True)
        else:
            self.acq_dot_card.setStyleSheet(f"color:{C['txt3']}; font-size:18px;")
            self.acq_lbl_card.setText("已暂停")
            self.btn_start.setEnabled(True)
            self.btn_pause.setEnabled(False)

    def append_log(self, msg):
        ts = datetime.now().strftime('%H:%M:%S')
        self.log.append(f'<span style="color:{C["txt3"]}">[{ts}]</span>'
                         f' <span style="color:{C["green"]}">{msg}</span>')

    # ── 基线测量UI状态 ──
    def set_baseline_enabled(self, on):
        """连接成功后启用基线测量按钮"""
        self.btn_baseline.setEnabled(on)

    def set_baseline_waiting(self):
        """基线测量：等待用户触发"""
        self.baseline_status_lbl.setText("等待基线测量")
        self.baseline_status_lbl.setStyleSheet(f"color:{C['yellow']}; font-size:16px; font-weight:600; background:transparent;")
        self.baseline_progress_fill.setStyleSheet(f"background:{C['yellow']}; border-radius:6px; border:none;")
        self.baseline_progress_fill.setFixedWidth(0)
        self.baseline_pct_lbl.setText("0%")
        self.baseline_pct_lbl.setStyleSheet(f"color:{C['txt3']}; font-size:14px; background:transparent;")

    def set_baseline_progress(self, percent):
        """基线测量进行中：更新进度条"""
        pct = max(0, min(100, percent))
        bar_width = int(self.baseline_progress_frame.width() * pct / 100)
        self.baseline_progress_fill.setFixedWidth(bar_width)
        self.baseline_progress_fill.setStyleSheet(f"background:{C['yellow']}; border-radius:6px; border:none;")
        self.baseline_status_lbl.setText("基线测量中...")
        self.baseline_status_lbl.setStyleSheet(f"color:{C['yellow']}; font-size:16px; font-weight:600; background:transparent;")
        self.baseline_pct_lbl.setText(f"{pct}%")
        self.baseline_pct_lbl.setStyleSheet(f"color:{C['yellow']}; font-size:14px; font-weight:600; background:transparent;")
        self.btn_baseline.setEnabled(False)

    def set_baseline_complete(self):
        """基线测量完成"""
        bar_width = self.baseline_progress_frame.width()
        self.baseline_progress_fill.setFixedWidth(bar_width)
        self.baseline_progress_fill.setStyleSheet(f"background:{C['green']}; border-radius:6px; border:none;")
        self.baseline_status_lbl.setText("基线就绪 ✓")
        self.baseline_status_lbl.setStyleSheet(f"color:{C['green']}; font-size:16px; font-weight:700; background:transparent;")
        self.baseline_pct_lbl.setText("100%")
        self.baseline_pct_lbl.setStyleSheet(f"color:{C['green']}; font-size:14px; font-weight:600; background:transparent;")
        self.btn_baseline.setEnabled(True)
        self.btn_baseline.setText("🔄 重新校准")


# ══════════════════════════════════════════════════
#  页面：EEG 设置（可拖动）
# ══════════════════════════════════════════════════
class EEGSettingsPage(QWidget):
    sig_hp_toggle    = pyqtSignal(bool)
    sig_lp_toggle    = pyqtSignal(bool)
    sig_notch_toggle = pyqtSignal(bool)
    sig_hp_params    = pyqtSignal(float, int)
    sig_lp_params    = pyqtSignal(float, int)
    sig_notch_params = pyqtSignal(float, float)
    sig_offset       = pyqtSignal(float)
    sig_ch_raw       = pyqtSignal(int, bool)
    sig_ch_filt      = pyqtSignal(int, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")
        outer = QVBoxLayout(self); outer.setContentsMargins(28,24,28,24); outer.setSpacing(14)

        outer.addWidget(SectionTitle("EEG 采集设置", "通道控制 · 滤波器配置 · 可拖动边框调节大小", C['blue']))

        # ── 水平分割器：通道控制 | 滤波器设置 ──
        h_splitter = QSplitter(Qt.Horizontal)
        outer.addWidget(h_splitter, 1)

        # ====== 左栏：通道控制 ======
        ch_card = _card()
        cc = QVBoxLayout(ch_card); cc.setContentsMargins(18,16,18,16); cc.setSpacing(14)
        cc.addWidget(self._hdr("📺 通道控制"))

        off_row = QHBoxLayout(); off_row.setSpacing(14)
        off_lbl = QLabel("通道偏移"); off_lbl.setStyleSheet(f"color:{C['txt2']}; font-size:17px;"); off_lbl.setFixedWidth(95)
        self.off_slider = QSlider(Qt.Horizontal); self.off_slider.setRange(50,500); self.off_slider.setValue(200)
        self.off_val = QLabel("200 μV"); self.off_val.setStyleSheet(f"color:{C['cyan']}; font-weight:700; min-width:75px; font-size:17px;")
        self.off_slider.valueChanged.connect(lambda v: (self.off_val.setText(f"{v} μV"), self.sig_offset.emit(float(v))))
        off_row.addWidget(off_lbl); off_row.addWidget(self.off_slider); off_row.addWidget(self.off_val)
        cc.addLayout(off_row)

        glob_row = QHBoxLayout(); glob_row.setSpacing(24)
        self.cb_all_raw  = QCheckBox("全部原始"); self.cb_all_raw.setChecked(True)
        self.cb_all_filt = QCheckBox("全部滤波"); self.cb_all_filt.setChecked(True)
        self.cb_all_raw.stateChanged.connect(self._toggle_all_raw)
        self.cb_all_filt.stateChanged.connect(self._toggle_all_filt)
        glob_row.addWidget(self.cb_all_raw); glob_row.addWidget(self.cb_all_filt); glob_row.addStretch()
        cc.addLayout(glob_row)

        grid = QGridLayout(); grid.setSpacing(10)
        hdr_ch  = QLabel("通道"); hdr_ch.setStyleSheet(f"color:{C['txt3']}; font-size:14px;")
        hdr_raw = QLabel("原始"); hdr_raw.setStyleSheet(f"color:{C['txt3']}; font-size:14px;"); hdr_raw.setAlignment(Qt.AlignCenter)
        hdr_fl  = QLabel("滤波"); hdr_fl.setStyleSheet(f"color:{C['txt3']}; font-size:14px;"); hdr_fl.setAlignment(Qt.AlignCenter)
        grid.addWidget(hdr_ch,0,0); grid.addWidget(hdr_raw,0,1); grid.addWidget(hdr_fl,0,2)
        self.ch_raw_cbs = []; self.ch_filt_cbs = []
        for i in range(NUM_CHANNELS):
            col_r = CH_RAW[i]; col_f = CH_FILT[i]
            lbl = QLabel(f"CH {i+1:02d}")
            lbl.setStyleSheet(f"color:{col_r}; font-weight:700; font-size:16px;")
            rcb = QCheckBox(); rcb.setChecked(True)
            rcb.setStyleSheet(f"QCheckBox::indicator:checked {{background:{col_r}; border-color:{col_r};}}")
            rcb.stateChanged.connect(lambda s,ch=i: self.sig_ch_raw.emit(ch, s==Qt.Checked))
            fcb = QCheckBox(); fcb.setChecked(True)
            fcb.setStyleSheet(f"QCheckBox::indicator:checked {{background:{col_f}; border-color:{col_f};}}")
            fcb.stateChanged.connect(lambda s,ch=i: self.sig_ch_filt.emit(ch, s==Qt.Checked))
            grid.addWidget(lbl,i+1,0); grid.addWidget(rcb,i+1,1,Qt.AlignCenter); grid.addWidget(fcb,i+1,2,Qt.AlignCenter)
            self.ch_raw_cbs.append(rcb); self.ch_filt_cbs.append(fcb)
        cc.addLayout(grid)
        cc.addStretch()
        h_splitter.addWidget(ch_card)

        # ====== 右栏：滤波器设置 ======
        # 滤波器区域也用垂直分割器让三个滤波器可以各自拖高度
        flt_splitter = QSplitter(Qt.Vertical)

        self.hp_grp = FilterGroupBox("🔺 高通滤波器", C['orange'])
        self.hp_cutoff = QDoubleSpinBox(); self.hp_cutoff.setRange(.1,100); self.hp_cutoff.setValue(.5); self.hp_cutoff.setSingleStep(.5)
        self.hp_order  = QComboBox(); [self.hp_order.addItem(str(n)) for n in [2,4,6,8]]; self.hp_order.setCurrentIndex(1)
        self.hp_grp.add_row("截止频率 (Hz)", self.hp_cutoff)
        self.hp_grp.add_row("阶数", self.hp_order)
        self.hp_grp.toggle.stateChanged.connect(lambda s: self.sig_hp_toggle.emit(s==Qt.Checked))
        self.hp_cutoff.valueChanged.connect(self._emit_hp)
        self.hp_order.currentIndexChanged.connect(self._emit_hp)
        flt_splitter.addWidget(self.hp_grp)

        self.lp_grp = FilterGroupBox("🔻 低通滤波器", C['blue'])
        self.lp_cutoff = QDoubleSpinBox(); self.lp_cutoff.setRange(10,200); self.lp_cutoff.setValue(100); self.lp_cutoff.setSingleStep(5)
        self.lp_order  = QComboBox(); [self.lp_order.addItem(str(n)) for n in [2,4,6,8]]; self.lp_order.setCurrentIndex(1)
        self.lp_grp.add_row("截止频率 (Hz)", self.lp_cutoff)
        self.lp_grp.add_row("阶数", self.lp_order)
        self.lp_grp.toggle.stateChanged.connect(lambda s: self.sig_lp_toggle.emit(s==Qt.Checked))
        self.lp_cutoff.valueChanged.connect(self._emit_lp)
        self.lp_order.currentIndexChanged.connect(self._emit_lp)
        flt_splitter.addWidget(self.lp_grp)

        self.nt_grp = FilterGroupBox("🚫 陷波滤波器", C['red'])
        self.nt_freq = QDoubleSpinBox(); self.nt_freq.setRange(45,65); self.nt_freq.setValue(50); self.nt_freq.setSingleStep(.5)
        self.nt_q    = QDoubleSpinBox(); self.nt_q.setRange(10,100); self.nt_q.setValue(30); self.nt_q.setSingleStep(5)
        self.nt_grp.add_row("频率 (Hz)", self.nt_freq)
        self.nt_grp.add_row("品质 Q", self.nt_q)
        self.nt_grp.toggle.stateChanged.connect(lambda s: self.sig_notch_toggle.emit(s==Qt.Checked))
        self.nt_freq.valueChanged.connect(self._emit_notch)
        self.nt_q.valueChanged.connect(self._emit_notch)
        flt_splitter.addWidget(self.nt_grp)

        flt_splitter.setSizes([180, 180, 180])

        h_splitter.addWidget(flt_splitter)
        h_splitter.setSizes([500, 500])

    def _hdr(self, text):
        l = QLabel(text); l.setStyleSheet(f"font-size:18px; font-weight:700; color:{C['txt']}; background:transparent;")
        return l

    def _emit_hp(self):
        self.sig_hp_params.emit(self.hp_cutoff.value(), int(self.hp_order.currentText()))
    def _emit_lp(self):
        self.sig_lp_params.emit(self.lp_cutoff.value(), int(self.lp_order.currentText()))
    def _emit_notch(self):
        self.sig_notch_params.emit(self.nt_freq.value(), self.nt_q.value())

    def _toggle_all_raw(self, state):
        en = state == Qt.Checked
        for i,cb in enumerate(self.ch_raw_cbs):
            cb.blockSignals(True); cb.setChecked(en); cb.blockSignals(False)
            self.sig_ch_raw.emit(i, en)
    def _toggle_all_filt(self, state):
        en = state == Qt.Checked
        for i,cb in enumerate(self.ch_filt_cbs):
            cb.blockSignals(True); cb.setChecked(en); cb.blockSignals(False)
            self.sig_ch_filt.emit(i, en)


# ══════════════════════════════════════════════════
#  页面：EEG 波形显示
# ══════════════════════════════════════════════════
class EEGPlotPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")
        lay = QVBoxLayout(self); lay.setContentsMargins(20,16,20,16); lay.setSpacing(12)

        top = QWidget()
        top.setStyleSheet(f"background:{C['card']}; border-radius:12px; border:none;")
        top.setFixedHeight(52)
        tl = QHBoxLayout(top); tl.setContentsMargins(18,0,18,0); tl.setSpacing(16)
        title = QLabel("🧠 EEG 8通道 · 500Hz"); title.setStyleSheet(f"font-weight:700; color:{C['txt']}; font-size:18px;")
        tl.addWidget(title)
        tl.addStretch()
        self.offset_lbl = QLabel("偏移: 200 μV")
        self.offset_lbl.setStyleSheet(f"color:{C['txt2']}; font-size:15px;")
        tl.addWidget(self.offset_lbl)
        lay.addWidget(top)

        self.pw = pg.PlotWidget()
        self._style_plot(self.pw)
        self.pw.setXRange(0, DISPLAY_SECONDS)
        self.pw.setYRange(-300, (NUM_CHANNELS-1)*CHANNEL_OFFSET+500)
        self.pw.setMouseEnabled(x=True, y=True)
        lay.addWidget(self.pw, 1)

        self.raw_curves  = []
        self.filt_curves = []
        self.ch_labels   = []
        for i in range(NUM_CHANNELS):
            rc = self.pw.plot([], [], pen=pg.mkPen(CH_RAW[i],  width=1.0))
            fc = self.pw.plot([], [], pen=pg.mkPen(CH_FILT[i], width=1.8))
            self.raw_curves.append(rc); self.filt_curves.append(fc)
            lbl = pg.TextItem(f" CH{i+1:02d}", color=CH_RAW[i], anchor=(0,.5))
            lbl.setFont(QFont("Consolas", 12, QFont.Bold))
            lbl.setPos(.2, (NUM_CHANNELS-1-i)*CHANNEL_OFFSET)
            self.pw.addItem(lbl); self.ch_labels.append(lbl)
        
        self.x_range_set = False

    def _style_plot(self, pw):
        pw.setBackground(C['card'])
        pw.showGrid(x=True, y=True, alpha=.08)
        ap = pg.mkPen(C['border'], width=1)
        for ax in ['left','bottom','right','top']:
            a = pw.getAxis(ax); a.setPen(ap)
            a.setTextPen(pg.mkPen(C['txt2'])); a.setTickFont(QFont("Consolas",10))
        pw.setLabel('left', '幅值 (μV)', **{'color':C['txt2'],'font-size':'12pt'})
        pw.setLabel('bottom', '时间 (s)', **{'color':C['txt2'],'font-size':'12pt'})

    def update_offset_label(self, v):
        self.offset_lbl.setText(f"偏移:{v:.0f} μV")

    def update_ch_labels(self, offset):
        for i,lbl in enumerate(self.ch_labels):
            lbl.setPos(.2, (NUM_CHANNELS-1-i)*offset)
        self.pw.setYRange(-300, (NUM_CHANNELS-1)*offset+500)

    # 新增方法：滚动更新波形
    def update_plot_rolling(self, raw_all, filt_all, show_raw, show_filt, offset):
        """滚动更新EEG波形，横坐标随时间自动滚动"""
        # 获取有效数据长度
        if not raw_all or not any(raw_all):
            return

        # 找到所有通道的最小数据长度
        mn = min((len(ch) for ch in raw_all if len(ch) > 0), default=0)
        if mn == 0:
            return

        # 只显示最近 DISPLAY_POINTS 个点
        display_len = min(mn, DISPLAY_POINTS)
        start_idx = mn - display_len

        # 时间轴：最新数据在 t=0 处，旧数据在负方向
        t = np.linspace(-display_len / SAMPLE_RATE, 0, display_len)

        # 更新每条曲线
        for ch in range(NUM_CHANNELS):
            y_offset = (NUM_CHANNELS - 1 - ch) * offset

            # 更新原始信号曲线
            if show_raw[ch] and len(raw_all[ch]) >= display_len:
                raw_data = np.array(raw_all[ch][start_idx:start_idx + display_len]) + y_offset
                self.raw_curves[ch].setData(t, raw_data)

            # 更新滤波信号曲线
            if show_filt[ch] and len(filt_all[ch]) >= display_len:
                filt_data = np.array(filt_all[ch][start_idx:start_idx + display_len]) + y_offset
                self.filt_curves[ch].setData(t, filt_data)

        # 保持横坐标范围显示最近的 DISPLAY_SECONDS 秒
        self.pw.setXRange(-DISPLAY_SECONDS, 0)


# ══════════════════════════════════════════════════
#  页面：fNIRS 波形
# ══════════════════════════════════════════════════
class FNIRSPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        # 设置透明背景
        self.setStyleSheet("background:transparent;")
        # 创建垂直布局并设置边距和间距
        lay = QVBoxLayout(self);
        lay.setContentsMargins(20, 16, 20, 16);
        lay.setSpacing(14)
        # 添加区域标题：fNIRS近红外光谱
        lay.addWidget(SectionTitle("fNIRS 近红外光谱", "760nm / 850nm 双波长 · 10Hz 采样", C['purple']))

        # 创建垂直分割器并设置样式
        splitter = QSplitter(Qt.Vertical)
        splitter.setHandleWidth(6)
        splitter.setStyleSheet(f"QSplitter::handle {{ background:{C['border']}; border-radius:3px; }}")
        lay.addWidget(splitter, 1)

        # --- fNIRS双波长数据显示区 ---
        fc = QWidget();
        fc.setStyleSheet(f"background:{C['card']}; border-radius:14px; border:none;")
        fl = QVBoxLayout(fc);
        fl.setContentsMargins(18, 16, 18, 16);
        fl.setSpacing(12)
        # 创建四个数值显示框：近端760nm、近端850nm、远端760nm、远端850nm
        vals_row = QHBoxLayout();
        vals_row.setSpacing(16)
        self.val_boxes = {}
        for key, label, col in [('n760', '近端 760nm', C['red']), ('f760', '远端 760nm', C['orange']),
                                ('n850', '近端 850nm', C['blue']), ('f850', '远端 850nm', C['cyan'])]:
            vb = QWidget()
            vb.setStyleSheet(f"background:{C['card2']}; border-radius:10px; border:none;")
            vl = QVBoxLayout(vb);
            vl.setContentsMargins(16, 12, 16, 12);
            vl.setSpacing(5)
            num = QLabel("0.00");
            num.setAlignment(Qt.AlignCenter)
            num.setStyleSheet(f"color:{col}; font-size:30px; font-weight:700;")
            lbl = QLabel(label);
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setStyleSheet(f"color:{C['txt2']}; font-size:15px;")
            vl.addWidget(num);
            vl.addWidget(lbl)
            vals_row.addWidget(vb);
            self.val_boxes[key] = num
        fl.addLayout(vals_row)
        # 创建fNIRS曲线图并绑定数据
        self.fnirs_pw = pg.PlotWidget()
        self._style_plot(self.fnirs_pw, '采样点', '幅值')
        self.fnirs_curves = {}
        for key, (r, g, b) in FNIRS_COLORS.items():
            self.fnirs_curves[key] = self.fnirs_pw.plot([], [], pen=pg.mkPen((r, g, b), width=2.0), name=key)
        self.fnirs_pw.addLegend(offset=(10, 10))
        self.fnirs_pw.setMouseEnabled(x=True, y=True)
        fl.addWidget(self.fnirs_pw)
        splitter.addWidget(fc)

        # --- 加速度计数据显示区 ---
        ac = QWidget();
        ac.setStyleSheet(f"background:{C['card']}; border-radius:14px; border:none;")
        al = QVBoxLayout(ac);
        al.setContentsMargins(18, 16, 18, 16);
        al.setSpacing(12)
        # 创建三轴加速度显示框：X、Y、Z
        ax_row = QHBoxLayout();
        ax_row.setSpacing(16)
        self.accel_boxes = {}
        for key, col in [('x', C['red']), ('y', C['green']), ('z', C['blue'])]:
            ab = QWidget()
            ab.setStyleSheet(f"background:{C['card2']}; border-radius:10px; border:none;")
            abl = QVBoxLayout(ab);
            abl.setContentsMargins(16, 12, 16, 12);
            abl.setSpacing(5)
            num = QLabel("0.0");
            num.setAlignment(Qt.AlignCenter)
            num.setStyleSheet(f"color:{col}; font-size:30px; font-weight:700;")
            lbl = QLabel(f"{key.upper()} 轴 (mg)");
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setStyleSheet(f"color:{C['txt2']}; font-size:15px;")
            abl.addWidget(num);
            abl.addWidget(lbl)
            ax_row.addWidget(ab);
            self.accel_boxes[key] = num
        al.addLayout(ax_row)
        # 创建加速度曲线图并绑定数据
        self.accel_pw = pg.PlotWidget()
        self._style_plot(self.accel_pw, '采样点', '加速度 (mg)')
        self.accel_curves = {}
        for key, (r, g, b) in ACCEL_COLORS.items():
            self.accel_curves[key] = self.accel_pw.plot([], [], pen=pg.mkPen((r, g, b), width=2.0),
                                                        name=f"{key.upper()} 轴")
        self.accel_pw.addLegend(offset=(10, 10))
        self.accel_pw.setMouseEnabled(x=True, y=True)
        al.addWidget(self.accel_pw)
        splitter.addWidget(ac)

        # 设置上下两个区域的初始大小比例
        splitter.setSizes([340, 240])

        self.fnirs_y_range_set = False
        self.accel_y_range_set = False

    def _style_plot(self, pw, xl, yl):
        pw.setBackground(C['card'])
        pw.showGrid(x=True, y=True, alpha=.08)
        ap = pg.mkPen(C['border'], width=1)
        for ax in ['left', 'bottom', 'right', 'top']:
            a = pw.getAxis(ax);
            a.setPen(ap)
            a.setTextPen(pg.mkPen(C['txt2']));
            a.setTickFont(QFont("Consolas", 10))
        pw.setLabel('left', yl, **{'color': C['txt2'], 'font-size': '12pt'})
        pw.setLabel('bottom', xl, **{'color': C['txt2'], 'font-size': '12pt'})

    def update_fnirs(self, data, fnirs_snap):
        max_len = 0
        for key in ['n760', 'f760', 'n850', 'f850']:
            y = fnirs_snap[key]
            if y:
                max_len = max(max_len, len(y))
                self.fnirs_curves[key].setData(list(range(len(y))), y)
            if key in data:
                self.val_boxes[key].setText(f"{data[key]:.2f}")

        if max_len > 0:
            self.fnirs_pw.setXRange(0, max_len, padding=0)

        if not self.fnirs_y_range_set:
            all_data = []
            for key in ['n760', 'f760', 'n850', 'f850']:
                all_data.extend(fnirs_snap[key])
            if len(all_data) > 10:
                mn, mx = np.percentile(all_data, 2), np.percentile(all_data, 98)
                if mx > mn:
                    self.fnirs_pw.setYRange(mn - (mx - mn) * 0.1, mx + (mx - mn) * 0.1)
                    self.fnirs_y_range_set = True

        if 'accel' in data:
            for ax in ['x', 'y', 'z']:
                self.accel_boxes[ax].setText(f"{data['accel'].get(ax, 0):.1f}")

        max_accel_len = 0
        for ax in ['x', 'y', 'z']:
            y = fnirs_snap[f'accel_{ax}']
            if y:
                max_accel_len = max(max_accel_len, len(y))
                self.accel_curves[ax].setData(list(range(len(y))), y)

        if max_accel_len > 0:
            self.accel_pw.setXRange(0, max_accel_len, padding=0)

        if not self.accel_y_range_set:
            aall = []
            for ax in ['x', 'y', 'z']:
                aall += fnirs_snap[f'accel_{ax}']
            if len(aall) > 10:
                mn, mx = np.percentile(aall, 2), np.percentile(aall, 98)
                if mx > mn:
                    self.accel_pw.setYRange(mn - (mx - mn) * 0.15, mx + (mx - mn) * 0.15)
                    self.accel_y_range_set = True


# ══════════════════════════════════════════════════
#  主窗口（侧边栏可拖动）
# ══════════════════════════════════════════════════
class EmotionOxygenAnalysisPage(QWidget):
    """Final analysis page for emotion probability and cerebral oxygen status."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")

        self.t0 = None
        self.time_buf = deque(maxlen=500)
        self.emotion_buf = {
            'positive': deque(maxlen=500),
            'neutral': deque(maxlen=500),
        }
        # fNIRS 基线存储（用于PC端备用StO2计算）
        self._f760_baseline = None
        self._f850_baseline = None
        self._baseline_samples = 0

        # PC端本地SRS引擎 — 从原始光强数据重新计算ΔHb（绕过MCU截断）
        self._srs = fNIRSOxygenSRS()
        self._pc_calib_count = 0
        self._pc_calib_sum_f760 = 0.0
        self._pc_calib_sum_f850 = 0.0
        self._pc_baseline_ready = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 16, 20, 16)
        outer.setSpacing(14)
        outer.addWidget(SectionTitle("实时分析结果",
                                     "情绪概率 · 脑血氧指标 · 运动状态综合判断",
                                     C['cyan']))

        # ── 改成垂直分割器，包裹上方内容和下方结果栏 ──
        v_splitter = QSplitter(Qt.Vertical)
        v_splitter.setHandleWidth(6)
        v_splitter.setStyleSheet(f"QSplitter::handle {{ background:{C['border']}; border-radius:3px; }}")
        outer.addWidget(v_splitter, 1)

        # ── 上方：水平分割器（情绪曲线 + 血氧指标）──
        main_splitter = QSplitter(Qt.Horizontal)
        main_splitter.setHandleWidth(6)
        main_splitter.setStyleSheet(f"QSplitter::handle {{ background:{C['border']}; border-radius:3px; }}")

        # ===== 情绪概率曲线 =====
        curve_card = QWidget()
        curve_card.setStyleSheet(f"background:{C['card']}; border-radius:14px; border:none;")
        curve_lay = QVBoxLayout(curve_card)
        curve_lay.setContentsMargins(18, 16, 18, 16)
        curve_lay.setSpacing(12)

        curve_head = QHBoxLayout()
        ttl = QLabel("情绪概率曲线")
        ttl.setStyleSheet(f"color:{C['txt']}; font-size:18px; font-weight:700;")
        curve_head.addWidget(ttl)
        curve_head.addStretch()
        for text, col in [("积极", C['green']), ("中性", C['blue'])]:
            lg = QLabel(f"● {text}")
            lg.setStyleSheet(f"color:{col}; font-size:15px; font-weight:600;")
            curve_head.addWidget(lg)
        curve_lay.addLayout(curve_head)

        self.emotion_pw = pg.PlotWidget()
        self._style_plot(self.emotion_pw, "时间 (s)", "概率")
        self.emotion_pw.setYRange(0, 1, padding=0)
        self.emotion_pw.setXRange(0, 20, padding=0)
        self.emotion_pw.getViewBox().setLimits(yMin=0, yMax=1, minYRange=0.05, maxYRange=1)
        self.emotion_curves = {
            'positive': self.emotion_pw.plot([], [], pen=pg.mkPen(C['green'], width=2.4)),
            'neutral': self.emotion_pw.plot([], [], pen=pg.mkPen(C['blue'], width=2.4)),
        }
        curve_lay.addWidget(self.emotion_pw, 1)
        main_splitter.addWidget(curve_card)

        # ===== 血氧指标 =====
        oxygen_card = QWidget()
        oxygen_card.setMinimumWidth(310)
        oxygen_card.setStyleSheet(f"background:{C['card']}; border-radius:14px; border:none;")
        oxygen_lay = QVBoxLayout(oxygen_card)
        oxygen_lay.setContentsMargins(18, 16, 18, 16)
        oxygen_lay.setSpacing(12)

        # ── 标题行 ──
        oxygen_title = QLabel("🫀 血氧指标")
        oxygen_title.setStyleSheet(f"color:{C['txt']}; font-size:18px; font-weight:700;")
        oxygen_lay.addWidget(oxygen_title)

        # ── 静息基线状态行 ──
        self.resting_row = QWidget()
        self.resting_row.setStyleSheet(f"background:{C['card2']}; border-radius:8px; border:none;")
        rr_lay = QHBoxLayout(self.resting_row)
        rr_lay.setContentsMargins(14, 8, 14, 8)
        rr_lay.setSpacing(10)

        self.resting_label = QLabel("Baseline")
        self.resting_label.setStyleSheet(
            f"color:{C['txt3']}; font-size:14px; font-weight:500; background:transparent;")
        rr_lay.addWidget(self.resting_label)

        self.resting_value = QLabel("--")
        self.resting_value.setStyleSheet(
            f"color:{C['txt2']}; font-size:14px; font-weight:600; background:transparent;")
        rr_lay.addWidget(self.resting_value, 1)
        rr_lay.addStretch()
        oxygen_lay.addWidget(self.resting_row)

        # ── 分隔 ──
        oxygen_lay.addWidget(_sep())

        self.oxygen_boxes = {}
        for key, label, col in [
            ('HbO', 'ΔHbO 氧合 (μM)', C['green']),
            ('HbR', 'ΔHbR 脱氧 (μM)', C['red']),
            ('HbT', 'ΔHbT 总量 (μM)', C['purple']),
            ('StO2', 'rSO₂ 血氧饱和度', C['cyan']),
        ]:
            box = QWidget()
            box.setStyleSheet(f"background:{C['card2']}; border-radius:12px; border:none;")
            bl = QVBoxLayout(box)
            bl.setContentsMargins(18, 14, 18, 14)
            bl.setSpacing(6)
            val = QLabel("--")
            val.setAlignment(Qt.AlignCenter)
            val.setStyleSheet(f"color:{col}; font-size:32px; font-weight:700;")
            name = QLabel(label)
            name.setAlignment(Qt.AlignCenter)
            name.setWordWrap(True)
            name.setStyleSheet(f"color:{C['txt2']}; font-size:13px;")
            bl.addWidget(val)
            bl.addWidget(name)
            oxygen_lay.addWidget(box)
            self.oxygen_boxes[key] = val

        oxygen_lay.addStretch()
        main_splitter.addWidget(oxygen_card)
        main_splitter.setSizes([1080, 360])

        v_splitter.addWidget(main_splitter)

        # ── 下方：结果栏（现在可以拖动了）──
        result_bar = QWidget()
        result_bar.setStyleSheet(f"background:{C['card']}; border-radius:14px; border:none;")
        rb = QHBoxLayout(result_bar)
        rb.setContentsMargins(18, 14, 18, 14)
        rb.setSpacing(16)
        self.result_labels = {}
        for key, label, col in [
            ('emotion', '当前情绪', C['green']),
            ('confidence', '情绪置信度', C['blue']),
            ('motion', '运动状态', C['yellow']),
            ('hint', '状态提示', C['cyan']),
        ]:
            cell = QWidget()
            cell.setStyleSheet(f"background:{C['card2']}; border-radius:10px; border:none;")
            cl = QVBoxLayout(cell)
            cl.setContentsMargins(16, 10, 16, 10)
            cl.setSpacing(4)
            name = QLabel(label)
            name.setStyleSheet(f"color:{C['txt2']}; font-size:14px;")
            val = QLabel("--")
            val.setWordWrap(True)
            val.setStyleSheet(f"color:{col}; font-size:22px; font-weight:700;")
            cl.addWidget(name)
            cl.addWidget(val)
            rb.addWidget(cell, 2 if key == 'hint' else 1)
            self.result_labels[key] = val

        v_splitter.addWidget(result_bar)

        # 设置垂直分割器的初始比例（上方占大部分，下方占小部分）
        v_splitter.setSizes([700, 200])

    def _style_plot(self, pw, xl, yl):
        pw.setBackground(C['card'])
        pw.showGrid(x=True, y=True, alpha=.08)
        axis_pen = pg.mkPen(C['border'], width=1)
        for name in ['left', 'bottom', 'right', 'top']:
            ax = pw.getAxis(name)
            ax.setPen(axis_pen)
            ax.setTextPen(pg.mkPen(C['txt2']))
            ax.setTickFont(QFont("Consolas", 10))
        pw.setLabel('left', yl, **{'color': C['txt2'], 'font-size': '12pt'})
        pw.setLabel('bottom', xl, **{'color': C['txt2'], 'font-size': '12pt'})
        pw.setMouseEnabled(x=True, y=False)

    def reset(self):
        self.t0 = None
        self.time_buf.clear()
        for buf in self.emotion_buf.values():
            buf.clear()
        for curve in self.emotion_curves.values():
            curve.setData([], [])
        for key in self.oxygen_boxes:
            self.oxygen_boxes[key].setText("--")
            self.oxygen_boxes[key].setStyleSheet(
                f"color:{C['cyan'] if key == 'StO2' else C['green'] if key == 'HbO' else C['red'] if key == 'HbR' else C['purple']}; "
                f"font-size:32px; font-weight:700;")
        for key in self.result_labels:
            self.result_labels[key].setText("--")
        # 重置fNIRS基线
        self._f760_baseline = None
        self._f850_baseline = None
        self._baseline_samples = 0
        # 重置PC端SRS
        self._srs.reset()
        self._pc_calib_count = 0
        self._pc_calib_sum_f760 = 0.0
        self._pc_calib_sum_f850 = 0.0
        self._pc_baseline_ready = False
        # 重置静息基线状态
        self.resting_value.setText("--")
        self.resting_value.setStyleSheet(
            f"color:{C['txt2']}; font-size:14px; font-weight:600; background:transparent;")

    def update_analysis(self, data, fnirs_snap):
        # ── 提取原始光强值（始终可用） ──
        f760 = float(data.get('f760', 0))
        f850 = float(data.get('f850', 0))

        # ===== PC端本地SRS校准跟踪 =====
        if 'oxygen' in data:
            oxy = data['oxygen']
            calibrated = oxy.get('calibrated', False)

            if calibrated:
                # ── MCU校准完成 → PC端也设基线 ──
                if not self._pc_baseline_ready and self._pc_calib_count >= 10:
                    b760 = self._pc_calib_sum_f760 / self._pc_calib_count
                    b850 = self._pc_calib_sum_f850 / self._pc_calib_count
                    self._srs.set_baseline(b760, b850)
                    self._pc_baseline_ready = True

                calib_type = oxy.get('calib_type', 'fresh')
                if calib_type == 'loaded':
                    self.resting_value.setText("loaded from flash")
                    self.resting_value.setStyleSheet(
                        f"color:{C['green']}; font-size:14px; font-weight:600; background:transparent;")
                else:
                    self.resting_value.setText("calibrated (fresh)")
                    self.resting_value.setStyleSheet(
                        f"color:{C['green']}; font-size:14px; font-weight:600; background:transparent;")
            else:
                # ── 校准进行中 → PC端同步累加光强数据 ──
                calib_type = oxy.get('calib_type', '')
                progress = oxy.get('calib_progress', 0)
                progress = max(0, min(100, progress))

                self.resting_value.setText(f"calibrating... {progress}%")
                self.resting_value.setStyleSheet(
                    f"color:{C['yellow']}; font-size:14px; font-weight:600; background:transparent;")

                if calib_type == 'calibrating' and f760 > 1 and f850 > 1:
                    self._pc_calib_count += 1
                    self._pc_calib_sum_f760 += f760
                    self._pc_calib_sum_f850 += f850

                # 校准期间显示进度
                self.oxygen_boxes['StO2'].setText(f"{progress}%")
                self.oxygen_boxes['StO2'].setStyleSheet(
                    f"color:{C['yellow']}; font-size:28px; font-weight:700;")
        else:
            self.resting_value.setText("--")
            self.resting_value.setStyleSheet(
                f"color:{C['txt2']}; font-size:14px; font-weight:600; background:transparent;")

        # ===== PC端本地SRS计算 ΔHb（μM精度），MCU的rSO2 =====
        # rSO2 始终用 MCU 的比值法（已验证准确），ΔHb 用 PC 端重算（避免截断）
        mcu_rso2 = 65.0
        if 'oxygen' in data:
            mcu_rso2 = float(data['oxygen'].get('rSO2', 65.0))

        if self._pc_baseline_ready and f760 > 1 and f850 > 1:
            srs_result = self._srs.compute(0, f760, 0, f850)
            metrics = {
                'HbO':  srs_result.delta_hbo * 1000.0,
                'HbR':  srs_result.delta_hbr * 1000.0,
                'HbT':  srs_result.delta_hbt * 1000.0,
                'StO2': mcu_rso2,
            }
        elif 'oxygen' in data and data['oxygen'].get('calibrated', False):
            oxy = data['oxygen']
            metrics = {
                'HbO':  0.0,
                'HbR':  0.0,
                'HbT':  0.0,
                'StO2': mcu_rso2,
            }
        else:
            # 未校准 → 用备用算法
            metrics = self._calc_oxygen_metrics(data)

        # 情绪数据（优先使用单片机推理结果）
        if 'emotion' in data:
            em = data['emotion']
            positive = max(0.0, float(em.get('positive', 0.5)))
            neutral = max(0.0, float(em.get('neutral', 0.5)))
            total = positive + neutral
            if total <= 0:
                positive = neutral = 0.5
                total = 1.0
            probs = {'positive': positive / total, 'neutral': neutral / total}
        else:
            probs = self._calc_emotion_probs(metrics)

        motion_state, hint = self._calc_motion(fnirs_snap)

        # 更新时间轴
        ts = data.get('ts', time.time() * 1000)
        now_s = float(ts) / 1000.0
        if self.t0 is None:
            self.t0 = now_s
        rel_t = now_s - self.t0

        self.time_buf.append(rel_t)
        for key, val in probs.items():
            self.emotion_buf[key].append(val)

        # 更新情绪曲线
        x = np.array(self.time_buf, dtype=float)
        if len(x) > 0:
            latest = float(x[-1])
            x_left = max(0.0, latest - 20.0)
            x_right = x_left + 20.0
            for key, curve in self.emotion_curves.items():
                curve.setData(x, np.array(self.emotion_buf[key], dtype=float))
            self.emotion_pw.setYRange(0, 1, padding=0)
            self.emotion_pw.setXRange(x_left, x_right, padding=0)

        # 更新血氧指标显示（ΔHb 用 μM）
        self.oxygen_boxes['HbO'].setText(f"{metrics['HbO']:.2f}")
        self.oxygen_boxes['HbR'].setText(f"{metrics['HbR']:.2f}")
        self.oxygen_boxes['HbT'].setText(f"{metrics['HbT']:.2f}")
        self.oxygen_boxes['StO2'].setText(f"{metrics['StO2']:.0f}%")
        # 校准完成后恢复正常颜色
        if 'oxygen' in data and data['oxygen'].get('calibrated', False):
            self.oxygen_boxes['StO2'].setStyleSheet(
                f"color:{C['cyan']}; font-size:32px; font-weight:700;")

        # 更新结果栏
        names = {'positive': '积极', 'neutral': '中性'}
        best_key = max(probs, key=probs.get)
        self.result_labels['emotion'].setText(names[best_key])
        self.result_labels['confidence'].setText(f"{probs[best_key]:.2f}")
        self.result_labels['motion'].setText(motion_state)
        self.result_labels['hint'].setText(hint)

    def _calc_oxygen_metrics(self, data):
        """PC端备用血氧计算 — 使用光强比值法，与MCU端算法一致"""
        def val(key):
            try:
                return float(data.get(key, 0.0))
            except (TypeError, ValueError):
                return 0.0

        f760 = val('f760')
        f850 = val('f850')

        # 自动建立基线（取前30个样本 ≈ 3秒）
        if self._baseline_samples < 30 and f760 > 0 and f850 > 0:
            if self._f760_baseline is None:
                self._f760_baseline = f760
                self._f850_baseline = f850
            else:
                # 指数移动平均
                alpha = 0.05
                self._f760_baseline = alpha * f760 + (1 - alpha) * self._f760_baseline
                self._f850_baseline = alpha * f850 + (1 - alpha) * self._f850_baseline
            self._baseline_samples += 1

        # 用光强比值推算 StO2（与MCU比值法一致）
        if (self._f760_baseline and self._f850_baseline
                and self._f760_baseline > 0 and self._f850_baseline > 0
                and f760 > 0 and f850 > 0):
            baseline_ratio = self._f760_baseline / self._f850_baseline
            current_ratio = f760 / f850
            ratio_change = (current_ratio - baseline_ratio) / baseline_ratio
            # 与MCU一致：比值变化1% → rSO2变化2%
            sto2 = 65.0 + ratio_change * 200.0
            sto2 = max(20.0, min(100.0, sto2))
        else:
            sto2 = 65.0

        # SRS ΔHb 在PC端不做精确计算，给占位值
        return {'HbO': 0.0, 'HbR': 0.0, 'HbT': 0.0, 'StO2': sto2}

    def _calc_emotion_probs(self, metrics):
        hbo = metrics['HbO']
        sto2 = metrics['StO2']
        positive = 0.35 + 0.25 * math.tanh((sto2 - 68.0) / 12.0 + hbo / 20.0)
        neutral = 1.0 - positive
        vals = np.array([positive, neutral], dtype=float)
        vals = np.clip(vals, 0.05, 0.90)
        vals = vals / vals.sum()
        return {'positive': float(vals[0]), 'neutral': float(vals[1])}

    def _calc_motion(self, fnirs_snap):
        try:
            xs = np.array(fnirs_snap.get('accel_x', [])[-12:], dtype=float)
            ys = np.array(fnirs_snap.get('accel_y', [])[-12:], dtype=float)
            zs = np.array(fnirs_snap.get('accel_z', [])[-12:], dtype=float)
        except Exception:
            xs = ys = zs = np.array([], dtype=float)

        if min(len(xs), len(ys), len(zs)) < 3:
            return "静止", "信号稳定，可用于分析"

        amp = float(np.sqrt((xs.max() - xs.min()) ** 2 +
                            (ys.max() - ys.min()) ** 2 +
                            (zs.max() - zs.min()) ** 2))
        if amp < 15:
            return "静止", "信号稳定，可用于分析"
        if amp < 80:
            return "轻微运动", "存在轻微头动，结果可参考"
        return "明显运动", "头动较大，结果仅供参考"


@dataclass
class ExperimentMark:
    timestamp: str
    elapsed_sec: float
    fnirs_sample_id: int
    event_type: str
    label: str


class ExperimentPage(QWidget):
    sig_save_trial = pyqtSignal()
    sig_start_recording = pyqtSignal()
    sig_stop_recording = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("background:transparent;")
        self.setFocusPolicy(Qt.StrongFocus)

        self.marks = []
        self.ratings = {}
        self._trial_start_wall = None
        self._latest_ts_ms = None
        self._trial_start_ts_ms = None
        self._latest_fnirs_sample = 0
        self._last_mark_text = "--"
        self._phase_plan = []
        self._phase_index = -1
        self._phase_started_at = None
        self._current_phase = None
        self._phase_rating_recorded = False
        self._running = False
        self._anim_step = 0
        self._last_valence = "--"

        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 14, 22, 16)
        outer.setSpacing(12)
        outer.addWidget(SectionTitle("实验标注", "固定流程 · 中性/积极交替刺激 · 愉悦度自动记录", C['orange']))

        top = QSplitter(Qt.Horizontal)
        top.setHandleWidth(4)
        top.setStyleSheet(f"QSplitter::handle {{ background:{C['border']}; border-radius:3px; }}")
        outer.addWidget(top, 4)

        left_col = QWidget()
        left_col.setStyleSheet("background:transparent;")
        left_lay = QVBoxLayout(left_col)
        left_lay.setContentsMargins(0, 0, 0, 0)
        left_lay.setSpacing(10)

        info_card = _card()
        info_lay = QVBoxLayout(info_card)
        info_lay.setContentsMargins(16, 12, 16, 12)
        info_lay.setSpacing(8)
        info_lay.addWidget(self._card_title("被试信息", C['cyan']))

        self.subject_input = QLineEdit("subject01")
        self.trial_input = QLineEdit("E1")
        self.material_input = QLineEdit()
        self.material_input.setPlaceholderText("例如 neutral1/positive1 视频素材说明")
        for inp in [self.subject_input, self.trial_input, self.material_input]:
            inp.setFixedHeight(38)
        self.valence_value_lbl = QLabel("--")
        self.valence_value_lbl.setFixedHeight(38)
        self.valence_value_lbl.setAlignment(Qt.AlignCenter)
        self.valence_value_lbl.setStyleSheet(
            f"background:{C['card2']}; color:{C['yellow']}; border-radius:8px; "
            "padding:6px; font-size:18px; font-weight:700;"
        )

        info_lay.addLayout(self._form_row("被试", self.subject_input))
        info_lay.addLayout(self._form_row("试次", self.trial_input))
        info_lay.addLayout(self._form_row("素材备注", self.material_input))
        info_lay.addLayout(self._form_row("最近愉悦度", self.valence_value_lbl))
        info_lay.addStretch()

        self.collect_dot = QLabel("● 采集状态跟随主控制台")
        self.collect_dot.setStyleSheet(f"color:{C['green']}; font-size:13px; font-weight:600;")
        info_lay.addWidget(_sep())
        info_lay.addWidget(self.collect_dot)
        left_lay.addWidget(info_card, 1)

        ctrl_card = _card()
        ctrl_lay = QVBoxLayout(ctrl_card)
        ctrl_lay.setContentsMargins(16, 12, 16, 12)
        ctrl_lay.setSpacing(10)
        ctrl_lay.addWidget(self._card_title("实验控制面板", C['green']))

        btn_row = QVBoxLayout()
        btn_row.setSpacing(8)
        self.btn_start = self._mark_button("开始实验", "success")
        self.btn_clear = self._mark_button("清空标记", "default")
        self.btn_save = self._mark_button("保存数据", "primary")
        btn_row.addWidget(self.btn_start)
        btn_row.addWidget(self.btn_clear)
        btn_row.addWidget(self.btn_save)
        ctrl_lay.addLayout(btn_row)

        self.btn_start.clicked.connect(self.start_experiment)
        self.btn_clear.clicked.connect(self.reset_marks)
        self.btn_save.clicked.connect(self.save_trial)

        ctrl_lay.addStretch()
        left_lay.addWidget(ctrl_card, 1)
        top.addWidget(left_col)

        stage_card = _card()
        stage_lay = QVBoxLayout(stage_card)
        stage_lay.setContentsMargins(22, 16, 22, 16)
        stage_lay.setSpacing(8)
        self.phase_icon = QLabel("⏳")
        self.phase_icon.setAlignment(Qt.AlignCenter)
        self.phase_icon.setStyleSheet("font-size:34px;")
        self.phase_title = QLabel("等待开始")
        self.phase_title.setAlignment(Qt.AlignCenter)
        self.phase_title.setStyleSheet(f"color:{C['txt']}; font-size:28px; font-weight:700;")
        self.phase_subtitle = QLabel("点击「开始实验」后，上位机会自动完成准备、播放提示、评分和休息流程。")
        self.phase_subtitle.setAlignment(Qt.AlignCenter)
        self.phase_subtitle.setWordWrap(True)
        self.phase_subtitle.setStyleSheet(f"color:{C['txt2']}; font-size:16px;")
        self.countdown_lbl = QLabel("--")
        self.countdown_lbl.setAlignment(Qt.AlignCenter)
        self.countdown_lbl.setStyleSheet(f"color:{C['cyan']}; font-size:42px; font-weight:800;")
        self.phase_progress = QProgressBar()
        self.phase_progress.setRange(0, 100)
        self.phase_progress.setValue(0)
        self.phase_progress.setTextVisible(False)
        self.phase_progress.setFixedHeight(9)
        self.phase_progress.setStyleSheet(f"""
            QProgressBar {{ background:{C['border']}; border:none; border-radius:6px; }}
            QProgressBar::chunk {{ background:{C['cyan']}; border-radius:6px; }}
        """)
        self.elapsed_lbl = QLabel("00:00")
        self.sample_lbl = QLabel("0")
        self.current_lbl = QLabel("--")
        self.mark_count_lbl = QLabel("0")
        self.rating_hint = QLabel("评分阶段会启用下方 1-5 按钮，点击后自动记录。")
        self.rating_hint.setAlignment(Qt.AlignCenter)
        self.rating_hint.setStyleSheet(f"color:{C['txt2']}; font-size:15px;")
        rating_row = QHBoxLayout()
        rating_row.setSpacing(8)
        self.valence_buttons = []
        for score, text in [
            (1, "1\n很不愉悦"),
            (2, "2\n不愉悦"),
            (3, "3\n一般"),
            (4, "4\n愉悦"),
            (5, "5\n很愉悦"),
        ]:
            btn = ActionButton(text, "default")
            btn.setMinimumHeight(54)
            btn.setEnabled(False)
            btn.setFocusPolicy(Qt.NoFocus)
            btn.clicked.connect(lambda _, v=score: self._record_valence(v))
            rating_row.addWidget(btn)
            self.valence_buttons.append(btn)
        stage_lay.addWidget(self.phase_icon)
        stage_lay.addWidget(self.phase_title)
        stage_lay.addWidget(self.phase_subtitle)
        stage_lay.addWidget(self.countdown_lbl)
        stage_lay.addWidget(self.phase_progress)
        stage_lay.addWidget(self.rating_hint)
        stage_lay.addLayout(rating_row)
        top.addWidget(stage_card)
        top.setSizes([420, 1040])

        timeline_card = _card()
        timeline_lay = QVBoxLayout(timeline_card)
        timeline_lay.setContentsMargins(16, 12, 16, 12)
        timeline_lay.setSpacing(8)
        timeline_lay.addWidget(self._card_title("标记时间线", C['blue']))
        self.timeline = QTextEdit()
        self.timeline.setReadOnly(True)
        self.timeline.setPlaceholderText("开始实验后，阶段切换和愉悦度评分会自动记录在这里。")
        timeline_lay.addWidget(self.timeline, 1)
        outer.addWidget(timeline_card, 1)

        self._ui_timer = QTimer(self)
        self._ui_timer.timeout.connect(self._tick_workflow)
        self._ui_timer.start(200)

    def _card_title(self, text, color):
        lbl = QLabel(text)
        lbl.setStyleSheet(f"color:{color}; font-size:17px; font-weight:700;")
        return lbl

    def _form_row(self, label, widget):
        row = QHBoxLayout()
        row.setSpacing(8)
        lbl = QLabel(label)
        lbl.setFixedWidth(92)
        lbl.setStyleSheet(f"color:{C['txt2']}; font-size:14px;")
        row.addWidget(lbl)
        row.addWidget(widget, 1)
        return row

    def _mark_button(self, text, variant):
        btn = ActionButton(text, variant)
        btn.setMinimumHeight(48)
        btn.setFocusPolicy(Qt.NoFocus)
        return btn

    def _state_value(self, text, color=None):
        lbl = QLabel(text)
        lbl.setAlignment(Qt.AlignCenter)
        lbl.setWordWrap(True)
        lbl.setStyleSheet(
            f"background:{C['card2']}; color:{color or C['txt']}; "
            "border-radius:8px; padding:8px; font-size:17px; font-weight:700;"
        )
        return lbl

    def _add_state_cell(self, grid, row, col, title, value):
        wrap = QWidget()
        wrap.setStyleSheet("background:transparent;")
        lay = QVBoxLayout(wrap)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        lbl = QLabel(title)
        lbl.setStyleSheet(f"color:{C['txt2']}; font-size:13px;")
        lay.addWidget(lbl)
        lay.addWidget(value)
        grid.addWidget(wrap, row, col)

    def tick(self, data, fnirs_count):
        self._latest_fnirs_sample = int(fnirs_count)
        self.sample_lbl.setText(str(self._latest_fnirs_sample))
        ts = data.get('ts') if isinstance(data, dict) else None
        if ts is not None:
            try:
                self._latest_ts_ms = float(ts)
            except (TypeError, ValueError):
                pass
        self._refresh_elapsed()

    def add_mark(self, event_type, label):
        if self._trial_start_wall is None:
            self._trial_start_wall = time.monotonic()
            self._trial_start_ts_ms = self._latest_ts_ms

        elapsed = self._elapsed_seconds()
        mark = ExperimentMark(
            timestamp=datetime.now().strftime("%H:%M:%S"),
            elapsed_sec=elapsed,
            fnirs_sample_id=self._latest_fnirs_sample,
            event_type=event_type,
            label=label,
        )
        self.marks.append(mark)
        self._last_mark_text = label
        self.mark_count_lbl.setText(str(len(self.marks)))
        self.timeline.append(
            f"{mark.timestamp}  {mark.elapsed_sec:7.2f}s  "
            f"#{mark.fnirs_sample_id:<6}  {mark.event_type:<15}  {mark.label}"
        )
        self.setFocus()

    def _build_phase_plan(self):
        plan = [{
            'kind': 'prepare',
            'duration': 5,
            'title': '准备阶段',
            'subtitle': '请被试保持安静，眼睛自然注视屏幕，实验即将开始。',
            'icon': '⏳',
            'start_event': 'prepare_start',
            'start_label': '准备开始',
        }]
        sequence = []
        for idx in range(1, 4):
            sequence.append(('neutral', '中性', idx))
            sequence.append(('positive', '积极', idx))
        for order, (code, name, idx) in enumerate(sequence, start=1):
            plan.append({
                'kind': 'video',
                'duration': 45,
                'emotion_code': code,
                'emotion_name': name,
                'video_index': idx,
                'title': f'播放{name}视频 {idx}/3',
                'subtitle': f'请播放 {code}_{idx}.mp4。被试只需观看视频，保持身体稳定。',
                'icon': '▶',
                'start_event': f'{code}_{idx}_video_start',
                'start_label': f'{name}{idx} 视频开始',
                'end_event': f'{code}_{idx}_video_end',
                'end_label': f'{name}{idx} 视频结束',
            })
            plan.append({
                'kind': 'rating',
                'duration': 10,
                'emotion_code': code,
                'emotion_name': name,
                'video_index': idx,
                'title': f'{name}视频 {idx}/3 愉悦度评分',
                'subtitle': '请被试根据刚才视频带来的主观感受，点击 1-5 分。',
                'icon': '★',
            })
            if order < len(sequence):
                plan.append({
                    'kind': 'rest',
                    'duration': 15,
                    'title': '休息恢复',
                    'subtitle': '请被试放松并保持安静，等待下一段视频。',
                    'icon': '…',
                    'start_event': f'rest_{order}_start',
                    'start_label': f'休息 {order} 开始',
                    'end_event': f'rest_{order}_end',
                    'end_label': f'休息 {order} 结束',
                })
        return plan

    def start_experiment(self):
        self.reset_marks()
        self._phase_plan = self._build_phase_plan()
        self._running = True
        self._phase_index = -1
        self._trial_start_wall = time.monotonic()
        self._trial_start_ts_ms = self._latest_ts_ms
        self.btn_start.setEnabled(False)
        self.sig_start_recording.emit()
        self._advance_phase()

    def _advance_phase(self):
        if self._current_phase is not None:
            self._finish_current_phase()

        self._phase_index += 1
        if self._phase_index >= len(self._phase_plan):
            self._finish_experiment()
            return

        self._current_phase = self._phase_plan[self._phase_index]
        self._phase_started_at = time.monotonic()
        self._phase_rating_recorded = False
        self.current_lbl.setText(self._current_phase['title'])
        self._set_rating_enabled(self._current_phase['kind'] == 'rating')
        if self._current_phase.get('start_event'):
            self.add_mark(self._current_phase['start_event'], self._current_phase['start_label'])
        self._update_stage_display()

    def _finish_current_phase(self):
        phase = self._current_phase
        if not phase:
            return
        if phase['kind'] == 'rating' and not self._phase_rating_recorded:
            self._add_rating_mark(None, timeout=True)
        if phase.get('end_event'):
            self.add_mark(phase['end_event'], phase['end_label'])

    def _finish_experiment(self):
        self._running = False
        self._current_phase = None
        self._phase_started_at = None
        self.btn_start.setEnabled(True)
        self._set_rating_enabled(False)
        self.current_lbl.setText("实验结束")
        self.phase_icon.setText("✓")
        self.phase_title.setText("实验结束")
        self.phase_subtitle.setText("本轮中性/积极各 3 段刺激已完成，可以保存数据。")
        self.countdown_lbl.setText("完成")
        self.phase_progress.setValue(100)
        self.rating_hint.setText("请点击「保存数据「，导出 EEG、fNIRS 和标记时间线。")
        self.add_mark("experiment_end", "实验结束")

    def _tick_workflow(self):
        self._anim_step = (self._anim_step + 1) % 4
        self._refresh_elapsed()
        if not self._running or self._current_phase is None or self._phase_started_at is None:
            return
        elapsed = time.monotonic() - self._phase_started_at
        if elapsed >= self._current_phase['duration']:
            self._advance_phase()
        else:
            self._update_stage_display()

    def _update_stage_display(self):
        phase = self._current_phase
        if not phase:
            return
        elapsed = max(0.0, time.monotonic() - self._phase_started_at)
        duration = max(1.0, float(phase['duration']))
        remaining = max(0, int(math.ceil(duration - elapsed)))
        dots = "." * self._anim_step
        self.phase_icon.setText(phase.get('icon', '⏳') + dots)
        self.phase_title.setText(phase['title'])
        self.phase_subtitle.setText(phase['subtitle'])
        self.countdown_lbl.setText(f"{remaining:02d}s")
        self.phase_progress.setValue(int(min(100, max(0, elapsed / duration * 100))))
        if phase['kind'] == 'rating':
            self.rating_hint.setText("此刻进行愉悦度打分：1=很不愉悦，3=一般，5=很愉悦。")
        elif phase['kind'] == 'video':
            self.rating_hint.setText("正在采集该视频刺激下的 EEG/fNIRS 数据，请勿评分。")
        elif phase['kind'] == 'prepare':
            self.rating_hint.setText("准备阶段不需要操作。")
        else:
            self.rating_hint.setText("休息阶段不需要操作，等待下一段视频。")

    def _set_rating_enabled(self, enabled):
        for btn in self.valence_buttons:
            btn.setEnabled(enabled)

    def _record_valence(self, value):
        if not self._running or not self._current_phase or self._current_phase['kind'] != 'rating':
            return
        if self._phase_rating_recorded:
            return
        self._add_rating_mark(value)
        self._phase_rating_recorded = True
        self._last_valence = str(value)
        self.valence_value_lbl.setText(str(value))
        self._advance_phase()

    def _add_rating_mark(self, value, timeout=False):
        phase = self._current_phase or {}
        code = phase.get('emotion_code', 'unknown')
        name = phase.get('emotion_name', '未知')
        idx = phase.get('video_index', 0)
        event = f"{code}_{idx}_rating"
        if timeout or value is None:
            label = f"{name}{idx} 愉悦度=NA timeout"
            self.ratings[event] = ''
        else:
            label = f"{name}{idx} 愉悦度={value}"
            self.ratings[event] = value
        self.add_mark(event, label)

    def _elapsed_seconds(self):
        if self._trial_start_wall is None:
            return 0.0
        if self._latest_ts_ms is not None and self._trial_start_ts_ms is not None:
            return max(0.0, (self._latest_ts_ms - self._trial_start_ts_ms) / 1000.0)
        return max(0.0, time.monotonic() - self._trial_start_wall)

    def _refresh_elapsed(self):
        sec = int(self._elapsed_seconds())
        self.elapsed_lbl.setText(f"{sec // 60:02d}:{sec % 60:02d}")

    def metadata(self):
        return {
            'subject': self.subject_input.text().strip() or "subject01",
            'trial': self.trial_input.text().strip() or "E1",
            'material': self.material_input.text().strip(),
            'workflow': 'neutral-positive alternating x3',
            'last_valence': self._last_valence,
            'ratings': dict(self.ratings),
            'saved_at': datetime.now().strftime("%Y%m%d_%H%M%S"),
        }

    def save_trial(self):
        self.sig_stop_recording.emit()
        self.sig_save_trial.emit()

    def reset_marks(self):
        self._running = False
        self.sig_stop_recording.emit()
        self.marks.clear()
        self.ratings.clear()
        self._phase_plan = []
        self._phase_index = -1
        self._phase_started_at = None
        self._current_phase = None
        self._phase_rating_recorded = False
        self._trial_start_wall = None
        self._trial_start_ts_ms = None
        self._last_mark_text = "--"
        self._last_valence = "--"
        self.timeline.clear()
        self.current_lbl.setText("--")
        self.mark_count_lbl.setText("0")
        self.elapsed_lbl.setText("00:00")
        self.valence_value_lbl.setText("--")
        self.btn_start.setEnabled(True)
        self._set_rating_enabled(False)
        self.phase_icon.setText("⏳")
        self.phase_title.setText("等待开始")
        self.phase_subtitle.setText("点击「开始实验「后，上位机会自动完成准备、播放提示、评分和休息流程。")
        self.countdown_lbl.setText("--")
        self.phase_progress.setValue(0)
        self.rating_hint.setText("评分阶段会启用下方 1-5 按钮，点击后自动记录。")
        self.setFocus()

    def mark_saved(self):
        self.reset_marks()

    def keyPressEvent(self, event):
        if event.modifiers() & Qt.ControlModifier and event.key() == Qt.Key_S:
            self.save_trial()
            event.accept()
            return
        if event.key() == Qt.Key_Space and not self._running:
            self.start_experiment()
        elif Qt.Key_1 <= event.key() <= Qt.Key_5:
            self._record_valence(event.key() - Qt.Key_0)
        else:
            super().keyPressEvent(event)
            return
        event.accept()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.receiver = DataReceiver()
        self._conn_check_timer = None    # 连接确认超时定时器
        self.show_raw  = [True]*NUM_CHANNELS
        self.show_filt = [True]*NUM_CHANNELS
        self.ch_offset = CHANNEL_OFFSET

        self.setWindowTitle("边缘AI脑情绪监测系统")
        self.setGeometry(40, 40, 1760, 1060)
        self.setStyleSheet(QSS)

        self._sf = StarfieldWidget(self)
        self._sf.setGeometry(self.rect()); self._sf.lower()

        root_w = QWidget(); root_w.setStyleSheet("background:transparent;")
        self.setCentralWidget(root_w)
        root = QHBoxLayout(root_w); root.setContentsMargins(0,0,0,0); root.setSpacing(0)

        # ── 水平分割器：侧边栏 | 内容区 ──
        self._main_splitter = QSplitter(Qt.Horizontal)
        self._main_splitter.setOpaqueResize(False)
        self._main_splitter.setChildrenCollapsible(False)

        sidebar = self._build_sidebar()
        self._main_splitter.addWidget(sidebar)

        right = QWidget(); right.setStyleSheet("background:transparent;")
        rl = QVBoxLayout(right); rl.setContentsMargins(0,0,0,0); rl.setSpacing(0)

        topbar = self._build_topbar()
        rl.addWidget(topbar)

        self.stack = QStackedWidget(); self.stack.setStyleSheet("background:transparent;")
        rl.addWidget(self.stack, 1)

        self._main_splitter.addWidget(right)
        root.addWidget(self._main_splitter)

        self._main_splitter.setSizes([260, 1500])

        self.pg_dash   = DashboardPage()
        self.pg_acq    = AcquisitionPage()
        self.pg_eeg_s  = EEGSettingsPage()
        self.pg_eeg_p  = EEGPlotPage()
        self.pg_fnirs  = FNIRSPage()
        self.pg_analysis = EmotionOxygenAnalysisPage()
        self.pg_experiment = ExperimentPage()
        for pg in [self.pg_dash, self.pg_acq, self.pg_eeg_s, self.pg_eeg_p, self.pg_fnirs, self.pg_analysis, self.pg_experiment]:
            self.stack.addWidget(pg)

        sb = QStatusBar(); self.setStatusBar(sb)
        self.sb_lbl = QLabel("就绪")
        self.sb_lbl.setStyleSheet(f"color:{C['txt2']}; font-size:15px;")
        sb.addWidget(self.sb_lbl)
        self.clock_lbl = QLabel()
        self.clock_lbl.setStyleSheet(f"color:{C['txt2']}; font-size:15px;")
        sb.addPermanentWidget(self.clock_lbl)

        self._connect_signals()

        self._plot_timer = QTimer(); self._plot_timer.timeout.connect(self._update_plot); self._plot_timer.start(UPDATE_INTERVAL)
        self._stat_timer = QTimer(); self._stat_timer.timeout.connect(self._update_stats); self._stat_timer.start(1000)
        self._clock_timer= QTimer(); self._clock_timer.timeout.connect(self._tick_clock); self._clock_timer.start(1000)

        self._nav_goto(0)

    def _build_sidebar(self):
        sb = QWidget()
        sb.setMinimumWidth(200)
        sb.setStyleSheet(f"background:rgba(21,26,36,0.95); border:none;")
        lay = QVBoxLayout(sb); lay.setContentsMargins(14,20,14,20); lay.setSpacing(6)

        logo_w = QWidget(); logo_w.setStyleSheet("background:transparent;")
        ll = QHBoxLayout(logo_w); ll.setContentsMargins(10,0,10,0); ll.setSpacing(12)
        li = QLabel("🧠"); li.setStyleSheet("font-size:30px; background:transparent;")
        lt = QLabel("NeuroView"); lt.setStyleSheet(f"font-size:20px; font-weight:700; color:{C['txt']}; background:transparent;")
        ll.addWidget(li); ll.addWidget(lt)
        lay.addWidget(logo_w)
        lay.addSpacing(6)
        lay.addWidget(_sep())
        lay.addSpacing(10)

        self._nav_btns = []
        nav_items = [
            ("主控制台",    "🏠", 0),
            ("采集控制",    "📡", 1),
            ("EEG 设置",   "⚙",  2),
            ("EEG 波形",   "📈", 3),
            ("fNIRS 采集", "🔴", 4),
            ("情绪血氧分析", "🧪", 5),
            ("实验标注", "📝", 6),
        ]
        sections = [("基础功能", [0,1]), ("脑电图 EEG", [2,3]), ("fNIRS 近红外", [4,5]), ("实验", [6])]
        btn_map = {}
        for label,ic,idx in nav_items: btn_map[idx] = NavButton(label, ic)

        for sec_title, idxs in sections:
            sec_lbl = QLabel(sec_title.upper())
            sec_lbl.setStyleSheet(f"color:{C['txt3']}; font-size:13px; font-weight:700; letter-spacing:2px; padding:10px 10px 6px; background:transparent;")
            lay.addWidget(sec_lbl)
            for idx in idxs:
                btn = btn_map[idx]
                btn.clicked.connect(lambda _,i=idx: self._nav_goto(i))
                lay.addWidget(btn)
                self._nav_btns.append(btn)

        lay.addStretch()
        lay.addWidget(_sep())

        ver = QLabel("v2.0  ·  EEG+fNIRS")
        ver.setStyleSheet(f"color:{C['txt3']}; font-size:13px; padding:8px 10px; background:transparent;")
        lay.addWidget(ver)
        return sb

    def _build_topbar(self):
        bar = QWidget()
        bar.setFixedHeight(60)
        bar.setStyleSheet(f"background:rgba(21,26,36,0.95); border:none;")
        bl = QHBoxLayout(bar);
        bl.setContentsMargins(28, 0, 28, 0);
        bl.setSpacing(20)

        self.page_title = QLabel("主控制台")
        self.page_title.setStyleSheet(f"font-size:21px; font-weight:700; color:{C['txt']};")
        bl.addWidget(self.page_title)
        bl.addWidget(_sep(vertical=True))

        # 连接状态
        self.conn_dot = QLabel("●");
        self.conn_dot.setStyleSheet(f"color:{C['txt3']}; font-size:19px;")
        self.conn_text = QLabel("未连接");
        self.conn_text.setStyleSheet(f"color:{C['txt2']}; font-size:16px;")
        bl.addWidget(self.conn_dot);
        bl.addWidget(self.conn_text)

        bl.addWidget(_sep(vertical=True))

        # 采集状态
        self.acq_dot = QLabel("●");
        self.acq_dot.setStyleSheet(f"color:{C['txt3']}; font-size:19px;")
        self.acq_text = QLabel("未采集");
        self.acq_text.setStyleSheet(f"color:{C['txt2']}; font-size:16px;")
        bl.addWidget(self.acq_dot);
        bl.addWidget(self.acq_text)

        bl.addStretch()
        return bar

    def _connect_signals(self):
        r = self.receiver
        r.status_message.connect(self._on_status)
        r.fnirs_data_received.connect(self._on_fnirs)

        aq = self.pg_acq
        aq.sig_connect.connect(self._connect_only)
        aq.sig_disconnect.connect(self._disconnect)
        aq.sig_start_collect.connect(self._start_collect)
        aq.sig_stop_collect.connect(self._stop_collect)
        aq.sig_clear.connect(self._clear)
        aq.sig_save_eeg.connect(lambda: self._save('eeg'))
        aq.sig_save_fnirs.connect(lambda: self._save('fnirs'))
        aq.sig_show_raw.connect(self._toggle_all_raw)
        aq.sig_show_filtered.connect(self._toggle_all_filt)
        aq.btn_baseline.clicked.connect(self._on_baseline_start)

        es = self.pg_eeg_s
        es.sig_hp_toggle.connect(lambda v: (r.hp.toggle(v), r.reapply()))
        es.sig_lp_toggle.connect(lambda v: (r.lp.toggle(v), r.reapply()))
        es.sig_notch_toggle.connect(lambda v: (r.notch.toggle(v), r.reapply()))
        es.sig_hp_params.connect(lambda fc, ord: (r.hp.update_params(fc, ord), r.reapply()))
        es.sig_lp_params.connect(lambda fc, ord: (r.lp.update_params(fc, ord), r.reapply()))
        es.sig_notch_params.connect(lambda freq, q: (r.notch.update_params(freq, q), r.reapply()))
        es.sig_offset.connect(self._on_offset)
        es.sig_ch_raw.connect(lambda ch, v: self._set_ch_raw(ch, v))
        es.sig_ch_filt.connect(lambda ch, v: self._set_ch_filt(ch, v))
        self.pg_experiment.sig_save_trial.connect(self._save_trial_with_marks)
        self.pg_experiment.sig_start_recording.connect(self.receiver.start_recording)
        self.pg_experiment.sig_stop_recording.connect(self.receiver.stop_recording)

    def _nav_goto(self, idx):
        titles = ["主控制台","采集控制","EEG 设置","EEG 波形","fNIRS 采集","情绪状态与脑血氧综合监测","实验标注"]
        self.stack.setCurrentIndex(idx)
        self.page_title.setText(titles[idx])
        for i,btn in enumerate(self._nav_btns):
            btn.setChecked(i == idx)
        if idx == 6:
            self.pg_experiment.setFocus()

    def _connect_only(self, ip, port):
        """只建立UDP连接，等待真实数据确认后才算连接成功"""
        if self.receiver.start(ip, port):
            # 切换到「等待数据」状态，不立即显示已连接
            self.conn_dot.setStyleSheet(f"color:{C['yellow']}; font-size:19px;")
            self.conn_text.setText("等待数据...")
            self.pg_acq.set_connecting()

            # 连接数据确认信号
            self.receiver.connection_live.connect(self._on_connection_confirmed)

            # 3 秒超时定时器
            self._conn_check_timer = QTimer()
            self._conn_check_timer.setSingleShot(True)
            self._conn_check_timer.timeout.connect(self._on_connection_timeout)
            self._conn_check_timer.start(3000)

    def _on_connection_confirmed(self, _live):
        """收到真实数据包 → 连接确认"""
        if self._conn_check_timer:
            self._conn_check_timer.stop()
            self._conn_check_timer = None
        try:
            self.receiver.connection_live.disconnect(self._on_connection_confirmed)
        except Exception:
            pass
        self.conn_dot.setStyleSheet(f"color:{C['green']}; font-size:19px;")
        self.conn_text.setText("已连接")
        self.pg_acq.set_connected(True)
        self.pg_acq.set_baseline_enabled(True)
        self.pg_acq.set_baseline_waiting()

    def _on_connection_timeout(self):
        """3秒内未收到任何数据 → 连接失败"""
        self._conn_check_timer = None
        try:
            self.receiver.connection_live.disconnect(self._on_connection_confirmed)
        except Exception:
            pass
        self.receiver.stop()
        self.conn_dot.setStyleSheet(f"color:{C['txt3']}; font-size:19px;")
        self.conn_text.setText("未连接")
        self.acq_dot.setStyleSheet(f"color:{C['txt3']}; font-size:19px;")
        self.acq_text.setText("未采集")
        self.pg_acq.set_connected(False)
        QMessageBox.warning(self, "连接失败",
            "未检测到设备数据，请检查：\n"
            "1. 单片机是否已上电\n"
            "2. IP 地址和端口是否正确\n"
            "3. 网络连接是否正常")

    def _start_collect(self):
        """开始采集数据"""
        self.receiver.start_collecting()
        self.acq_dot.setStyleSheet(f"color:{C['green']}; font-size:19px;")
        self.acq_text.setText("采集中")
        self.pg_acq.set_collecting(True)

    def _on_baseline_start(self):
        """用户点击「开始基线测量」→ 发送 recalibrate 命令给ESP32"""
        if not self.receiver.esp32_ip:
            QMessageBox.warning(self, "提示", "尚未检测到设备IP地址，请等待数据到达后再试。")
            return
        self.pg_acq.set_baseline_progress(0)
        self.receiver.send_recalibrate()

    def _stop_collect(self):
        """暂停采集，保持连接"""
        self.receiver.stop_collecting()
        self.acq_dot.setStyleSheet(f"color:{C['txt3']}; font-size:19px;")
        self.acq_text.setText("已暂停")
        self.pg_acq.set_collecting(False)

    def _disconnect(self):
        """完全断开连接"""
        # 清理连接确认定时器
        if self._conn_check_timer:
            self._conn_check_timer.stop()
            self._conn_check_timer = None
        try:
            self.receiver.connection_live.disconnect(self._on_connection_confirmed)
        except Exception:
            pass
        self.receiver.stop()
        self.conn_dot.setStyleSheet(f"color:{C['txt3']}; font-size:19px;")
        self.conn_text.setText("未连接")
        self.acq_dot.setStyleSheet(f"color:{C['txt3']}; font-size:19px;")
        self.acq_text.setText("未采集")
        self.pg_acq.set_connected(False)
        self.pg_acq.set_collecting(False)

    def _clear(self):
        # 清空曲线显示
        for ch in range(NUM_CHANNELS):
            self.pg_eeg_p.raw_curves[ch].setData([], [])
            self.pg_eeg_p.filt_curves[ch].setData([], [])
        for c in self.pg_fnirs.fnirs_curves.values():
            c.setData([], [])
        for c in self.pg_fnirs.accel_curves.values():
            c.setData([], [])
        self.pg_analysis.reset()
        self.pg_experiment.reset_marks()

        # 清空 EEG 数据缓冲区
        for ch in range(NUM_CHANNELS):
            self.receiver.raw_buf[ch].clear()
            self.receiver.filt_buf[ch].clear()

        # 清空 fNIRS 数据缓冲区
        for k in self.receiver.fnirs_buf:
            self.receiver.fnirs_buf[k].clear()

        # 重置滤波器状态（可选，避免残留）
        self.receiver.hp.reset()
        self.receiver.lp.reset()
        self.receiver.notch.reset()

        # 重置统计计数
        self.receiver.packet_count = 0
        self.receiver.error_count = 0
        self.receiver.sample_count = 0
        self.receiver.fnirs_count = 0
        self.receiver.last_seq = -1
        self.receiver.last_sample_count = 0
        self.receiver.last_sample_time = time.time()
        self.receiver.current_sr = 0.0

        # 更新统计显示
        self.pg_acq.sb_pkt.set("0")
        self.pg_acq.sb_err.set("0")
        self.pg_acq.sb_smp.set("0")
        self.pg_acq.sb_sr.set("--- Hz")
        self.pg_acq.sb_fni.set("0")

    def _toggle_all_raw(self, en):
        for i in range(NUM_CHANNELS):
            self.show_raw[i] = en
            self.pg_eeg_p.raw_curves[i].setVisible(en)

    def _toggle_all_filt(self, en):
        for i in range(NUM_CHANNELS):
            self.show_filt[i] = en
            self.pg_eeg_p.filt_curves[i].setVisible(en)

    def _set_ch_raw(self, ch, v):
        self.show_raw[ch] = v
        self.pg_eeg_p.raw_curves[ch].setVisible(v)

    def _set_ch_filt(self, ch, v):
        self.show_filt[ch] = v
        self.pg_eeg_p.filt_curves[ch].setVisible(v)

    def _on_offset(self, v):
        self.ch_offset = v
        self.pg_eeg_p.update_ch_labels(v)
        self.pg_eeg_p.update_offset_label(v)

    def _on_fnirs(self, data):
        snap = self.receiver.fnirs_snapshot()
        self.pg_fnirs.update_fnirs(data, snap)
        # data 中已经包含了 emotion 字段，直接传给分析页面
        self.pg_analysis.update_analysis(data, snap)
        self.pg_acq.sb_fni.set(self.receiver.fnirs_count)
        self.pg_experiment.tick(data, self.receiver.fnirs_count)

        # ── 更新基线测量UI ──
        if 'oxygen' in data:
            oxy = data['oxygen']
            if oxy.get('calibrated', False):
                # 校准已完成
                self.pg_acq.set_baseline_complete()
            elif oxy.get('calib_type', '') == 'waiting':
                # 等待用户触发
                pass
            else:
                # 校准进行中
                progress = oxy.get('calib_progress', 0)
                self.pg_acq.set_baseline_progress(int(progress))

    def _on_status(self, msg):
        self.pg_acq.append_log(msg)
        self.sb_lbl.setText(msg[:80])

    def _update_plot(self):
        snap = self.receiver.eeg_snapshot()
        raw_all = snap['raw']
        filt_all = snap['filtered']

        # 当前真实采样帧数：_parse_eeg 里 sample_count 是"通道点数"，
        # 8 通道每采一帧会 +8，所以这里要除以 NUM_CHANNELS。
        current_frame = snap['sample_count'] // NUM_CHANNELS
        if current_frame <= 0:
            return

        off = self.ch_offset

        # 横坐标使用"真实采集时间"，而不是 len(deque)/SAMPLE_RATE。
        # 因为 raw_buf/filt_buf 是 maxlen=DISPLAY_POINTS 的 deque，20 秒后 len 会固定为 10000；
        # 如果继续用 len 算时间，横坐标就永远停在 0~20，和后续数据不同步。
        current_time = current_frame / SAMPLE_RATE
        x_right = max(DISPLAY_SECONDS, current_time)
        x_left = x_right - DISPLAY_SECONDS

        for ch in range(NUM_CHANNELS):
            co = (NUM_CHANNELS - 1 - ch) * off

            # 原始信号
            if self.show_raw[ch] and len(raw_all[ch]) > 0:
                y = np.array(raw_all[ch])
                n = len(y)
                start_frame = current_frame - n
                t = (np.arange(n) + start_frame) / SAMPLE_RATE
                self.pg_eeg_p.raw_curves[ch].setData(t, y + co)
            else:
                self.pg_eeg_p.raw_curves[ch].setData([], [])

            # 滤波信号
            if self.show_filt[ch] and len(filt_all[ch]) > 0:
                y = np.array(filt_all[ch])
                n = len(y)
                start_frame = current_frame - n
                t = (np.arange(n) + start_frame) / SAMPLE_RATE
                self.pg_eeg_p.filt_curves[ch].setData(t, y + co)
            else:
                self.pg_eeg_p.filt_curves[ch].setData([], [])

            # 通道标签跟着横坐标窗口左边走，避免 20 秒后标签停在 x=0 看不见
            self.pg_eeg_p.ch_labels[ch].setPos(x_left + 0.2, (NUM_CHANNELS - 1 - ch) * off)

        # 关键：窗口随真实采集时间滚动
        self.pg_eeg_p.pw.setXRange(x_left, x_right, padding=0)


    def _update_stats(self):
        snap = self.receiver.eeg_snapshot()
        self.pg_acq.sb_pkt.set(snap['packet_count'])
        self.pg_acq.sb_err.set(snap['error_count'])
        self.pg_acq.sb_smp.set(snap['sample_count'])
        sr = snap['sample_rate']
        self.pg_acq.sb_sr.set(f"{sr:.0f} Hz" if sr>0 else "--- Hz")

    def _tick_clock(self):
        self.clock_lbl.setText(datetime.now().strftime("%H:%M:%S"))

    def _save(self, dtype):
        if dtype == 'eeg':
            snap = self.receiver.eeg_snapshot()
            if not snap['sample_count']:
                QMessageBox.warning(self,"提示","无 EEG 数据"); return
            fn,_ = QFileDialog.getSaveFileName(self,"保存 EEG 数据",
                f"eeg_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv","CSV (*.csv)")
            if not fn: return
            try:
                import csv
                with open(fn,'w',newline='') as f:
                    w = csv.writer(f)
                    w.writerow(['采样率',f"{snap['sample_rate']:.1f} Hz"])
                    w.writerow(['总包数',snap['packet_count']])
                    w.writerow(['CRC错误',snap['error_count']])
                    w.writerow([])
                    hdr = ['时间(s)']
                    for ch in range(NUM_CHANNELS):
                        hdr += [f"CH{ch+1}_Raw(uV)", f"CH{ch+1}_Filt(uV)"]
                    w.writerow(hdr)
                    ml = max(len(d) for d in snap['raw']) if snap['raw'] else 0
                    for i in range(ml):
                        row = [f"{i/SAMPLE_RATE:.4f}"]
                        for ch in range(NUM_CHANNELS):
                            row.append(snap['raw'][ch][i] if i<len(snap['raw'][ch]) else '')
                            row.append(snap['filtered'][ch][i] if i<len(snap['filtered'][ch]) else '')
                        w.writerow(row)
                QMessageBox.information(self,"完成",f"已保存：{fn}")
            except Exception as e:
                QMessageBox.critical(self,"错误",str(e))
        else:
            snap = self.receiver.fnirs_snapshot()
            if not snap['count']:
                QMessageBox.warning(self,"提示","无 fNIRS 数据"); return
            fn,_ = QFileDialog.getSaveFileName(self,"保存 fNIRS 数据",
                f"fnirs_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv","CSV (*.csv)")
            if not fn: return
            try:
                import csv
                with open(fn,'w',newline='') as f:
                    w = csv.writer(f)
                    w.writerow(['样本数',snap['count']])
                    w.writerow([])
                    w.writerow(['ID','n760','f760','n850','f850','ax','ay','az','timestamp'])
                    ml = max(len(snap['n760']),len(snap.get('accel_x',[])),1)
                    for i in range(ml):
                        r = [i]
                        for k in ['n760','f760','n850','f850']:
                            r.append(snap[k][i] if i<len(snap[k]) else '')
                        for k in ['accel_x','accel_y','accel_z']:
                            r.append(snap[k][i] if i<len(snap[k]) else '')
                        r.append(snap['ts'][i] if i<len(snap['ts']) else '')
                        w.writerow(r)
                QMessageBox.information(self,"完成",f"已保存：{fn}")
            except Exception as e:
                QMessageBox.critical(self,"错误",str(e))

    def _safe_filename_part(self, text, fallback):
        text = (text or "").strip() or fallback
        safe = ''.join(ch if ch.isalnum() or ch in ('-', '_') else '_' for ch in text)
        return safe or fallback

    def _get_phase_at(self, elapsed_sec, marks):
        """Determine experiment phase and valence at a given elapsed time."""
        phase = "pre_trial"
        valence = ""
        for m in marks:
            if m.elapsed_sec <= elapsed_sec + 0.001:
                et = m.event_type
                if '_start' in et or et == 'experiment_end':
                    phase = et.replace('_start', '')
                elif '_rating' in et:
                    phase = et
                    label = m.label
                    if 'valence=' in label or '愉悦度=' in label:
                        try:
                            valence = label.split('=')[-1].strip().split()[0]
                        except Exception:
                            valence = ""
                elif '_end' in et:
                    pass
        return phase, valence

    def _save_trial_with_marks(self):
        meta = self.pg_experiment.metadata()
        marks = list(self.pg_experiment.marks)
        if not marks:
            QMessageBox.warning(self, "提示", "还没有实验标记，请先点击「开始实验「。")
            return

        rec = self.receiver.get_recording()
        if not rec['eeg'] and not rec['fnirs']:
            QMessageBox.warning(self, "提示", "录制数据为空，请重新实验。")
            return

        subject = self._safe_filename_part(meta['subject'], "subject01")
        trial = self._safe_filename_part(meta['trial'], "E1")
        stamp = meta['saved_at']

        out_dir = Path(__file__).resolve().parent / "data" / subject
        out_dir.mkdir(parents=True, exist_ok=True)
        prefix = f"{trial}_experiment_{stamp}"
        eeg_path = out_dir / f"{prefix}_eeg.csv"
        fnirs_path = out_dir / f"{prefix}_fnirs.csv"
        marks_path = out_dir / f"{prefix}_marks.csv"

        try:
            self._write_recording_eeg(eeg_path, rec['eeg'], marks)
            self._write_recording_fnirs(fnirs_path, rec['fnirs'], marks)
            self._write_trial_marks_csv(marks_path, meta, marks)
        except Exception as e:
            QMessageBox.critical(self, "保存失败", str(e))
            return

        self.pg_experiment.mark_saved()
        QMessageBox.information(
            self,
            "保存完成",
            f"EEG: {len(rec['eeg'])} 样本点 ({len(rec['eeg'])/500:.1f}s)\n"
            f"fNIRS: {len(rec['fnirs'])} 样本点 ({len(rec['fnirs'])/10:.1f}s)\n\n"
            f"已保存至:\n{eeg_path}\n{fnirs_path}\n{marks_path}"
        )

    def _write_recording_eeg(self, path, eeg_data, marks):
        """写入完整 EEG 录制数据，含 phase 和 valence 列"""
        with open(path, 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f)
            w.writerow(['# 采样率', '500 Hz'])
            w.writerow(['# 通道数', '8'])
            w.writerow(['# 数据行数', str(len(eeg_data))])
            w.writerow([])
            hdr = ['时间(s)']
            for ch in range(NUM_CHANNELS):
                hdr += [f"CH{ch+1}_Raw(uV)", f"CH{ch+1}_Filt(uV)"]
            hdr += ['phase', 'valence']
            w.writerow(hdr)
            for rel_sec, raw_8, filt_8 in eeg_data:
                phase, valence = self._get_phase_at(rel_sec, marks)
                row = [f"{rel_sec:.4f}"]
                for ch in range(NUM_CHANNELS):
                    row.append(f"{raw_8[ch]:.2f}" if ch < len(raw_8) else '')
                    row.append(f"{filt_8[ch]:.2f}" if ch < len(filt_8) else '')
                row.append(phase)
                row.append(valence)
                w.writerow(row)

    def _write_recording_fnirs(self, path, fnirs_data, marks):
        """写入完整 fNIRS 录制数据，含 phase 和 valence 列"""
        with open(path, 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f)
            w.writerow(['# 采样率', '10 Hz'])
            w.writerow(['# 数据行数', str(len(fnirs_data))])
            w.writerow([])
            w.writerow(['rel_id', 'rel_sec', 'n760', 'f760', 'n850', 'f850',
                        'accel_x', 'accel_y', 'accel_z', 'timestamp_ms',
                        'phase', 'valence'])
            for rec_row in fnirs_data:
                rel_id = rec_row['rel_id']
                rel_sec = rec_row['rel_sec']
                d = rec_row['data']
                phase, valence = self._get_phase_at(rel_sec, marks)

                accel = d.get('accel', {})
                row = [
                    rel_id,
                    f"{rel_sec:.3f}",
                    f"{d.get('n760', 0):.2f}",
                    f"{d.get('f760', 0):.2f}",
                    f"{d.get('n850', 0):.2f}",
                    f"{d.get('f850', 0):.2f}",
                    f"{accel.get('x', 0):.1f}" if isinstance(accel, dict) else '',
                    f"{accel.get('y', 0):.1f}" if isinstance(accel, dict) else '',
                    f"{accel.get('z', 0):.1f}" if isinstance(accel, dict) else '',
                    d.get('ts', ''),
                    phase,
                    valence,
                ]
                w.writerow(row)

    def _write_trial_marks_csv(self, path, meta, marks):
        with open(path, 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f)
            w.writerow([f"# 被试: {meta['subject']}"])
            w.writerow([f"# 试次: {meta['trial']}"])
            w.writerow([f"# 实验流程: {meta['workflow']}"])
            w.writerow([f"# 素材备注: {meta['material']}"])
            w.writerow([f"# 最近愉悦度: {meta['last_valence']}"])
            for key, val in sorted(meta.get('ratings', {}).items()):
                w.writerow([f"# {key}: valence={val if val != '' else 'NA'}"])
            w.writerow(["# 备注: "])
            w.writerow(["#"])
            w.writerow(['时间戳', '经过秒', 'fNIRS样本号', '事件类型', '标签'])
            for mark in marks:
                w.writerow([
                    mark.timestamp,
                    f"{mark.elapsed_sec:.3f}",
                    mark.fnirs_sample_id,
                    mark.event_type,
                    mark.label,
                ])

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self,'_sf'): self._sf.setGeometry(self.rect())

    def closeEvent(self, e):
        self.receiver.stop(); e.accept()


# ══════════════════════════════════════════════════
def main():
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    pg.setConfigOptions(antialias=True, useOpenGL=True)
    pg.setConfigOption('background', C['card'])
    pg.setConfigOption('foreground', C['txt2'])
    w = MainWindow(); w.show()
    sys.exit(app.exec_())

if __name__ == '__main__':
    main()
