# 冲突检测算法说明

**文件**：`core/detection/engine.py`

## 两层结构

1. **预筛选**：策略对 `(p1, p2)` 仅当 `prefilter_pair(p1, p2)` 为真时进入第二层。  
   条件与 `Policy.overlaps_with()` 一致：match 可能重叠（含 CIDR/端口）、作用域相交、时间可重叠。

2. **静态检测**：在通过预筛选的对上判定四类冲突；**资源冲突**另按交换机维度对「匹配可连通」的策略做带宽累加。

## 四类冲突

| 类型 | 枚举值 | 说明 |
|------|--------|------|
| 行为冲突 | `BEHAVIOR_CONFLICT` | 预筛选通过后，动作为互斥对（如 ALLOW/DENY、DENY/QOS 等） |
| 冗余冲突 | `REDUNDANCY_CONFLICT` | 同动作；完全重复，或一方在匹配/作用域/时间上被另一方包含且优先级相同 |
| 遮蔽冲突 | `SHADOWING_CONFLICT` | 同动作；更具体、低优先级规则被更泛化、高优先级规则遮蔽 |
| 资源冲突 | `RESOURCE_CONFLICT` | 同一交换机上、预筛选两两连通的策略，`bandwidth_mbps` 之和超过阈值 |

## 依赖

- `MatchPredicate.overlaps()`：协议、IP 网段相交、端口区间相交  
- `Policy.overlaps_with()`：match + scope + time  
- 资源阈值：`bandwidth_mbps` 默认合计上限 1000（可在引擎内扩展配置）

## 示例

```python
from core.detection.engine import ConflictDetector, prefilter_pair
detector = ConflictDetector(strict_mode=True)
conflicts = detector.detect(policies)
```
