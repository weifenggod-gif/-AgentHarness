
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



猫猫Agent 插件制作说明（开发者规范）
本文档面向想为猫猫Agent 开发插件、或二次开发内核的开发者。 读完你将掌握：插件结构、清单配置、上下文 API、事件机制、 生命周期管理、以及打包注意事项。

一、架构总览
猫猫Agent 采用"微内核 + 插件"架构：

entry.py → Kernel（内核） → 按 plugins.json 加载插件 ↓ 每个插件拿到一个 Context（ctx） ↓ 插件通过 ctx 注册服务 / 监听事件 / 提供能力

内核只做三件事：

读清单、拓扑排序（按 depends 依赖关系）
加载插件、调用其 setup(ctx)
卸载时倒序调用清理钩子
所有功能（LLM、GUI、沙盒、会话、工具）都是插件，内核本身不含业务逻辑。

二、插件最小结构
一个插件就是一个 .py 文件，必须暴露一个 setup(ctx) 函数：

# plugins/hello_plugin.py
def setup(ctx):
    ctx.log.info("hello 插件已就绪")
    ctx.provide("hello", {"greet": lambda: "你好"})
要点： · setup(ctx) 是唯一入口，内核加载时调用一次 · ctx.log 是带插件名前缀的 logger（logging.getLogger("plugin.")） · ctx.provide(name, obj) 把对象注册为全局服务，其他插件可 inject · 插件不需要继承任何基类，函数式即可

三、插件清单（plugins.json）
每个插件必须在 plugins.json 的 plugins 数组里登记：

{
  "id": "hello",                    // 唯一标识，也是 ctx.plugin_id
  "path": "plugins/hello_plugin.py",// 相对项目根的路径
  "priority": 50,                   // 加载优先级（小的先加载）
  "depends": ["config"],            // 依赖的服务名（拓扑排序用）
  "enabled": true,                  // 是否启用
  "title": "示例插件",               // 显示名（配置界面用）
  "settings": [                     // 可选：暴露给配置界面的设置项
    {
      "key": "greeting",            // 配置键（写入 config.json）
      "label": "问候语",             // 界面显示名
      "type": "str",                // str / int / bool / choice
      "default": "你好",
      "scope": "root",              // root=写 config.json 顶层
      "hint": "启动时显示的问候语"    // 可选：提示文字
    }
  ]
}
字段说明： id 必填，全局唯一，建议用英文小写下划线 path 必填，相对项目根目录的 .py 路径 priority 可选，默认 50；数字越小越先加载 depends 可选，列出依赖的服务名；内核会保证被依赖者先加载 enabled 可选，默认 true；false 则跳过加载 title 可选，配置界面显示名 settings 可选，配置项数组，见下节

四、settings 配置项规范
settings 让插件把自己的配置暴露到配置界面，用户改完写入 config.json。

每个设置项字段： key 必填，配置键名（写入 config.json 的键） label 必填，界面显示的中文名 type 必填，类型：str / int / bool / choice default 必填，默认值 scope 必填，目前用 "root"（写 config.json 顶层） hint 可选，鼠标悬停提示 options 仅 type=choice 时必填，格式： [{"value": "dark", "label": "深色"}, ...]

示例（choice 类型）： { "key": "theme_mode", "label": "主题", "type": "choice", "default": "light", "scope": "root", "options": [ {"value": "light", "label": "浅色"}, {"value": "dark", "label": "深色"} ] }

插件内读取配置： cfg = ctx.config # 整个 config 字典 val = cfg.get("greeting", "你好")

五、Context（ctx）API 全表
ctx 是插件与内核、与其他插件交互的唯一通道。

【服务注册】 ctx.provide(name, obj) 注册全局服务（其他插件可 inject） ctx.unprovide(name) 注销服务（卸载时自动调用，一般不用手动） ctx.inject(name) 获取依赖服务，不存在则抛 KeyError ctx.has(name) 判断服务是否存在，返回 bool

【局部事件（仅本插件内）】 ctx.on(event, handler) 监听本插件事件，返回取消函数 ctx.emit(event, *a, **k) 触发本插件事件

【全局事件（跨插件）】 ctx.on_global(event, handler) 监听全局事件 ctx.emit_global(event, *a, **k) 触发全局事件（所有插件都能收到）

【生命周期】 ctx.effect(disposer) 注册卸载时执行的清理函数（线程、文件句柄等） ctx.dispose() 内核卸载插件时自动调用，一般不用手动

