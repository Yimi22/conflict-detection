"""
Ryu SDN控制器接口：用于与SDN控制器通信。

支持Mock和真实Ryu控制器两种模式。
"""
from typing import List, Dict, Optional
from abc import ABC, abstractmethod
import requests
import logging


class RyuInterface(ABC):
    """
    Ryu SDN控制器接口。
    
    用于与Ryu控制器通信，下发流表规则，查询网络状态。
    """
    
    def __init__(self, controller_url: str = "http://localhost:8080", config: dict = None):
        """
        初始化Ryu接口。
        
        Args:
            controller_url: 控制器URL
            config: 配置字典
        """
        self.controller_url = controller_url
        self.config = config or {}
        self.is_connected = False
    
    @abstractmethod
    def connect(self) -> bool:
        """
        连接到Ryu控制器。
        
        Returns:
            是否连接成功
        """
        pass
    
    @abstractmethod
    def install_flow_entry(self, flow_entry: dict) -> bool:
        """
        安装流表项。
        
        Args:
            flow_entry: 流表项配置
                {
                    "dpid": "1",
                    "match": {...},
                    "actions": [...],
                    "priority": 100
                }
            
        Returns:
            是否成功安装
        """
        pass
    
    @abstractmethod
    def remove_flow_entry(self, flow_entry_id: str) -> bool:
        """
        移除流表项。
        
        Args:
            flow_entry_id: 流表项ID
            
        Returns:
            是否成功移除
        """
        pass
    
    @abstractmethod
    def get_network_stats(self) -> Dict:
        """
        获取网络统计信息。
        
        Returns:
            网络统计信息字典
        """
        pass
    
    @abstractmethod
    def get_switch_info(self, switch_id: str) -> Optional[Dict]:
        """
        获取交换机信息。
        
        Args:
            switch_id: 交换机ID
            
        Returns:
            交换机信息字典，如果不存在则返回None
        """
        pass


