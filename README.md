# 知序 ZhiXu · 个人学习助理

> 一个会**先规划、再执行**的学习助理：拆解任务 → 检索你的资料 → 制定计划 / 出题 / 汇总进度 → 记住你走过的每一步。

**项目性质**：个人独立完成的课程设计（Agent 编排、后端、前端均由我实现）。  
**技术栈**：**LangGraph + FastAPI + Vue 3 + PostgreSQL + Qdrant**。

📄 文档：[设计文档](docs/设计文档.md) · [视频讲解大纲](docs/视频讲解大纲.md) · [验收清单](docs/验收清单.md)

---

## 一、它解决了什么问题

市面上的「AI 问答」大多是「一问一答」。但真实的学习过程需要四件事：

| 学习中的需求 | 知序的做法 |
| --- | --- |
| 「我该先做什么」 | **自主规划**：先把需求拆成步骤并展示给用户，再逐步执行 |
| 「这是我自己资料里的内容吗」 | **RAG 知识库**：上传 PDF / Word / 笔记，回答带 `[1]` 引用与页码 |
| 「我学会了没有」 | **出题与错题本**：自动命题、判分、按遗忘曲线安排复习 |
| 「它记得我吗」 | **长短记忆**：会话摘要 + 用户画像 + Qdrant 语义记忆，跨会话召回 |

而且，**工具出错时它不会崩**——会自动重试、自我修复、换方案，并如实告诉你哪一步失败了。

---

## 二、核心亮点

### 1. 自主规划（Agent 的核心）

每轮对话都走一条 LangGraph 状态图：

```
        ┌────────┐    ┌─────────┐    ┌──────────┐
用户提问 → │  plan  │ → │ execute │ → │ critique │
        └────────┘    └─────────┘    └────┬─────┘
             ↑                              │ 失败且未达上限
             └────────── replan ───────────┘
                                            │ 成功 / 放弃
                                       ┌────▼─────┐
                                       │ respond  │ → 流式回答
                                       └──────────┘
```

- **plan**：模型判断意图，输出 `{thought, steps[]}`，前端立即显示「执行计划」；
- **execute**：逐个调用工具，每一步实时推送 `running → success/failed`；
- **critique**：有失败时调用修复模型生成补救步骤（最多 2 轮），并推送 `replan` 事件；
- **respond**：把工具结果、引用、失败原因一起交给模型，流式生成回答。

**不是「假装规划」**：计划是模型输出的真实 JSON，步骤状态来自真实执行结果，前端时间线可逐步回放。

### 2. 六个工具，统一容错

| 工具 | 作用 |
| --- | --- |
| `knowledge_search` | 在用户知识库中混合检索，返回带文件名 / 页码的片段 |
| `quiz_generate` | 基于资料或主题生成单选题，写入题库 |
| `study_plan_create` | 把目标拆成周计划 + 每日任务并落库 |
| `progress_report` | 纯 SQL 聚合：完成率、掌握度、薄弱点、正确率、待复习 |
| `mistake_book` | 查询错题本，按遗忘曲线排序 |
| `calculator` | 安全 AST 求值（不用 `eval`），支持 sqrt / log / 三角 / 常数 |

所有工具都经过 `run_tool()` 统一包装：

- **参数白名单**：只保留函数签名接受的参数，模型编造参数也不会 `TypeError`；
- **超时控制**：默认 60s，超时自动重试一次；
- **异常分类**：业务异常（`ToolError`）带 `hint` 直接反馈；瞬时异常（网络 / 超时）自动重试；
- **降级策略**：计划生成失败 → 本地模板兜底；向量服务失败 → 本地哈希向量；Qdrant 挂了 → Postgres 关键词检索；
- **如实告知**：任何失败都会写入 `warnings`，并在回答里明确说明。

### 3. RAG：不止是「向量检索」

- **结构感知切分**：中文优先分隔符（`。；！？`），不把一句话从中间截断；
- **保留页码与标题**：PDF 逐页解析，引用可以精确到「第 12 页」；
- **混合检索**：Qdrant 向量召回 → 字符二元组词法重排（`0.8 × 向量分 + 0.2 × 词法分`），提升专有名词命中率；
- **多级兜底**：向量库不可用时退化为 SQL `LIKE` + 词法打分，功能不中断。

