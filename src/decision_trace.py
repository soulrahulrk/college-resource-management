"""
Structured Decision Trace Module

CRITICAL DESIGN PRINCIPLE:
The LLM (Groq/GPT) can ONLY verbalize decisions that are already traced.
It CANNOT invent explanations. Every recommendation must trace back to:
1. Constraints checked (and their pass/fail status)
2. Penalties applied (with exact values)
3. Alternatives evaluated (with scores and rejection reasons)

This makes the system:
- AUDITABLE: Every decision can be reviewed
- EXPLAINABLE: Explanations are grounded in facts
- DEBUGGABLE: When things go wrong, we know why
- TRUSTWORTHY: No hallucinated justifications

TRACE STRUCTURE:
{
    "decision_id": "uuid",
    "timestamp": "ISO datetime",
    "decision_type": "schedule_move|merge|conflict_resolution",
    "trigger": "what caused this decision",
    
    "hard_constraints": [
        {"constraint": "room_available", "passed": true, "value": "Room 101 free at 10AM Monday"},
        {"constraint": "faculty_available", "passed": true, "value": "Dr. Smith has no conflict"},
        ...
    ],
    
    "soft_constraints": [
        {"constraint": "no_faculty_break", "violated": false, "penalty": 0},
        {"constraint": "building_travel", "violated": true, "penalty": 25, "details": "Block A to Block C = 8 min walk"},
        ...
    ],
    
    "alternatives": [
        {"option": "Room 101", "score": 145, "status": "selected"},
        {"option": "Room 102", "score": 120, "status": "rejected", "reason": "Lower capacity savings"},
        {"option": "Room 103", "score": -1, "status": "rejected", "reason": "Hard constraint: faculty conflict"},
        ...
    ],
    
    "cost_benefit_analysis": {
        "total_benefit": 145,
        "total_cost": 68,
        "net_benefit": 77,
        "components": {...}
    },
    
    "final_decision": {
        "action": "move_to_room_101",
        "confidence": 0.85,
        "escalation_level": "none"
    }
}
"""

from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional, Any, Union
from datetime import datetime
from enum import Enum
import uuid
import json


class DecisionType(Enum):
    """Types of decisions the optimizer can make."""
    SCHEDULE_MOVE = "schedule_move"
    ROOM_CHANGE = "room_change"
    TIME_CHANGE = "time_change"
    DAY_CHANGE = "day_change"
    MERGE_SECTIONS = "merge_sections"
    SPLIT_SECTION = "split_section"
    CONFLICT_RESOLUTION = "conflict_resolution"
    EMERGENCY_RELOCATION = "emergency_relocation"
    MAINTENANCE_ADJUSTMENT = "maintenance_adjustment"
    NO_ACTION = "no_action"


class ConstraintStatus(Enum):
    """Status of a constraint check."""
    PASSED = "passed"
    FAILED = "failed"
    VIOLATED = "violated"      # Soft constraint violated
    NOT_APPLICABLE = "not_applicable"


class EscalationLevel(Enum):
    """Escalation levels for human review."""
    NONE = "none"
    LOW = "low"           # Log only
    MEDIUM = "medium"     # Flag for review
    HIGH = "high"         # Requires approval
    CRITICAL = "critical" # Immediate human intervention


class AlternativeStatus(Enum):
    """Status of an evaluated alternative."""
    SELECTED = "selected"
    REJECTED = "rejected"
    DEFERRED = "deferred"     # Might be considered later
    INFEASIBLE = "infeasible" # Violates hard constraints


@dataclass
class ConstraintCheck:
    """Record of a constraint check."""
    constraint_name: str
    constraint_type: str  # 'hard' or 'soft'
    status: ConstraintStatus
    expected_value: Any = None
    actual_value: Any = None
    penalty: float = 0.0
    details: str = ""
    
    def to_dict(self) -> Dict:
        return {
            "constraint": self.constraint_name,
            "type": self.constraint_type,
            "status": self.status.value,
            "expected": self.expected_value,
            "actual": self.actual_value,
            "penalty": self.penalty,
            "details": self.details
        }


