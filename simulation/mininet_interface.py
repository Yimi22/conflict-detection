"""
Mininet接口：用于网络模拟。

支持Mock和真实Mininet两种模式。
"""
from typing import List, Dict, Optional
from abc import ABC, abstractmethod
import logging
import subprocess
import time


class MininetInterface(ABC):
    """
    Mininet网络模拟接口。
    
    用于创建和管理虚拟网络拓扑，执行策略。
    """
    
    def __init__(self, config: dict = None):
        """
        初始化Mininet接口。
        
        Args:
            config: 配置字典
        """
        self.config = config or {}
        self.is_running = False
    
    @abstractmethod
    def create_topology(self, topology_config: dict):
        """
        创建网络拓扑。
        
        Args:
            topology_config: 拓扑配置字典
                {
                    "switches": ["s1", "s2"],
                    "hosts": ["h1", "h2"],
                    "links": [("s1", "s2"), ("s1", "h1")]
                }
        """
        pass
    
    @abstractmethod
    def apply_policy(self, policy_id: str, policy_config: dict) -> bool:
        """
        在网络中应用策略。
        
        Args:
            policy_id: 策略ID
            policy_config: 策略配置
            
        Returns:
            是否成功应用
        """
        pass
    
    @abstractmethod
    def remove_policy(self, policy_id: str) -> bool:
        """
        移除策略。
        
        Args:
            policy_id: 策略ID
            
        Returns:
            是否成功移除
        """
        pass
    
    @abstractmethod
    def start(self):
        """启动Mininet网络"""
        pass
    
    @abstractmethod
    def stop(self):
        """停止Mininet网络"""
        pass
    
    def get_topology(self) -> Dict:
        """获取当前网络拓扑"""
        # TODO: 实现拓扑查询
        return {}
    
    @abstractmethod
    def run_command(self, command: str) -> tuple[bool, str]:
        """
        在Mininet网络中执行命令。
        
        Args:
            command: 要执行的命令（如 "h1 ping -c 3 h2"）
            
        Returns:
            (是否成功, 输出结果)
        """
        pass