### 4. 双层记忆

| 类型 | 存储 | 机制 |
| --- | --- | --- |
| 短期 | `messages` 表 + `conversations.summary` | 最近 12 条消息直接注入；每 8 轮由模型压缩会话摘要 |
| 长期·结构化 | `user_profiles` 表 | 水平、偏好、事实、长期画像 |
| 长期·语义 | Qdrant `zhixu_memories` | 每 3 轮抽取事实与偏好并向量化，对话前按语义召回 |

不使用 LangGraph checkpointer，而是**自己落库**——这样刷新页面、换设备都能续聊，也方便直接查数据库审计。

### 5. 错题本与遗忘曲线

- 答错 → `next_review_at = 今天 + 1 天`；
- 答对一次 → `+3 天`；
- 累计答对 2 次 → 标记 `resolved`，移出错题本；
- 知识点掌握度随作答动态调整：答对 `mastery += 0.12 × (1 - mastery)`，答错 `-0.1`。

---

## 三、快速开始

### 前置条件

- Docker Desktop
- Python 3.11+（开发使用 3.12）
- Node.js 18+（开发使用 20/24）

### 1. 配置环境变量

```bash
cp .env.example .env
```

编辑 `.env`，填入两个密钥：

```ini
DEEPSEEK_API_KEY=sk-...        # 规划 / 作答 / 出题
SILICONFLOW_API_KEY=sk-...     # bge-m3 向量化 + 兜底模型
```

> `.env` 已在 `.gitignore` 中，不会被提交。

### 2. 启动数据库与向量库

```bash
docker compose up -d
```

- PostgreSQL → `localhost:5433`
- Qdrant → `localhost:6333`（控制台：http://localhost:6333/dashboard）

### 3. 启动后端

```bash
cd backend
python -m venv .venv

# Windows
.\.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

> **国内网络 / 安装很慢时**：推荐用 `uv` 安装，通常 1 分钟内完成。
> ```bash
> pip install uv
> uv pip install -r requirements.txt --python .\.venv\Scripts\python.exe ^
>   --index-url https://pypi.tuna.tsinghua.edu.cn/simple ^
>   --cache-dir .uvcache
> ```
> `requirements.txt` 已全部精确锁定版本，并保持纯 ASCII（Windows 中文环境用 GBK 读取，含中文注释会导致解码报错）。

- API 文档：http://localhost:8000/docs
- 健康检查：http://localhost:8000/api/health

首次启动会自动建表并创建 Qdrant collection。

> **想实时观察后端日志？**
> 直接双击 `backend\run-backend.cmd`：会打开一个独立控制台窗口，自动切换 UTF-8（中文不乱码）、
> 开启 `--reload`（改代码自动重启），并实时打印每个请求、模型 / Qdrant 调用、工具告警与异常堆栈。
> 也可以手动执行等价命令：
> ```powershell
> cd backend
> $env:PYTHONUTF8=1; $env:PYTHONIOENCODING='utf-8'
> .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
> ```

### 4. 生成演示数据（可选但推荐）

```bash
cd backend
.\.venv\Scripts\python.exe -m scripts.seed_demo
```

会创建演示账号、两份示例资料、4 周学习计划、7 道题与 2 条错题。

```
账号：demo@zhixu.ai
密码：demo123456
```

### 5. 启动前端

```bash
cd frontend
npm install
npm run dev
```

打开 http://localhost:5173 —— 点击「一键填入」后再点「登录」即可进入演示账号。

> **Windows 构建报 `remove ...\Temp\esbuild-...: Access is denied`**：
> 系统临时目录被安全软件锁定所致。`npm run dev / build` 已通过 `frontend/scripts/vite-run.mjs`
> 自动把 `TMP/TEMP` 指向项目内 `.tmp`，无需手动处理。

### 6. 自检（可选）

后端启动后，可运行两个脚本验证接口与完整链路：

```bash
cd backend
.\.venv\Scripts\python.exe -m scripts.smoke_test     # 登录 / 知识库 / 看板 / 测验 / SSE 对话 / 多轮
.\.venv\Scripts\python.exe -m scripts.scenario_test  # 空知识库 / 出题 / 建计划 / 勾选任务 / 异常输入
```

---

## 四、目录结构

```
zhixu/
├── docker-compose.yml          # PostgreSQL 16 + Qdrant
├── .env / .env.example
├── backend/
│   ├── requirements.txt
│   ├── seed/                   # 示例学习资料
│   ├── scripts/seed_demo.py    # 演示数据脚本
│   └── app/
│       ├── main.py             # FastAPI 入口 + 生命周期
│       ├── core/               # 配置、JWT、密码哈希
│       ├── db/                 # 引擎、会话、建表
│       ├── models/             # 14 张 ORM 表
│       ├── schemas/            # Pydantic 出入参
│       ├── api/routes/         # auth / conversations / chat / kb / quiz / study
│       ├── agent/
│       │   ├── graph.py        # LangGraph 状态图
│       │   ├── nodes.py        # 规划 / 执行 / 修复 / 回答
│       │   ├── prompts.py      # 提示词
│       │   └── tools/          # 6 个工具 + 注册表
│       └── services/           # llm / embeddings / vector_store / rag / memory / agent_runner
└── frontend/
    └── src/
        ├── layouts/AppLayout.vue
        ├── views/              # Auth / Chat / Knowledge / Quiz / Dashboard
        ├── components/         # 自研 UI + 对话组件
        ├── stores/             # Pinia：auth / chat / ui
        ├── api/                # axios 封装 + SSE 解析
        └── style.css           # 浅色设计系统
