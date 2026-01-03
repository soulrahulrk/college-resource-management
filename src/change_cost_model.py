"""
Change Cost Modeling Module

PHILOSOPHY:
"Just because an optimization is mathematically better doesn't mean it should be done."

This module quantifies the REAL COSTS of making schedule changes:
- Student disruption (rescheduling, confusion, missed classes)
- Faculty inconvenience (preference violations, extra travel)
- Administrative overhead (notifications, updates, approvals)

A change is only recommended if:
    net_benefit = resource_savings - change_cost > threshold

This prevents the optimizer from churning changes that look good on paper
but create chaos in practice.

REAL-WORLD EXAMPLES:
1. Moving a Friday class to Monday: High student disruption (different study patterns)
2. Moving a class to a different building: Faculty travel time, student confusion
3. Moving classes for a popular professor: High resistance, many affected students
4. Moving during exam week: VERY high disruption, likely rejected
"""

from dataclasses import dataclass, field
from typing import List, Dict, Optional, Tuple
from datetime import datetime, timedelta
from enum import Enum
import math
import sys
import os

# Handle imports for both module and standalone execution
try:
    from config import DAYS
except ImportError:
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from config import DAYS


class ChangeType(Enum):
    """Types of schedule changes."""
    TIME_CHANGE = "time_change"            # Same day, different slot
    DAY_CHANGE = "day_change"              # Different day
    ROOM_CHANGE = "room_change"            # Same building, different room
    BUILDING_CHANGE = "building_change"    # Different building
    FACULTY_CHANGE = "faculty_change"      # Different faculty (rare)
    CANCELLATION = "cancellation"
    MERGE = "merge"                        # Merge two sections
    SPLIT = "split"                        # Split a section


class ResistanceLevel(Enum):
    """Levels of administrative/stakeholder resistance."""
    NONE = 0
    LOW = 1
    MODERATE = 2
    HIGH = 3
    VERY_HIGH = 4


