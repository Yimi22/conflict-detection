"""
静态冲突检测引擎。

实现7种冲突类型的检测算法：
1. Action Conflict: 动作冲突
2. Scope Shadowing: 作用域遮蔽
3. Temporal Conflict: 时间冲突
4. Priority Conflict: 优先级冲突
5. Resource Conflict: 资源冲突
6. Implicit Conflict: 隐式冲突
7. Causal Chain Conflict: 因果链冲突
"""
from dataclasses import dataclass
from enum import Enum
from typing import List, Set, Dict, Tuple
from datetime import datetime

from core.policy.models import Policy, Action


class ConflictType(str, Enum):
    """冲突类型枚举"""
    ACTION_CONFLICT = "ACTION_CONFLICT"              # 动作冲突
    SCOPE_SHADOWING = "SCOPE_SHADOWING"              # 作用域遮蔽
    TEMPORAL_CONFLICT = "TEMPORAL_CONFLICT"          # 时间冲突
    PRIORITY_CONFLICT = "PRIORITY_CONFLICT"          # 优先级冲突
    RESOURCE_CONFLICT = "RESOURCE_CONFLICT"          # 资源冲突
    IMPLICIT_CONFLICT = "IMPLICIT_CONFLICT"          # 隐式冲突
    CAUSAL_CHAIN_CONFLICT = "CAUSAL_CHAIN_CONFLICT"  # 因果链冲突


@dataclass
class ConflictReport:
    """冲突报告：记录检测到的冲突详情"""
    conflict_type: ConflictType
    policy_ids: List[str]  # 涉及的政策ID列表（至少2个）
    severity: str = "MEDIUM"  # 严重程度：LOW, MEDIUM, HIGH, CRITICAL
    description: str = ""
    details: Dict = None  # 冲突的详细信息
    
    def __post_init__(self):
        if self.details is None:
            self.details = {}


