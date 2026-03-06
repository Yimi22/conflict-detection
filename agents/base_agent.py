"""Base agent class for all agents."""

from abc import ABC, abstractmethod
from typing import Any, Dict


class BaseAgent(ABC):
    """所有代理的基类"""
    
    def __init__(self, name: str, config: Dict[str, Any] = None):
        """
        初始化代理。
        
        Args:
            name: 代理名称
            config: 配置字典
        """
        self.name = name
        self.config = config or {}
    
    @abstractmethod
    def execute(self, *args, **kwargs) -> Any:
        """执行代理的主要功能。子类必须实现此方法。"""
        pass

