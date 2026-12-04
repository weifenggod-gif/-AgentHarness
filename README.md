
猫猫Agent —— 微内核插件化桌面自动化助手
================================================================

【项目简介】
猫猫Agent 是一个基于"微内核 + 插件"架构的 Windows 桌面自动化助手。
它通过大模型（LLM）理解自然语言指令，自动操作鼠标键盘、读写文件、
执行脚本，完成各类桌面任务。支持桌面原生窗口（Tkinter）和 Web 界面
两种操作方式，可接入 DeepSeek、通义千问等 OpenAI 兼容接口。

核心设计：
  · 微内核：内核只负责插件加载/卸载/事件总线，功能全部由插件提供
  · 插件化：每个能力（LLM、GUI、沙盒、会话、工具）都是独立插件
  · 双界面：桌面原生窗口 + 浏览器 Web 界面，可同时或单独启用
  · 沙盒执行：代码在受限子进程中运行，支持本地/Docker 后端
  · 视觉模式：截图 + 红色网格，让模型"看见"屏幕并定位点击


【环境要求】
================================================================
  · Windows 10/11（高 DPI 屏幕已适配）
  · Python 3.10+（源码运行）
  · 依赖库：见 requirements 说明（tkinter 为 Python 自带）


【快速开始（源码运行）】
================================================================
1. 安装依赖（推荐装到项目内 libs 目录，避免污染全局）：
     pip install --target libs -r requirements.txt
   或直接运行 entry.py，缺库时按报错提示安装。

2. 复制配置模板并填入你的 API Key：
     复制 config.example.json 为 config.json
     编辑 config.json，把 api_key 改成你自己的密钥

3. 启动：
     python entry.py

   启动后：
     · 桌面模式：弹出原生窗口
     · Web 模式：浏览器打开 http://127.0.0.1:8766
     · 两种模式由 config.json 的 launch_mode 控制（desktop/web/both）


【配置说明（config.json 关键项）】
================================================================
  api_profiles      模型接口列表（name/base_url/api_key/model）
  current_api_index 当前使用的接口索引
  vision_mode       视觉模式：cloud（云端传图）/ local（本地）
  max_steps         单轮任务最大工具调用步数
  max_tokens        单次回复最大 token 数
  temperature       采样温度
  launch_mode       启动模式：desktop / web / both
  http_port         Web 服务端口（默认 8766）
  show_console      是否显示控制台窗口
  sandbox           沙盒配置（backend: local/docker）

  ⚠️ config.json 含 API 密钥，请勿提交到公开仓库！
     开源时请使用 config.example.json 作为模板。


【打包发布】
================================================================
项目提供两个打包版本（build.py 生成）：

  · 用户版（猫猫Agent.exe）
      内核锁进 exe，插件/web_ui/config 外置可改。
      适合普通用户，防止误改内核。

  · 极客版（猫猫Agent-极客版.exe）
      内核 + 插件全部外置，改完重启即生效。
      适合开发者调试和二次开发。

  打包命令：
     python build.py

  产物位于 dist/ 目录。


【目录结构】
================================================================
  entry.py            启动入口（单例锁、模式选择、主循环）
  config.py           配置加载与目录初始化
  kernel/             微内核（插件加载、事件总线、上下文）
  plugins/            所有功能插件
  web_ui/             Web 界面（HTML/CSS/JS）
  kb/                 知识库（协议、系统提示、任务记录）
  libs/               本地依赖库（pip --target 安装）
  logs/               运行日志（自动生成）
  workspace/          工作目录（自动生成）
  tmp/                临时文件（自动生成）
  config.json         用户配置（含密钥，不提交）
  config.example.json 配置模板（可提交）
  plugins.json        插件清单


【常见问题】
================================================================
Q: 启动提示"程序似乎已经在运行"？
A: 上次异常退出留下锁文件，删除项目根的 .running.lock 即可。

Q: Web 界面打不开？
A: 检查 config.json 的 http_port 是否被占用，或 launch_mode 是否含 web。

Q: 模型不响应 / 报 401？
A: 检查 config.json 里的 api_key 是否正确、base_url 是否可达。

Q: 桌面窗口不显示？
A: 检查 launch_mode 是否为 desktop 或 both，以及 show_console 设置。


【开源协议】
================================================================
（请在此处填写你选择的协议，如 MIT / Apache-2.0）
================================================================
