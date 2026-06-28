"""
静态冲突检测引擎（两层结构）。

第一层：预筛选 —— 仅当 match、scope、time 上可能同时作用于同一类流量时，策略对进入第二层。
第二层：四类核心冲突 —— 行为、冗余、遮蔽、资源。
"""
from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Set, Tuple

from core.policy.models import Policy, Action, MatchPredicate, TimeWindow


class ConflictType(str, Enum):
    BEHAVIOR_CONFLICT = "BEHAVIOR_CONFLICT"  # 行为冲突：互斥动作
    REDUNDANCY_CONFLICT = "REDUNDANCY_CONFLICT"  # 冗余：相同/包含关系下的重复配置
    SHADOWING_CONFLICT = "SHADOWING_CONFLICT"  # 遮蔽：低优先级规则在效果上不可达
    RESOURCE_CONFLICT = "RESOURCE_CONFLICT"  # 资源：组合需求超容量


@dataclass
class ConflictReport:
    conflict_type: ConflictType
    policy_ids: List[str]
    severity: str = "MEDIUM"
    description: str = ""
    details: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        if self.details is None:
            self.details = {}


# ---------------------------------------------------------------------------
# 第一层：预筛选（可能冲突的策略对）
# ---------------------------------------------------------------------------

def prefilter_pair(p1: Policy, p2: Policy) -> bool:
    """
    判断策略对是否进入第二层检测。
    条件：匹配可能重叠、作用域相交、时间可重叠（与 Policy.overlaps_with 一致）。
    """
    return p1.overlaps_with(p2)


# ---------------------------------------------------------------------------
# Match / 时间 辅助
# ---------------------------------------------------------------------------

def _match_dump(m: MatchPredicate) -> Dict[str, Any]:
    d = m.model_dump()
    for k in ("src_port", "dst_port"):
        if d.get(k) is not None:
            d[k] = tuple(d[k])
    return d


def _match_equal(m1: MatchPredicate, m2: MatchPredicate) -> bool:
    return _match_dump(m1) == _match_dump(m2)


def _network_subset_or_equal(small: str, big: str) -> bool:
    """small 网段是否为 big 的子网或相等（均为 CIDR）。"""
    try:
        ns = ipaddress.ip_network(small, strict=False)
        nb = ipaddress.ip_network(big, strict=False)
        return ns.subnet_of(nb) or ns == nb
    except Exception:
        return small.strip() == big.strip()


def _match_more_specific_or_equal(narrow: MatchPredicate, broad: MatchPredicate) -> bool:
    """
    narrow 匹配的流量 ⊆ broad 匹配的流量（broad 更泛化或相等）。
    """
    if not narrow.protocol and broad.protocol:
        return False
    if narrow.protocol and broad.protocol and narrow.protocol != broad.protocol:
        return False

    for ip_field in ("src_ip", "dst_ip"):
        nv = getattr(narrow, ip_field)
        bv = getattr(broad, ip_field)
        if not nv and bv:
            return False
        if nv:
            if not bv:
                continue
            if not _network_subset_or_equal(nv, bv):
                return False
    # 端口：narrow 区间 ⊆ broad 区间
    for port_field in ("src_port", "dst_port"):
        np = getattr(narrow, port_field)
        bp = getattr(broad, port_field)
        if not np and bp:
            return False
        if np:
            if not bp:
                continue
            n1, n2 = np
            b1, b2 = bp
            if not (b1 <= n1 and n2 <= b2):
                return False
    if narrow.vlan_id is not None and broad.vlan_id is not None and narrow.vlan_id != broad.vlan_id:
        return False
    if narrow.dscp is not None and broad.dscp is not None and narrow.dscp != broad.dscp:
        return False
    return True


def _time_subset_or_equal(inner: TimeWindow | None, outer: TimeWindow | None) -> bool:
    if inner is None and outer is None:
        return True
    if inner is None:
        return True
    if outer is None:
        return False
    return outer.start_time <= inner.start_time and inner.end_time <= outer.end_time


def _time_overlap(t1: TimeWindow | None, t2: TimeWindow | None) -> bool:
    if not t1 or not t2:
        return True
    return t1.overlaps(t2)


