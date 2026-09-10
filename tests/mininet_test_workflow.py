"""
Mininet测试工作流：自动化测试流程管理。

功能：
1. 启动Mininet网络
2. 启动Ryu控制器
3. 执行测试场景
4. 验证结果
5. 清理环境
"""
import sys
import os
import time
import subprocess
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import logging
from typing import Optional

from simulation.mininet_interface import RealMininetInterface
from simulation.ryu_interface import RealRyuInterface
from simulation.topology_builder import TopologyBuilder
from tests.mininet_integration_test import MininetIntegrationTest

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class MininetTestWorkflow:
    """Mininet测试工作流管理器"""
    
    def __init__(self, topology_file: str = None):
        """
        初始化测试工作流。
        
        Args:
            topology_file: 拓扑配置文件路径
        """
        if topology_file is None:
            topology_file = project_root / "tests" / "topologies" / "simple_topology.json"
        
        self.topology_file = str(topology_file)
        self.topology_builder = TopologyBuilder.from_file(self.topology_file)
        self.mininet: Optional[RealMininetInterface] = None
        self.ryu: Optional[RealRyuInterface] = None
        self.ryu_process: Optional[subprocess.Popen] = None
    
    def start_ryu_controller(self) -> bool:
        """启动Ryu控制器"""
        logger.info("启动Ryu控制器...")
        
        try:
            # simple_switch_13 提供基础学习交换，ofctl_rest 提供 /stats REST API。
            ryu_apps = ["ryu.app.simple_switch_13", "ryu.app.ofctl_rest"]
            self.ryu_process = subprocess.Popen(
                ["ryu-manager", *ryu_apps],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True
            )
            
            # 等待控制器启动
            time.sleep(3)
            
            # 检查进程是否还在运行
            if self.ryu_process.poll() is not None:
                logger.error("Ryu控制器启动失败")
                stdout, stderr = self.ryu_process.communicate()
                logger.error(f"stdout: {stdout}")
                logger.error(f"stderr: {stderr}")
                return False
            
            logger.info("Ryu控制器已启动")
            return True
            
        except FileNotFoundError:
            logger.error("未找到ryu-manager命令，请确保Ryu已安装")
            logger.info("可以通过以下方式安装：pip install ryu")
            return False
        except Exception as e:
            logger.error(f"启动Ryu控制器失败: {e}")
            return False
    
    def stop_ryu_controller(self):
        """停止Ryu控制器"""
        if self.ryu_process:
            logger.info("停止Ryu控制器...")
            self.ryu_process.terminate()
            try:
                self.ryu_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.ryu_process.kill()
            logger.info("Ryu控制器已停止")
    
    def setup_environment(self) -> bool:
        """设置测试环境"""
        logger.info("=" * 60)
        logger.info("设置测试环境")
        logger.info("=" * 60)
        
        # 验证拓扑配置
        is_valid, errors = self.topology_builder.validate()
        if not is_valid:
            logger.error(f"拓扑配置无效: {errors}")
            return False
        
        # 启动Ryu控制器
        if not self.start_ryu_controller():
            logger.error("无法启动Ryu控制器")
            return False
        
        # 创建Mininet接口
        self.mininet = RealMininetInterface()
        
        # 创建拓扑
        topology_config = {
            "switches": self.topology_builder.get_switches(),
            "hosts": self.topology_builder.get_hosts(),
            "links": self.topology_builder.get_links(),
        }
        
        try:
            self.mininet.create_topology(topology_config)
        except ImportError:
            logger.error("Mininet未安装，无法创建真实拓扑")
            logger.info("可以通过以下方式安装：")
            logger.info("  Linux: git clone https://github.com/mininet/mininet && cd mininet && ./util/install.sh -a")
            logger.info("  Windows: 使用Docker: docker pull iwaseyusuke/mininet-wifi")
            return False
        except Exception as e:
            logger.error(f"创建拓扑失败: {e}")
            return False
        
        # 启动Mininet网络
        self.mininet.start()
        
        # 连接Ryu控制器
        ryu_url = "http://localhost:8080"
        self.ryu = RealRyuInterface(controller_url=ryu_url)
        if not self.ryu.connect():
            logger.error("无法连接到Ryu控制器")
            return False
        
        logger.info("测试环境设置完成")
        return True
    
    def teardown_environment(self):
        """清理测试环境"""
        logger.info("清理测试环境...")
        
        if self.mininet:
            self.mininet.stop()
        
        self.stop_ryu_controller()
        
        logger.info("测试环境清理完成")
    
    def run_test_scenario(self, scenario_name: str, test_func):
        """运行测试场景"""
        logger.info("\n" + "=" * 60)
        logger.info(f"运行测试场景: {scenario_name}")
        logger.info("=" * 60)
        
        try:
            result = test_func()
            status = "✓ 通过" if result else "✗ 失败"
            logger.info(f"\n场景 {scenario_name}: {status}")
            return result
        except Exception as e:
            logger.error(f"测试场景 {scenario_name} 执行失败: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def run_workflow(self):
        """运行完整测试工作流"""
        logger.info("=" * 60)
        logger.info("开始Mininet测试工作流")
        logger.info("=" * 60)
        
        if not self.setup_environment():
            logger.error("测试环境设置失败，退出")
            return False
        
        results = {}
        
        try:
            # 创建测试实例
            test = MininetIntegrationTest(use_mock=False)
            test.mininet = self.mininet
            test.ryu = self.ryu
            test.topology_builder = self.topology_builder
            test.workflow = test.workflow  # 使用已有的工作流实例
            
            # 运行测试场景
            results["意图翻译"] = self.run_test_scenario(
                "意图翻译",
                test.test_intent_translation
            )
            
            results["冲突检测"] = self.run_test_scenario(
                "冲突检测",
                test.test_conflict_detection
            )
            
            results["策略下发"] = self.run_test_scenario(
                "策略下发",
                test.test_policy_deployment
            )
            
            results["端到端测试"] = self.run_test_scenario(
                "端到端测试",
                test.test_end_to_end
            )
            
            results["流量验证"] = self.run_test_scenario(
                "流量验证",
                test.test_traffic_verification
            )
            
        finally:
            self.teardown_environment()
        
        # 汇总结果
        logger.info("\n" + "=" * 60)
        logger.info("测试工作流结果汇总")
        logger.info("=" * 60)
        
        passed = sum(1 for v in results.values() if v)
        total = len(results)
        
        for scenario_name, result in results.items():
            status = "✓ 通过" if result else "✗ 失败"
            logger.info(f"{scenario_name}: {status}")
        
        logger.info(f"\n总计: {passed}/{total} 个场景通过")
        
        return passed == total


def main():
    """主函数"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Mininet测试工作流")
    parser.add_argument(
        "--topology",
        type=str,
        help="拓扑配置文件路径（默认: tests/topologies/simple_topology.json）"
    )
    
    args = parser.parse_args()
    
    workflow = MininetTestWorkflow(topology_file=args.topology)
    success = workflow.run_workflow()
    
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
