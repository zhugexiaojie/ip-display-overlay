#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
IP 显示工具 - 简化测试版本
用于测试IP地址自动检测与更新功能
"""
import socket
import time
import tkinter as tk
import threading
import platform
import ctypes

# -------------------- 配置 --------------------
CFG = {
    'alpha': 0.85,
    'bg': '#000001',
    'fg': 'lime',
    'fail_fg': 'red',
    'font': ('宋体', 12, 'bold'),
    'refresh_inner_s': 10,       # 内网 10 秒（更快检测IP变化）
    'margin_right_p': 0.04,
    'margin_bottom_p': 0.05,
}

# -------------------- 网络监控 --------------------
class NetworkMonitor:
    def __init__(self):
        self.inner_ip = None

    def get_inner_ip(self) -> str | None:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.settimeout(2)
                s.connect(('8.8.8.8', 80))
                ip = s.getsockname()[0]
                self.inner_ip = ip
                return ip
        except Exception as e:
            print(f'[WARN] 获取内网IP失败: {e}')
            self.inner_ip = None
            return None

# -------------------- 主窗口 --------------------
class IPWindow(tk.Tk):
    def __init__(self):
        super().__init__()
        self.network_monitor = NetworkMonitor()
        self.ip_label = None
        self._setup_window()
        self._create_widgets()
        self._reposition()
        self._start_refresh()

    def _setup_window(self):
        if platform.system() == 'Windows':
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(2)
            except Exception:
                pass
        self.overrideredirect(True)
        self.config(bg=CFG['bg'])
        self.wm_attributes('-transparentcolor', CFG['bg'])
        self.wm_attributes('-alpha', CFG['alpha'])
        self.wm_attributes('-topmost', True)

    def _create_widgets(self):
        self.ip_label = tk.Label(
            self,
            text='IP: 检测中...',
            font=CFG['font'],
            fg=CFG['fg'],
            bg=CFG['bg'],
            padx=8,
            pady=4
        )
        self.ip_label.pack()
        
        # 添加一个退出按钮
        exit_btn = tk.Button(
            self,
            text='X',
            command=self.quit,
            bg='red',
            fg='white',
            padx=2,
            pady=0,
            width=2,
            bd=0
        )
        exit_btn.pack(side=tk.RIGHT)

    def _reposition(self):
        self.update_idletasks()
        if platform.system() == 'Windows':
            scr_w = ctypes.windll.user32.GetSystemMetrics(0)
            scr_h = ctypes.windll.user32.GetSystemMetrics(1)
            task_h = ctypes.windll.user32.GetSystemMetrics(15)
        else:
            scr_w = self.winfo_screenwidth()
            scr_h = self.winfo_screenheight()
            task_h = 0
            
        w, h = self.winfo_width(), self.winfo_height()
        x = scr_w - w - int(scr_w * CFG['margin_right_p'])
        y = scr_h - h - int(scr_h * CFG['margin_bottom_p']) - task_h
        self.geometry(f'+{x}+{y}')

    def _start_refresh(self):
        def loop():
            last_inner_ip = None  # 用于跟踪内网IP变化
            
            while True:
                try:
                    # 每次都检查内网IP
                    inner = self.network_monitor.get_inner_ip()
                    
                    inner_txt = inner or 'N/A'
                    color = CFG['fg'] if inner else CFG['fail_fg']
                    text = f'内网: {inner_txt}'
                    
                    # 检查内网IP是否发生变化，如果变化则立即更新UI
                    if inner != last_inner_ip:
                        last_inner_ip = inner
                        self.ip_label.config(text=text, fg=color)
                        print(f'IP已更新: {text}')
                    
                except Exception as e:
                    print(f'[ERROR] 刷新IP时出错: {e}')
                    self.ip_label.config(text='内网: N/A', fg=CFG['fail_fg'])
                
                # 保持短间隔以快速检测IP变化
                time.sleep(CFG['refresh_inner_s'])

        threading.Thread(target=loop, daemon=True).start()

# -------------------- 入口 --------------------
if __name__ == '__main__':
    app = IPWindow()
    app.mainloop()
