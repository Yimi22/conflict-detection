"""
主工作流：演示完整的策略冲突检测与自修复流程。

工作流程：
1. 输入：自然语言意图
2. 翻译代理：转换为Policy对象
3. 检测代理：检测冲突
4. 如果发现冲突：
   - 修复代理：检索RAG知识库，生成修复方案
   - 检测代理：验证修复
5. 输出：最终策略
"""
import sys
import io
from typing import List
from datetime import datetime, timedelta

# Windows系统设置UTF-8编码，解决乱码问题
if sys.platform == 'win32':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

from core.policy.models import Policy
from core.detection.engine import ConflictReport
from agents.intent_translation_agent import IntentTranslationAgent
from agents.conflict_detection_agent import ConflictDetectionAgent
from agents.conflict_repair_agent import ConflictRepairAgent
from agents.monitoring_agent import MonitoringAgent
from rag.knowledge_base import KnowledgeBase
from utils.logger import setup_logger
from utils.config import load_config
from utils.policy_identity import bind_intent_to_policies


class PolicyWorkflow:
    """策略工作流：管理完整的策略生命周期"""
    
    def __init__(self, config: dict = None):
        """
        初始化工作流。
        
        Args:
            config: 配置字典
        """
        self.config = config or {}
        import logging
        log_level_str = self.config.get("log_level", "INFO")
        log_level = getattr(logging, log_level_str.upper(), logging.INFO)
        self.logger = setup_logger(level=log_level)
        
        # 初始化知识库
        rag_config = self.config.get("rag", {})
        self.knowledge_base = KnowledgeBase(
            storage_type=rag_config.get("storage_type", "memory"),
            config=rag_config
        )
        
        # 初始化代理
        agent_config = self.config.get("agents", {})
        self.translation_agent = IntentTranslationAgent(config=agent_config)
        self.detection_agent = ConflictDetectionAgent(config=agent_config)
        self.repair_agent = ConflictRepairAgent(
            knowledge_base=self.knowledge_base,
            config=agent_config
        )
        self.monitoring_agent = MonitoringAgent(config=agent_config)
        
        self.logger.info("策略工作流初始化完成")
    
    def run(self, intent: str, max_repair_iterations: int = 3) -> tuple[List[Policy], List[ConflictReport], str]:
        """
        执行完整工作流。
        
        Args:
            intent: 自然语言意图
            max_repair_iterations: 最大修复迭代次数
            
        Returns:
            (最终策略列表, 剩余冲突报告列表, intent_id)
        """
        self.logger.info(f"开始处理意图: {intent}")
        
        # 步骤1: 意图翻译
        self.logger.info("步骤1: 意图翻译...")
        policies = self.translation_agent.execute(intent)
        if not policies:
            self.logger.warning("未能从意图中提取策略，使用示例策略")
            policies = self._create_example_policies()
        
        # 意图层标识：同一 intent 产生的策略集共享 intent_id，供策略层检测后聚合与部署决策
        intent_id, policies = bind_intent_to_policies(policies)
        self.logger.info(f"意图实例 ID: {intent_id}，策略数: {len(policies)}")
        
        self.logger.info(f"翻译得到 {len(policies)} 个策略（Policy IR）")
        for i, policy in enumerate(policies):
            self.logger.info(f"  策略 {i+1}: {policy.action.value}, 优先级={policy.priority}, 作用域={policy.scope}")
        
        # 步骤2: 冲突检测
        self.logger.info("步骤2: 冲突检测...")
        intent_analysis = self.detection_agent.analyze_single_intent(policies)
        conflicts = intent_analysis.conflicts
        self.logger.info(f"检测到 {len(conflicts)} 个冲突")
        
        # 步骤3: 冲突修复（迭代）
        iteration = 0
        while conflicts and iteration < max_repair_iterations:
            iteration += 1
            self.logger.info(f"步骤3.{iteration}: 冲突修复（迭代 {iteration}/{max_repair_iterations}）...")
            
            # 修复代理生成修复方案
            repaired_policies = self.repair_agent.execute(policies, conflicts)
            
            # 验证修复
            repaired_analysis = self.detection_agent.analyze_single_intent(repaired_policies)
            is_fixed = len(repaired_analysis.conflicts) == 0
            remaining_conflicts = repaired_analysis.conflicts
            
            if is_fixed:
                self.logger.info("✓ 所有冲突已修复！")
                policies = repaired_policies
                conflicts = []
                break
            else:
                self.logger.info(f"还有 {len(remaining_conflicts)} 个冲突未解决")
                policies = repaired_policies
                conflicts = remaining_conflicts
        
        if conflicts:
            self.logger.warning(f"仍有 {len(conflicts)} 个冲突未解决（达到最大迭代次数）")
            for conflict in conflicts:
                self.logger.warning(f"  - [{conflict.conflict_type.value}] {conflict.description}")
        
        # 输出最终策略（完整的Policy IR）
        self.logger.info("=" * 50)
        self.logger.info("最终策略列表（Policy IR）:")
        for i, policy in enumerate(policies, 1):
            self.logger.info(f"策略 {i}:")
            self.logger.info(f"  ID: {policy.policy_id}")
            # 1. Match: 匹配条件
            match_info = []
            if policy.match.src_ip:
                match_info.append(f"源IP={policy.match.src_ip}")
            if policy.match.dst_ip:
                match_info.append(f"目标IP={policy.match.dst_ip}")
            if policy.match.src_port:
                match_info.append(f"源端口={policy.match.src_port}")
            if policy.match.dst_port:
                match_info.append(f"目标端口={policy.match.dst_port}")
            if policy.match.protocol:
                match_info.append(f"协议={policy.match.protocol}")
            if policy.match.dscp is not None:
                match_info.append(f"DSCP={policy.match.dscp}")
            if policy.match.vlan_id is not None:
                match_info.append(f"VLAN={policy.match.vlan_id}")
            self.logger.info(f"  匹配条件: {', '.join(match_info) if match_info else '无'}")
            # 2. Action: 动作
            self.logger.info(f"  动作: {policy.action.value}")
            # 3. Scope: 作用域
            self.logger.info(f"  作用域: {policy.scope}")
            # 4. Time Window: 时间窗口
            if policy.time_window:
                self.logger.info(f"  时间窗口: {policy.time_window.start_time} 至 {policy.time_window.end_time}")
            else:
                self.logger.info(f"  时间窗口: 永久生效")
            # 5. Priority: 优先级
            self.logger.info(f"  优先级: {policy.priority}")
            # 6. Resource Constraints: 资源约束
            if policy.resource_constraints:
                self.logger.info(f"  资源约束: {policy.resource_constraints}")
            else:
                self.logger.info(f"  资源约束: 无")
            # 描述
            if policy.description:
                self.logger.info(f"  描述: {policy.description}")
        
        return policies, conflicts, intent_id
    
    def _create_example_policies(self) -> List[Policy]:
        """
        创建示例策略（用于演示）。
        
        当意图翻译失败时使用。
        """
        from core.policy.models import MatchPredicate, TimeWindow
        
        # 示例策略1：允许视频流量
        policy1 = Policy(
            policy_id="policy_1",
            match=MatchPredicate(
                dst_port=(8000, 9000),
                protocol="TCP"
            ),
            action="ALLOW",
            scope={"switch_1", "switch_2"},
            priority=200,
            resource_constraints={"bandwidth_mbps": 50},
            description="允许视频流量"
        )
        
        # 示例策略2：限制带宽
        policy2 = Policy(
            policy_id="policy_2",
            match=MatchPredicate(
                src_ip="192.168.1.0/24",
                protocol="TCP"
            ),
            action="QOS",
            scope={"switch_1"},
            priority=100,
            resource_constraints={"bandwidth_mbps": 10},
            description="限制租户A带宽为10Mbps"
        )
        
        return [policy1, policy2]


