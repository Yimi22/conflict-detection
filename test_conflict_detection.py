"""
测试冲突检测功能：创建有冲突的策略并测试冲突检测引擎
"""
from core.policy.models import Policy, MatchPredicate, Action
from core.detection.engine import ConflictDetector, ConflictType
from agents.conflict_detection_agent import ConflictDetectionAgent


def create_conflicting_policies() -> list[Policy]:
    """
    创建一组有冲突的策略用于测试。
    
    冲突类型：
    1. 动作冲突：两个策略在相同匹配条件上应用ALLOW和DENY
    2. 遮蔽冲突：高优先级泛化策略覆盖低优先级具体策略
    3. 资源冲突：同一交换机上可重叠QoS策略的资源需求总和超过容量
    """
    policies = []
    
    # 策略1：允许192.168.1.0/24访问80端口
    policy1 = Policy(
        policy_id="policy_1",
        match=MatchPredicate(
            src_ip="192.168.1.0/24",
            dst_port=(80, 80),
            protocol="TCP"
        ),
        action=Action.ALLOW,
        scope={"switch_1", "switch_2"},
        priority=200,
        description="允许租户A访问HTTP服务"
    )
    policies.append(policy1)
    
    # 策略2：拒绝192.168.1.0/24访问80端口（动作冲突）
    policy2 = Policy(
        policy_id="policy_2",
        match=MatchPredicate(
            src_ip="192.168.1.0/24",
            dst_port=(80, 80),
            protocol="TCP"
        ),
        action=Action.DENY,
        scope={"switch_1", "switch_2"},
        priority=300,
        description="拒绝租户A访问HTTP服务（安全策略）"
    )
    policies.append(policy2)
    
    # 策略3：低优先级具体ALLOW，会被策略7的高优先级泛化ALLOW遮蔽
    policy3 = Policy(
        policy_id="policy_3",
        match=MatchPredicate(
            src_ip="192.168.2.0/24",
            dst_port=(443, 443),
            protocol="TCP"
        ),
        action=Action.ALLOW,
        scope={"switch_1"},
        priority=100,
        description="允许租户B访问HTTPS服务"
    )
    policies.append(policy3)
    
    # 策略4：QoS策略，带宽限制600Mbps
    policy4 = Policy(
        policy_id="policy_4",
        match=MatchPredicate(
            protocol="TCP"
        ),
        action=Action.QOS,
        scope={"switch_1"},
        priority=100,
        resource_constraints={"bandwidth_mbps": 600},
        description="限制租户C带宽为600Mbps"
    )
    policies.append(policy4)
    
    # 策略5：QoS策略，带宽限制500Mbps，与策略4合计超过1000Mbps阈值
    policy5 = Policy(
        policy_id="policy_5",
        match=MatchPredicate(
            protocol="TCP"
        ),
        action=Action.QOS,
        scope={"switch_1"},
        priority=150,
        resource_constraints={"bandwidth_mbps": 500},
        description="限制租户D带宽为500Mbps"
    )
    policies.append(policy5)
    
    # 策略6：作用域遮蔽测试 - 作用域更大，包含策略4和5的作用域
    policy6 = Policy(
        policy_id="policy_6",
        match=MatchPredicate(
            src_ip="192.168.0.0/16",
            protocol="TCP"
        ),
        action=Action.DENY,
        scope={"switch_1", "switch_2", "switch_3"},  # 包含switch_1
        priority=400,
        description="拒绝所有192.168.0.0/16流量"
    )
    policies.append(policy6)

    # 策略7：高优先级泛化ALLOW，用于遮蔽策略3
    policy7 = Policy(
        policy_id="policy_7",
        match=MatchPredicate(
            src_ip="192.168.0.0/16",
            protocol="TCP"
        ),
        action=Action.ALLOW,
        scope={"switch_1", "switch_2"},
        priority=300,
        description="允许所有192.168.0.0/16 TCP流量"
    )
    policies.append(policy7)
    
    return policies


def test_conflict_detection():
    """测试冲突检测功能"""
    print("=" * 70)
    print("冲突检测功能测试")
    print("=" * 70)
    print()
    
    # 创建有冲突的策略
    print("创建测试策略...")
    policies = create_conflicting_policies()
    print(f"创建了 {len(policies)} 个策略\n")
    
    # 显示策略列表
    print("策略列表：")
    for policy in policies:
        print(f"  {policy.policy_id}: {policy.action.value}, 优先级={policy.priority}, 作用域={policy.scope}")
        if policy.resource_constraints:
            print(f"    资源约束: {policy.resource_constraints}")
    print()
    
    # 创建冲突检测器
    detector = ConflictDetector(strict_mode=True)
    
    # 执行冲突检测
    print("执行冲突检测...")
    print("-" * 70)
    conflicts = detector.detect(policies)
    
    # 显示冲突报告
    print(f"\n检测到 {len(conflicts)} 个冲突：\n")
    
    if conflicts:
        for i, conflict in enumerate(conflicts, 1):
            print(f"冲突 {i}:")
            print(f"  类型: {conflict.conflict_type.value}")
            print(f"  严重程度: {conflict.severity}")
            print(f"  涉及策略: {', '.join(conflict.policy_ids)}")
            print(f"  描述: {conflict.description}")
            if conflict.details:
                print(f"  详情: {conflict.details}")
            print()
    else:
        print("未检测到冲突！")
    
    print("=" * 70)
    
    # 使用ConflictDetectionAgent测试
    print("\n使用ConflictDetectionAgent测试...")
    agent = ConflictDetectionAgent()
    agent_conflicts = agent.execute(policies)
    print(f"Agent检测到 {len(agent_conflicts)} 个冲突")
    
    return conflicts


if __name__ == "__main__":
    test_conflict_detection()
