# 老邢 Agent (Lao Xing Agent)

> 你自己的 AI Agent，在你的机器上永久运行。可靠、透明、完全属于你。

**老邢 Agent** 是一款从零构建的私有 AI Agent 系统，融合了三大精华：

- **Hermes Agent** 的健壮 Python 代码库、工具注册表、技能系统和上下文压缩
- **OpenClaw** 的工作空间即记忆、TELOS 人格框架、红/黄/绿安全分级、心跳监控
- **Goal-Driven** 的 Master + Subagent 架构，支持自主追求上百小时的复杂目标并可验证

不同于云端 AI 助手，老邢 Agent 运行在您的 macmini 上，了解您的项目、记住您的偏好、从经验中成长。您的数据永远不会离开您的硬件。

---

## 核心特性

### 🛡️ 安全设计
- **红级** — 阻止 + 确认危险命令（`rm -rf /`, `curl | sh` 等）
- **黄级** — 执行 + 记录系统修改操作（`sudo`, `pip install` 等）
- **绿级** — 自由执行安全操作
- 所有操作同时记录到 SQLite 和 Markdown 审计文件

### 🧠 记忆系统
- **双层记忆**：SQLite 保障速度与可靠性，Markdown 文件保障可读性
- **每日日志** — 每个会话自动记录
- **长期记忆** — 项目、决策、偏好、经验教训
- **记忆提炼** — 每周从日志中提取关键洞察

### ⚡ 技能系统
- 技能就是带有 `SKILL.md` 清单的目录
- **自动保存**：解决复杂问题后可保存为技能
- **自动加载**：对话中出现相关关键词时激活技能
- 安装的技能跨会话持久化

### 💓 环境感知
- 后台心跳检查邮件、日历、天气
- 只在重要时刻通知，非每次检查都打扰
- 通过 `HEARTBEAT.md` 完全可配置
- 在守护进程后台运行，不依赖 cron

### 🎭 持久身份
- 名字、emoji、性格在纯文本中定义（`IDENTITY.md`）
- 核心价值观和输出标准在 `SOUL.md`
- 用户档案和偏好设置在 `USER.md`
- Agent 有性格 — 有观点、记住上下文、随时间成长

### 🏗️ 清晰架构
- **Daemon** — 纯 Python asyncio，Unix 域套接字上的 JSON-RPC
- **Gateway** — FastAPI，REST + SSE，传输层（无业务逻辑）
- **客户端** — React，可编译为 Web / Tauri 桌面 / Capacitor 移动端

---

## 系统架构

```
┌─────────────────────────────────────────────────────────────┐
│                         macmini                              │
│  ┌───────────────────────────────────────────────────────┐  │
│  │                   老邢 Agent Daemon                     │  │
│  │  Python 3.11 — asyncio                                │  │
│  │  • Agent 运行时（对话循环、工具）                         │  │
│  │  • 记忆引擎（SQLite + 文件同步）                         │  │
│  │  • 技能执行器                                            │  │
│  │  • 心跳调度器                                            │  │
│  │  • 安全策略引擎                                          │  │
│  │  监听：~/.aegis/aegis.sock (UDS)                       │  │
│  └────────────────────────┬──────────────────────────────┘  │
│                           │ JSON-RPC                        │
│  ┌────────────────────────▼──────────────────────────────┐  │
│  │                    Aegis Gateway                         │  │
│  │  Python 3.11 — FastAPI + uvicorn                       │  │
│  │  • REST API（工作空间、记忆、技能、会话）                  │  │
│  │  • SSE 流式输出（Agent 输出）                           │  │
│  │  • 多平台适配器（Telegram、飞书等）                       │  │
│  │  监听：127.0.0.1:18792                                  │  │
│  └────────────────────────┬──────────────────────────────┘  │
│                           │ HTTP/SSE                        │
│  ┌────────────────────────▼──────────────────────────────┐  │
│  │                       客户端                            │  │
│  │  • Web（PWA — 本地服务或任意静态主机）                   │  │
│  │  • Tauri 桌面端（macOS / Windows）                     │  │
│  │  • Capacitor 移动端（iOS / Android）                   │  │
│  └───────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────┘
```

---

## 快速开始

### 安装

```bash
cd ~
git clone https://github.com/howtimeschange/laoxing-agent.git
cd laoxing-agent
make install
```

### 初始化

```bash
aegis init

# 回答 5 个问题：
# 1. 我该怎么称呼你？
# 2. 你希望我怎么称呼你？（随意 / 正式 / 姓氏+称谓）
# 3. 你的时区？
# 4. 我该叫什么名字？
# 5. 我的性格用一句话怎么形容？
```

### 运行

```bash
# 守护进程
make daemon

# 或启动 Gateway 并打开 Web UI
make gateway &
open http://127.0.0.1:18792
```

---

## 配置

```yaml
# ~/.aegis/config.yaml
model:
  default: minimax/MiniMax-M2.7-highspeed
  context_length: 200000

gateway:
  host: 127.0.0.1
  port: 18792

heartbeat:
  interval_minutes: 30

safety:
  mode: strict
```

---

## 目录结构

```
aegis/
├── daemon/                  # 核心守护进程
│   └── src/aegis/
│       ├── daemon.py         # 入口点
│       ├── config.py         # 配置管理
│       ├── memory/db.py      # SQLite 数据库层
│       ├── rpc/server.py    # JSON-RPC UDS 服务器
│       ├── runtime/agent.py  # Agent 运行时（20+ 工具）
│       ├── heartbeat/        # 后台心跳调度
│       ├── safety/policy.py  # 红/黄/绿安全策略
│       ├── skill_manager.py  # 技能管理
│       └── workspace/        # 工作空间引导
│
├── gateway/                 # FastAPI 网关
│   └── src/aegis_gateway/
│       ├── main.py          # FastAPI 入口
│       ├── rpc_client.py    # RPC 客户端
│       └── routes/          # REST API 路由
│
├── web/                     # React 前端（PWA）
│   └── src/
│
└── workspace/              # Agent 工作空间模板
    ├── IDENTITY.md          # Agent 身份定义
    ├── SOUL.md              # 核心价值观
    ├── USER.md              # 用户档案
    ├── AGENTS.md            # Agent 行为规范
    └── memory/              # 记忆存储
```

---

## 开发

```bash
# 安装依赖
make install

# 开发模式（热重载）
make dev

# 仅启动守护进程
make daemon

# 仅启动网关
make gateway

# 构建 Web 客户端
make web

# 运行测试
make test

# 代码格式化
make fmt

# 清理构建产物
make clean
```

---

## 技术栈

| 层次 | 技术 |
|------|------|
| 核心 | Python 3.11, asyncio, aiosqlite, structlog |
| Agent | 流式 LLM 调用, 20+ 内置工具, 技能系统 |
| 网关 | FastAPI, uvicorn, SSE |
| 前端 | React 18, TypeScript, Tailwind CSS, Vite |
| 安全 | 红/黄/绿分级策略, 审计日志 |
| 存储 | SQLite (WAL 模式), Markdown 文件 |

---

## 文档

- [SPEC.md](./SPEC.md) — 完整系统规格
- [BOOTSTRAP.md](./workspace/BOOTSTRAP.md) — 工作空间引导说明
- [GOALS.md](./workspace/GOALS.md) — 目标驱动架构说明

---

## License

MIT

---

*老邢 Agent：守护、智慧、存在。*
