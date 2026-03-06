#!/usr/bin/env python
"""
运行仿真测试脚本

使用方法:
    python scripts/run_simulation_test.py [--mock] [--real]
"""
import sys
from pathlib import Path

# 添加项目根目录到路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from tests.mininet_test_workflow import MininetTestWorkflow

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="运行Mininet仿真测试")
    parser.add_argument(
        "--mock",
        action="store_true",
        help="使用Mock接口（不需要真实Mininet/Ryu）"
    )
    parser.add_argument(
        "--real",
        action="store_true",
        help="使用真实Mininet和Ryu（需要先启动）"
    )
    parser.add_argument(
        "--topology",
        type=str,
        help="拓扑配置文件路径"
    )
    
    args = parser.parse_args()
    
    if args.mock:
        # 使用Mock接口
        from tests.mininet_integration_test import MininetIntegrationTest
        test = MininetIntegrationTest(use_mock=True)
        success = test.run_all_tests()
    else:
        # 使用真实Mininet/Ryu
        workflow = MininetTestWorkflow(topology_file=args.topology)
        success = workflow.run_workflow()
    
    sys.exit(0 if success else 1)