class RealMininetInterface(MininetInterface):
    """
    真实Mininet接口。
    
    通过Python API或SSH连接到真实的Mininet。
    """
    
    def __init__(self, config: dict = None):
        super().__init__(config)
        self.logger = logging.getLogger(__name__)
        self.net = None  # Mininet网络对象
        self.connection_type = config.get("connection_type", "python_api") if config else "python_api"
        self.ssh_host = config.get("ssh_host", "localhost") if config else "localhost"
        self.ssh_port = config.get("ssh_port", 22) if config else 22
        self.ssh_user = config.get("ssh_user", "mininet") if config else "mininet"
        self.ssh_password = config.get("ssh_password", "") if config else ""
    
    def create_topology(self, topology_config: dict):
        """创建Mininet拓扑"""
        if self.connection_type == "python_api":
            self._create_topology_python_api(topology_config)
        else:
            self.logger.warning("SSH连接方式暂未实现")
    
    def _create_topology_python_api(self, topology_config: dict):
        """使用Python API创建拓扑"""
        try:
            from mininet.net import Mininet
            from mininet.node import Controller, OVSSwitch
            from mininet.link import TCLink
            
            self.net = Mininet(controller=Controller, switch=OVSSwitch, link=TCLink)
            
            # 添加控制器
            c0 = self.net.addController('c0')
            
            # 添加交换机
            switches = {}
            for switch_config in topology_config.get("switches", []):
                switch_id = switch_config.get("id")
                switches[switch_id] = self.net.addSwitch(switch_id)
            
            # 添加主机
            hosts = {}
            for host_config in topology_config.get("hosts", []):
                host_id = host_config.get("id")
                ip = host_config.get("ip", "")
                hosts[host_id] = self.net.addHost(host_id, ip=ip)
            
            # 添加链路
            for link_config in topology_config.get("links", []):
                from_switch = link_config.get("from")
                to_switch = link_config.get("to")
                if from_switch in switches and to_switch in switches:
                    # 配置链路参数
                    link_params = {}
                    if "bandwidth" in link_config:
                        # 转换带宽（如 "100Mbps" -> 100）
                        bw_str = link_config["bandwidth"]
                        if "Mbps" in bw_str:
                            link_params["bw"] = int(bw_str.replace("Mbps", ""))
                    if "delay" in link_config:
                        link_params["delay"] = link_config["delay"]
                    if "loss" in link_config:
                        link_params["loss"] = link_config["loss"]
                    
                    self.net.addLink(switches[from_switch], switches[to_switch], **link_params)
            
            # 添加主机到交换机的链路
            for host_config in topology_config.get("hosts", []):
                host_id = host_config.get("id")
                switch_id = host_config.get("switch")
                if host_id in hosts and switch_id in switches:
                    self.net.addLink(hosts[host_id], switches[switch_id])
            
            self.topology = topology_config
            self.logger.info("Mininet拓扑创建成功")
            
        except ImportError:
            self.logger.error("Mininet未安装，无法使用Python API模式")
            raise
        except Exception as e:
            self.logger.error(f"创建Mininet拓扑失败: {e}")
            raise
    
    def apply_policy(self, policy_id: str, policy_config: dict) -> bool:
        """应用策略（通过Ryu控制器）"""
        # Mininet接口主要负责拓扑管理，策略应用通过Ryu接口
        self.logger.info(f"策略 {policy_id} 需要通过Ryu接口应用")
        return True
    
    def remove_policy(self, policy_id: str) -> bool:
        """移除策略（通过Ryu控制器）"""
        self.logger.info(f"策略 {policy_id} 需要通过Ryu接口移除")
        return True
    
    def start(self):
        """启动Mininet网络"""
        if self.net:
            self.net.start()
            self.is_running = True
            self.logger.info("Mininet网络已启动")
            # 等待网络稳定
            time.sleep(2)
        else:
            self.logger.error("网络未创建，无法启动")
    
    def stop(self):
        """停止Mininet网络"""
        if self.net:
            self.net.stop()
            self.is_running = False
            self.logger.info("Mininet网络已停止")
    
    def run_command(self, command: str) -> tuple[bool, str]:
        """在Mininet网络中执行命令"""
        if not self.net or not self.is_running:
            return False, "网络未运行"
        
        try:
            # 解析命令：格式如 "h1 ping -c 3 h2"
            parts = command.split()
            if len(parts) < 2:
                return False, "命令格式错误"
            
            host_id = parts[0]
            cmd = " ".join(parts[1:])
            
            # 获取主机对象
            host = self.net.get(host_id)
            if not host:
                return False, f"主机 {host_id} 不存在"
            
            # 执行命令
            result = host.cmd(cmd)
            return True, result
            
        except Exception as e:
            self.logger.error(f"执行命令失败: {e}")
            return False, str(e)
    
    def get_topology(self) -> Dict:
        """获取当前拓扑"""
        return self.topology.copy() if hasattr(self, 'topology') else {}


class MockMininetInterface(MininetInterface):
    """
    Mock版本的Mininet接口。
    
    用于测试和开发，不连接真实的Mininet。
    """
    
    def __init__(self, config: dict = None):
        super().__init__(config)
        self.topology: Dict = {}
        self.applied_policies: Dict[str, dict] = {}
        self.logger = logging.getLogger(__name__)
    
    def create_topology(self, topology_config: dict):
        """创建Mock拓扑"""
        self.topology = topology_config
        self.logger.info(f"[MockMininet] 创建拓扑: {topology_config}")
    
    def apply_policy(self, policy_id: str, policy_config: dict) -> bool:
        """应用Mock策略"""
        self.applied_policies[policy_id] = policy_config
        self.logger.info(f"[MockMininet] 应用策略 {policy_id}: {policy_config}")
        return True
    
    def remove_policy(self, policy_id: str) -> bool:
        """移除Mock策略"""
        if policy_id in self.applied_policies:
            del self.applied_policies[policy_id]
            self.logger.info(f"[MockMininet] 移除策略 {policy_id}")
            return True
        return False
    
    def start(self):
        """启动Mock网络"""
        self.is_running = True
        self.logger.info("[MockMininet] 网络已启动")
    
    def stop(self):
        """停止Mock网络"""
        self.is_running = False
        self.applied_policies.clear()
        self.logger.info("[MockMininet] 网络已停止")
    
    def run_command(self, command: str) -> tuple[bool, str]:
        """执行Mock命令"""
        self.logger.info(f"[MockMininet] 执行命令: {command}")
        return True, f"[Mock] 命令执行成功: {command}"
    
    def get_topology(self) -> Dict:
        """获取Mock拓扑"""
        return self.topology.copy()