class ConflictDetector:
    """
    冲突检测引擎。
    
    实现对策略集合的全面冲突检测，支持7种冲突类型。
    """
    
    def __init__(self, strict_mode: bool = True):
        """
        初始化冲突检测器。
        
        Args:
            strict_mode: 严格模式，如果为True则进行更严格的检测
        """
        self.strict_mode = strict_mode
    
    def detect(self, policies: List[Policy]) -> List[ConflictReport]:
        """
        检测策略列表中的所有冲突。
        
        Args:
            policies: 策略列表
            
        Returns:
            冲突报告列表
        """
        conflicts: List[ConflictReport] = []
        
        # 为策略分配ID（如果没有）
        for idx, policy in enumerate(policies):
            if not policy.policy_id:
                policy.policy_id = f"policy_{idx}"
        
        # 检测各种类型的冲突
        conflicts.extend(self._detect_action_conflicts(policies))
        conflicts.extend(self._detect_scope_shadowing(policies))
        conflicts.extend(self._detect_temporal_conflicts(policies))
        conflicts.extend(self._detect_priority_conflicts(policies))
        conflicts.extend(self._detect_resource_conflicts(policies))
        conflicts.extend(self._detect_implicit_conflicts(policies))
        conflicts.extend(self._detect_causal_chain_conflicts(policies))
        
        return conflicts
    
    def _detect_action_conflicts(self, policies: List[Policy]) -> List[ConflictReport]:
        """
        检测动作冲突。
        
        定义：两个策略在重叠的匹配条件、作用域和时间窗口上应用了互斥的动作。
        
        算法思路：
        1. 遍历所有策略对 (p1, p2)
        2. 检查是否重叠（match + scope + time_window）
        3. 检查动作是否互斥（如ALLOW vs DENY）
        4. 生成冲突报告
        
        TODO: 完善互斥动作定义矩阵
        - ALLOW vs DENY: 互斥
        - QOS vs DENY: 可能互斥（取决于具体场景）
        - 其他组合的互斥性判断
        """
        conflicts: List[ConflictReport] = []
        
        # 定义互斥动作对
        mutually_exclusive_actions: Set[Tuple[Action, Action]] = {
            (Action.ALLOW, Action.DENY),
            (Action.DENY, Action.ALLOW),
        }
        
        for i, p1 in enumerate(policies):
            for j, p2 in enumerate(policies[i+1:], start=i+1):
                # 检查是否重叠
                if not p1.overlaps_with(p2):
                    continue
                
                # 检查动作是否互斥
                action_pair = (p1.action, p2.action)
                if action_pair in mutually_exclusive_actions:
                    conflicts.append(ConflictReport(
                        conflict_type=ConflictType.ACTION_CONFLICT,
                        policy_ids=[p1.policy_id or f"policy_{i}", p2.policy_id or f"policy_{j}"],
                        severity="HIGH",
                        description=f"策略 {p1.policy_id} ({p1.action}) 与策略 {p2.policy_id} ({p2.action}) 在重叠区域存在互斥动作",
                        details={
                            "action_1": p1.action.value,
                            "action_2": p2.action.value,
                            "overlap_scope": list(p1.scope & p2.scope) if p1.scope & p2.scope else [],
                        }
                    ))
        
        return conflicts
    
    def _detect_scope_shadowing(self, policies: List[Policy]) -> List[ConflictReport]:
        """
        检测作用域遮蔽。
        
        定义：一个策略的作用域完全覆盖另一个策略的作用域，且两者具有冲突的动作/优先级。
        
        算法思路：
        1. 对策略按优先级排序
        2. 检查是否存在 scope(p1) ⊆ scope(p2) 的情况
        3. 如果存在，且动作冲突或优先级不合理，则报告
        
        TODO: 实现精确的子集检测算法
        - 需要考虑作用域的层级关系（如交换机层级、端口层级）
        - 需要定义"完全覆盖"的判定标准
        """
        conflicts: List[ConflictReport] = []
        
        for i, p1 in enumerate(policies):
            for j, p2 in enumerate(policies):
                if i == j:
                    continue
                
                # 检查 p2 的作用域是否完全包含 p1 的作用域
                # TODO: 实现更精确的子集检测（考虑网络拓扑层级）
                if p1.scope and p2.scope and p1.scope.issubset(p2.scope):
                    # 如果匹配条件也重叠，且动作不同
                    if p1.match.overlaps(p2.match) and p1.action != p2.action:
                        # 优先级低的策略可能被遮蔽
                        if p1.priority < p2.priority:
                            conflicts.append(ConflictReport(
                                conflict_type=ConflictType.SCOPE_SHADOWING,
                                policy_ids=[p1.policy_id or f"policy_{i}", p2.policy_id or f"policy_{j}"],
                                severity="MEDIUM",
                                description=f"策略 {p2.policy_id} 的作用域完全覆盖策略 {p1.policy_id}，可能导致遮蔽",
                                details={
                                    "shadowed_policy": p1.policy_id,
                                    "shadowing_policy": p2.policy_id,
                                    "priority_diff": p2.priority - p1.priority,
                                }
                            ))
        
        return conflicts
    
    def _detect_temporal_conflicts(self, policies: List[Policy]) -> List[ConflictReport]:
        """
        检测时间冲突。
        
        定义：两个策略在重叠的时间窗口内应用了冲突的动作。
        
        算法思路：
        1. 检查所有策略对的时间窗口重叠
        2. 结合匹配条件、作用域和动作判断是否冲突
        3. 如果时间窗口重叠且其他条件也重叠且动作冲突，则报告
        
        TODO: 优化时间窗口重叠检测算法
        - 使用区间树或线段树提高效率（当策略数量很大时）
        """
        conflicts: List[ConflictReport] = []
        
        for i, p1 in enumerate(policies):
            if not p1.time_window:
                continue
            
            for j, p2 in enumerate(policies[i+1:], start=i+1):
                if not p2.time_window:
                    continue
                
                # 检查时间窗口重叠
                if p1.time_window.overlaps(p2.time_window):
                    # 如果匹配条件和作用域也重叠，且动作不同
                    if p1.overlaps_with(p2) and p1.action != p2.action:
                        conflicts.append(ConflictReport(
                            conflict_type=ConflictType.TEMPORAL_CONFLICT,
                            policy_ids=[p1.policy_id or f"policy_{i}", p2.policy_id or f"policy_{j}"],
                            severity="MEDIUM",
                            description=f"策略 {p1.policy_id} 和 {p2.policy_id} 在重叠的时间窗口内存在冲突",
                            details={
                                "overlap_start": max(p1.time_window.start_time, p2.time_window.start_time).isoformat(),
                                "overlap_end": min(p1.time_window.end_time, p2.time_window.end_time).isoformat(),
                            }
                        ))
        
        return conflicts
    
    def _detect_priority_conflicts(self, policies: List[Policy]) -> List[ConflictReport]:
        """
        检测优先级冲突。
        
        定义：
        1. 相同优先级：两个重叠的策略具有相同的优先级
        2. 循环依赖：策略之间存在优先级循环依赖
        
        算法思路：
        1. 检测相同优先级：遍历所有策略对，检查优先级是否相等
        2. 检测循环依赖：构建优先级依赖图，检测是否存在环
        
        TODO: 实现循环依赖检测算法
        - 使用有向图检测环（DFS或拓扑排序）
        - 定义依赖关系的判断标准（可能基于策略依赖关系，不仅仅是优先级）
        """
        conflicts: List[ConflictReport] = []
        
        # 检测相同优先级冲突
        for i, p1 in enumerate(policies):
            for j, p2 in enumerate(policies[i+1:], start=i+1):
                if p1.priority == p2.priority and p1.overlaps_with(p2):
                    conflicts.append(ConflictReport(
                        conflict_type=ConflictType.PRIORITY_CONFLICT,
                        policy_ids=[p1.policy_id or f"policy_{i}", p2.policy_id or f"policy_{j}"],
                        severity="LOW",
                        description=f"策略 {p1.policy_id} 和 {p2.policy_id} 具有相同的优先级 ({p1.priority})，执行顺序不确定",
                        details={
                            "priority": p1.priority,
                        }
                    ))
        
        # TODO: 实现循环依赖检测
        # 1. 构建依赖图
        # 2. 使用DFS检测环
        # 3. 如果存在环，生成冲突报告
        
        return conflicts
    
    def _detect_resource_conflicts(self, policies: List[Policy]) -> List[ConflictReport]:
        """
        检测资源冲突。
        
        定义：多个策略在同一作用域内申请的资源总和超过了可用容量。
        
        算法思路：
        1. 按作用域分组策略
        2. 对于每个作用域，累加所有策略的资源需求
        3. 与资源容量比较（需要从网络状态获取）
        4. 如果超过，则报告
        
        TODO: 实现精确的资源累加算法
        - 需要考虑时间窗口：只有在重叠时间窗口内的策略才累加
        - 需要定义资源容量来源（从MonitoringAgent获取）
        - 需要处理不同类型的资源约束（带宽、队列、CPU等）
        """
        conflicts: List[ConflictReport] = []
        
        # 按作用域分组
        scope_policies: Dict[frozenset, List[Policy]] = {}
        for policy in policies:
            if not policy.scope:
                continue
            scope_key = frozenset(policy.scope)
            if scope_key not in scope_policies:
                scope_policies[scope_key] = []
            scope_policies[scope_key].append(policy)
        
        # 检查每个作用域的资源使用
        for scope, scope_policy_list in scope_policies.items():
            # 累加资源需求
            total_resources: Dict[str, float] = {}
            involved_policies: List[str] = []
            
            for policy in scope_policy_list:
                involved_policies.append(policy.policy_id or "unknown")
                for resource_type, amount in policy.resource_constraints.items():
                    if resource_type not in total_resources:
                        total_resources[resource_type] = 0
                    # 处理字符串形式的数值（如"10Mbps"）
                    try:
                        if isinstance(amount, str):
                            # 提取数字部分
                            import re
                            numeric_match = re.search(r'(\d+\.?\d*)', amount)
                            if numeric_match:
                                amount = float(numeric_match.group(1))
                            else:
                                continue  # 无法解析，跳过
                        total_resources[resource_type] += float(amount)
                    except (ValueError, TypeError):
                        continue  # 无法转换，跳过
            
            # TODO: 从MonitoringAgent获取资源容量
            # capacity = monitoring_agent.get_capacity(scope)
            # 暂时使用硬编码的阈值
            capacity_thresholds: Dict[str, float] = {
                "bandwidth_mbps": 1000.0,  # 假设总带宽1Gbps
                "queue_size": 10000,
            }
            
            # 检查是否超过容量
            for resource_type, total_amount in total_resources.items():
                threshold = capacity_thresholds.get(resource_type)
                if threshold and total_amount > threshold:
                    conflicts.append(ConflictReport(
                        conflict_type=ConflictType.RESOURCE_CONFLICT,
                        policy_ids=involved_policies,
                        severity="HIGH",
                        description=f"作用域 {list(scope)} 的资源 {resource_type} 需求 ({total_amount}) 超过容量阈值 ({threshold})",
                        details={
                            "scope": list(scope),
                            "resource_type": resource_type,
                            "total_demand": total_amount,
                            "capacity_threshold": threshold,
                        }
                    ))
        
        return conflicts
    
    def _detect_implicit_conflicts(self, policies: List[Policy]) -> List[ConflictReport]:
        """
        检测隐式冲突。
        
        定义：隐藏在策略组合中的资源竞争，即使单个策略看起来合理，但组合后可能导致问题。
        
        例如：
        - 策略A：限制带宽到50Mbps
        - 策略B：保证最低延迟<10ms
        - 这两个策略在同一链路上可能冲突（低延迟需要充足带宽缓冲）
        
        算法思路：
        1. 识别具有相互制约的资源约束的策略对
        2. 检查它们是否在同一作用域
        3. 评估组合效应
        
        TODO: 实现隐式冲突检测的启发式算法
        - 定义资源约束之间的相互制约关系矩阵
        - 使用规则引擎或知识库匹配冲突模式
        """
        conflicts: List[ConflictReport] = []
        
        # 定义资源约束之间的相互制约关系
        # TODO: 从RAG知识库加载冲突模式
        implicit_conflict_patterns = [
            {
                "pattern": [("bandwidth_mbps", "<", 50), ("latency_ms", "<", 10)],
                "description": "低带宽和高延迟要求可能冲突"
            },
            # 更多模式...
        ]
        
        # TODO: 实现模式匹配算法
        # 1. 对每个策略，检查其资源约束
        # 2. 查找匹配的冲突模式
        # 3. 检查是否有其他策略在同一作用域满足模式的另一部分
        # 4. 如果找到，生成冲突报告
        
        return conflicts
    
    def _detect_causal_chain_conflicts(self, policies: List[Policy]) -> List[ConflictReport]:
        """
        检测因果链冲突。
        
        定义：策略之间的依赖关系被破坏，导致因果链断裂。
        
        例如：
        - 策略A：要求流量经过安全网关
        - 策略B：直接路由流量（绕过安全网关）
        - 这两个策略的组合破坏了安全策略的因果链
        
        算法思路：
        1. 构建策略依赖图（基于动作类型、作用域等）
        2. 检测依赖链是否被破坏
        3. 识别导致破坏的策略组合
        
        TODO: 实现因果链检测算法
        - 定义策略依赖关系的判断标准
        - 使用图算法检测路径断裂
        - 可能需要网络拓扑信息来准确判断
        """
        conflicts: List[ConflictReport] = []
        
        # TODO: 实现因果链检测
        # 1. 构建策略依赖图
        #    - 节点：策略
        #    - 边：依赖关系（如：REDIRECT策略依赖特定路径）
        # 2. 检测关键路径是否被破坏
        # 3. 识别破坏依赖的策略组合
        
        return conflicts