@dataclass
class StudentDisruptionCost:
    """
    Cost model for student disruption.
    
    Factors:
    - Number of students affected
    - Severity of change (time vs building)
    - Notice period given
    - Exam proximity
    - Cumulative changes (fatigue)
    """
    base_cost_per_student: float = 1.0
    
    # Multipliers for change type
    type_multipliers: Dict[ChangeType, float] = field(default_factory=lambda: {
        ChangeType.TIME_CHANGE: 1.5,
        ChangeType.DAY_CHANGE: 3.0,         # Day changes are very disruptive
        ChangeType.ROOM_CHANGE: 0.5,
        ChangeType.BUILDING_CHANGE: 2.0,
        ChangeType.CANCELLATION: 5.0,
        ChangeType.MERGE: 2.5,
        ChangeType.SPLIT: 2.0,
    })
    
    # Notice period discounts (more notice = less disruption)
    notice_period_multipliers: Dict[str, float] = field(default_factory=lambda: {
        "same_day": 3.0,           # Same day notice: very bad
        "next_day": 2.0,
        "2_3_days": 1.5,
        "week": 1.0,               # A week notice: baseline
        "2_weeks": 0.7,
        "month": 0.3,              # A month notice: minimal impact
    })
    
    # Day transition difficulties (some changes are harder)
    day_transition_penalties: Dict[Tuple[str, str], float] = field(default_factory=lambda: {
        # Weekend to weekday transitions
        ("Saturday", "Monday"): 1.5,
        ("Monday", "Saturday"): 1.3,
        
        # Early week to late week
        ("Monday", "Friday"): 1.4,
        ("Tuesday", "Friday"): 1.2,
        
        # Late to early is especially disruptive
        ("Friday", "Monday"): 1.6,
        ("Friday", "Tuesday"): 1.4,
    })
    
    # Exam period multiplier
    exam_period_multiplier: float = 4.0
    
    # Cumulative fatigue (students get frustrated with repeated changes)
    cumulative_change_penalty: float = 0.5  # Added per previous change in semester
    
    def calculate(
        self,
        num_students: int,
        change_type: ChangeType,
        notice_days: int,
        from_day: Optional[str] = None,
        to_day: Optional[str] = None,
        is_exam_period: bool = False,
        previous_changes_this_course: int = 0
    ) -> Tuple[float, Dict]:
        """
        Calculate student disruption cost.
        
        Returns:
            (total_cost, breakdown_dict)
        """
        breakdown = {}
        
        # Base cost
        base = num_students * self.base_cost_per_student
        breakdown["base_cost"] = base
        
        # Change type multiplier
        type_mult = self.type_multipliers.get(change_type, 1.0)
        breakdown["change_type_multiplier"] = type_mult
        
        # Notice period multiplier
        if notice_days == 0:
            notice_mult = self.notice_period_multipliers["same_day"]
        elif notice_days == 1:
            notice_mult = self.notice_period_multipliers["next_day"]
        elif notice_days <= 3:
            notice_mult = self.notice_period_multipliers["2_3_days"]
        elif notice_days <= 7:
            notice_mult = self.notice_period_multipliers["week"]
        elif notice_days <= 14:
            notice_mult = self.notice_period_multipliers["2_weeks"]
        else:
            notice_mult = self.notice_period_multipliers["month"]
        breakdown["notice_period_multiplier"] = notice_mult
        
        # Day transition penalty
        day_penalty = 1.0
        if from_day and to_day and from_day != to_day:
            day_penalty = self.day_transition_penalties.get(
                (from_day, to_day), 1.0
            )
        breakdown["day_transition_penalty"] = day_penalty
        
        # Exam period
        exam_mult = self.exam_period_multiplier if is_exam_period else 1.0
        breakdown["exam_period_multiplier"] = exam_mult
        
        # Cumulative fatigue
        fatigue = 1.0 + (previous_changes_this_course * self.cumulative_change_penalty)
        breakdown["cumulative_fatigue"] = fatigue
        
        # Total
        total = base * type_mult * notice_mult * day_penalty * exam_mult * fatigue
        breakdown["total_cost"] = total
        
        return total, breakdown


@dataclass
class FacultyInconvenienceCost:
    """
    Cost model for faculty inconvenience.
    
    Factors:
    - Preference violations (time, room, day)
    - Travel time between buildings
    - Preparation time disruption
    - Seniority (senior faculty changes cost more politically)
    """
    base_cost: float = 10.0  # Faculty changes are weighted higher
    
    # Preference violation costs
    preference_violations: Dict[str, float] = field(default_factory=lambda: {
        "preferred_time": 20.0,
        "preferred_room": 10.0,
        "preferred_building": 15.0,
        "avoid_time": 30.0,         # Moving TO a time they avoid is very bad
        "avoid_day": 35.0,
    })
    
    # Inter-building travel penalty per minute
    travel_time_cost_per_minute: float = 2.0
    
    # Seniority multiplier (senior faculty changes are harder)
    seniority_multipliers: Dict[str, float] = field(default_factory=lambda: {
        "junior": 0.8,
        "mid": 1.0,
        "senior": 1.5,
        "professor": 2.0,
        "hod": 3.0,  # Department heads: very political
    })
    
    # No-break penalty (if change removes a break between classes)
    break_removal_penalty: float = 25.0
    
    def calculate(
        self,
        change_type: ChangeType,
        seniority: str = "mid",
        preference_violations: List[str] = None,
        travel_time_minutes: int = 0,
        removes_break: bool = False
    ) -> Tuple[float, Dict]:
        """
        Calculate faculty inconvenience cost.
        
        Returns:
            (total_cost, breakdown_dict)
        """
        breakdown = {}
        
        # Base cost
        cost = self.base_cost
        breakdown["base_cost"] = cost
        
        # Preference violations
        violation_cost = 0
        if preference_violations:
            for violation in preference_violations:
                v_cost = self.preference_violations.get(violation, 5.0)
                violation_cost += v_cost
        breakdown["preference_violation_cost"] = violation_cost
        cost += violation_cost
        
        # Travel time
        travel_cost = travel_time_minutes * self.travel_time_cost_per_minute
        breakdown["travel_cost"] = travel_cost
        cost += travel_cost
        
        # Break removal
        if removes_break:
            cost += self.break_removal_penalty
            breakdown["break_removal_penalty"] = self.break_removal_penalty
        
        # Seniority multiplier
        sen_mult = self.seniority_multipliers.get(seniority, 1.0)
        breakdown["seniority_multiplier"] = sen_mult
        
        total = cost * sen_mult
        breakdown["total_cost"] = total
        
        return total, breakdown


