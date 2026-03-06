"""
拓扑构建工具：用于创建和管理网络拓扑配置。
"""
import json
from typing import Dict, List, Optional
from pathlib import Path


class TopologyBuilder:
    """网络拓扑构建器"""
    
    def __init__(self, topology_config: Dict = None):
        """
        初始化拓扑构建器。
        
        Args:
            topology_config: 拓扑配置字典或JSON文件路径
        """
        if isinstance(topology_config, str):
            # 如果是文件路径，加载JSON
            with open(topology_config, 'r', encoding='utf-8') as f:
                self.config = json.load(f)
        elif isinstance(topology_config, dict):
            self.config = topology_config
        else:
            self.config = {}
    
    @classmethod
    def from_file(cls, file_path: str) -> "TopologyBuilder":
        """从JSON文件加载拓扑配置"""
        return cls(file_path)
    
    def get_switches(self) -> List[Dict]:
        """获取交换机列表"""
        return self.config.get("switches", [])
    
    def get_hosts(self) -> List[Dict]:
        """获取主机列表"""
        return self.config.get("hosts", [])
    
    def get_links(self) -> List[Dict]:
        """获取链路列表"""
        return self.config.get("links", [])
    
    def get_switch_by_id(self, switch_id: str) -> Optional[Dict]:
        """根据ID获取交换机信息"""
        for switch in self.get_switches():
            if switch.get("id") == switch_id:
                return switch
        return None
    
    def get_host_by_id(self, host_id: str) -> Optional[Dict]:
        """根据ID获取主机信息"""
        for host in self.get_hosts():
            if host.get("id") == host_id:
                return host
        return None
    
    def get_hosts_by_switch(self, switch_id: str) -> List[Dict]:
        """获取连接到指定交换机的所有主机"""
        return [host for host in self.get_hosts() if host.get("switch") == switch_id]
    
    def get_switch_dpid(self, switch_id: str) -> Optional[int]:
        """获取交换机的DPID（数字格式）"""
        switch = self.get_switch_by_id(switch_id)
        if switch:
            dpid = switch.get("dpid")
            if isinstance(dpid, str):
                # 如果是字符串，尝试转换为数字
                if dpid.startswith("s") or dpid.startswith("switch_"):
                    try:
                        return int(dpid.replace("s", "").replace("switch_", ""))
                    except ValueError:
                        pass
                try:
                    return int(dpid)
                except ValueError:
                    pass
            elif isinstance(dpid, int):
                return dpid
        return None
    
    def validate(self) -> tuple[bool, List[str]]:
        """
        验证拓扑配置的有效性。
        
        Returns:
            (是否有效, 错误列表)
        """
        errors = []
        
        # 检查必要字段
        if "switches" not in self.config:
            errors.append("缺少switches字段")
        if "hosts" not in self.config:
            errors.append("缺少hosts字段")
        
        # 检查交换机配置
        switches = self.get_switches()
        switch_ids = {s.get("id") for s in switches if s.get("id")}
        for switch in switches:
            if not switch.get("id"):
                errors.append("交换机缺少id字段")
            if not switch.get("dpid"):
                errors.append(f"交换机 {switch.get('id')} 缺少dpid字段")
        
        # 检查主机配置
        for host in self.get_hosts():
            if not host.get("id"):
                errors.append("主机缺少id字段")
            if not host.get("ip"):
                errors.append(f"主机 {host.get('id')} 缺少ip字段")
            if not host.get("switch"):
                errors.append(f"主机 {host.get('id')} 缺少switch字段")
            else:
                # 检查主机连接的交换机是否存在
                if host.get("switch") not in switch_ids:
                    errors.append(f"主机 {host.get('id')} 连接的交换机 {host.get('switch')} 不存在")
        
        # 检查链路配置
        for link in self.get_links():
            if not link.get("from") or not link.get("to"):
                errors.append("链路缺少from或to字段")
            else:
                if link.get("from") not in switch_ids:
                    errors.append(f"链路源交换机 {link.get('from')} 不存在")
                if link.get("to") not in switch_ids:
                    errors.append(f"链路目标交换机 {link.get('to')} 不存在")
        
        return len(errors) == 0, errors
    
    def to_mininet_script(self) -> str:
        """
        生成Mininet Python脚本。
        
        Returns:
            Mininet Python脚本代码
        """
        script_lines = [
            "#!/usr/bin/env python",
            "from mininet.net import Mininet",
            "from mininet.node import Controller, OVSSwitch",
            "from mininet.cli import CLI",
            "from mininet.log import setLogLevel",
            "",
            "def create_topology():",
            "    setLogLevel('info')",
            "    net = Mininet(controller=Controller, switch=OVSSwitch)",
            "",
            "    # 添加控制器",
            "    c0 = net.addController('c0')",
            "",
        ]
        
        # 添加交换机
        for switch in self.get_switches():
            switch_id = switch.get("id", "")
            script_lines.append(f"    {switch_id} = net.addSwitch('{switch_id}')")
        
        script_lines.append("")
        
        # 添加主机
        for host in self.get_hosts():
            host_id = host.get("id", "")
            ip = host.get("ip", "")
            script_lines.append(f"    {host_id} = net.addHost('{host_id}', ip='{ip}')")
        
        script_lines.append("")
        
        # 添加链路
        for link in self.get_links():
            from_switch = link.get("from", "")
            to_switch = link.get("to", "")
            script_lines.append(f"    net.addLink({from_switch}, {to_switch})")
        
        # 添加主机到交换机的链路
        for host in self.get_hosts():
            host_id = host.get("id", "")
            switch_id = host.get("switch", "")
            script_lines.append(f"    net.addLink({host_id}, {switch_id})")
        
        script_lines.extend([
            "",
            "    net.start()",
            "    CLI(net)",
            "    net.stop()",
            "",
            "if __name__ == '__main__':",
            "    create_topology()",
        ])
        
        return "\n".join(script_lines)