def _mutually_exclusive_actions(a1: Action, a2: Action) -> bool:
    pairs = {
        (Action.ALLOW, Action.DENY),
        (Action.DENY, Action.ALLOW),
        (Action.DENY, Action.QOS),
        (Action.QOS, Action.DENY),
        (Action.DENY, Action.REDIRECT),
        (Action.REDIRECT, Action.DENY),
    }
    return (a1, a2) in pairs


class ConflictDetector:
    def __init__(self, strict_mode: bool = True):
        self.strict_mode = strict_mode
        self._capacity_thresholds: Dict[str, float] = {
            "bandwidth_mbps": 1000.0,
            "queue_size": 10000.0,
        }

    def detect(self, policies: List[Policy]) -> List[ConflictReport]:
        conflicts: List[ConflictReport] = []
        for idx, policy in enumerate(policies):
            if not policy.policy_id:
                policy.policy_id = f"policy_{idx}"

        seen_pair_behavior: Set[Tuple[str, str]] = set()

        # ---------- 第二层：基于预筛选对的检测（行为 / 冗余 / 遮蔽）----------
        for i, p1 in enumerate(policies):
            for j, p2 in enumerate(policies[i + 1 :], start=i + 1):
                if not prefilter_pair(p1, p2):
                    continue
                id1, id2 = p1.policy_id, p2.policy_id
                key = tuple(sorted((id1, id2)))

                # 1) 行为冲突（最高优先）
                if _mutually_exclusive_actions(p1.action, p2.action):
                    conflicts.append(
                        ConflictReport(
                            conflict_type=ConflictType.BEHAVIOR_CONFLICT,
                            policy_ids=[id1, id2],
                            severity="HIGH",
                            description=(
                                f"策略 {id1}({p1.action.value}) 与 {id2}({p2.action.value}) "
                                f"在重叠的时空与匹配条件下动作互斥"
                            ),
                            details={
                                "layer": "static",
                                "prefilter": True,
                                "action_1": p1.action.value,
                                "action_2": p2.action.value,
                            },
                        )
                    )
                    seen_pair_behavior.add(key)
                    continue

                # 2) 冗余冲突：同动作，配置重复或包含关系
                if p1.action == p2.action:
                    if _match_equal(p1.match, p2.match) and p1.scope == p2.scope:
                        tw1, tw2 = p1.time_window, p2.time_window
                        if tw1 == tw2 or (tw1 is None and tw2 is None):
                            conflicts.append(
                                ConflictReport(
                                    conflict_type=ConflictType.REDUNDANCY_CONFLICT,
                                    policy_ids=[id1, id2],
                                    severity="LOW",
                                    description=f"策略 {id1} 与 {id2} 匹配、作用域、时间与动作完全相同，属重复配置",
                                    details={"kind": "duplicate", "prefilter": True},
                                )
                            )
                            continue
                    # 一者匹配+作用域+时间被另一者包含，同动作、同优先级 → 冗余
                    if p1.priority == p2.priority:
                        if (
                            p1.scope
                            and p2.scope
                            and p1.scope <= p2.scope
                            and _match_more_specific_or_equal(p1.match, p2.match)
                            and _time_subset_or_equal(p1.time_window, p2.time_window)
                            and not _match_equal(p1.match, p2.match)
                        ):
                            conflicts.append(
                                ConflictReport(
                                    conflict_type=ConflictType.REDUNDANCY_CONFLICT,
                                    policy_ids=[id1, id2],
                                    severity="LOW",
                                    description=(
                                        f"策略 {id1} 在匹配/作用域/时间上被 {id2} 包含，动作相同且优先级相同，属冗余"
                                    ),
                                    details={"kind": "containment", "contained": id1, "container": id2},
                                )
                            )
                            continue
                        if (
                            p2.scope <= p1.scope
                            and _match_more_specific_or_equal(p2.match, p1.match)
                            and _time_subset_or_equal(p2.time_window, p1.time_window)
                            and not _match_equal(p1.match, p2.match)
                        ):
                            conflicts.append(
                                ConflictReport(
                                    conflict_type=ConflictType.REDUNDANCY_CONFLICT,
                                    policy_ids=[id1, id2],
                                    severity="LOW",
                                    description=(
                                        f"策略 {id2} 在匹配/作用域/时间上被 {id1} 包含，动作相同且优先级相同，属冗余"
                                    ),
                                    details={"kind": "containment", "contained": id2, "container": id1},
                                )
                            )
                            continue

                # 3) 遮蔽冲突：同动作，高优先级泛化规则覆盖低优先级更具体规则
                if p1.action == p2.action:
                    hi, lo = (p1, p2) if p1.priority > p2.priority else (p2, p1)
                    hi_id, lo_id = hi.policy_id, lo.policy_id
                    if hi.priority > lo.priority:
                        if hi.scope and lo.scope and lo.scope <= hi.scope:
                            if _match_more_specific_or_equal(lo.match, hi.match) and not _match_equal(
                                lo.match, hi.match
                            ):
                                conflicts.append(
                                    ConflictReport(
                                        conflict_type=ConflictType.SHADOWING_CONFLICT,
                                        policy_ids=[lo_id, hi_id],
                                        severity="MEDIUM",
                                        description=(
                                            f"策略 {lo_id} 较具体但优先级较低，被 {hi_id} 遮蔽，对重叠流量可能永不生效"
                                        ),
                                        details={
                                            "shadowed": lo_id,
                                            "shadowing": hi_id,
                                            "prefilter": True,
                                        },
                                    )
                                )
                            elif _match_equal(lo.match, hi.match):
                                conflicts.append(
                                    ConflictReport(
                                        conflict_type=ConflictType.SHADOWING_CONFLICT,
                                        policy_ids=[lo_id, hi_id],
                                        severity="MEDIUM",
                                        description=(
                                            f"策略 {lo_id} 与 {hi_id} 匹配与动作相同但优先级更低，后者遮蔽前者"
                                        ),
                                        details={
                                            "shadowed": lo_id,
                                            "shadowing": hi_id,
                                            "kind": "same_match",
                                        },
                                    )
                                )

        resource_reports = self._detect_resource_conflicts(policies)
        seen_res: Set[Tuple[str, frozenset]] = set()
        for r in resource_reports:
            k = (r.details.get("switch", ""), frozenset(r.policy_ids))
            if k in seen_res:
                continue
            seen_res.add(k)
            conflicts.append(r)
        return conflicts

    def _detect_resource_conflicts(self, policies: List[Policy]) -> List[ConflictReport]:
        """资源冲突：同一交换机上、匹配可重叠的策略对带宽（等）求和超阈值。"""
        out: List[ConflictReport] = []
        switches: Set[str] = set()
        for p in policies:
            switches |= p.scope

        for s in switches:
            candidates = [
                p
                for p in policies
                if s in p.scope and p.resource_constraints and "bandwidth_mbps" in p.resource_constraints
            ]
            n = len(candidates)
            parent = list(range(n))

            def find(x: int) -> int:
                if parent[x] != x:
                    parent[x] = find(parent[x])
                return parent[x]

            def union(a: int, b: int) -> None:
                ra, rb = find(a), find(b)
                if ra != rb:
                    parent[rb] = ra

            for a in range(n):
                for b in range(a + 1, n):
                    if prefilter_pair(candidates[a], candidates[b]):
                        union(a, b)

            comps: Dict[int, List[int]] = {}
            for i in range(n):
                r = find(i)
                comps.setdefault(r, []).append(i)

            for _, indices in comps.items():
                total = 0.0
                ids: List[str] = []
                for i in indices:
                    p = candidates[i]
                    ids.append(p.policy_id)
                    amt = p.resource_constraints.get("bandwidth_mbps", 0)
                    if isinstance(amt, str):
                        m = re.search(r"(\d+\.?\d*)", amt)
                        total += float(m.group(1)) if m else 0
                    else:
                        try:
                            total += float(amt)
                        except (TypeError, ValueError):
                            pass
                th = self._capacity_thresholds.get("bandwidth_mbps", 1000.0)
                if total > th and len(indices) >= 1:
                    out.append(
                        ConflictReport(
                            conflict_type=ConflictType.RESOURCE_CONFLICT,
                            policy_ids=ids,
                            severity="HIGH",
                            description=(
                                f"交换机 {s} 上可重叠策略对带宽需求合计 {total} Mbps，超过阈值 {th} Mbps"
                            ),
                            details={
                                "switch": s,
                                "total_demand_mbps": total,
                                "capacity_threshold": th,
                                "prefilter": True,
                            },
                        )
                    )
        return out
