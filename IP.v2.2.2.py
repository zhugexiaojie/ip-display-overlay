#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
IP 显示工具 – 增强版（支持多网卡、网络速度监控和网络事件提醒）
@author: kimi, Rush_Rabbit, AI Assistant
"""
import gc
import os
import platform
import re
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from threading import Thread
from datetime import datetime

import ctypes
import pystray
from PIL import Image

# 尝试导入psutil库，用于多网卡和网速监控功能
try:
    import psutil
    print(f"成功导入psutil库，版本: {psutil.__version__}")
except ImportError as e:
    print(f"导入psutil库失败: {e}")
    print("请安装psutil库以支持多网卡和网络速度监控功能：pip install psutil")
    psutil = None

# -------------------- 配置 --------------------
CFG = {
    'alpha': 1.0,  # 保持不透明以确保文字清晰
    'bg': '#000001',  # 使用一个不太常用的颜色作为透明色
    'fg': '#00ff00',  # 保持亮绿色以增强可读性
    'fail_fg': '#ff0000',
    'speed_fg': '#ffff00',  # 网速显示颜色
    'event_fg': '#ff9900',  # 事件提醒颜色
    'font': ('Microsoft YaHei UI', 12, 'bold'),  # 增大字体大小并保持粗体，增强绿色文字的视觉效果
    'refresh_inner_s': 5,        # 内网IP刷新间隔（秒）- 缩短为5秒
    'refresh_gw_s': 300,         # 网关IP刷新间隔（秒）- 缩短为5分钟
    'refresh_speed_s': 2,        # 网速刷新间隔（秒）
    'margin_right_p': 0.01,      # 右边距占屏幕宽度的比例
    'margin_left_p': 0.01,       # 左边距占屏幕宽度的比例
    'margin_bottom_p': 0.01,     # 下边距占屏幕高度的比例
    'margin_top_p': 0.01,        # 上边距占屏幕高度的比例
    'position': 'bottom_right',  # 改回默认右下角位置
    'show_all_nics': False,      # 是否默认显示所有网卡
    'show_speed': True,          # 是否默认显示网速
}

# -------------------- 工具 --------------------
def get_resource_path(rel: str) -> Path:
    try:
        base = Path(sys._MEIPASS)
    except AttributeError:
        base = Path.cwd()
    return base / rel

def get_startup_status():
    """检查是否设置了开机启动"""
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, 
                            r'SOFTWARE\Microsoft\Windows\CurrentVersion\Run', 
                            0, winreg.KEY_READ)
        try:
            winreg.QueryValueEx(key, 'IPDisplayTool')
            return True
        except FileNotFoundError:
            return False
        finally:
            key.Close()
    except Exception as e:
        print(f"[ERROR] 检查开机启动失败: {e}")
        return False

def set_startup_status(enabled):
    """设置开机启动状态"""
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, 
                            r'SOFTWARE\Microsoft\Windows\CurrentVersion\Run', 
                            0, winreg.KEY_SET_VALUE)
        
        if enabled:
            # 获取当前可执行文件路径
            exe_path = os.path.abspath(sys.executable)
            winreg.SetValueEx(key, 'IPDisplayTool', 0, winreg.REG_SZ, exe_path)
            print("已设置开机启动")
        else:
            try:
                winreg.DeleteValue(key, 'IPDisplayTool')
                print("已取消开机启动")
            except FileNotFoundError:
                pass
    except Exception as e:
        print(f"[ERROR] 设置开机启动失败: {e}")
    finally:
        if 'key' in locals():
            key.Close()

def create_tray_icon() -> Image.Image:
    try:
        ico = get_resource_path('ip.ico')
        if ico.exists():
            return Image.open(ico).resize((64, 64), Image.LANCZOS)
    except Exception as e:
        print('[WARN] 加载 ip.ico 失败:', e)

    from PIL import ImageDraw
    img = Image.new('RGB', (64, 64), 'blue')
    dc = ImageDraw.Draw(img)
    dc.rectangle([16, 16, 48, 48], fill='lime')
    return img

# -------------------- 网络监控 --------------------
class NetworkMonitor:
    __slots__ = ('inner_ip', 'gateway_ip', 'last_gateway_refresh', 'nic_info', 
                'prev_io_counters', 'current_speeds', 'nic_status_history')

    def __init__(self):
        self.inner_ip = None
        self.gateway_ip = None
        self.last_gateway_refresh = 0
        self.nic_info = {}
        self.prev_io_counters = None
        self.current_speeds = {}
        self.nic_status_history = {}
        # 初始化上一次网络IO计数
        if psutil:
            self.prev_io_counters = psutil.net_io_counters(pernic=True)

    def get_inner_ip(self) -> str | None:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.settimeout(2)
                s.connect(('8.8.8.8', 80))
                ip = s.getsockname()[0]
                self.inner_ip = ip
                return ip
        except Exception:
            self.inner_ip = None
            return None
    
    def get_all_nics_info(self, show_all=False):
        """
        获取所有网卡信息
        show_all: 是否显示所有网卡，包括非活跃的
        """
        if not psutil:
            # 如果没有psutil，返回单网卡模式的信息
            self.nic_info = {"主网卡": {
                "ip": self.get_inner_ip(),
                "gateway": self.get_gateway_ip(),
                "status": "up" if self.inner_ip else "down"
            }}
            return self.nic_info
        
        try:
            self.nic_info = {}
            # 获取所有网卡信息
            addrs = psutil.net_if_addrs()
            stats = psutil.net_if_stats()
            
            for nic_name, nic_stats in stats.items():
                # 如果只显示活跃网卡，则跳过非活跃的
                if not show_all and not nic_stats.isup:
                    continue
                
                # 获取IP地址信息
                ip_addresses = []
                mac_address = None
                if nic_name in addrs:
                    for addr in addrs[nic_name]:
                        if addr.family == socket.AF_INET:
                            ip_addresses.append(addr.address)
                        elif hasattr(addr, 'address') and ':' not in addr.address:
                            mac_address = addr.address
                
                # 记录网卡状态历史，用于检测变化
                is_active = nic_stats.isup and len(ip_addresses) > 0
                status_key = "active" if is_active else "inactive"
                
                # 检测状态变化
                if nic_name in self.nic_status_history:
                    previous_status = self.nic_status_history[nic_name]
                    if previous_status != status_key:
                        self.nic_status_history[nic_name] = status_key
                else:
                    self.nic_status_history[nic_name] = status_key
                
                self.nic_info[nic_name] = {
                    "ip": ip_addresses[0] if ip_addresses else None,
                    "all_ips": ip_addresses,
                    "mac": mac_address,
                    "status": "up" if nic_stats.isup else "down",
                    "speed": getattr(nic_stats, 'speed', 0),  # 网卡速度，单位Mbps
                    "active": is_active
                }
            
            return self.nic_info
        except Exception as e:
            print(f"[ERROR] 获取网卡信息失败: {e}")
            return {}
    
    def get_network_speed(self):
        """
        计算所有网卡的上传和下载速度
        """
        if not psutil or not self.prev_io_counters:
            return {}
        
        try:
            current_io = psutil.net_io_counters(pernic=True)
            self.current_speeds = {}
            
            for nic_name, counters in current_io.items():
                if nic_name in self.prev_io_counters:
                    prev = self.prev_io_counters[nic_name]
                    # 计算差值
                    bytes_sent = counters.bytes_sent - prev.bytes_sent
                    bytes_recv = counters.bytes_recv - prev.bytes_recv
                    
                    # 计算速度（字节/秒）
                    interval = CFG['refresh_speed_s']
                    upload_speed = bytes_sent / interval
                    download_speed = bytes_recv / interval
                    
                    self.current_speeds[nic_name] = {
                        "upload": upload_speed,
                        "download": download_speed,
                        "upload_human": self._format_bytes(upload_speed),
                        "download_human": self._format_bytes(download_speed)
                    }
            
            # 更新上一次计数
            self.prev_io_counters = current_io
            return self.current_speeds
        except Exception as e:
            print(f"[ERROR] 获取网速失败: {e}")
            return {}
    
    def _format_bytes(self, bytes_value):
        """
        将字节数格式化为人类可读的格式
        """
        for unit in ['B', 'KB', 'MB', 'GB']:
            if bytes_value < 1024 or unit == 'GB':
                return f"{bytes_value:.2f} {unit}/s"
            bytes_value /= 1024
        return f"{bytes_value:.2f} TB/s"
    
    def check_nic_events(self):
        """
        检查网卡状态变化事件
        """
        events = []
        current_time = datetime.now().strftime("%H:%M:%S")
        
        for nic_name, info in self.nic_info.items():
            if nic_name in self.nic_status_history:
                previous_status = self.nic_status_history[nic_name]
                current_status = "active" if info["active"] else "inactive"
                
                if previous_status != current_status:
                    # 有状态变化
                    event_type = "连接" if current_status == "active" else "断开"
                    events.append({
                        "time": current_time,
                        "nic": nic_name,
                        "type": event_type,
                        "ip": info["ip"]
                    })
                    # 更新历史记录
                    self.nic_status_history[nic_name] = current_status
        
        return events

    def get_gateway_ip(self, force_refresh=False) -> str | None:
        now = time.time()
        if not force_refresh and self.gateway_ip and \
           (now - self.last_gateway_refresh < CFG['refresh_gw_s']):
            return self.gateway_ip

        try:
            system = platform.system()
            if system == 'Windows':
                # route 表（GBK）
                txt = subprocess.check_output('route print 0.0.0.0', shell=True, timeout=5)
                txt = txt.decode('gbk', errors='ignore')
                m = re.search(r'^\s*0\.0\.0\.0\s+0\.0\.0\.0\s+([0-9.]+)', txt, re.M)
                if m:
                    self.gateway_ip = m.group(1)
                    self.last_gateway_refresh = now
                    return self.gateway_ip
                # 兜底 ipconfig（GBK）
                txt = subprocess.check_output('ipconfig', shell=True, timeout=5)
                txt = txt.decode('gbk', errors='ignore')
                m = re.search(r'Default Gateway[ .]*:\s*([0-9.]+)', txt, re.I)
                if m:
                    self.gateway_ip = m.group(1)
                    self.last_gateway_refresh = now
                    return self.gateway_ip

            elif system == 'Darwin':  # macOS
                txt = subprocess.check_output('netstat -rn | grep default', shell=True, timeout=5)
                txt = txt.decode('utf-8', errors='ignore')
                m = re.search(r'default\s+([0-9.]+)', txt)
                if m:
                    self.gateway_ip = m.group(1)
                    self.last_gateway_refresh = now
                    return self.gateway_ip

            else:  # Linux
                try:
                    txt = subprocess.check_output('ip route show default', shell=True, timeout=5)
                    txt = txt.decode('utf-8', errors='ignore')
                    m = re.search(r'default via ([0-9.]+)', txt)
                    if m:
                        self.gateway_ip = m.group(1)
                        self.last_gateway_refresh = now
                        return self.gateway_ip
                except Exception:
                    pass
                txt = subprocess.check_output('netstat -rn', shell=True, timeout=5)
                txt = txt.decode('utf-8', errors='ignore')
                m = re.search(r'^0\.0\.0\.0\s+([0-9.]+)', txt, re.M)
                if m:
                    self.gateway_ip = m.group(1)
                    self.last_gateway_refresh = now
                    return self.gateway_ip
        except Exception as e:
            print('[WARN] 获取网关失败:', e)
        return self.gateway_ip if self.gateway_ip else None

# -------------------- 主窗口 --------------------
class IPWindow(tk.Tk):
    __slots__ = ('network_monitor', 'tray_icon', 'ip_label', 'last_gateway_refresh', 
                'current_view', 'event_notification', 'last_event_time')

    def __init__(self):
        super().__init__()
        self.network_monitor = NetworkMonitor()
        self.tray_icon = None
        self.ip_label = None
        self.last_gateway_refresh = 0
        self.current_view = "default"  # default, all_nics, speed
        self.event_notification = None
        self.last_event_time = 0
        self.window_position = CFG.get('position', 'top_right')  # 当前窗口位置
        self._setup_window()
        self._create_widgets()
        self._reposition()
        self._setup_tray_icon()
        self._start_refresh()
        gc.collect()

    def _setup_window(self):
        if platform.system() == 'Windows':
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                pass
        self.overrideredirect(True)
        self.config(bg=CFG['bg'])
        # 启用透明背景，移除黑色背景
        self.wm_attributes('-transparentcolor', CFG['bg'])
        self.wm_attributes('-alpha', CFG['alpha'])
        self.wm_attributes('-topmost', True)
        # 启用窗口拖动
        self.bind('<Button-1>', self._start_drag)
        self.bind('<B1-Motion>', self._on_drag)
        if platform.system() == 'Windows':
            try:
                hwnd = ctypes.windll.user32.GetParent(self.winfo_id())
                style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
                ctypes.windll.user32.SetWindowLongW(hwnd, -20, style | 0x00000020)
            except Exception:
                pass

    def _create_widgets(self):
        self.ip_label = tk.Label(
            self,
            text='IP: 检测中...',
            font=CFG['font'],
            fg=CFG['fg'],
            bg=CFG['bg'],
            padx=8,
            pady=4,
            justify=tk.LEFT,
            borderwidth=0,  # 移除边框
            highlightthickness=0  # 移除高亮边框
        )
        self.ip_label.pack()
        
        # 创建事件通知标签
        self.event_notification = tk.Label(
            self,
            text='',
            font=CFG['font'],
            fg=CFG['event_fg'],
            bg=CFG['bg'],
            padx=8,
            pady=4,
            borderwidth=0,  # 移除边框
            highlightthickness=0  # 移除高亮边框
        )
        self.event_notification.pack()
        self.event_notification.pack_forget()  # 初始隐藏

    def _reposition(self):
        self.update_idletasks()
        # 限制最大宽度，防止显示内容过多时窗口过大
        max_width = 400
        current_width = self.winfo_width()
        
        if current_width > max_width:
            # 如果内容过长，调整字体大小
            font_config = list(CFG['font'])
            font_config[1] = max(8, font_config[1] - 2)  # 减小字体大小但不小于8
            temp_font = tuple(font_config)
            self.ip_label.config(font=temp_font)
            self.event_notification.config(font=temp_font)
            self.update_idletasks()
        
        # 获取主显示器的屏幕尺寸，避免跨屏显示问题
        scr_w = ctypes.windll.user32.GetSystemMetrics(0)
        scr_h = ctypes.windll.user32.GetSystemMetrics(1)
        task_h = ctypes.windll.user32.GetSystemMetrics(15)  # 任务栏高度
        w, h = self.winfo_width(), self.winfo_height()
        
        # 根据当前选择的位置调整窗口定位
        if self.window_position == 'top_left':
            # 左上角显示
            x = int(scr_w * CFG['margin_left_p'])
            y = int(scr_h * CFG['margin_top_p'])
        elif self.window_position == 'bottom_right':
            # 右下角显示 - 优化位置，减少向下偏移
            x = scr_w - w - int(scr_w * CFG['margin_right_p'])
            y = scr_h - h - int(scr_h * CFG['margin_bottom_p']) - task_h
        else:  # top_right
            # 右上角显示 - 增加左边距以避免内容超出屏幕到副屏
            x = scr_w - w - int(scr_w * CFG['margin_right_p']) - 100  # 额外左移100像素，增加更多边距
            y = int(scr_h * CFG['margin_top_p'])
        
        # 确保窗口完全在主显示器内，避免跨屏显示问题
        x = max(0, min(x, scr_w - w))
        y = max(0, min(y, scr_h - h))
        
        self.geometry(f'+{x}+{y}')
    
    def _start_drag(self, event):
        """开始拖动窗口"""
        self.x = event.x
        self.y = event.y
    
    def _on_drag(self, event):
        """拖动窗口过程"""
        x = self.winfo_pointerx() - self.x
        y = self.winfo_pointery() - self.y
        self.geometry(f'+{x}+{y}')

    def _setup_tray_icon(self):
        def quit_app(icon, item):
            self.quit_app()

        def show_hide(icon, item):
            if self.winfo_viewable():
                self.withdraw()
                gc.collect()
            else:
                self.deiconify()
                self._reposition()

        def restart(icon, item):
            self.restart_app()
            
        def toggle_view(icon, item):
            """切换显示模式"""
            if self.current_view == "default":
                self.current_view = "all_nics"
                self.ip_label.config(text="显示所有网卡信息...")
            elif self.current_view == "all_nics":
                self.current_view = "speed"
                self.ip_label.config(text="显示网络速度...")
            else:
                self.current_view = "default"
                self.ip_label.config(text="显示默认信息...")
            
        def toggle_all_nics(icon, item):
            """切换是否显示所有网卡"""
            CFG['show_all_nics'] = not CFG['show_all_nics']
                
        def toggle_speed(icon, item):
            """切换是否显示网速"""
            CFG['show_speed'] = not CFG['show_speed']
                
        def toggle_startup(icon, item):
            """切换开机启动"""
            is_startup = get_startup_status()
            set_startup_status(not is_startup)
            
        def set_position(position):
            """设置窗口位置"""
            def callback(icon, item):
                self.window_position = position
                self._reposition()
            return callback

        # 位置子菜单
        position_menu = pystray.Menu(
            pystray.MenuItem('右上角', set_position('top_right'), checked=lambda item: self.window_position == 'top_right'),
            pystray.MenuItem('左上角', set_position('top_left'), checked=lambda item: self.window_position == 'top_left'),
            pystray.MenuItem('右下角', set_position('bottom_right'), checked=lambda item: self.window_position == 'bottom_right')
        )

        menu = pystray.Menu(
            pystray.MenuItem('显示/隐藏', show_hide),
            pystray.MenuItem('切换显示模式', toggle_view),
            pystray.MenuItem('窗口位置', position_menu),
            pystray.MenuItem('显示所有网卡', toggle_all_nics, checked=lambda item: CFG['show_all_nics']),
            pystray.MenuItem('显示网速', toggle_speed, checked=lambda item: CFG['show_speed']),
            pystray.MenuItem('开机启动', toggle_startup, checked=lambda item: get_startup_status()),
            pystray.MenuItem('重启', restart),
            pystray.MenuItem('退出', quit_app)
        )
        image = create_tray_icon()
        self.tray_icon = pystray.Icon('ip_display', image, 'IP 显示工具', menu)
        threading.Thread(target=self.tray_icon.run, daemon=True).start()

    def _start_refresh(self):
        def loop():
            last_inner_ip = None  # 用于跟踪内网IP变化
            cnt = 0
            last_speed_check = 0
            
            while True:
                try:
                    if cnt % 50 == 0:  # 增加垃圾回收间隔，因为检测更频繁了
                        gc.collect()
                    
                    now = time.time()
                    force_gateway_refresh = (now - self.last_gateway_refresh >= CFG['refresh_gw_s'])
                    
                    # 每次都检查内网IP和多网卡信息
                    inner = self.network_monitor.get_inner_ip()
                    nic_info = self.network_monitor.get_all_nics_info(CFG['show_all_nics'])
                    
                    # 检查网络事件
                    events = self.network_monitor.check_nic_events()
                    if events:
                        self._show_notification(events)
                    else:
                        # 如果没有新事件且通知已显示超过5秒，则隐藏通知
                        if now - self.last_event_time > 5 and self.event_notification.winfo_ismapped():
                            self.event_notification.pack_forget()
                    
                    # 定期检查网速
                    if now - last_speed_check >= CFG['refresh_speed_s']:
                        self.network_monitor.get_network_speed()
                        last_speed_check = now
                    
                    # 只在需要时检查网关IP
                    gw = self.network_monitor.get_gateway_ip(force_refresh=force_gateway_refresh)
                    if force_gateway_refresh:
                        self.last_gateway_refresh = now
                    
                    # 根据当前视图模式生成显示文本
                    text, color = self._generate_display_text(inner, gw, nic_info)
                    
                    # 更新UI
                    self.ip_label.config(text=text, fg=color)
                    if self.tray_icon:
                        # 托盘显示简洁信息
                        if self.current_view == "default":
                            inner_txt = inner or 'N/A'
                            gw_txt = gw or 'N/A'
                            tray_text = f'内网: {inner_txt}\n网关: {gw_txt}'
                            if CFG['show_speed'] and self.network_monitor.current_speeds:
                                # 添加主要网卡的网速信息
                                for nic_name, speed_info in self.network_monitor.current_speeds.items():
                                    tray_text += f"\n{nic_name}: ↑{speed_info['upload_human']} ↓{speed_info['download_human']}"
                                    break  # 只显示第一个网卡的速度
                            self.tray_icon.title = tray_text
                    
                    cnt += 1
                except Exception as e:
                    print(f'[ERROR] 刷新IP时出错: {e}')
                    self.ip_label.config(text='检测出错', fg=CFG['fail_fg'])
                
                # 保持短间隔以快速检测IP变化
                time.sleep(CFG['refresh_inner_s'])
        
        Thread(target=loop, daemon=True).start()
    
    def _generate_display_text(self, inner, gw, nic_info):
        """
        根据当前视图模式生成显示文本
        """
        try:
            if self.current_view == "all_nics":
                # 显示所有网卡信息
                lines = []
                active_count = 0
                
                # 优先显示活跃网卡
                for nic_name, info in sorted(nic_info.items(), key=lambda x: not x[1]["active"]):
                    if info["active"]:
                        active_count += 1
                        # 限制显示的网卡数量，避免窗口过长
                        if active_count > 5 and len(nic_info) > 5:
                            lines.append("... 更多网卡信息请点击切换显示模式")
                            break
                        
                        ip_text = info["ip"] or "无IP"
                        # 缩短过长的网卡名称
                        display_name = nic_name[:20] + "..." if len(nic_name) > 20 else nic_name
                        lines.append(f"▶ {display_name}: {ip_text}")
                        # 如果配置了显示网速且有网速信息
                        if CFG['show_speed'] and nic_name in self.network_monitor.current_speeds:
                            speed = self.network_monitor.current_speeds[nic_name]
                            lines.append(f"  ↑{speed['upload_human']} ↓{speed['download_human']}")
                    else:
                        # 非活跃网卡只显示名称和状态，不显示详细信息
                        display_name = nic_name[:20] + "..." if len(nic_name) > 20 else nic_name
                        if active_count < 5:  # 只显示前几个非活跃网卡
                            lines.append(f"◀ {display_name}: 未连接")
                            active_count += 1
                
                if not lines:
                    return "暂无网卡信息", CFG['fail_fg']
                return "\n".join(lines), CFG['fg']
                
            elif self.current_view == "speed":
                # 显示网络速度信息
                lines = []
                active_count = 0
                
                # 按下载速度降序排列网卡
                if self.network_monitor.current_speeds:
                    sorted_nics = sorted(
                        self.network_monitor.current_speeds.items(),
                        key=lambda x: x[1]["download"],
                        reverse=True
                    )
                    
                    for nic_name, speed_info in sorted_nics:
                        if nic_name in nic_info and nic_info[nic_name]["active"]:
                            active_count += 1
                            if active_count > 3:  # 只显示前3个网卡的详细速度信息
                                continue
                            
                            display_name = nic_name[:20] + "..." if len(nic_name) > 20 else nic_name
                            lines.append(f"▶ {display_name}:")
                            lines.append(f"  ↑{speed_info['upload_human']}")
                            lines.append(f"  ↓{speed_info['download_human']}")
                
                if not lines:
                    if psutil:
                        return "暂无网速信息", CFG['fail_fg']
                    else:
                        return "请安装psutil以查看网速", CFG['fail_fg']
                return "\n".join(lines), CFG['speed_fg']
                
            else:  # default view
                # 显示默认信息
                inner_txt = inner or 'N/A'
                gw_txt = gw or 'N/A'
                lines = [f"内网: {inner_txt}", f"网关: {gw_txt}"]
                
                # 如果配置了显示网速
                if CFG['show_speed'] and self.network_monitor.current_speeds:
                    # 查找与当前IP匹配的网卡
                    for nic_name, info in nic_info.items():
                        if info["ip"] == inner:
                            if nic_name in self.network_monitor.current_speeds:
                                speed = self.network_monitor.current_speeds[nic_name]
                                lines.append(f"速度: ↑{speed['upload_human']} ↓{speed['download_human']}")
                            break
                    # 如果没有找到匹配的网卡，显示第一个活跃网卡的速度
                    else:
                        for nic_name, speed_info in self.network_monitor.current_speeds.items():
                            if nic_name in nic_info and nic_info[nic_name]["active"]:
                                display_name = nic_name[:15] + "..." if len(nic_name) > 15 else nic_name
                                lines.append(f"{display_name}: ↑{speed_info['upload_human']} ↓{speed_info['download_human']}")
                                break
                
                color = CFG['fg'] if inner else CFG['fail_fg']
                return "\n".join(lines), color
                
        except Exception as e:
            print(f"[ERROR] 生成显示文本出错: {e}")
            return "显示错误", CFG['fail_fg']
    
    def _show_notification(self, events):
        """
        显示网络事件通知
        """
        try:
            # 只显示最新的事件
            event = events[-1]
            notification_text = f"[{event['time']}] {event['nic']} 已{event['type']}"
            if event['ip']:
                notification_text += f" IP: {event['ip']}"
            
            self.event_notification.config(text=notification_text)
            
            # 显示通知
            if not self.event_notification.winfo_ismapped():
                self.event_notification.pack()
                # 显示通知后重新定位窗口
                self.after(100, self._reposition)
            
            # 更新时间戳
            self.last_event_time = time.time()
            
            # 更新托盘图标提醒
            if self.tray_icon:
                self.tray_icon.title = f"网络事件: {notification_text}"
                # 闪烁托盘图标以提醒用户（Windows）
                if platform.system() == 'Windows':
                    try:
                        self.tray_icon.notify(notification_text, "网络事件")
                    except Exception:
                        pass  # 如果系统不支持通知，静默失败
        except Exception as e:
            print(f"[ERROR] 显示通知出错: {e}")

        Thread(target=loop, daemon=True).start()

    def quit_app(self):
        if self.tray_icon:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
        gc.collect()
        self.quit()
        self.destroy()
        os._exit(0)

    def restart_app(self):
        if self.tray_icon:
            self.tray_icon.stop()
        python = sys.executable
        os.execl(python, python, *sys.argv)

# -------------------- 入口 --------------------
if __name__ == '__main__':
    if platform.system() == 'Windows':
        try:
            ctypes.windll.kernel32.SetProcessWorkingSetSize(-1, 8 * 1024 * 1024, 16 * 1024 * 1024)
        except Exception:
            pass
    sys.dont_write_bytecode = True
    IPWindow().mainloop()