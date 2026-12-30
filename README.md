# IP 显示悬浮工具

Windows 桌面悬浮窗，用于查看本机内网 IP、默认网关、多网卡状态和网络流量。窗口可拖动，支持系统托盘和可选开机启动。

## 运行

建议使用 Python 3.10 或更新版本。首次安装依赖：

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
py IP.v2.2.2.py
```

`psutil` 用于网卡和网速信息；缺少它时，基础 IP 显示仍可运行，但部分网卡/速度信息不可用。

## 打包

```powershell
py -m pip install pyinstaller
py -m PyInstaller --noconfirm --clean IP.v2.2.2.spec
```

输出位于 `dist/IP.v2.2.2.exe`。构建产物不会提交到仓库。

## 项目文件

- `IP.v2.2.2.py`：运行入口、网络采集和 Tk 界面。
- `IP.v2.2.2.spec`：PyInstaller 配置。
- `ip.ico`：应用图标。
- `test_ip_update.py`：旧的手动更新验证脚本，不是自动化测试套件。

技术结构和系统副作用见 [`docs/TECHNICAL.md`](docs/TECHNICAL.md)。

## 隐私和系统行为

当前版本通过本机 socket、Windows 网络命令和可选 psutil 读取网络状态，没有配置外部 IP 查询服务。用户启用“开机启动”时，程序会在当前用户的 `HKCU\Software\Microsoft\Windows\CurrentVersion\Run` 下写入启动项；关闭时会删除该项。

源文件保留原有作者字段。项目尚未指定仓库许可证；公开可见不代表获得二次使用授权。

## 同步与迭代

本地目录、GitHub 仓库和 `main` 分支的同步命令见项目目录中的 `公开项目仓库索引.md`。