@dataclass
class EvaluatedAlternative:
    """Record of an evaluated alternative option."""
    option_id: str
    option_description: str
    score: float
    status: AlternativeStatus
    rejection_reason: str = ""
    
    # Detailed scoring breakdown
    benefit_score: float = 0.0
    cost_score: float = 0.0
    penalty_score: float = 0.0
    
    # Constraints
    hard_constraint_violations: List[str] = field(default_factory=list)
    soft_constraint_penalties: Dict[str, float] = field(default_factory=dict)
    
    def to_dict(self) -> Dict:
        return {
            "option_id": self.option_id,
            "description": self.option_description,
            "score": self.score,
            "status": self.status.value,
            "rejection_reason": self.rejection_reason,
            "scoring": {
                "benefit": self.benefit_score,
                "cost": self.cost_score,
                "penalty": self.penalty_score
            },
            "hard_violations": self.hard_constraint_violations,
            "soft_penalties": self.soft_constraint_penalties
        }


@dataclass
class CostBenefitAnalysis:
    """Detailed cost-benefit analysis for a decision."""
    # Benefits
    capacity_savings: float = 0.0
    energy_savings: float = 0.0
    utilization_improvement: float = 0.0
    conflict_resolution_value: float = 0.0
    other_benefits: Dict[str, float] = field(default_factory=dict)
    total_benefit: float = 0.0
    
    # Costs
    student_disruption_cost: float = 0.0
    faculty_inconvenience_cost: float = 0.0
    admin_overhead_cost: float = 0.0
    other_costs: Dict[str, float] = field(default_factory=dict)
    total_cost: float = 0.0
    
    # Net
    net_benefit: float = 0.0
    
    def calculate_totals(self):
        """Calculate total benefit, cost, and net."""
        self.total_benefit = (
            self.capacity_savings +
            self.energy_savings +
            self.utilization_improvement +
            self.conflict_resolution_value +
            sum(self.other_benefits.values())
        )
        
        self.total_cost = (
            self.student_disruption_cost +
            self.faculty_inconvenience_cost +
            self.admin_overhead_cost +
            sum(self.other_costs.values())
        )
        
        self.net_benefit = self.total_benefit - self.total_cost
    
    def to_dict(self) -> Dict:
        return {
            "benefits": {
                "capacity_savings": self.capacity_savings,
                "energy_savings": self.energy_savings,
                "utilization_improvement": self.utilization_improvement,
                "conflict_resolution": self.conflict_resolution_value,
                "other": self.other_benefits,
                "total": self.total_benefit
            },
            "costs": {
                "student_disruption": self.student_disruption_cost,
                "faculty_inconvenience": self.faculty_inconvenience_cost,
                "admin_overhead": self.admin_overhead_cost,
                "other": self.other_costs,
                "total": self.total_cost
            },
            "net_benefit": self.net_benefit
        }