def main():
    """主函数"""
    import sys
    
    # 加载配置
    config = load_config()
    
    # 创建工作流
    workflow = PolicyWorkflow(config=config)
    
    # 检查是否有命令行参数指定使用测试模式
    use_test_case = "--test-conflict" in sys.argv or "-t" in sys.argv
    
    if use_test_case:
        # 使用测试用例：创建有冲突的策略
        print("=" * 60)
        print("网络策略冲突检测与自修复系统 - 冲突测试模式")
        print("=" * 60)
        print("使用预设的有冲突的策略进行测试...")
        print("=" * 60)
        print()
        
        # 直接创建有冲突的策略，跳过意图翻译
        from core.policy.models import Policy, MatchPredicate, Action
        
        policies = [
            # 策略1：允许192.168.1.0/24访问80端口
            Policy(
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
            ),
            # 策略2：拒绝192.168.1.0/24访问80端口（动作冲突）
            Policy(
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
            ),
            # 策略3：QoS策略，带宽限制50Mbps
            Policy(
                policy_id="policy_3",
                match=MatchPredicate(
                    src_ip="192.168.3.0/24",
                    protocol="TCP"
                ),
                action=Action.QOS,
                scope={"switch_1"},
                priority=200,  # 与策略1相同优先级（优先级冲突）
                resource_constraints={"bandwidth_mbps": 50},
                description="限制租户C带宽为50Mbps"
            ),
            # 策略4：QoS策略，带宽限制60Mbps（资源冲突）
            Policy(
                policy_id="policy_4",
                match=MatchPredicate(
                    src_ip="192.168.4.0/24",
                    protocol="TCP"
                ),
                action=Action.QOS,
                scope={"switch_1"},
                priority=150,
                resource_constraints={"bandwidth_mbps": 60},
                description="限制租户D带宽为60Mbps"
            ),
        ]
        
        # 直接进行冲突检测
        workflow.logger.info(f"测试策略列表（共{len(policies)}个策略）:")
        for policy in policies:
            workflow.logger.info(f"  {policy.policy_id}: {policy.action.value}, 优先级={policy.priority}, 作用域={policy.scope}")
        
        conflicts = workflow.detection_agent.execute(policies)
        workflow.logger.info(f"\n检测到 {len(conflicts)} 个冲突\n")
        
        # 显示冲突报告
        if conflicts:
            workflow.logger.info("冲突报告:")
            for i, conflict in enumerate(conflicts, 1):
                workflow.logger.info(f"\n冲突 {i}:")
                workflow.logger.info(f"  类型: {conflict.conflict_type.value}")
                workflow.logger.info(f"  严重程度: {conflict.severity}")
                workflow.logger.info(f"  涉及策略: {', '.join(conflict.policy_ids)}")
                workflow.logger.info(f"  描述: {conflict.description}")
                if conflict.details:
                    workflow.logger.info(f"  详情: {conflict.details}")
        
        # 输出最终策略
        workflow.logger.info("\n" + "=" * 50)
        workflow.logger.info("策略列表（Policy IR）:")
        for i, policy in enumerate(policies, 1):
            workflow.logger.info(f"策略 {i}:")
            workflow.logger.info(f"  ID: {policy.policy_id}")
            workflow.logger.info(f"  动作: {policy.action.value}")
            workflow.logger.info(f"  优先级: {policy.priority}")
            workflow.logger.info(f"  作用域: {policy.scope}")
            if policy.resource_constraints:
                workflow.logger.info(f"  资源约束: {policy.resource_constraints}")
        
        print()
        print("=" * 60)
        print("测试完成")
        print("=" * 60)
        print(f"检测到 {len(conflicts)} 个冲突")
        return 0
    
    # 正常模式：使用自然语言意图
    intent = """
    允许租户A的视频流量通过，但限制带宽为10Mbps。
    同时，拒绝租户B从192.168.2.0/24访问80端口。
    """
    
    print("=" * 60)
    print("网络策略冲突检测与自修复系统")
    print("=" * 60)
    print(f"输入意图: {intent.strip()}")
    print("=" * 60)
    print("提示: 使用 --test-conflict 或 -t 参数测试冲突检测功能")
    print("=" * 60)
    print()
    
    # 运行工作流
    try:
        final_policies, remaining_conflicts, intent_id = workflow.run(intent)
        
        print()
        print("=" * 60)
        print("工作流执行完成")
        print("=" * 60)
        print(f"意图实例 ID: {intent_id}")
        
        if remaining_conflicts:
            print(f"警告: 仍有 {len(remaining_conflicts)} 个冲突未解决")
        else:
            print("[成功] 所有策略已成功处理，无冲突")
        
        return 0
    
    except Exception as e:
        workflow.logger.error(f"工作流执行失败: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())