@dataclass
class AdministrativeOverheadCost:
    """
    Cost model for administrative overhead.
    
    Factors:
    - Notification effort (emails, SMS, notices)
    - System updates required
    - Approval chain length
    - Documentation requirements
    """
    # Base costs
    notification_cost_per_recipient: float = 0.5
    system_update_cost: float = 5.0
    
    # Approval chain costs (per approver)
    approval_costs: Dict[str, float] = field(default_factory=lambda: {
        "none": 0,
        "faculty": 5.0,
        "hod": 15.0,
        "dean": 30.0,
        "principal": 50.0,
    })
    
    # Documentation requirements
    documentation_costs: Dict[str, float] = field(default_factory=lambda: {
        "none": 0,
        "informal": 2.0,
        "email_record": 5.0,
        "formal_memo": 15.0,
        "committee_approval": 40.0,
    })
    
    def calculate(
        self,
        num_recipients: int,
        approval_chain: List[str] = None,
        documentation_level: str = "email_record"
    ) -> Tuple[float, Dict]:
        """
        Calculate administrative overhead cost.
        
        Returns:
            (total_cost, breakdown_dict)
        """
        breakdown = {}
        
        # Notification cost
        notif_cost = num_recipients * self.notification_cost_per_recipient
        breakdown["notification_cost"] = notif_cost
        
        # System update
        breakdown["system_update_cost"] = self.system_update_cost
        
        # Approval chain
        approval_cost = 0
        if approval_chain:
            for approver in approval_chain:
                approval_cost += self.approval_costs.get(approver, 5.0)
        breakdown["approval_cost"] = approval_cost
        
        # Documentation
        doc_cost = self.documentation_costs.get(documentation_level, 5.0)
        breakdown["documentation_cost"] = doc_cost
        
        total = notif_cost + self.system_update_cost + approval_cost + doc_cost
        breakdown["total_cost"] = total
        
        return total, breakdown


@dataclass
class ChangeCostResult:
    """Complete change cost assessment."""
    student_disruption_cost: float
    student_breakdown: Dict
    
    faculty_inconvenience_cost: float
    faculty_breakdown: Dict
    
    admin_overhead_cost: float
    admin_breakdown: Dict
    
    total_change_cost: float
    
    resource_savings: float = 0
    energy_savings: float = 0
    conflict_resolution_value: float = 0
    total_benefit: float = 0
    
    net_benefit: float = 0
    
    recommendation: str = "unknown"  # 'proceed', 'caution', 'avoid', 'do_nothing'
    recommendation_reason: str = ""
    
    resistance_level: ResistanceLevel = ResistanceLevel.LOW


