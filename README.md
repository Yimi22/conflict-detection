# 网络策略冲突检测与自修复系统

基于 Agent 和 LLM 的网络策略冲突检测与自动修复系统，支持策略下发到 Mininet/Ryu 仿真网络。

## 项目概述

- 将自然语言意图转换为网络策略（Policy IR）
- 检测策略之间的冲突（7 种冲突类型）
- 通过 RAG 知识库自动修复冲突
- 支持策略下发到 Mininet/Ryu 仿真网络

## 快速开始

### 安装

```bash
pip install -r requirements.txt
```

### 运行

```bash
# 1. 启动后端 API
python start_api.py

# 2. 启动前端（另开终端）
python start_frontend.py
```

访问 `http://localhost:7860` 使用 Web 界面。

## 配置

在项目根目录创建 `.env` 文件：

```env
# LLM API（至少配置一个）
SILICONFLOW_API_KEY=sk-your-key
DEEPSEEK_API_KEY=sk-your-key

# Agent
AGENT_MODEL_NAME=deepseek-ai/DeepSeek-V3
AGENT_TEMPERATURE=0.1

# 仿真网络（部署到 Mininet 时）
RYU_CONTROLLER_URL=http://<虚拟机IP>:8080
```

---

## 研究指南

### 问题 1：代码是通用的还是只能完成「拒绝 h1 访问 h2 的 80 端口」？

**答：代码是通用的。**

- **Policy IR**：支持任意 `src_ip`、`dst_ip`、`src_port`、`dst_port`、`protocol`（TCP/UDP/ICMP）、`action`（ALLOW/DENY/QOS 等）、`scope`、`priority`、`resource_constraints` 等字段。
- **意图翻译**：LLM 可将任意自然语言意图转换为 Policy IR，不限于 h1/h2。
- **冲突检测**：基于 Policy IR 的通用算法，与具体主机名无关。
- **部署到仿真**：当前 `api/main.py` 中有一处 **Mininet 默认拓扑的主机名映射**（`h1`→`10.0.0.1`，`h2`→`10.0.0.2` 等），仅用于将 LLM 输出的主机名（如 h1、h2）转为 Mininet 默认 IP。若使用 CIDR（如 `192.168.1.0/24`）或具体 IP，则直接透传，无需映射。

**结论**：策略逻辑是通用的；部署时若使用主机名，需在 `host_to_ip` 中补充对应拓扑的映射。

---

### 问题 2：冲突检测研究应使用什么拓扑？Policy IR 示例？

**建议：在固定拓扑上进行冲突检测实验。**

冲突检测基于 Policy IR 的语义（match、action、scope、priority 等），与具体网络拓扑解耦。但若需验证「策略下发后是否生效」，则需要固定拓扑以保持实验可复现。

#### 推荐拓扑：多交换机 + 多主机

```
        [s1]
       /  |  \
     h1   h2   h3
      |   |   |
   10.0.0.1  10.0.0.2  10.0.0.3
```

或线性拓扑（便于观察作用域遮蔽）：

```
h1 -- [s1] -- [s2] -- [s3] -- h2
```

- **多交换机**：便于测试 **Scope Shadowing**（作用域遮蔽）
- **多主机**：便于构造 **Action Conflict**、**Priority Conflict**
- **QoS 策略**：需要 **Resource Conflict** 时，可配置链路带宽

#### Policy IR 示例（用于冲突检测实验）

| 冲突类型 | 策略 1 | 策略 2 | 说明 |
|----------|--------|--------|------|
| **Action Conflict** | ALLOW 192.168.1.0/24 → 80 | DENY 192.168.1.0/24 → 80 | 同一流量、互斥动作 |
| **Priority Conflict** | 优先级 200，ALLOW h1→h2 | 优先级 200，DENY h1→h2 | 相同优先级、重叠匹配 |
| **Scope Shadowing** | scope={s1}，ALLOW | scope={s1,s2}，DENY | 作用域包含、动作冲突 |
| **Temporal Conflict** | 9:00–12:00 ALLOW | 10:00–11:00 DENY | 时间窗口重叠、动作冲突 |
| **Resource Conflict** | 带宽 50Mbps | 带宽 60Mbps | 同一 scope 资源需求超容量 |

**JSON 示例（Action Conflict）**：

```json
[
  {
    "match": {"src_ip": "192.168.1.0/24", "dst_port": [80, 80], "protocol": "TCP"},
    "action": "ALLOW",
    "scope": ["switch_1", "switch_2"],
    "priority": 200,
    "description": "允许租户A访问HTTP"
  },
  {
    "match": {"src_ip": "192.168.1.0/24", "dst_port": [80, 80], "protocol": "TCP"},
    "action": "DENY",
    "scope": ["switch_1", "switch_2"],
    "priority": 300,
    "description": "拒绝租户A访问HTTP（安全策略）"
  }
]
```

使用测试模式可跳过意图翻译，直接加载预设策略：`python main.py --test-conflict`。

