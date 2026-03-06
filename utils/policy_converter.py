"""
策略转换工具：将Policy对象转换为各种格式。

用于与SDN控制器、网络模拟器等系统集成。
"""
from typing import Dict, Any, List
from core.policy.models import Policy, Action


def policy_to_flow_entry(policy: Policy, switch_id: str = None) -> Dict[str, Any]:
    """
    将Policy对象转换为OpenFlow流表项格式。
    
    Args:
        policy: 策略对象
        switch_id: 交换机ID（如果指定）
        
    Returns:
        OpenFlow流表项字典
    """
    flow_entry = {
        "match": {},
        "actions": [],
        "priority": policy.priority,
    }
    
    # 转换匹配条件
    match = policy.match
    if match.src_ip:
        flow_entry["match"]["ipv4_src"] = match.src_ip
    if match.dst_ip:
        flow_entry["match"]["ipv4_dst"] = match.dst_ip
    # 处理源端口
    if match.src_port:
        min_port, max_port = match.src_port
        if min_port == max_port:
            # 单个端口
            if match.protocol and match.protocol.upper() == "UDP":
                flow_entry["match"]["udp_src"] = min_port
            else:
                flow_entry["match"]["tcp_src"] = min_port
        else:
            # 端口范围：OpenFlow 1.3+支持，但需要设置mask
            # 简化处理：使用最小端口，实际部署时可能需要多个流表项
            if match.protocol and match.protocol.upper() == "UDP":
                flow_entry["match"]["udp_src"] = min_port
            else:
                flow_entry["match"]["tcp_src"] = min_port
            # 注意：OpenFlow的端口范围匹配需要mask，这里简化处理
    
    # 处理目标端口
    if match.dst_port:
        min_port, max_port = match.dst_port
        if min_port == max_port:
            # 单个端口
            if match.protocol and match.protocol.upper() == "UDP":
                flow_entry["match"]["udp_dst"] = min_port
            else:
                flow_entry["match"]["tcp_dst"] = min_port
        else:
            # 端口范围：简化处理
            if match.protocol and match.protocol.upper() == "UDP":
                flow_entry["match"]["udp_dst"] = min_port
            else:
                flow_entry["match"]["tcp_dst"] = min_port
    # 处理协议类型
    if match.protocol:
        flow_entry["match"]["eth_type"] = 0x0800  # IPv4
        protocol_upper = match.protocol.upper()
        if protocol_upper == "TCP":
            flow_entry["match"]["ip_proto"] = 6
        elif protocol_upper == "UDP":
            flow_entry["match"]["ip_proto"] = 17
        elif protocol_upper == "ICMP":
            flow_entry["match"]["ip_proto"] = 1
        # 其他协议可以继续扩展
    
    # 转换动作
    if policy.action == Action.ALLOW:
        flow_entry["actions"].append("OUTPUT:normal")
    elif policy.action == Action.DENY:
        flow_entry["actions"] = []  # 不输出，即丢弃
    elif policy.action == Action.QOS:
        # QoS动作：需要设置队列或meter
        # 简化处理：先允许通过，QoS配置需要额外的meter表项
        flow_entry["actions"].append("OUTPUT:normal")
        if "bandwidth_mbps" in policy.resource_constraints:
            # 注意：实际QoS需要配置meter表，这里先标记
            flow_entry["qos"] = {
                "bandwidth_mbps": policy.resource_constraints["bandwidth_mbps"]
            }
            # 可以添加meter_id，需要配合meter表使用
            # flow_entry["meter_id"] = meter_id
    
    if switch_id:
        # 转换switch_id为dpid（数字格式）
        if isinstance(switch_id, str):
            # 将 switch_1/s1 转为 dpid 数字（Ryu 需要整数）
            try:
                if switch_id.startswith("switch_"):
                    num_str = switch_id[7:]  # "switch_".__len__ == 7
                elif switch_id.startswith("s") and len(switch_id) > 1:
                    num_str = switch_id[1:]
                else:
                    num_str = switch_id
                flow_entry["dpid"] = int(num_str)
            except (ValueError, TypeError):
                flow_entry["dpid"] = 1  # 默认 Mininet 单交换机
        else:
            flow_entry["dpid"] = int(switch_id) if isinstance(switch_id, (int, float)) else 1
    
    return flow_entry


def validate_flow_entry(flow_entry: dict) -> tuple[bool, str]:
    """
    验证流表项格式是否正确。
    
    Args:
        flow_entry: 流表项字典
        
    Returns:
        (是否有效, 错误信息)
    """
    # 检查必要字段
    if "match" not in flow_entry:
        return False, "缺少match字段"
    
    if "actions" not in flow_entry:
        return False, "缺少actions字段"
    
    # 检查匹配条件是否为空
    if not flow_entry["match"]:
        return False, "match字段不能为空"
    
    # 检查优先级
    if "priority" in flow_entry:
        priority = flow_entry["priority"]
        if not isinstance(priority, int) or priority < 0 or priority > 65535:
            return False, f"优先级无效: {priority}，应在0-65535之间"
    
    return True, ""


def policies_to_ryu_config(policies: List[Policy]) -> List[Dict[str, Any]]:
    """
    将策略列表转换为Ryu配置格式。
    
    Args:
        policies: 策略列表
        
    Returns:
        Ryu流表项列表
    """
    flow_entries = []
    for policy in policies:
        # 为每个作用域中的节点生成流表项
        for scope_item in policy.scope:
            flow_entry = policy_to_flow_entry(policy, switch_id=scope_item)
            flow_entry["id"] = f"{policy.policy_id}_{scope_item}"
            flow_entries.append(flow_entry)
    
    return flow_entries

