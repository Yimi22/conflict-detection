# 冲突检测算法说明

**文件**：`core/detection/engine.py`

## 7 种冲突类型

| 类型 | 状态 | 说明 |
|------|------|------|
| Action Conflict | ✅ | 互斥动作（ALLOW vs DENY） |
| Scope Shadowing | ✅ | 作用域覆盖导致遮蔽 |
| Temporal Conflict | ✅ | 时间窗口重叠 |
| Priority Conflict | ✅ | 相同优先级重叠 |
| Resource Conflict | ⚠️ | 资源超容量（阈值硬编码） |
| Implicit Conflict | ❌ | 占位 |
| Causal Chain Conflict | ❌ | 占位 |

## 依赖方法

- **Policy.overlaps_with()**：检查 match、scope、time_window 重叠
- **MatchPredicate.overlaps()**：当前仅检查协议，待实现 IP/端口范围重叠

## 使用示例

```python
from core.detection.engine import ConflictDetector
detector = ConflictDetector(strict_mode=True)
conflicts = detector.detect(policies)
```
