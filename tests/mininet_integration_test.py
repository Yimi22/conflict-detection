"""
Mininet集成测试：测试系统在Mininet环境中的功能。

测试场景：
1. 意图翻译测试
2. 冲突检测测试
3. 策略下发测试
4. 端到端测试
5. 冲突修复验证
"""
import sys
import os
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import logging
from typing import List, Dict

from simulation.mininet_interface import RealMininetInterface, MockMininetInterface
from simulation.ryu_interface import RealRyuInterface, MockRyuInterface
from simulation.topology_builder import TopologyBuilder
from utils.policy_converter import policy_to_flow_entry, policies_to_ryu_config, validate_flow_entry
from main import PolicyWorkflow
from utils.config import load_config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class MininetIntegrationTest:
    """Mininet集成测试类"""
    
    def __init__(self, use_mock: bool = True):
        """
        初始化测试环境。
        
        Args:
            use_mock: 是否使用Mock接口（True=Mock, False=真实Mininet/Ryu）
        """
        self.use_mock = use_mock
        self.config = load_config()
        
        # 初始化接口
        if use_mock:
            self.mininet = MockMininetInterface()
            self.ryu = MockRyuInterface()
        else:
            self.mininet = RealMininetInterface()
            ryu_url = self.config.get("simulation", {}).get("ryu_controller_url", "http://localhost:8080")
            self.ryu = RealRyuInterface(controller_url=ryu_url)
        
        # 加载拓扑
        topology_file = project_root / "tests" / "topologies" / "simple_topology.json"
        self.topology_builder = TopologyBuilder.from_file(str(topology_file))
        
        # 初始化工作流
        self.workflow = PolicyWorkflow(config=self.config)
    
    def setup(self):
        """设置测试环境"""
        logger.info("=" * 60)
        logger.info("设置测试环境")
        logger.info("=" * 60)
        
        # 验证拓扑配置
        is_valid, errors = self.topology_builder.validate()
        if not is_valid:
            logger.error(f"拓扑配置无效: {errors}")
            return False
        
        # 创建拓扑
        topology_config = {
            "switches": self.topology_builder.get_switches(),
            "hosts": self.topology_builder.get_hosts(),
            "links": self.topology_builder.get_links(),
        }
        self.mininet.create_topology(topology_config)
        
        # 启动网络
        self.mininet.start()
        
        # 连接Ryu控制器
        if not self.use_mock:
            if not self.ryu.connect():
                logger.error("无法连接到Ryu控制器")
                return False
        
        logger.info("测试环境设置完成")
        return True
    
    def teardown(self):
        """清理测试环境"""
        logger.info("清理测试环境...")
        self.mininet.stop()
        logger.info("测试环境清理完成")
    
    def test_intent_translation(self):
        """测试1：意图翻译"""
        logger.info("\n" + "=" * 60)
        logger.info("测试1：意图翻译")
        logger.info("=" * 60)
        
        intent = "允许h1访问h2，但限制带宽为10Mbps"
        logger.info(f"输入意图: {intent}")
        
        # 执行意图翻译
        policies = self.workflow.translation_agent.execute(intent)
        
        if not policies:
            logger.error("意图翻译失败：未生成策略")
            return False
        
        logger.info(f"成功生成 {len(policies)} 个策略")
        for i, policy in enumerate(policies, 1):
            logger.info(f"策略{i}:")
            logger.info(f"  - ID: {policy.policy_id}")
            logger.info(f"  - 动作: {policy.action.value}")
            logger.info(f"  - 匹配条件: src_ip={policy.match.src_ip}, dst_ip={policy.match.dst_ip}")
            logger.info(f"  - 作用域: {policy.scope}")
            logger.info(f"  - 优先级: {policy.priority}")
        
        return len(policies) > 0
    
    def test_conflict_detection(self):
        """测试2：冲突检测"""
        logger.info("\n" + "=" * 60)
        logger.info("测试2：冲突检测")
        logger.info("=" * 60)
        
        # 创建已知有冲突的策略
        from core.policy.models import Policy, MatchPredicate, Action
        
        policy1 = Policy(
            policy_id="policy_1",
            match=MatchPredicate(
                src_ip="192.168.1.0/24",
                dst_ip="192.168.2.0/24",
                protocol="TCP"
            ),
            action=Action.ALLOW,
            scope={"s1", "s2"},
            priority=200
        )
        
        policy2 = Policy(
            policy_id="policy_2",
            match=MatchPredicate(
                src_ip="192.168.1.1",
                dst_ip="192.168.2.1",
                protocol="TCP"
            ),
            action=Action.DENY,
            scope={"s1", "s2"},
            priority=300
        )
        
        policies = [policy1, policy2]
        logger.info(f"测试策略对: policy1 (ALLOW) vs policy2 (DENY)")
        
        # 执行冲突检测
        conflicts = self.workflow.detection_agent.execute(policies)
        
        logger.info(f"检测到 {len(conflicts)} 个冲突")
        for conflict in conflicts:
            logger.info(f"  - 类型: {conflict.conflict_type.value}")
            logger.info(f"  - 涉及策略: {conflict.policy_ids}")
            logger.info(f"  - 严重程度: {conflict.severity}")
        
        # 验证：应该检测到动作冲突
        has_action_conflict = any(
            c.conflict_type.value == "BEHAVIOR_CONFLICT" for c in conflicts
        )
        
        if has_action_conflict:
            logger.info("✓ 成功检测到动作冲突")
            return True
        else:
            logger.warning("⚠ 未检测到预期的动作冲突")
            return False
    
    def test_policy_deployment(self):
        """测试3：策略下发"""
        logger.info("\n" + "=" * 60)
        logger.info("测试3：策略下发")
        logger.info("=" * 60)
        
        # 创建测试策略
        from core.policy.models import Policy, MatchPredicate, Action
        
        policy = Policy(
            policy_id="test_policy",
            match=MatchPredicate(
                src_ip="192.168.1.1",
                dst_ip="192.168.2.1",
                protocol="TCP"
            ),
            action=Action.ALLOW,
            scope={"s1", "s2"},
            priority=100
        )
        
        # 转换为流表项
        flow_entries = policies_to_ryu_config([policy])
        logger.info(f"生成 {len(flow_entries)} 个流表项")
        
        # 验证流表项
        for flow_entry in flow_entries:
            is_valid, error = validate_flow_entry(flow_entry)
            if not is_valid:
                logger.error(f"流表项无效: {error}")
                return False
            logger.info(f"流表项验证通过: dpid={flow_entry.get('dpid')}")
        
        # 下发到Ryu（如果是真实模式）
        if not self.use_mock:
            for flow_entry in flow_entries:
                if not self.ryu.install_flow_entry(flow_entry):
                    logger.error(f"流表项下发失败: {flow_entry.get('id')}")
                    return False
                logger.info(f"✓ 流表项下发成功: {flow_entry.get('id')}")
        else:
            logger.info("[Mock模式] 跳过实际下发")
        
        return True
    
    def test_end_to_end(self):
        """测试4：端到端测试"""
        logger.info("\n" + "=" * 60)
        logger.info("测试4：端到端测试")
        logger.info("=" * 60)
        
        intent = "允许h1访问h2的80端口，拒绝其他端口"
        logger.info(f"输入意图: {intent}")
        
        # 执行完整工作流
        final_policies, remaining_conflicts, _intent_id = self.workflow.run(intent, max_repair_iterations=3)
        
        logger.info(f"生成 {len(final_policies)} 个最终策略")
        logger.info(f"剩余 {len(remaining_conflicts)} 个冲突")
        
        if len(remaining_conflicts) > 0:
            logger.warning("仍有未解决的冲突:")
            for conflict in remaining_conflicts:
                logger.warning(f"  - {conflict.conflict_type.value}: {conflict.policy_ids}")
        
        # 转换为流表项并下发
        if final_policies:
            flow_entries = policies_to_ryu_config(final_policies)
            logger.info(f"准备下发 {len(flow_entries)} 个流表项")
            
            if not self.use_mock:
                for flow_entry in flow_entries:
                    self.ryu.install_flow_entry(flow_entry)
        
        return len(final_policies) > 0
    
    def test_traffic_verification(self):
        """测试5：流量验证（需要真实Mininet）"""
        logger.info("\n" + "=" * 60)
        logger.info("测试5：流量验证")
        logger.info("=" * 60)
        
        if self.use_mock:
            logger.info("[Mock模式] 跳过流量验证")
            return True
        
        # 测试连通性
        logger.info("测试h1到h2的连通性...")
        success, output = self.mininet.run_command("h1 ping -c 3 h2")
        if success:
            logger.info(f"Ping结果:\n{output}")
            if "3 received" in output or "3 packets transmitted, 3 received" in output:
                logger.info("✓ 连通性测试通过")
                return True
            else:
                logger.warning("⚠ 连通性测试失败")
                return False
        else:
            logger.error(f"执行ping命令失败: {output}")
            return False
    
    def run_all_tests(self):
        """运行所有测试"""
        logger.info("=" * 60)
        logger.info("开始Mininet集成测试")
        logger.info("=" * 60)
        
        if not self.setup():
            logger.error("测试环境设置失败")
            return
        
        results = {}
        
        try:
            # 运行测试
            results["意图翻译"] = self.test_intent_translation()
            results["冲突检测"] = self.test_conflict_detection()
            results["策略下发"] = self.test_policy_deployment()
            results["端到端测试"] = self.test_end_to_end()
            results["流量验证"] = self.test_traffic_verification()
            
        finally:
            self.teardown()
        
        # 汇总结果
        logger.info("\n" + "=" * 60)
        logger.info("测试结果汇总")
        logger.info("=" * 60)
        
        passed = sum(1 for v in results.values() if v)
        total = len(results)
        
        for test_name, result in results.items():
            status = "✓ 通过" if result else "✗ 失败"
            logger.info(f"{test_name}: {status}")
        
        logger.info(f"\n总计: {passed}/{total} 个测试通过")
        
        return passed == total


def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Mininet集成测试")
    parser.add_argument(
        "--real",
        action="store_true",
        help="使用真实的Mininet和Ryu（需要先启动）"
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        default=True,
        help="使用Mock接口（默认）"
    )
    
    args = parser.parse_args()
    
    use_mock = not args.real
    
    if use_mock:
        logger.info("使用Mock接口进行测试")
    else:
        logger.info("使用真实Mininet和Ryu进行测试")
        logger.warning("请确保Mininet和Ryu已启动")
    
    test = MininetIntegrationTest(use_mock=use_mock)
    success = test.run_all_tests()
    
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