@dataclass
class DecisionTrace:
    """
    Complete decision trace for an optimization decision.
    
    This is the SINGLE SOURCE OF TRUTH for why a decision was made.
    LLMs can only verbalize what's in this trace.
    """
    # Identification
    decision_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = field(default_factory=datetime.now)
    
    # Context
    decision_type: DecisionType = DecisionType.NO_ACTION
    trigger: str = ""                    # What triggered this decision
    context: Dict[str, Any] = field(default_factory=dict)
    
    # Affected entities
    schedule_entry_id: Optional[str] = None
    affected_courses: List[str] = field(default_factory=list)
    affected_faculty: List[str] = field(default_factory=list)
    affected_students_count: int = 0
    
    # Constraint checks
    hard_constraints: List[ConstraintCheck] = field(default_factory=list)
    soft_constraints: List[ConstraintCheck] = field(default_factory=list)
    
    # Alternatives evaluation
    alternatives: List[EvaluatedAlternative] = field(default_factory=list)
    
    # Cost-benefit analysis
    cost_benefit: CostBenefitAnalysis = field(default_factory=CostBenefitAnalysis)
    
    # Final decision
    chosen_option: Optional[str] = None
    chosen_option_description: str = ""
    confidence_score: float = 0.0
    
    # Escalation
    escalation_level: EscalationLevel = EscalationLevel.NONE
    escalation_reason: str = ""
    
    # Status
    status: str = "proposed"  # proposed, approved, applied, rejected, rolled_back
    applied_by: Optional[str] = None
    applied_at: Optional[datetime] = None
    
    # Notes and warnings
    warnings: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    
    def add_hard_constraint(
        self,
        name: str,
        passed: bool,
        expected: Any = None,
        actual: Any = None,
        details: str = ""
    ):
        """Add a hard constraint check."""
        self.hard_constraints.append(ConstraintCheck(
            constraint_name=name,
            constraint_type="hard",
            status=ConstraintStatus.PASSED if passed else ConstraintStatus.FAILED,
            expected_value=expected,
            actual_value=actual,
            details=details
        ))
    
    def add_soft_constraint(
        self,
        name: str,
        violated: bool,
        penalty: float = 0.0,
        details: str = ""
    ):
        """Add a soft constraint check."""
        self.soft_constraints.append(ConstraintCheck(
            constraint_name=name,
            constraint_type="soft",
            status=ConstraintStatus.VIOLATED if violated else ConstraintStatus.PASSED,
            penalty=penalty,
            details=details
        ))
    
    def add_alternative(
        self,
        option_id: str,
        description: str,
        score: float,
        selected: bool = False,
        rejection_reason: str = "",
        benefit_score: float = 0.0,
        cost_score: float = 0.0,
        penalty_score: float = 0.0,
        hard_violations: List[str] = None,
        soft_penalties: Dict[str, float] = None
    ):
        """Add an evaluated alternative."""
        if hard_violations:
            status = AlternativeStatus.INFEASIBLE
        elif selected:
            status = AlternativeStatus.SELECTED
        else:
            status = AlternativeStatus.REJECTED
        
        self.alternatives.append(EvaluatedAlternative(
            option_id=option_id,
            option_description=description,
            score=score,
            status=status,
            rejection_reason=rejection_reason,
            benefit_score=benefit_score,
            cost_score=cost_score,
            penalty_score=penalty_score,
            hard_constraint_violations=hard_violations or [],
            soft_constraint_penalties=soft_penalties or {}
        ))
    
    def set_final_decision(
        self,
        option_id: str,
        description: str,
        confidence: float = 0.8
    ):
        """Set the final chosen option."""
        self.chosen_option = option_id
        self.chosen_option_description = description
        self.confidence_score = confidence
        
        # Mark the alternative as selected
        for alt in self.alternatives:
            if alt.option_id == option_id:
                alt.status = AlternativeStatus.SELECTED
    
    def escalate(self, level: EscalationLevel, reason: str):
        """Escalate decision for human review."""
        self.escalation_level = level
        self.escalation_reason = reason
        self.warnings.append(f"ESCALATED ({level.value}): {reason}")
    
    def all_hard_constraints_passed(self) -> bool:
        """Check if all hard constraints passed."""
        return all(
            c.status == ConstraintStatus.PASSED
            for c in self.hard_constraints
        )
    
    def get_total_penalty(self) -> float:
        """Get total penalty from soft constraints."""
        return sum(c.penalty for c in self.soft_constraints)
    
    def to_dict(self) -> Dict:
        """Convert to dictionary for storage/serialization."""
        return {
            "decision_id": self.decision_id,
            "timestamp": self.timestamp.isoformat(),
            "decision_type": self.decision_type.value,
            "trigger": self.trigger,
            "context": self.context,
            
            "affected": {
                "schedule_entry_id": self.schedule_entry_id,
                "courses": self.affected_courses,
                "faculty": self.affected_faculty,
                "student_count": self.affected_students_count
            },
            
            "hard_constraints": [c.to_dict() for c in self.hard_constraints],
            "soft_constraints": [c.to_dict() for c in self.soft_constraints],
            
            "alternatives": [a.to_dict() for a in self.alternatives],
            
            "cost_benefit": self.cost_benefit.to_dict(),
            
            "decision": {
                "chosen_option": self.chosen_option,
                "description": self.chosen_option_description,
                "confidence": self.confidence_score
            },
            
            "escalation": {
                "level": self.escalation_level.value,
                "reason": self.escalation_reason
            },
            
            "status": self.status,
            "warnings": self.warnings,
            "notes": self.notes
        }
    
    def to_json(self, indent: int = 2) -> str:
        """Serialize to JSON string."""
        return json.dumps(self.to_dict(), indent=indent, default=str)
    
    @classmethod
    def from_dict(cls, data: Dict) -> 'DecisionTrace':
        """Create from dictionary."""
        trace = cls(
            decision_id=data.get("decision_id", str(uuid.uuid4())),
            timestamp=datetime.fromisoformat(data.get("timestamp", datetime.now().isoformat())),
            decision_type=DecisionType(data.get("decision_type", "no_action")),
            trigger=data.get("trigger", ""),
            context=data.get("context", {})
        )
        
        # Load affected entities
        affected = data.get("affected", {})
        trace.schedule_entry_id = affected.get("schedule_entry_id")
        trace.affected_courses = affected.get("courses", [])
        trace.affected_faculty = affected.get("faculty", [])
        trace.affected_students_count = affected.get("student_count", 0)
        
        # Load constraints
        for c in data.get("hard_constraints", []):
            trace.hard_constraints.append(ConstraintCheck(
                constraint_name=c["constraint"],
                constraint_type="hard",
                status=ConstraintStatus(c["status"]),
                expected_value=c.get("expected"),
                actual_value=c.get("actual"),
                penalty=c.get("penalty", 0),
                details=c.get("details", "")
            ))
        
        for c in data.get("soft_constraints", []):
            trace.soft_constraints.append(ConstraintCheck(
                constraint_name=c["constraint"],
                constraint_type="soft",
                status=ConstraintStatus(c["status"]),
                penalty=c.get("penalty", 0),
                details=c.get("details", "")
            ))
        
        # Load decision
        decision = data.get("decision", {})
        trace.chosen_option = decision.get("chosen_option")
        trace.chosen_option_description = decision.get("description", "")
        trace.confidence_score = decision.get("confidence", 0)
        
        # Load escalation
        escalation = data.get("escalation", {})
        trace.escalation_level = EscalationLevel(escalation.get("level", "none"))
        trace.escalation_reason = escalation.get("reason", "")
        
        trace.status = data.get("status", "proposed")
        trace.warnings = data.get("warnings", [])
        trace.notes = data.get("notes", [])
        
        return trace