class RealRyuInterface(RyuInterface):
    """
    真实Ryu控制器接口。
    
    通过REST API连接到真实的Ryu控制器。
    """
    
    def __init__(self, controller_url: str = "http://localhost:8080", config: dict = None):
        super().__init__(controller_url, config)
        self.logger = logging.getLogger(__name__)
        self.timeout = config.get("timeout", 10) if config else 10
    
    def connect(self) -> bool:
        """连接到Ryu控制器"""
        try:
            # 尝试获取交换机列表来验证连接
            response = requests.get(
                f"{self.controller_url}/stats/switches",
                timeout=self.timeout
            )
            if response.status_code == 200:
                self.is_connected = True
                self.logger.info(f"成功连接到Ryu控制器: {self.controller_url}")
                return True
            else:
                self.logger.error(f"连接失败: HTTP {response.status_code}")
                return False
        except requests.exceptions.RequestException as e:
            self.logger.error(f"连接Ryu控制器失败: {e}")
            return False
    
    def install_flow_entry(self, flow_entry: dict) -> bool:
        """安装流表项到Ryu控制器"""
        if not self.is_connected:
            if not self.connect():
                return False
        
        try:
            # Ryu REST API格式
            dpid = flow_entry.get("dpid")
            if not dpid:
                self.logger.error("流表项缺少dpid字段")
                return False
            
            # 构建Ryu API请求格式
            ryu_flow = {
                "dpid": int(dpid) if isinstance(dpid, str) else dpid,
                "priority": flow_entry.get("priority", 100),
                "match": self._convert_match(flow_entry.get("match", {})),
                "actions": self._convert_actions(flow_entry.get("actions", [])),
            }
            
            # 添加cookie和idle_timeout（可选）
            if "cookie" in flow_entry:
                ryu_flow["cookie"] = flow_entry["cookie"]
            if "idle_timeout" in flow_entry:
                ryu_flow["idle_timeout"] = flow_entry["idle_timeout"]
            
            response = requests.post(
                f"{self.controller_url}/stats/flowentry/add",
                json=ryu_flow,
                timeout=self.timeout
            )
            
            if response.status_code == 200:
                self.logger.info(f"成功安装流表项到交换机 {dpid}")
                return True
            else:
                self.logger.error(f"安装流表项失败: HTTP {response.status_code}, {response.text}")
                return False
                
        except requests.exceptions.RequestException as e:
            self.logger.error(f"安装流表项时出错: {e}")
            return False
    
    def remove_flow_entry(self, flow_entry_id: str) -> bool:
        """移除流表项（需要提供完整的流表项信息）"""
        # Ryu需要完整的流表项信息来删除
        # 这里简化处理，实际应该存储流表项信息
        self.logger.warning("remove_flow_entry需要完整的流表项信息，当前未实现")
        return False
    
    def remove_flow_entry_by_match(self, dpid: int, match: dict, priority: int = None) -> bool:
        """根据匹配条件删除流表项"""
        if not self.is_connected:
            if not self.connect():
                return False
        
        try:
            ryu_flow = {
                "dpid": dpid,
                "match": self._convert_match(match),
            }
            if priority is not None:
                ryu_flow["priority"] = priority
            
            response = requests.post(
                f"{self.controller_url}/stats/flowentry/delete_strict",
                json=ryu_flow,
                timeout=self.timeout
            )
            
            if response.status_code == 200:
                self.logger.info(f"成功删除流表项")
                return True
            else:
                self.logger.error(f"删除流表项失败: HTTP {response.status_code}")
                return False
                
        except requests.exceptions.RequestException as e:
            self.logger.error(f"删除流表项时出错: {e}")
            return False
    
    def get_network_stats(self) -> Dict:
        """获取网络统计信息"""
        if not self.is_connected:
            if not self.connect():
                return {}
        
        try:
            # 获取交换机列表
            switches_response = requests.get(
                f"{self.controller_url}/stats/switches",
                timeout=self.timeout
            )
            
            switches = switches_response.json() if switches_response.status_code == 200 else []
            
            # 获取每个交换机的流表统计
            total_flows = 0
            for dpid in switches:
                flows_response = requests.get(
                    f"{self.controller_url}/stats/flow/{dpid}",
                    timeout=self.timeout
                )
                if flows_response.status_code == 200:
                    flows = flows_response.json().get(str(dpid), [])
                    total_flows += len(flows)
            
            return {
                "total_flows": total_flows,
                "active_switches": len(switches),
                "switches": switches,
            }
        except requests.exceptions.RequestException as e:
            self.logger.error(f"获取网络统计失败: {e}")
            return {}
    
    def get_switch_info(self, switch_id: str) -> Optional[Dict]:
        """获取交换机信息"""
        if not self.is_connected:
            if not self.connect():
                return None
        
        try:
            dpid = int(switch_id) if isinstance(switch_id, str) else switch_id
            
            # 获取流表
            flows_response = requests.get(
                f"{self.controller_url}/stats/flow/{dpid}",
                timeout=self.timeout
            )
            flows = flows_response.json().get(str(dpid), []) if flows_response.status_code == 200 else []
            
            # 获取端口信息
            ports_response = requests.get(
                f"{self.controller_url}/stats/port/{dpid}",
                timeout=self.timeout
            )
            ports = ports_response.json().get(str(dpid), []) if ports_response.status_code == 200 else []
            
            return {
                "id": switch_id,
                "dpid": dpid,
                "flows": flows,
                "ports": ports,
            }
        except requests.exceptions.RequestException as e:
            self.logger.error(f"获取交换机信息失败: {e}")
            return None
    
    def _convert_match(self, match: dict) -> dict:
        """将通用匹配条件转换为Ryu格式"""
        ryu_match = {}
        
        # IP地址
        if "ipv4_src" in match:
            ryu_match["ipv4_src"] = match["ipv4_src"]
        if "ipv4_dst" in match:
            ryu_match["ipv4_dst"] = match["ipv4_dst"]
        
        # 端口
        if "tcp_src" in match:
            ryu_match["tcp_src"] = match["tcp_src"]
        if "tcp_dst" in match:
            ryu_match["tcp_dst"] = match["tcp_dst"]
        if "udp_src" in match:
            ryu_match["udp_src"] = match["udp_src"]
        if "udp_dst" in match:
            ryu_match["udp_dst"] = match["udp_dst"]
        
        # 协议
        if "ip_proto" in match:
            ryu_match["ip_proto"] = match["ip_proto"]
        if "eth_type" in match:
            ryu_match["eth_type"] = match["eth_type"]
        
        return ryu_match
    
    def _convert_actions(self, actions: List) -> List:
        """将通用动作转换为Ryu格式"""
        ryu_actions = []
        
        for action in actions:
            if isinstance(action, str):
                # 字符串格式：如 "OUTPUT:normal" 或 "OUTPUT:2"
                if action.startswith("OUTPUT:"):
                    port = action.split(":")[1]
                    if port == "normal":
                        ryu_actions.append({"type": "OUTPUT", "port": "NORMAL"})
                    else:
                        ryu_actions.append({"type": "OUTPUT", "port": int(port)})
            elif isinstance(action, dict):
                # 字典格式：直接使用
                ryu_actions.append(action)
        
        return ryu_actions


class MockRyuInterface(RyuInterface):
    """
    Mock版本的Ryu接口。
    
    用于测试和开发，不连接真实的Ryu控制器。
    """
    
    def __init__(self, controller_url: str = "http://localhost:8080", config: dict = None):
        super().__init__(controller_url, config)
        self.flow_entries: Dict[str, dict] = {}
        self.switch_info: Dict[str, dict] = {}
        self.network_stats: Dict = {}
        self.logger = logging.getLogger(__name__)
    
    def connect(self) -> bool:
        """连接Mock控制器"""
        self.is_connected = True
        self.logger.info(f"[MockRyu] 连接到控制器: {self.controller_url}")
        return True
    
    def install_flow_entry(self, flow_entry: dict) -> bool:
        """安装Mock流表项"""
        entry_id = flow_entry.get("id", f"flow_{len(self.flow_entries)}")
        self.flow_entries[entry_id] = flow_entry
        self.logger.info(f"[MockRyu] 安装流表项 {entry_id}: {flow_entry}")
        return True
    
    def remove_flow_entry(self, flow_entry_id: str) -> bool:
        """移除Mock流表项"""
        if flow_entry_id in self.flow_entries:
            del self.flow_entries[flow_entry_id]
            self.logger.info(f"[MockRyu] 移除流表项 {flow_entry_id}")
            return True
        return False
    
    def get_network_stats(self) -> Dict:
        """获取Mock网络统计"""
        return {
            "total_flows": len(self.flow_entries),
            "active_switches": len(self.switch_info),
            "timestamp": "2024-01-01T00:00:00",
        }
    
    def get_switch_info(self, switch_id: str) -> Optional[Dict]:
        """获取Mock交换机信息"""
        return self.switch_info.get(switch_id, {
            "id": switch_id,
            "ports": [],
            "flows": [],
        })

