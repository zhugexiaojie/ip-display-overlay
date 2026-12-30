# Agent 指南

- 开始改动前先读 `README.md` 和 `docs/TECHNICAL.md`，并检查 `git status -sb`；保留已有工作区改动。
- `IP.v2.2.2.py` 是运行源码；改动启动项时保持用户明确操作后才写入 `HKCU\...\Run`。
- 网络信息保持本机处理，不加入外部 IP 查询或固定内网地址；保留源文件现有作者字段。
- 依赖来自 `requirements.txt`，打包入口来自 `IP.v2.2.2.spec`。检查命令：`py -m py_compile IP.v2.2.2.py test_ip_update.py`。
- 当前没有自动化测试套件；不要把 `test_ip_update.py` 当作可靠回归测试。
- 先确认工作区干净再 `git pull --ff-only origin main`；只有用户要求时才提交或推送。
