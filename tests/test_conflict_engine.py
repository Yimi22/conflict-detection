from core.detection.engine import ConflictDetector, ConflictType
from core.policy.models import Action, MatchPredicate, Policy


def _detect(policies: list[Policy]):
    return ConflictDetector(strict_mode=True).detect(policies)


def _types(conflicts):
    return {conflict.conflict_type for conflict in conflicts}


def test_behavior_conflict_allow_and_deny_same_traffic():
    policies = [
        Policy(
            policy_id="allow_web",
            match=MatchPredicate(src_ip="192.168.1.0/24", dst_port=(80, 80), protocol="TCP"),
            action=Action.ALLOW,
            scope={"switch_1"},
            priority=100,
        ),
        Policy(
            policy_id="deny_web",
            match=MatchPredicate(src_ip="192.168.1.0/24", dst_port=(80, 80), protocol="TCP"),
            action=Action.DENY,
            scope={"switch_1"},
            priority=200,
        ),
    ]

    conflicts = _detect(policies)

    assert ConflictType.BEHAVIOR_CONFLICT in _types(conflicts)


def test_redundancy_conflict_duplicate_policy():
    policies = [
        Policy(
            policy_id="allow_web_a",
            match=MatchPredicate(src_ip="10.0.0.0/24", dst_port=(443, 443), protocol="TCP"),
            action=Action.ALLOW,
            scope={"switch_1"},
            priority=100,
        ),
        Policy(
            policy_id="allow_web_b",
            match=MatchPredicate(src_ip="10.0.0.0/24", dst_port=(443, 443), protocol="TCP"),
            action=Action.ALLOW,
            scope={"switch_1"},
            priority=100,
        ),
    ]

    conflicts = _detect(policies)

    assert ConflictType.REDUNDANCY_CONFLICT in _types(conflicts)


def test_shadowing_conflict_broad_high_priority_rule_covers_specific_rule():
    policies = [
        Policy(
            policy_id="specific_https",
            match=MatchPredicate(src_ip="10.0.1.0/24", dst_port=(443, 443), protocol="TCP"),
            action=Action.ALLOW,
            scope={"switch_1"},
            priority=100,
        ),
        Policy(
            policy_id="broad_tcp",
            match=MatchPredicate(src_ip="10.0.0.0/16", protocol="TCP"),
            action=Action.ALLOW,
            scope={"switch_1", "switch_2"},
            priority=300,
        ),
    ]

    conflicts = _detect(policies)

    assert ConflictType.SHADOWING_CONFLICT in _types(conflicts)


def test_resource_conflict_overlapping_qos_exceeds_capacity():
    policies = [
        Policy(
            policy_id="video_qos",
            match=MatchPredicate(protocol="TCP"),
            action=Action.QOS,
            scope={"switch_1"},
            priority=100,
            resource_constraints={"bandwidth_mbps": 600},
        ),
        Policy(
            policy_id="backup_qos",
            match=MatchPredicate(protocol="TCP"),
            action=Action.QOS,
            scope={"switch_1"},
            priority=110,
            resource_constraints={"bandwidth_mbps": 500},
        ),
    ]

    conflicts = _detect(policies)

    assert ConflictType.RESOURCE_CONFLICT in _types(conflicts)