---

### 问题 3：RAG 和 Agent Memory 的区别？实验中如何用？

| 概念 | 含义 | 本项目中的实现 |
|------|------|----------------|
| **RAG 知识库** | 外部知识存储，通过检索增强生成 | `rag/knowledge_base.py`，存储策略规则、历史案例，供 ConflictRepairAgent 检索 |
| **Agent Memory** | 对话/会话历史，用于多轮上下文 | 本项目 **未实现**；各 Agent 为无状态调用 |

**区别简述**：

- **RAG**：持久化知识（规则、案例），按语义检索，用于「修复时参考」。
- **Agent Memory**：单次会话内的历史消息，用于多轮对话、上下文连贯。

**实验建议**：

- **冲突检测与修复**：使用 **RAG** 即可。ConflictRepairAgent 依赖 RAG 检索相似案例和规则来生成修复方案。
- **Agent Memory**：当前工作流为单次请求（意图 → 策略 → 检测 → 修复），无多轮对话，可不使用。
- 若未来增加「用户交互式确认修复」等多轮流程，再引入 Agent Memory。

**RAG 知识库应放什么**：

- 策略规则：如「ALLOW 与 DENY 在相同匹配条件下互斥」「优先级应唯一」等。
- 历史案例：如「某类冲突的典型修复方式」。
- 当前默认内容见 `rag/knowledge_base.py` 的 `_load_initial_data()`。可扩展为从文件/数据库加载更多规则和案例。

---

### 问题 4：硕士论文需要收集哪些数据指标？

建议收集的指标如下。

| 类别 | 指标 | 说明 |
|------|------|------|
| **LLM 调用** | Token 调用次数（input/output） | 意图翻译、冲突修复的 token 消耗 |
| **LLM 调用** | API 调用次数 | 每次请求的 LLM 调用次数 |
| **性能** | 端到端延迟（ms） | 从请求到返回的总时间 |
| **性能** | 各阶段耗时 | 翻译、检测、修复、部署各阶段耗时 |
| **效果** | 意图翻译成功率 | 正确解析为 Policy IR 的比例 |
| **效果** | 冲突检测准确率/召回率 | 与人工标注对比 |
| **效果** | 冲突修复成功率 | 修复后无剩余冲突的比例 |
| **效果** | 修复迭代次数 | 达到无冲突所需的迭代轮数 |
| **部署** | 策略下发成功率 | 成功安装到 Ryu 的流表比例 |

**实现建议**：在 `api/main.py` 的 `/api/run` 中增加埋点，记录上述指标并写入日志或数据库，便于后续分析。

---

## 项目结构

```
conflict-detection/
├── api/                 # FastAPI 后端
├── frontend/            # Gradio 前端
├── core/
│   ├── policy/          # Policy IR 模型
│   └── detection/       # 冲突检测引擎（7 种类型）
├── agents/              # IntentTranslation, ConflictDetection, ConflictRepair, Monitoring
├── rag/                 # RAG 知识库
├── simulation/          # Ryu/Mininet 接口
├── utils/               # 配置、日志、policy_converter
├── main.py              # 主工作流
├── start_api.py         # 启动 API
└── start_frontend.py    # 启动前端
```

## 冲突检测类型

| 类型 | 状态 | 说明 |
|------|------|------|
| Action Conflict | ✅ | ALLOW vs DENY 互斥 |
| Scope Shadowing | ✅ | 作用域覆盖导致遮蔽 |
| Temporal Conflict | ✅ | 时间窗口重叠 |
| Priority Conflict | ✅ | 相同优先级重叠 |
| Resource Conflict | ⚠️ | 资源超容量（需配置阈值） |
| Implicit Conflict | ❌ | 待实现 |
| Causal Chain Conflict | ❌ | 待实现 |

## 网络仿真

- **Mininet + Ryu**：在虚拟机或 WSL2 中运行，Windows 通过 `RYU_CONTROLLER_URL` 连接。
- 详见 [docs/SIMULATION_GUIDE.md](docs/SIMULATION_GUIDE.md)。

## 更多文档

| 文档 | 说明 |
|------|------|
| [docs/SIMULATION_GUIDE.md](docs/SIMULATION_GUIDE.md) | 仿真环境搭建与使用 |
| [docs/CONFLICT_ALGORITHM.md](docs/CONFLICT_ALGORITHM.md) | 冲突检测算法说明 |
| [docs/DEVELOPMENT_NOTES.md](docs/DEVELOPMENT_NOTES.md) | 开发笔记（问题分析、改进计划、测试结果） |

## 常见问题

- **LLM 调用失败**：检查 `.env` 中的 API 密钥。
- **Ryu 连接失败**：确认 `RYU_CONTROLLER_URL` 指向虚拟机 IP，且 Ryu 已启动 `ryu.app.ofctl_rest`。
- **策略部署失败**：检查 Mininet 拓扑中的主机名与 `api/main.py` 中 `host_to_ip` 的映射是否一致。