class DecisionTraceStore:
    """
    Storage for decision traces.
    
    In production, this would be backed by a database.
    This implementation uses in-memory storage with optional file persistence.
    """
    
    def __init__(self, persist_path: Optional[str] = None):
        self.traces: Dict[str, DecisionTrace] = {}
        self.persist_path = persist_path
    
    def store(self, trace: DecisionTrace):
        """Store a decision trace."""
        self.traces[trace.decision_id] = trace
    
    def get(self, decision_id: str) -> Optional[DecisionTrace]:
        """Retrieve a decision trace by ID."""
        return self.traces.get(decision_id)
    
    def get_by_schedule_entry(self, entry_id: str) -> List[DecisionTrace]:
        """Get all traces for a schedule entry."""
        return [
            t for t in self.traces.values()
            if t.schedule_entry_id == entry_id
        ]
    
    def get_recent(self, limit: int = 100) -> List[DecisionTrace]:
        """Get most recent traces."""
        sorted_traces = sorted(
            self.traces.values(),
            key=lambda t: t.timestamp,
            reverse=True
        )
        return sorted_traces[:limit]
    
    def get_escalated(self, min_level: EscalationLevel = EscalationLevel.MEDIUM) -> List[DecisionTrace]:
        """Get traces that have been escalated."""
        level_order = {
            EscalationLevel.NONE: 0,
            EscalationLevel.LOW: 1,
            EscalationLevel.MEDIUM: 2,
            EscalationLevel.HIGH: 3,
            EscalationLevel.CRITICAL: 4
        }
        
        min_order = level_order[min_level]
        
        return [
            t for t in self.traces.values()
            if level_order.get(t.escalation_level, 0) >= min_order
        ]
    
    def get_pending_approval(self) -> List[DecisionTrace]:
        """Get traces pending human approval."""
        return [
            t for t in self.traces.values()
            if t.status == "proposed" and t.escalation_level in [EscalationLevel.HIGH, EscalationLevel.CRITICAL]
        ]
    
    def persist(self):
        """Persist traces to file."""
        if self.persist_path:
            data = {
                k: v.to_dict()
                for k, v in self.traces.items()
            }
            with open(self.persist_path, 'w') as f:
                json.dump(data, f, indent=2, default=str)
    
    def load(self):
        """Load traces from file."""
        if self.persist_path:
            try:
                with open(self.persist_path, 'r') as f:
                    data = json.load(f)
                    for k, v in data.items():
                        self.traces[k] = DecisionTrace.from_dict(v)
            except FileNotFoundError:
                pass  # No persisted data yet