```

---

## 五、SSE 事件协议

`POST /api/chat/stream` 返回 `text/event-stream`，事件类型：

| 事件 | 含义 |
| --- | --- |
| `meta` | 会话 id、用户消息 id |
| `memory` | 本轮加载的长期记忆（画像 / 事实 / 召回片段） |
| `stage` | 当前阶段：`planning` / `repairing` / `answering` |
| `plan` | 规划结果 `{thought, steps[]}` |
| `step` | 单个步骤状态更新（running / success / failed） |
| `replan` | 自我修复生成的新步骤 |
| `artifact` | 生成的学习计划 / 测验，前端显示跳转按钮 |
| `citations` | 引用列表 |
| `warning` | 失败与降级说明 |
| `token` | 回答的增量文本 |
| `done` | 结束，返回 message_id / trace_id / 耗时 |
| `error` | 致命错误 |

后端每 15s 发一次 `: ping` 心跳，避免代理层超时断流。

---

## 六、数据模型

14 张表，按职责分组：

- **用户**：`users`、`user_profiles`
- **对话**：`conversations`、`messages`、`agent_traces`
- **知识库**：`kb_documents`、`kb_chunks`
- **学习**：`study_goals`、`study_plans`、`study_tasks`
- **测验**：`knowledge_points`、`quiz_items`、`quiz_attempts`、`mistakes`

所有业务表都带 `user_id`，所有查询都带用户过滤——多用户数据隔离。

---

## 七、常见问题

**Q：向量化报错 / 检索结果不准？**
A：确认 `SILICONFLOW_API_KEY` 有效，且模型为 `BAAI/bge-m3`（1024 维）。前端知识库页会在降级时显示黄色提示。

**Q：上传 PDF 后状态一直是「处理中」？**
A：扫描版 PDF 没有文字层，解析会失败并显示原因。请换用文字版 PDF 或先做 OCR。

**Q：回答很慢？**
A：一轮对话包含「规划 + 多次工具调用 + 流式回答」。首字节通常在规划完成后立即返回（前端会先显示执行计划）。

**Q：Qdrant 数据想重置？**
A：`docker compose down -v` 会同时清空 Postgres 与 Qdrant 的数据卷。

---

## 八、许可

本项目为课程设计作品，仅供学习与演示使用。

---

## 相关项目

- [AI 数字教师 · Helper 核心服务](https://github.com/huaran-321/ai-digital-teacher-helper) — 3 人团队，本人负责 Helper 核心服务（FastAPI + GPT-SoVITS + SenseVoice）
- [车险出单智能体 · 会话与智能体编排](https://github.com/huaran-321/car-insurance-agent) — 3 人团队，本人负责会话与智能体编排（七阶段状态机 + 11 个工具）
- [社区智治 · 安卓端与本地智能体网关](https://github.com/huaran-321/community-ai-android) — 3 人团队，本人负责 Android 端与本地智能体网关
