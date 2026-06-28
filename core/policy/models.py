"""
Policy Intermediate Representation (IR) Models.

定义了网络策略的中间表示形式，用于策略分析、冲突检测和修复。
"""
import ipaddress
from datetime import datetime
from enum import Enum
from typing import Dict, Set, Optional, Any
from pydantic import BaseModel, Field, field_validator


class Action(str, Enum):
    """策略动作类型枚举"""
    ALLOW = "ALLOW"      # 允许流量通过
    DENY = "DENY"        # 拒绝流量
    QOS = "QOS"          # 服务质量控制
    REDIRECT = "REDIRECT"  # 重定向流量
    MIRROR = "MIRROR"    # 镜像流量
    LOG = "LOG"          # 记录日志


class MatchPredicate(BaseModel):
    """
    匹配谓词：用于描述流量特征的条件集合。
    
    支持多维度匹配：
    - src_ip, dst_ip: IP地址范围（CIDR格式）
    - src_port, dst_port: 端口范围
    - protocol: 协议类型（TCP/UDP/ICMP等）
    - dscp: 差分服务代码点
    - vlan_id: VLAN标识
    """
    src_ip: Optional[str] = Field(default=None, description="源IP地址（CIDR格式）")
    dst_ip: Optional[str] = Field(default=None, description="目标IP地址（CIDR格式）")
    src_port: Optional[tuple[int, int]] = Field(default=None, description="源端口范围 (min, max)")
    dst_port: Optional[tuple[int, int]] = Field(default=None, description="目标端口范围 (min, max)")
    protocol: Optional[str] = Field(default=None, description="协议类型（TCP/UDP/ICMP等）")
    dscp: Optional[int] = Field(default=None, description="差分服务代码点")
    vlan_id: Optional[int] = Field(default=None, description="VLAN标识")
    
    def overlaps(self, other: "MatchPredicate") -> bool:
        """检查两个匹配谓词是否可能匹配到同一类流量（预筛选用）。"""
        if self.protocol and other.protocol and self.protocol.upper() != other.protocol.upper():
            return False

        def _ip_overlap(a: Optional[str], b: Optional[str]) -> bool:
            if not a or not b:
                return True
            try:
                return ipaddress.ip_network(a, strict=False).overlaps(
                    ipaddress.ip_network(b, strict=False)
                )
            except Exception:
                return a == b

        if not _ip_overlap(self.src_ip, other.src_ip) or not _ip_overlap(self.dst_ip, other.dst_ip):
            return False

        def _port_overlap(
            p1: Optional[tuple], p2: Optional[tuple]
        ) -> bool:
            if not p1 or not p2:
                return True
            a1, a2 = p1[0], p1[1]
            b1, b2 = p2[0], p2[1]
            return max(a1, b1) <= min(a2, b2)

        if not _port_overlap(self.src_port, other.src_port):
            return False
        if not _port_overlap(self.dst_port, other.dst_port):
            return False

        if self.vlan_id is not None and other.vlan_id is not None and self.vlan_id != other.vlan_id:
            return False
        if self.dscp is not None and other.dscp is not None and self.dscp != other.dscp:
            return False
        return True


class TimeWindow(BaseModel):
    """时间窗口：定义策略生效的时间范围"""
    start_time: datetime = Field(description="开始时间")
    end_time: datetime = Field(description="结束时间")
    
    @field_validator("end_time")
    @classmethod
    def validate_time_range(cls, v: datetime, info) -> datetime:
        """验证结束时间必须晚于开始时间"""
        if "start_time" in info.data and v <= info.data["start_time"]:
            raise ValueError("结束时间必须晚于开始时间")
        return v
    
    def overlaps(self, other: "TimeWindow") -> bool:
        """检查两个时间窗口是否重叠"""
        return not (self.end_time <= other.start_time or other.end_time <= self.start_time)


class Policy(BaseModel):
    """
    网络策略的中间表示（IR）。
    
    包含6个核心字段（语义严格定义）：
    1. match: 流量匹配条件（匹配谓词的集合）
    2. action: 策略动作（允许/拒绝/QoS等）
    3. scope: 作用域（节点/链路集合）
    4. time_window: 时间窗口（生效时间段）
    5. priority: 优先级（整数，数值越大优先级越高）
    6. resource_constraints: 资源约束（带宽/队列限制等）
    """
    # 1. Match: 流量匹配条件
    match: MatchPredicate = Field(description="流量匹配谓词")
    
    # 2. Action: 策略动作
    action: Action = Field(description="策略动作类型")
    
    # 3. Scope: 作用域（节点/链路集合）
    scope: Set[str] = Field(
        default_factory=set,
        description="作用域：策略应用的网络节点或链路集合（如交换机ID、端口ID等）"
    )
    
    # 4. Time Window: 时间窗口
    time_window: Optional[TimeWindow] = Field(
        default=None,
        description="时间窗口：策略生效的时间范围。None表示永久生效"
    )
    
    # 5. Priority: 优先级
    priority: int = Field(
        default=100,
        ge=0,
        le=1000,
        description="策略优先级：数值越大优先级越高（范围：0-1000）"
    )
    
    # 6. Resource Constraints: 资源约束
    resource_constraints: Dict[str, Any] = Field(
        default_factory=dict,
        description="资源约束字典，例如：{'bandwidth_mbps': 100, 'queue_size': 1000, 'latency_ms': 50}"
    )
    
    # 元数据：意图层与策略层关联
    intent_id: Optional[str] = Field(
        default=None,
        description="所属意图实例 ID；同一 intent 翻译出的多条策略共享同一 intent_id，供意图层聚合与部署决策",
    )
    policy_id: Optional[str] = Field(
        default=None,
        description="策略在所属意图下的唯一标识；冲突检测与报告以策略为单位引用 policy_id",
    )
    description: Optional[str] = Field(default=None, description="策略描述")
    created_at: Optional[datetime] = Field(default_factory=datetime.now, description="创建时间")
    
    def overlaps_with(self, other: "Policy") -> bool:
        """
        检查两个策略是否在匹配条件、作用域和时间窗口上存在重叠。
        
        返回True表示两个策略可能应用到相同的流量上。
        """
        # 检查匹配条件重叠
        if not self.match.overlaps(other.match):
            return False
        
        # 检查作用域重叠
        if self.scope and other.scope and not (self.scope & other.scope):
            return False
        
        # 检查时间窗口重叠
        if self.time_window and other.time_window:
            if not self.time_window.overlaps(other.time_window):
                return False
        elif self.time_window or other.time_window:
            # 如果只有一个策略有时间窗口限制，则可能存在重叠
            pass
        
        return True