def generate_explanation_from_trace(trace: DecisionTrace) -> str:
    """
    Generate a human-readable explanation from a decision trace.
    
    This is what the LLM should use to verbalize decisions.
    IT CAN ONLY USE INFORMATION FROM THE TRACE.
    """
    lines = []
    
    # Decision type and trigger
    lines.append(f"**Decision: {trace.decision_type.value.replace('_', ' ').title()}**")
    lines.append(f"Trigger: {trace.trigger}")
    lines.append("")
    
    # Hard constraints
    passed_hard = [c for c in trace.hard_constraints if c.status == ConstraintStatus.PASSED]
    failed_hard = [c for c in trace.hard_constraints if c.status == ConstraintStatus.FAILED]
    
    if failed_hard:
        lines.append("⛔ **Hard Constraint Violations:**")
        for c in failed_hard:
            lines.append(f"  - {c.constraint_name}: {c.details}")
        lines.append("")
    
    if passed_hard:
        lines.append(f"✅ **Hard Constraints Passed:** {len(passed_hard)}/{len(trace.hard_constraints)}")
        lines.append("")
    
    # Soft constraints with penalties
    violated_soft = [c for c in trace.soft_constraints if c.status == ConstraintStatus.VIOLATED]
    if violated_soft:
        total_penalty = sum(c.penalty for c in violated_soft)
        lines.append(f"⚠️ **Soft Constraint Penalties:** {total_penalty:.1f}")
        for c in violated_soft:
            lines.append(f"  - {c.constraint_name}: -{c.penalty:.1f} ({c.details})")
        lines.append("")
    
    # Alternatives considered
    if trace.alternatives:
        lines.append(f"**Alternatives Considered:** {len(trace.alternatives)}")
        selected = [a for a in trace.alternatives if a.status == AlternativeStatus.SELECTED]
        if selected:
            s = selected[0]
            lines.append(f"  ✓ **Selected:** {s.option_description} (score: {s.score:.1f})")
        
        rejected = [a for a in trace.alternatives if a.status == AlternativeStatus.REJECTED][:3]
        for r in rejected:
            lines.append(f"  ✗ {r.option_description}: {r.rejection_reason}")
        lines.append("")
    
    # Cost-benefit
    cb = trace.cost_benefit
    if cb.total_benefit > 0 or cb.total_cost > 0:
        lines.append(f"**Cost-Benefit Analysis:**")
        lines.append(f"  Benefit: {cb.total_benefit:.1f}")
        lines.append(f"  Cost: {cb.total_cost:.1f}")
        lines.append(f"  **Net Benefit: {cb.net_benefit:.1f}**")
        lines.append("")
    
    # Final decision
    if trace.chosen_option:
        lines.append(f"**Final Decision:** {trace.chosen_option_description}")
        lines.append(f"Confidence: {trace.confidence_score:.0%}")
    else:
        lines.append("**Final Decision:** No action recommended")
    
    # Escalation
    if trace.escalation_level != EscalationLevel.NONE:
        lines.append("")
        lines.append(f"🚨 **Escalated ({trace.escalation_level.value}):** {trace.escalation_reason}")
    
    return "\n".join(lines)


