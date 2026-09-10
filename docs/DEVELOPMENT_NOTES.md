# 开发笔记（合并自冲突分析、改进计划、测试结果）

## 当前定位

本项目不是只做离线策略检测，后续需要在 Mininet 网络拓扑上完成闭环实验：

1. 自然语言意图生成 `Policy IR`
2. 静态冲突检测与修复
3. 结合拓扑、数据集和知识库生成可解释修复依据
4. 通过 Ryu REST API、OVS/OpenFlow 规则或自定义控制器下发策略
5. 在 Mininet 拓扑中验证连通性、阻断效果、路径选择和 QoS/资源约束

因此 `simulation/`、`topologies/`、`configs/`、Ryu/OVS 相关脚本和知识库代码都属于实验闭环支撑，不应按“当前主流程未完全调用”直接删除。第三方 SDN submodule 是否保留，应按实验环境依赖单独评估。

## 一、问题与原因

### 1. 不同模型产生不同冲突结果

- **主因**：不同 LLM 生成的 Policy IR 不一致（IP 范围、端口、作用域、优先级）
- **次因**：虽然 `MatchPredicate.overlaps()` 已实现 CIDR、端口范围、协议、VLAN/DSCP 的基础重叠判断，但仍缺少策略标准化和拓扑语义映射
- **次因**：缺少策略标准化，未统一不同模型的输出格式

### 2. 硅基流动模型测试结果（简要）

- **可用**：DeepSeek-V3、Qwen2.5-72B、Qwen2.5-32B
- **不可用**：meta-llama/Llama-3.1-70B、deepseek-chat（模型名不存在）
- **差异**：同一意图下，各模型在 IP、动作、优先级上输出不同

### 3. 待完善项

| 项 | 说明 |
|----|------|
| 策略标准化 | 统一主机名、IP/CIDR、端口范围、scope、priority 等字段 |
| 拓扑语义映射 | 将 `scope`、路径、区域和链路容量绑定到 `configs/topology_info.json` 与运行时端口映射 |
| 资源冲突 | 从拓扑配置、Mininet/OVS/Ryu 运行状态或数据集获取容量，而不是只用固定阈值 |
| 动作互斥矩阵 | 继续补充 REDIRECT、MIRROR、LOG、QOS 与安全策略的组合语义 |
| 隐式/因果链冲突 | 占位实现，待补充算法 |
| 修复执行器 | 将 LLM 修复建议结构化为可验证的 Policy patch，而不是只读文本建议 |
| 流表生成与部署 | 补齐 `Policy IR -> OpenFlow/Ryu/OVS` 的路径、端口、meter/queue 映射 |

## 二、改进优先级

1. **短期**：统一配置入口、改进 LLM 提示词、添加 Policy IR 校验和策略标准化
2. **中期**：补齐结构化修复器、拓扑语义映射、资源容量配置和数据集/知识库组织
3. **长期**：完成 Mininet + OVS + Ryu 控制器闭环实验，形成可重复运行的检测、修复、部署、验证流程

## 三、测试命令

```bash
python -m pytest -q tests/test_conflict_engine.py  # 核心检测单测
python main.py --test-conflict                    # 手动冲突检测演示
python tests/mininet_integration_test.py --mock   # 仿真 Mock 测试
python scripts/start_ryu.py                       # 启动 Ryu simple_switch_13 + ofctl_rest
```
