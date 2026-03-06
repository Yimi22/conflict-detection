"""
监控代理：从网络获取实时状态。

接口用于获取网络状态（延迟、带宽使用率等），供冲突检测和修复使用。
"""
from typing import Dict, List, Optional
from dataclasses import dataclass

from agents.base_agent import BaseAgent


@dataclass
class NetworkState:
    """网络状态数据类"""
    node_id: str
    latency_ms: Optional[float] = None  # 延迟（毫秒）
    bandwidth_usage_mbps: Optional[float] = None  # 带宽使用率（Mbps）
    bandwidth_capacity_mbps: Optional[float] = None  # 带宽容量（Mbps）
    queue_utilization: Optional[float] = None  # 队列利用率（0-1）
    packet_loss_rate: Optional[float] = None  # 丢包率（0-1）
    
    @property
    def available_bandwidth_mbps(self) -> Optional[float]:
        """可用带宽"""
        if self.bandwidth_capacity_mbps is not None and self.bandwidth_usage_mbps is not None:
            return max(0, self.bandwidth_capacity_mbps - self.bandwidth_usage_mbps)
        return None


class MonitoringAgent(BaseAgent):
    """
    监控代理。
    
    从SDN控制器（如Ryu）或Mininet获取网络状态。
    当前实现为Mock版本，后续可以连接真实的SDN控制器。
    """
    
    def __init__(self, config: dict = None):
        super().__init__("MonitoringAgent", config)
        
        # Mock数据存储
        self.mock_states: Dict[str, NetworkState] = {}
        
        # 初始化Mock数据
        self._initialize_mock_data()
    
    def _initialize_mock_data(self):
        """初始化Mock网络状态数据"""
        # 模拟一些网络节点的状态
        self.mock_states = {
            "switch_1": NetworkState(
                node_id="switch_1",
                latency_ms=5.0,
                bandwidth_usage_mbps=200.0,
                bandwidth_capacity_mbps=1000.0,
                queue_utilization=0.3,
                packet_loss_rate=0.001,
            ),
            "switch_2": NetworkState(
                node_id="switch_2",
                latency_ms=8.0,
                bandwidth_usage_mbps=150.0,
                bandwidth_capacity_mbps=1000.0,
                queue_utilization=0.25,
                packet_loss_rate=0.0005,
            ),
            "link_1_2": NetworkState(
                node_id="link_1_2",
                latency_ms=2.0,
                bandwidth_usage_mbps=100.0,
                bandwidth_capacity_mbps=1000.0,
                queue_utilization=0.2,
                packet_loss_rate=0.0001,
            ),
        }
    
    def execute(self, scope: Optional[List[str]] = None) -> Dict[str, NetworkState]:
        """
        获取网络状态。
        
        Args:
            scope: 要查询的节点/链路ID列表。如果为None，返回所有状态
            
        Returns:
            节点ID到网络状态的映射
        """
        if scope is None:
            return self.mock_states.copy()
        
        # 过滤指定作用域
        return {node_id: state for node_id, state in self.mock_states.items() if node_id in scope}
    
    def get_state(self, node_id: str) -> Optional[NetworkState]:
        """
        获取单个节点的网络状态。
        
        Args:
            node_id: 节点ID
            
        Returns:
            网络状态，如果节点不存在则返回None
        """
        return self.mock_states.get(node_id)
    
    def get_capacity(self, scope: List[str], resource_type: str = "bandwidth_mbps") -> Optional[float]:
        """
        获取作用域的资源容量。
        
        Args:
            scope: 作用域（节点/链路列表）
            resource_type: 资源类型（如 "bandwidth_mbps", "queue_size"）
            
        Returns:
            总容量，如果无法获取则返回None
        """
        total_capacity = 0.0
        found = False
        
        for node_id in scope:
            state = self.mock_states.get(node_id)
            if state:
                if resource_type == "bandwidth_mbps" and state.bandwidth_capacity_mbps:
                    total_capacity += state.bandwidth_capacity_mbps
                    found = True
                elif resource_type == "queue_size" and state.queue_utilization is not None:
                    # TODO: 从实际状态计算队列大小
                    # 暂时使用估算值
                    total_capacity += 10000  # 假设每个节点有10000的队列容量
                    found = True
        
        return total_capacity if found else None
    
    def update_mock_state(self, node_id: str, state: NetworkState):
        """
        更新Mock状态（用于测试）。
        
        TODO: 在实际实现中，此方法应该从SDN控制器获取实时数据
        """
        self.mock_states[node_id] = state
    
    def connect_to_sdn_controller(self, controller_url: str):
        """
        连接到SDN控制器（如Ryu）。
        
        TODO: 实现与SDN控制器的连接
        - 使用REST API或消息队列
        - 定期轮询或订阅事件
        """
        pass