# ============================================================================
# USAGE EXAMPLE
# ============================================================================

if __name__ == "__main__":
    print("=" * 70)
    print("STRUCTURED DECISION TRACE - Example")
    print("=" * 70)
    
    # Create a decision trace
    trace = DecisionTrace(
        decision_type=DecisionType.ROOM_CHANGE,
        trigger="Optimization identified 60% waste in Room LH101 Monday 10AM"
    )
    
    # Set context
    trace.context = {
        "current_room": "LH101",
        "current_capacity": 150,
        "enrolled_students": 45,
        "current_utilization": 0.30
    }
    trace.schedule_entry_id = "SE_001"
    trace.affected_courses = ["CS101"]
    trace.affected_faculty = ["Dr. Smith"]
    trace.affected_students_count = 45
    
    # Add hard constraint checks
    trace.add_hard_constraint(
        "room_available", True,
        expected="Room free at Monday 10AM",
        actual="Room CL201 available",
        details="No existing allocation"
    )
    trace.add_hard_constraint(
        "faculty_available", True,
        expected="Dr. Smith free at Monday 10AM",
        actual="No conflict found"
    )
    trace.add_hard_constraint(
        "capacity_sufficient", True,
        expected=45,
        actual=60,
        details="Room CL201 capacity: 60"
    )
    trace.add_hard_constraint(
        "equipment_match", True,
        expected="projector",
        actual="projector, whiteboard"
    )
    
    # Add soft constraint checks
    trace.add_soft_constraint(
        "faculty_preference", False,
        details="CL201 is in faculty's preferred building"
    )
    trace.add_soft_constraint(
        "building_travel", True,
        penalty=15.0,
        details="Main Block to Block A = 6 min walk"
    )
    trace.add_soft_constraint(
        "same_floor", True,
        penalty=5.0,
        details="Different floor requires stairs"
    )
    
    # Add alternatives
    trace.add_alternative(
        "CL201", "Classroom 201, Block A",
        score=125, selected=True,
        benefit_score=150, cost_score=25, penalty_score=20
    )
    trace.add_alternative(
        "CL202", "Classroom 202, Block A",
        score=110, selected=False,
        rejection_reason="Lower overall score",
        benefit_score=140, cost_score=30
    )
    trace.add_alternative(
        "LH102", "Lecture Hall 102, Main",
        score=-1, selected=False,
        rejection_reason="Capacity too high (150), minimal savings",
        hard_violations=[]
    )
    trace.add_alternative(
        "LAB301", "Computer Lab 301",
        score=-100, selected=False,
        rejection_reason="Hard constraint: Equipment mismatch (no whiteboard)",
        hard_violations=["equipment_match"]
    )
    
    # Set cost-benefit
    trace.cost_benefit.capacity_savings = 100.0
    trace.cost_benefit.energy_savings = 25.0
    trace.cost_benefit.student_disruption_cost = 22.5
    trace.cost_benefit.admin_overhead_cost = 5.0
    trace.cost_benefit.calculate_totals()
    
    # Set final decision
    trace.set_final_decision(
        "CL201",
        "Move CS101 Monday 10AM from LH101 to CL201",
        confidence=0.85
    )
    
    # Print the trace
    print("\n📋 DECISION TRACE (JSON):")
    print("-" * 50)
    print(trace.to_json())
    
    # Generate explanation
    print("\n📝 GENERATED EXPLANATION:")
    print("-" * 50)
    print(generate_explanation_from_trace(trace))
    
    print("\n" + "=" * 70)
