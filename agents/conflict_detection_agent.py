"""
Conflict detection agent.

This module keeps the original policy-level detection entrypoint and adds
intent-aware analysis helpers:
1. detect conflicts inside a single translated intent first
2. only let internally consistent intent-level policy sets enter
   cross-intent conflict detection
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Dict, List

from agents.base_agent import BaseAgent
from core.detection.engine import ConflictDetector, ConflictReport
from core.policy.models import Policy


@dataclass
class IntentConflictAnalysis:
    """Internal conflict analysis result for one intent-level policy set."""

    intent_id: str
    policies: List[Policy]
    conflicts: List[ConflictReport] = field(default_factory=list)
    eligible_for_global_detection: bool = True

    @property
    def has_conflicts(self) -> bool:
        return bool(self.conflicts)


@dataclass
class ConflictAnalysisResult:
    """Two-phase intent-aware conflict analysis result."""

    intra_intent_results: List[IntentConflictAnalysis] = field(default_factory=list)
    inter_intent_conflicts: List[ConflictReport] = field(default_factory=list)

    @property
    def all_conflicts(self) -> List[ConflictReport]:
        conflicts: List[ConflictReport] = []
        for result in self.intra_intent_results:
            conflicts.extend(result.conflicts)
        conflicts.extend(self.inter_intent_conflicts)
        return conflicts

    @property
    def eligible_policies(self) -> List[Policy]:
        policies: List[Policy] = []
        for result in self.intra_intent_results:
            if result.eligible_for_global_detection:
                policies.extend(result.policies)
        return policies


class ConflictDetectionAgent(BaseAgent):
    """Agent wrapper around the conflict detector."""

    def __init__(self, config: dict = None):
        super().__init__("ConflictDetectionAgent", config)
        strict_mode = self.config.get("strict_mode", True)
        self.detector = ConflictDetector(strict_mode=strict_mode)

    def execute(self, policies: List[Policy]) -> List[ConflictReport]:
        """Backward-compatible policy-level conflict detection."""
        return self.detector.detect(policies)

    def analyze_single_intent(self, policies: List[Policy]) -> IntentConflictAnalysis:
        """
        Detect internal conflicts inside one translated intent first.

        Current behavior is strict:
        if intra-intent conflicts exist, this policy set will not enter the
        cross-intent detection pool.
        """
        if not policies:
            return IntentConflictAnalysis(
                intent_id="intent_unbound",
                policies=[],
                conflicts=[],
                eligible_for_global_detection=True,
            )

        intent_ids = {policy.intent_id for policy in policies if policy.intent_id}
        if len(intent_ids) > 1:
            raise ValueError("analyze_single_intent expects policies from exactly one intent")

        intent_id = next(iter(intent_ids), "intent_unbound")
        conflicts = self.detector.detect(policies)
        return IntentConflictAnalysis(
            intent_id=intent_id,
            policies=policies,
            conflicts=conflicts,
            eligible_for_global_detection=len(conflicts) == 0,
        )

    def analyze_intent_aware(self, policies: List[Policy]) -> ConflictAnalysisResult:
        """
        Two-phase conflict analysis:
        1. detect conflicts inside each intent-level policy set
        2. only detect cross-intent conflicts among internally consistent sets
        """
        grouped: Dict[str, List[Policy]] = defaultdict(list)
        for index, policy in enumerate(policies):
            grouped[policy.intent_id or f"intent_unbound_{index}"].append(policy)

        intra_results = [
            self.analyze_single_intent(intent_policies)
            for intent_policies in grouped.values()
        ]
        eligible_policies: List[Policy] = []
        for result in intra_results:
            if result.eligible_for_global_detection:
                eligible_policies.extend(result.policies)

        inter_intent_conflicts = self._detect_inter_intent_conflicts(eligible_policies)
        return ConflictAnalysisResult(
            intra_intent_results=intra_results,
            inter_intent_conflicts=inter_intent_conflicts,
        )

    def verify_fix(self, policies: List[Policy]) -> tuple[bool, List[ConflictReport]]:
        """Check whether repaired policies still contain conflicts."""
        conflicts = self.detector.detect(policies)
        return len(conflicts) == 0, conflicts

    def _detect_inter_intent_conflicts(self, policies: List[Policy]) -> List[ConflictReport]:
        """
        Run global detection on eligible policies and keep only cross-intent reports.
        """
        if len(policies) < 2:
            return []

        policy_to_intent = {
            policy.policy_id: policy.intent_id
            for policy in policies
            if policy.policy_id and policy.intent_id
        }

        conflicts = self.detector.detect(policies)
        cross_intent_conflicts: List[ConflictReport] = []
        for conflict in conflicts:
            intent_ids = {
                policy_to_intent.get(policy_id)
                for policy_id in conflict.policy_ids
                if policy_to_intent.get(policy_id)
            }
            if len(intent_ids) > 1:
                cross_intent_conflicts.append(conflict)
        return cross_intent_conflicts