class ChangeCostCalculator:
    """
    Main calculator for comprehensive change cost assessment.
    
    Usage:
        calculator = ChangeCostCalculator()
        result = calculator.calculate_total_change_cost(
            change_type=ChangeType.DAY_CHANGE,
            num_students=60,
            from_day="Monday",
            to_day="Friday",
            ...
        )
        
        if result.net_benefit > calculator.do_nothing_threshold:
            # Proceed with change
        else:
            # Skip this optimization
    """
    
    def __init__(
        self,
        student_cost_model: StudentDisruptionCost = None,
        faculty_cost_model: FacultyInconvenienceCost = None,
        admin_cost_model: AdministrativeOverheadCost = None,
        do_nothing_threshold: float = 50.0  # Minimum net benefit to recommend change
    ):
        self.student_cost = student_cost_model or StudentDisruptionCost()
        self.faculty_cost = faculty_cost_model or FacultyInconvenienceCost()
        self.admin_cost = admin_cost_model or AdministrativeOverheadCost()
        
        # CRITICAL: If net_benefit < threshold, recommend "DO NOTHING"
        self.do_nothing_threshold = do_nothing_threshold
        
        # Thresholds for different recommendations
        self.thresholds = {
            "proceed": 100.0,     # Strong recommendation to proceed
            "caution": 50.0,      # Proceed with caution
            "avoid": 0.0,         # Negative or barely positive
            # Below avoid threshold = "do_nothing"
        }
    
    def calculate_total_change_cost(
        self,
        # Required
        change_type: ChangeType,
        num_students: int,
        
        # Student disruption factors
        notice_days: int = 7,
        from_day: Optional[str] = None,
        to_day: Optional[str] = None,
        is_exam_period: bool = False,
        previous_changes: int = 0,
        
        # Faculty factors
        faculty_seniority: str = "mid",
        faculty_preference_violations: List[str] = None,
        travel_time_minutes: int = 0,
        removes_faculty_break: bool = False,
        
        # Admin factors
        num_notification_recipients: Optional[int] = None,
        approval_chain: List[str] = None,
        documentation_level: str = "email_record",
        
        # Benefits (from optimization calculations)
        resource_savings: float = 0,
        energy_savings: float = 0,
        conflict_resolution_value: float = 0,
    ) -> ChangeCostResult:
        """
        Calculate comprehensive change cost and return recommendation.
        """
        # Default notification recipients to students + faculty
        if num_notification_recipients is None:
            num_notification_recipients = num_students + 1
        
        # Calculate student disruption cost
        student_total, student_breakdown = self.student_cost.calculate(
            num_students=num_students,
            change_type=change_type,
            notice_days=notice_days,
            from_day=from_day,
            to_day=to_day,
            is_exam_period=is_exam_period,
            previous_changes_this_course=previous_changes
        )
        
        # Calculate faculty inconvenience cost
        faculty_total, faculty_breakdown = self.faculty_cost.calculate(
            change_type=change_type,
            seniority=faculty_seniority,
            preference_violations=faculty_preference_violations,
            travel_time_minutes=travel_time_minutes,
            removes_break=removes_faculty_break
        )
        
        # Calculate admin overhead cost
        admin_total, admin_breakdown = self.admin_cost.calculate(
            num_recipients=num_notification_recipients,
            approval_chain=approval_chain or [],
            documentation_level=documentation_level
        )
        
        # Total change cost
        total_change_cost = student_total + faculty_total + admin_total
        
        # Total benefit
        total_benefit = resource_savings + energy_savings + conflict_resolution_value
        
        # Net benefit
        net_benefit = total_benefit - total_change_cost
        
        # Determine recommendation
        recommendation, reason = self._get_recommendation(
            net_benefit=net_benefit,
            total_change_cost=total_change_cost,
            change_type=change_type,
            is_exam_period=is_exam_period,
            num_students=num_students
        )
        
        # Determine resistance level
        resistance = self._estimate_resistance(
            faculty_seniority=faculty_seniority,
            num_students=num_students,
            change_type=change_type,
            is_exam_period=is_exam_period,
            notice_days=notice_days
        )
        
        return ChangeCostResult(
            student_disruption_cost=student_total,
            student_breakdown=student_breakdown,
            faculty_inconvenience_cost=faculty_total,
            faculty_breakdown=faculty_breakdown,
            admin_overhead_cost=admin_total,
            admin_breakdown=admin_breakdown,
            total_change_cost=total_change_cost,
            resource_savings=resource_savings,
            energy_savings=energy_savings,
            conflict_resolution_value=conflict_resolution_value,
            total_benefit=total_benefit,
            net_benefit=net_benefit,
            recommendation=recommendation,
            recommendation_reason=reason,
            resistance_level=resistance
        )
    
    def _get_recommendation(
        self,
        net_benefit: float,
        total_change_cost: float,
        change_type: ChangeType,
        is_exam_period: bool,
        num_students: int
    ) -> Tuple[str, str]:
        """Determine recommendation based on net benefit and context."""
        
        # Hard block during exam period for disruptive changes
        if is_exam_period and change_type in [ChangeType.DAY_CHANGE, ChangeType.CANCELLATION]:
            return "avoid", "Changes during exam period should be avoided"
        
        # Large student population requires higher threshold
        adjusted_threshold = self.do_nothing_threshold
        if num_students > 100:
            adjusted_threshold *= 1.5
        if num_students > 200:
            adjusted_threshold *= 2.0
        
        # Decision logic
        if net_benefit >= self.thresholds["proceed"]:
            return "proceed", f"Strong positive net benefit ({net_benefit:.1f})"
        
        elif net_benefit >= self.thresholds["caution"]:
            return "caution", f"Moderate net benefit ({net_benefit:.1f}), review recommended"
        
        elif net_benefit >= self.thresholds["avoid"]:
            return "avoid", f"Marginal benefit ({net_benefit:.1f}), change cost likely not justified"
        
        else:
            return "do_nothing", f"Negative net benefit ({net_benefit:.1f}), do not proceed"
    
    def _estimate_resistance(
        self,
        faculty_seniority: str,
        num_students: int,
        change_type: ChangeType,
        is_exam_period: bool,
        notice_days: int
    ) -> ResistanceLevel:
        """Estimate likely stakeholder resistance to this change."""
        
        resistance_score = 0
        
        # Faculty seniority
        seniority_scores = {"junior": 0, "mid": 1, "senior": 2, "professor": 3, "hod": 4}
        resistance_score += seniority_scores.get(faculty_seniority, 1)
        
        # Number of students
        if num_students > 150:
            resistance_score += 2
        elif num_students > 80:
            resistance_score += 1
        
        # Change type severity
        if change_type in [ChangeType.CANCELLATION, ChangeType.DAY_CHANGE]:
            resistance_score += 2
        elif change_type in [ChangeType.BUILDING_CHANGE]:
            resistance_score += 1
        
        # Exam period
        if is_exam_period:
            resistance_score += 3
        
        # Short notice
        if notice_days <= 1:
            resistance_score += 2
        elif notice_days <= 3:
            resistance_score += 1
        
        # Map to level
        if resistance_score <= 1:
            return ResistanceLevel.NONE
        elif resistance_score <= 3:
            return ResistanceLevel.LOW
        elif resistance_score <= 5:
            return ResistanceLevel.MODERATE
        elif resistance_score <= 7:
            return ResistanceLevel.HIGH
        else:
            return ResistanceLevel.VERY_HIGH


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def quick_change_cost_check(
    num_students: int,
    change_type: ChangeType,
    resource_savings: float,
    notice_days: int = 7
) -> Tuple[bool, str]:
    """
    Quick check if a change is worth evaluating in detail.
    
    Returns:
        (should_evaluate, reason)
    """
    calculator = ChangeCostCalculator()
    
    result = calculator.calculate_total_change_cost(
        change_type=change_type,
        num_students=num_students,
        notice_days=notice_days,
        resource_savings=resource_savings
    )
    
    if result.recommendation in ["proceed", "caution"]:
        return True, f"Net benefit: {result.net_benefit:.1f}"
    else:
        return False, result.recommendation_reason