【其他】 ctx.config 当前配置字典 ctx.log 带插件名前缀的 logger ctx.plugin_id 本插件 id ctx.kernel 内核对象（高级用法，慎用）

六、事件机制
事件分两种：

局部事件（ctx.on / ctx.emit） 只在本插件内部传递，适合插件内部模块解耦。

全局事件（ctx.on_global / ctx.emit_global） 跨插件广播，适合松耦合协作。

内置全局事件： app.quit 请求退出程序（entry.py 监听此事件停止主循环） （其他事件由各插件自行约定，建议用 "模块.动作" 命名，如 "llm.done"）

示例：监听退出事件做清理 def setup(ctx): def on_quit(*a, **k): ctx.log.info("收到退出信号，清理中…") ctx.on_global("app.quit", on_quit)

七、依赖与加载顺序
内核按以下规则决定加载顺序：

先按 priority 升序
再按 depends 拓扑排序（被依赖者先加载）
如果你的插件依赖 llm 服务： { "id": "my_plugin", "path": "plugins/my_plugin.py", "priority": 60, "depends": ["llm"] }

插件内： def setup(ctx): llm = ctx.inject("llm") # 此时 llm 一定已加载 ctx.provide("my_service", MyService(llm))

⚠️ 注意：depends 写的是"服务名"，不是插件 id。 服务名由被依赖插件 ctx.provide() 时决定（如 llm 插件 provide("llm", ...)）。

八、生命周期与清理
插件卸载时，内核会：

倒序执行 ctx.effect() 注册的所有清理函数
自动摘掉本插件 provide 的服务
所以启动线程、打开文件、注册全局监听后，务必用 ctx.effect 登记清理：

import threading

def setup(ctx):
    stop = threading.Event()
    t = threading.Thread(target=worker, args=(stop,), daemon=True)
    t.start()

    def cleanup():
        stop.set()
        t.join(timeout=2)
    ctx.effect(cleanup)   # 卸载时自动调用
九、完整示例插件
下面是一个完整可用的示例插件，演示服务注册、配置读取、事件、清理：

# plugins/greeter_plugin.py
import threading

class Greeter:
    def __init__(self, cfg):
        self.cfg = cfg
    def greet(self):
        return self.cfg.get("greeting", "你好")

def setup(ctx):
    cfg = ctx.config
    greeter = Greeter(cfg)
    ctx.provide("greeter", greeter)

    # 监听全局事件
    def on_llm_done(*a, **k):
        ctx.log.info("LLM 完成一次调用")
    ctx.on_global("llm.done", on_llm_done)

    # 后台线程 + 清理
    stop = threading.Event()
    def worker():
        while not stop.wait(5):
            ctx.log.debug("心跳")
    t = threading.Thread(target=worker, daemon=True)
    t.start()
    ctx.effect(lambda: (stop.set(), t.join(timeout=2)))

    ctx.log.info("greeter 插件已就绪")
对应 plugins.json 条目： { "id": "greeter", "path": "plugins/greeter_plugin.py", "priority": 55, "depends": ["config"], "enabled": true, "title": "问候插件", "settings": [ {"key": "greeting", "label": "问候语", "type": "str", "default": "你好", "scope": "root"} ] }

十、调试与热重载
· 极客版（猫猫Agent-极客版.exe）内核和插件全部外置， 改完插件源码后重启程序即生效，无需重新打包。

· 用户版（猫猫Agent.exe）内核锁进 exe，插件外置。 改插件同样重启生效；改内核需重新打包。

· 调试建议：

用 python entry.py 直接跑源码，控制台能看到完整日志
ctx.log.info/debug 输出到控制台和 logs/
插件加载失败时，内核会打印异常堆栈，按提示排查
十一、打包注意事项
· 新增插件后，确保 plugins.json 已登记，且 path 正确 · 打包用 python build.py，产物在 dist/ · 用户版会把 kernel 打进 exe，插件仍外置 · 极客版用 --exclude-module kernel，内核外置 · 若插件依赖第三方库，需在 build.py 的 hiddenimports 里声明， 或把库装到 libs/ 目录（entry.py 会自动加入 sys.path）

十二、命名与代码规范建议
· 插件 id：英文小写下划线，如 my_plugin · 插件文件：_plugin.py，放 plugins/ 目录 · 服务名：简短英文，如 llm / sandbox / session · 全局事件：模块.动作，如 llm.done / task.finished · setup 内不要做耗时阻塞操作，重活放后台线程 · 所有后台线程用 ctx.effect 登记清理，避免退出卡死 · 配置项 key 与 config.json 保持一致，避免拼写错误

（完）
