"""
意图与策略标识：同一 intent 产生的策略集共享 intent_id，每条策略有稳定 policy_id。
用于策略层冲突检测与意图层部署决策的聚合。
"""
from __future__ import annotations

import uuid
from typing import List, Tuple

from core.policy.models import Policy


def bind_intent_to_policies(
    policies: List[Policy],
    intent_id: str | None = None,
) -> Tuple[str, List[Policy]]:
    """
    为同一意图对应的策略集绑定 intent_id，并保证 policy_id 在集内唯一、稳定。

    - intent_id：若未传入则生成 ``intent_<uuid>``。
    - policy_id：若已有且不重复则保留；否则使用 ``{intent_id}_p{idx}``。
    """
    iid = intent_id or f"intent_{uuid.uuid4().hex[:12]}"
    if not policies:
        return iid, []

    used: set[str] = set()
    out: List[Policy] = []
    for idx, p in enumerate(policies):
        raw = (p.policy_id or "").strip()
        if raw and raw not in used:
            pid = raw
        else:
            k = idx
            pid = f"{iid}_p{k}"
            while pid in used:
                k += 1
                pid = f"{iid}_p{k}"
        used.add(pid)
        out.append(p.model_copy(update={"intent_id": iid, "policy_id": pid}))
    return iid, out


def aggregate_intent_deployable(conflicts: list, intent_id: str) -> bool:
    """
    意图层部署决策：当前实现下策略集属于同一 intent，
    无剩余冲突则该 intent 可部署。
    """
    return len(conflicts) == 0