def estimate_notification_chain(
    change_type: ChangeType,
    faculty_seniority: str,
    num_students: int
) -> Tuple[List[str], str]:
    """
    Estimate the approval chain and documentation level needed for a change.
    
    Returns:
        (approval_chain, documentation_level)
    """
    approval_chain = []
    doc_level = "email_record"
    
    # Faculty approval always needed
    approval_chain.append("faculty")
    
    # Change type severity
    if change_type == ChangeType.CANCELLATION:
        approval_chain.append("hod")
        doc_level = "formal_memo"
    elif change_type == ChangeType.DAY_CHANGE:
        if num_students > 100:
            approval_chain.append("hod")
    elif change_type == ChangeType.BUILDING_CHANGE:
        if num_students > 80:
            approval_chain.append("hod")
    
    # Senior faculty changes need higher approval
    if faculty_seniority in ["professor", "hod"]:
        if "dean" not in approval_chain:
            approval_chain.append("hod")
    
    # Large student populations
    if num_students > 150:
        doc_level = "formal_memo"
    
    return approval_chain, doc_level


# ============================================================================
# USAGE EXAMPLE
# ============================================================================

if __name__ == "__main__":
    print("=" * 60)
    print("CHANGE COST MODELING - Example Calculations")
    print("=" * 60)
    
    calculator = ChangeCostCalculator()
    
    # Example 1: Minor room change (likely approved)
    print("\n📋 Example 1: Minor Room Change")
    print("-" * 40)
    result1 = calculator.calculate_total_change_cost(
        change_type=ChangeType.ROOM_CHANGE,
        num_students=40,
        notice_days=7,
        resource_savings=100.0,
        energy_savings=20.0
    )
    print(f"  Students affected: 40")
    print(f"  Change type: Room change")
    print(f"  Notice: 7 days")
    print(f"  Resource savings: 100.0")
    print(f"  ")
    print(f"  Total change cost: {result1.total_change_cost:.1f}")
    print(f"  Total benefit: {result1.total_benefit:.1f}")
    print(f"  Net benefit: {result1.net_benefit:.1f}")
    print(f"  Recommendation: {result1.recommendation.upper()}")
    print(f"  Reason: {result1.recommendation_reason}")
    
    # Example 2: Day change with short notice (likely rejected)
    print("\n📋 Example 2: Day Change (Short Notice)")
    print("-" * 40)
    result2 = calculator.calculate_total_change_cost(
        change_type=ChangeType.DAY_CHANGE,
        num_students=60,
        notice_days=1,
        from_day="Monday",
        to_day="Friday",
        faculty_seniority="senior",
        resource_savings=80.0
    )
    print(f"  Students affected: 60")
    print(f"  Change type: Day change (Mon→Fri)")
    print(f"  Notice: 1 day")
    print(f"  Faculty: Senior")
    print(f"  Resource savings: 80.0")
    print(f"  ")
    print(f"  Total change cost: {result2.total_change_cost:.1f}")
    print(f"  Total benefit: {result2.total_benefit:.1f}")
    print(f"  Net benefit: {result2.net_benefit:.1f}")
    print(f"  Recommendation: {result2.recommendation.upper()}")
    print(f"  Reason: {result2.recommendation_reason}")
    print(f"  Resistance level: {result2.resistance_level.name}")
    
    # Example 3: Exam period change (blocked)
    print("\n📋 Example 3: Change During Exam Period")
    print("-" * 40)
    result3 = calculator.calculate_total_change_cost(
        change_type=ChangeType.DAY_CHANGE,
        num_students=50,
        notice_days=3,
        is_exam_period=True,
        resource_savings=200.0  # Even high savings
    )
    print(f"  Students affected: 50")
    print(f"  Change type: Day change")
    print(f"  Notice: 3 days")
    print(f"  EXAM PERIOD: Yes")
    print(f"  Resource savings: 200.0")
    print(f"  ")
    print(f"  Total change cost: {result3.total_change_cost:.1f}")
    print(f"  Recommendation: {result3.recommendation.upper()}")
    print(f"  Reason: {result3.recommendation_reason}")
    
    print("\n" + "=" * 60)
