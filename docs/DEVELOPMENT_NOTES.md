# 开发笔记（合并自冲突分析、改进计划、测试结果）

## 一、问题与原因

### 1. 不同模型产生不同冲突结果

- **主因**：不同 LLM 生成的 Policy IR 不一致（IP 范围、端口、作用域、优先级）
- **次因**：`MatchPredicate.overlaps()` 当前为占位实现，未做精确 IP/端口重叠检测
- **次因**：缺少策略标准化，未统一不同模型的输出格式

### 2. 硅基流动模型测试结果（简要）

- **可用**：DeepSeek-V3、Qwen2.5-72B、Qwen2.5-32B
- **不可用**：meta-llama/Llama-3.1-70B、deepseek-chat（模型名不存在）
- **差异**：同一意图下，各模型在 IP、动作、优先级上输出不同

### 3. 待完善项

| 项 | 说明 |
|----|------|
| MatchPredicate.overlaps() | 实现 CIDR、端口范围重叠检测 |
| 资源冲突 | 配置化容量，从网络状态获取 |
| 动作互斥矩阵 | 补充 QOS vs DENY 等 |
| 隐式/因果链冲突 | 占位实现，待补充算法 |

## 二、改进优先级

1. **短期**：完善 overlaps()、改进 LLM 提示词、添加策略验证
2. **中期**：Policy IR 扩展字段、预过滤、策略标准化
3. **长期**：仿真环境集成、基于拓扑的冲突检测

## 三、测试命令

```bash
python main.py --test-conflict      # 冲突检测测试
python tests/mininet_integration_test.py --mock  # 仿真 Mock 测试
```
