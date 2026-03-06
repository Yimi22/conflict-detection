"""
冲突检测代理：封装冲突检测引擎。

将ConflictDetector封装为Agent接口，便于在Agent工作流中使用。
"""
from typing import List

from core.detection.engine import ConflictDetector, ConflictReport
from core.policy.models import Policy
from agents.base_agent import BaseAgent


class ConflictDetectionAgent(BaseAgent):
    """
    冲突检测代理。
    
    封装ConflictDetector，提供Agent接口。
    """
    
    def __init__(self, config: dict = None):
        super().__init__("ConflictDetectionAgent", config)
        
        strict_mode = self.config.get("strict_mode", True)
        self.detector = ConflictDetector(strict_mode=strict_mode)
    
    def execute(self, policies: List[Policy]) -> List[ConflictReport]:
        """
        执行冲突检测。
        
        Args:
            policies: 策略列表
            
        Returns:
            冲突报告列表
        """
        return self.detector.detect(policies)
    
    def verify_fix(self, policies: List[Policy]) -> tuple[bool, List[ConflictReport]]:
        """
        验证修复后的策略是否还有冲突。
        
        Args:
            policies: 修复后的策略列表
            
        Returns:
            (是否无冲突, 冲突报告列表)
        """
        conflicts = self.detector.detect(policies)
        return len(conflicts) == 0, conflicts

