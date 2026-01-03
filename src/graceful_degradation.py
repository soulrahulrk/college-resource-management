"""
Graceful Degradation & Failure Handling Module

DESIGN PHILOSOPHY:
Real systems fail. Networks go down. Data is missing. Constraints conflict.
A production system must:
1. NEVER crash silently - always return something useful
2. Return PARTIAL solutions when perfect is impossible
3. RANK compromises by severity
4. Know when to ESCALATE to humans

FAILURE MODES HANDLED:
1. Infeasible optimizations (no valid moves exist)
2. Missing data (attendance, room info, faculty preferences)
3. Conflicting constraints (can't satisfy all requirements)
4. External failures (API timeout, database unreachable)
5. Confidence too low (uncertain recommendations)

GRACEFUL DEGRADATION HIERARCHY:
1. Optimal solution → Apply automatically
2. Good solution with minor compromises → Apply with warning
3. Acceptable solution with trade-offs → Require approval
4. Partial solution → Present options to human
5. No solution → Explain why, suggest manual intervention
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Tuple, Callable
from datetime import datetime
from enum import Enum
import traceback
import logging


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class FailureType(Enum):
    """Types of failures the system can encounter."""
    # Data failures
    MISSING_DATA = "missing_data"
    INVALID_DATA = "invalid_data"
    STALE_DATA = "stale_data"
    
    # Constraint failures
    INFEASIBLE = "infeasible"                    # No solution exists
    CONFLICTING_CONSTRAINTS = "conflicting"      # Can't satisfy all
    OVER_CONSTRAINED = "over_constrained"        # Too many constraints
    
    # External failures
    API_TIMEOUT = "api_timeout"
    DATABASE_ERROR = "database_error"
    NETWORK_ERROR = "network_error"
    
    # Confidence failures
    LOW_CONFIDENCE = "low_confidence"
    AMBIGUOUS_CHOICE = "ambiguous_choice"
    
    # Resource failures
    RESOURCE_UNAVAILABLE = "resource_unavailable"
    CAPACITY_EXCEEDED = "capacity_exceeded"


class DegradationLevel(Enum):
    """Levels of graceful degradation."""
    OPTIMAL = "optimal"           # Best possible solution
    GOOD = "good"                 # Minor compromises
    ACCEPTABLE = "acceptable"     # Notable trade-offs
    PARTIAL = "partial"           # Incomplete solution
    MINIMAL = "minimal"           # Bare minimum functionality
    FAILED = "failed"             # Could not proceed


class EscalationAction(Enum):
    """Actions to take when escalating."""
    LOG_ONLY = "log_only"                    # Record for audit
    NOTIFY_ADMIN = "notify_admin"            # Send alert
    REQUIRE_APPROVAL = "require_approval"    # Block until approved
    IMMEDIATE_REVIEW = "immediate_review"    # Urgent human attention
    ROLLBACK = "rollback"                    # Undo changes


@dataclass
class Compromise:
    """
    A compromise made to achieve a solution.
    """
    constraint_name: str
    original_requirement: str
    compromised_to: str
    severity: float  # 0.0 (minor) to 1.0 (severe)
    impact_description: str
    affected_entities: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict:
        return {
            "constraint": self.constraint_name,
            "original": self.original_requirement,
            "compromised_to": self.compromised_to,
            "severity": self.severity,
            "impact": self.impact_description,
            "affected": self.affected_entities
        }


@dataclass
class PartialSolution:
    """
    A partial solution when optimal is not achievable.
    """
    solution_id: str
    degradation_level: DegradationLevel
    
    # What was achieved
    applied_changes: List[Dict] = field(default_factory=list)
    solved_count: int = 0
    total_attempted: int = 0
    
    # What was compromised
    compromises: List[Compromise] = field(default_factory=list)
    
    # What couldn't be solved
    unsolved_items: List[Dict] = field(default_factory=list)
    unsolved_reasons: Dict[str, str] = field(default_factory=dict)
    
    # Scoring
    solution_quality: float = 0.0  # 0.0 to 1.0
    confidence: float = 0.0
    
    # Human guidance
    manual_intervention_needed: List[str] = field(default_factory=list)
    suggested_actions: List[str] = field(default_factory=list)
    
    def add_compromise(
        self,
        constraint: str,
        original: str,
        compromised: str,
        severity: float,
        impact: str,
        affected: List[str] = None
    ):
        """Add a compromise to the solution."""
        self.compromises.append(Compromise(
            constraint_name=constraint,
            original_requirement=original,
            compromised_to=compromised,
            severity=severity,
            impact_description=impact,
            affected_entities=affected or []
        ))
    
    def calculate_quality(self):
        """Calculate overall solution quality."""
        if self.total_attempted == 0:
            self.solution_quality = 0.0
            return
        
        # Base quality from success rate
        success_rate = self.solved_count / self.total_attempted
        
        # Penalty for compromises
        compromise_penalty = sum(c.severity for c in self.compromises) * 0.1
        
        # Final quality
        self.solution_quality = max(0, success_rate - compromise_penalty)
        
        # Set degradation level based on quality
        if self.solution_quality >= 0.95:
            self.degradation_level = DegradationLevel.OPTIMAL
        elif self.solution_quality >= 0.8:
            self.degradation_level = DegradationLevel.GOOD
        elif self.solution_quality >= 0.6:
            self.degradation_level = DegradationLevel.ACCEPTABLE
        elif self.solution_quality >= 0.3:
            self.degradation_level = DegradationLevel.PARTIAL
        elif self.solution_quality > 0:
            self.degradation_level = DegradationLevel.MINIMAL
        else:
            self.degradation_level = DegradationLevel.FAILED
    
    def to_dict(self) -> Dict:
        return {
            "solution_id": self.solution_id,
            "degradation_level": self.degradation_level.value,
            "quality": self.solution_quality,
            "confidence": self.confidence,
            "solved": f"{self.solved_count}/{self.total_attempted}",
            "applied_changes": self.applied_changes,
            "compromises": [c.to_dict() for c in self.compromises],
            "unsolved": self.unsolved_items,
            "unsolved_reasons": self.unsolved_reasons,
            "needs_human": self.manual_intervention_needed,
            "suggestions": self.suggested_actions
        }


@dataclass
class FailureContext:
    """
    Context information about a failure.
    """
    failure_type: FailureType
    timestamp: datetime = field(default_factory=datetime.now)
    
    # What failed
    operation: str = ""
    component: str = ""
    
    # Details
    error_message: str = ""
    error_code: Optional[str] = None
    stack_trace: Optional[str] = None
    
    # Impact
    affected_operations: List[str] = field(default_factory=list)
    data_affected: Dict[str, Any] = field(default_factory=dict)
    
    # Recovery
    recovery_attempted: bool = False
    recovery_successful: bool = False
    recovery_method: str = ""
    
    def to_dict(self) -> Dict:
        return {
            "type": self.failure_type.value,
            "timestamp": self.timestamp.isoformat(),
            "operation": self.operation,
            "component": self.component,
            "error": self.error_message,
            "error_code": self.error_code,
            "affected_ops": self.affected_operations,
            "recovery": {
                "attempted": self.recovery_attempted,
                "successful": self.recovery_successful,
                "method": self.recovery_method
            }
        }


class GracefulDegradationHandler:
    """
    Main handler for graceful degradation.
    
    Usage:
        handler = GracefulDegradationHandler()
        
        # Wrap risky operations
        result = handler.with_fallback(
            primary=lambda: optimize_schedule(data),
            fallback=lambda: get_cached_schedule(),
            failure_type=FailureType.API_TIMEOUT
        )
        
        # Build partial solutions
        partial = handler.build_partial_solution(
            solved_items=[...],
            failed_items=[...],
            compromises=[...]
        )
    """
    
    def __init__(
        self,
        escalation_callback: Optional[Callable] = None,
        log_failures: bool = True
    ):
        self.escalation_callback = escalation_callback
        self.log_failures = log_failures
        self.failure_history: List[FailureContext] = []
        
        # Thresholds
        self.confidence_threshold = 0.7
        self.compromise_severity_threshold = 0.5
        self.escalation_threshold = 0.3  # Quality below this triggers escalation
    
    def with_fallback(
        self,
        primary: Callable,
        fallback: Callable,
        failure_type: FailureType,
        context: Dict = None
    ) -> Tuple[Any, Optional[FailureContext]]:
        """
        Execute primary operation with fallback on failure.
        
        Returns:
            (result, failure_context) - failure_context is None if primary succeeded
        """
        try:
            result = primary()
            return result, None
        
        except Exception as e:
            # Log the failure
            failure = FailureContext(
                failure_type=failure_type,
                operation=str(primary),
                error_message=str(e),
                stack_trace=traceback.format_exc() if self.log_failures else None,
                data_affected=context or {}
            )
            self.failure_history.append(failure)
            
            logger.warning(f"Primary operation failed: {e}. Attempting fallback.")
            
            # Try fallback
            try:
                result = fallback()
                failure.recovery_attempted = True
                failure.recovery_successful = True
                failure.recovery_method = "fallback"
                return result, failure
            
            except Exception as fallback_error:
                failure.recovery_attempted = True
                failure.recovery_successful = False
                logger.error(f"Fallback also failed: {fallback_error}")
                
                # Return None with failure context
                return None, failure
    
    def with_retry(
        self,
        operation: Callable,
        max_retries: int = 3,
        failure_type: FailureType = FailureType.API_TIMEOUT
    ) -> Tuple[Any, int, Optional[FailureContext]]:
        """
        Retry an operation multiple times.
        
        Returns:
            (result, attempts, failure_context)
        """
        last_error = None
        
        for attempt in range(1, max_retries + 1):
            try:
                result = operation()
                return result, attempt, None
            except Exception as e:
                last_error = e
                logger.warning(f"Attempt {attempt}/{max_retries} failed: {e}")
        
        # All retries failed
        failure = FailureContext(
            failure_type=failure_type,
            operation=str(operation),
            error_message=str(last_error),
            recovery_attempted=True,
            recovery_successful=False,
            recovery_method=f"retry_{max_retries}_times"
        )
        self.failure_history.append(failure)
        
        return None, max_retries, failure
    
    def build_partial_solution(
        self,
        solution_id: str,
        solved_items: List[Dict],
        failed_items: List[Dict],
        compromises: List[Compromise] = None,
        confidence: float = 0.8
    ) -> PartialSolution:
        """
        Build a partial solution from solved and failed items.
        """
        total = len(solved_items) + len(failed_items)
        
        solution = PartialSolution(
            solution_id=solution_id,
            degradation_level=DegradationLevel.PARTIAL,
            applied_changes=solved_items,
            solved_count=len(solved_items),
            total_attempted=total,
            compromises=compromises or [],
            unsolved_items=failed_items,
            confidence=confidence
        )
        
        # Add reasons for unsolved items
        for item in failed_items:
            item_id = item.get("id", str(item))
            reason = item.get("reason", "Unknown")
            solution.unsolved_reasons[item_id] = reason
        
        # Calculate quality
        solution.calculate_quality()
        
        # Generate suggestions
        solution.suggested_actions = self._generate_suggestions(solution)
        
        # Determine if human needed
        if solution.degradation_level in [DegradationLevel.PARTIAL, DegradationLevel.MINIMAL]:
            solution.manual_intervention_needed = [
                f"Review {len(failed_items)} unsolved items",
                "Consider relaxing constraints"
            ]
        
        return solution
    
    def _generate_suggestions(self, solution: PartialSolution) -> List[str]:
        """Generate actionable suggestions based on the partial solution."""
        suggestions = []
        
        # Based on compromises
        severe_compromises = [c for c in solution.compromises if c.severity > 0.7]
        if severe_compromises:
            suggestions.append(f"Review {len(severe_compromises)} severe compromises")
        
        # Based on unsolved items
        if solution.unsolved_items:
            common_reasons = {}
            for reason in solution.unsolved_reasons.values():
                common_reasons[reason] = common_reasons.get(reason, 0) + 1
            
            most_common = max(common_reasons, key=common_reasons.get, default=None)
            if most_common:
                suggestions.append(f"Most common failure: {most_common} ({common_reasons[most_common]} items)")
        
        # Based on quality
        if solution.solution_quality < 0.5:
            suggestions.append("Consider manual scheduling for remaining items")
        
        return suggestions
    
    def should_escalate(
        self,
        solution: PartialSolution = None,
        failure: FailureContext = None,
        confidence: float = None
    ) -> Tuple[bool, EscalationAction, str]:
        """
        Determine if escalation is needed.
        
        Returns:
            (should_escalate, action, reason)
        """
        # Check confidence
        if confidence is not None and confidence < self.confidence_threshold:
            return True, EscalationAction.REQUIRE_APPROVAL, f"Low confidence: {confidence:.0%}"
        
        # Check solution quality
        if solution:
            if solution.degradation_level == DegradationLevel.FAILED:
                return True, EscalationAction.IMMEDIATE_REVIEW, "Solution failed completely"
            
            if solution.degradation_level == DegradationLevel.MINIMAL:
                return True, EscalationAction.NOTIFY_ADMIN, "Solution quality is minimal"
            
            severe_compromises = [c for c in solution.compromises if c.severity > self.compromise_severity_threshold]
            if len(severe_compromises) > 2:
                return True, EscalationAction.REQUIRE_APPROVAL, f"{len(severe_compromises)} severe compromises"
        
        # Check failure severity
        if failure:
            critical_types = [FailureType.DATABASE_ERROR, FailureType.INFEASIBLE]
            if failure.failure_type in critical_types and not failure.recovery_successful:
                return True, EscalationAction.IMMEDIATE_REVIEW, f"Critical failure: {failure.failure_type.value}"
        
        return False, EscalationAction.LOG_ONLY, ""
    
    def escalate(
        self,
        action: EscalationAction,
        reason: str,
        context: Dict = None
    ):
        """
        Escalate an issue.
        """
        logger.warning(f"ESCALATION ({action.value}): {reason}")
        
        if self.escalation_callback:
            self.escalation_callback(action, reason, context)
    
    def handle_infeasible(
        self,
        attempted_operation: str,
        constraints_checked: List[Dict],
        reason: str
    ) -> PartialSolution:
        """
        Handle an infeasible optimization request.
        
        Returns a solution that explains what was tried and why it failed.
        """
        logger.warning(f"Infeasible: {attempted_operation} - {reason}")
        
        # Create failed solution
        solution = PartialSolution(
            solution_id=f"infeasible_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            degradation_level=DegradationLevel.FAILED,
            solved_count=0,
            total_attempted=1,
            confidence=0.0
        )
        
        solution.unsolved_items = [{
            "operation": attempted_operation,
            "reason": reason
        }]
        solution.unsolved_reasons[attempted_operation] = reason
        
        # Suggest relaxing constraints
        failing_constraints = [c for c in constraints_checked if not c.get("passed", True)]
        if failing_constraints:
            for c in failing_constraints[:3]:  # Top 3
                solution.suggested_actions.append(
                    f"Consider relaxing: {c.get('constraint', 'unknown')}"
                )
        
        solution.manual_intervention_needed = [
            "Manual scheduling required",
            "Consider alternative time slots or rooms"
        ]
        
        return solution
    
    def handle_missing_data(
        self,
        missing_fields: List[str],
        operation: str,
        default_values: Dict = None
    ) -> Tuple[Dict, FailureContext]:
        """
        Handle missing data by using defaults.
        
        Returns:
            (defaults_used, failure_context)
        """
        failure = FailureContext(
            failure_type=FailureType.MISSING_DATA,
            operation=operation,
            error_message=f"Missing fields: {', '.join(missing_fields)}",
            data_affected={"missing": missing_fields}
        )
        
        defaults_used = {}
        if default_values:
            for field in missing_fields:
                if field in default_values:
                    defaults_used[field] = default_values[field]
                    failure.recovery_method = "default_values"
            
            failure.recovery_attempted = True
            failure.recovery_successful = len(defaults_used) == len(missing_fields)
        
        self.failure_history.append(failure)
        
        return defaults_used, failure
    
    def get_failure_summary(self) -> Dict:
        """Get summary of all failures encountered."""
        if not self.failure_history:
            return {"total_failures": 0}
        
        by_type = {}
        recovered = 0
        
        for f in self.failure_history:
            type_name = f.failure_type.value
            by_type[type_name] = by_type.get(type_name, 0) + 1
            if f.recovery_successful:
                recovered += 1
        
        return {
            "total_failures": len(self.failure_history),
            "recovered": recovered,
            "recovery_rate": recovered / len(self.failure_history),
            "by_type": by_type,
            "most_recent": self.failure_history[-1].to_dict() if self.failure_history else None
        }


# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def safe_operation(
    operation: Callable,
    default: Any = None,
    failure_type: FailureType = FailureType.API_TIMEOUT,
    log_error: bool = True
) -> Tuple[Any, Optional[str]]:
    """
    Execute an operation safely, returning default on failure.
    
    Returns:
        (result_or_default, error_message_or_none)
    """
    try:
        return operation(), None
    except Exception as e:
        if log_error:
            logger.error(f"Safe operation failed: {e}")
        return default, str(e)


def rank_compromises(compromises: List[Compromise]) -> List[Compromise]:
    """Rank compromises by severity (worst first)."""
    return sorted(compromises, key=lambda c: c.severity, reverse=True)


def generate_degradation_report(solution: PartialSolution) -> str:
    """Generate human-readable degradation report."""
    lines = []
    
    level_emoji = {
        DegradationLevel.OPTIMAL: "✅",
        DegradationLevel.GOOD: "🟢",
        DegradationLevel.ACCEPTABLE: "🟡",
        DegradationLevel.PARTIAL: "🟠",
        DegradationLevel.MINIMAL: "🔴",
        DegradationLevel.FAILED: "⛔"
    }
    
    emoji = level_emoji.get(solution.degradation_level, "❓")
    lines.append(f"{emoji} **Solution Quality: {solution.degradation_level.value.upper()}**")
    lines.append(f"Success Rate: {solution.solved_count}/{solution.total_attempted} ({solution.solution_quality:.0%})")
    lines.append("")
    
    if solution.compromises:
        lines.append(f"**Compromises Made: {len(solution.compromises)}**")
        for c in rank_compromises(solution.compromises)[:5]:
            severity_bar = "█" * int(c.severity * 5) + "░" * (5 - int(c.severity * 5))
            lines.append(f"  [{severity_bar}] {c.constraint_name}: {c.impact_description}")
        lines.append("")
    
    if solution.unsolved_items:
        lines.append(f"**Unsolved Items: {len(solution.unsolved_items)}**")
        for item in solution.unsolved_items[:3]:
            reason = solution.unsolved_reasons.get(item.get("id", str(item)), "Unknown")
            lines.append(f"  ✗ {item.get('id', item)}: {reason}")
        lines.append("")
    
    if solution.manual_intervention_needed:
        lines.append("**⚠️ Manual Intervention Needed:**")
        for need in solution.manual_intervention_needed:
            lines.append(f"  • {need}")
        lines.append("")
    
    if solution.suggested_actions:
        lines.append("**Suggested Actions:**")
        for action in solution.suggested_actions:
            lines.append(f"  → {action}")
    
    return "\n".join(lines)


# ============================================================================
# USAGE EXAMPLE
# ============================================================================

if __name__ == "__main__":
    print("=" * 70)
    print("GRACEFUL DEGRADATION - Example")
    print("=" * 70)
    
    handler = GracefulDegradationHandler()
    
    # Example 1: Operation with fallback
    print("\n📋 Example 1: Operation with Fallback")
    print("-" * 50)
    
    def risky_operation():
        raise ConnectionError("Database timeout")
    
    def safe_fallback():
        return {"data": "cached_value", "source": "cache"}
    
    result, failure = handler.with_fallback(
        primary=risky_operation,
        fallback=safe_fallback,
        failure_type=FailureType.DATABASE_ERROR
    )
    
    print(f"  Result: {result}")
    print(f"  Failure occurred: {failure is not None}")
    if failure:
        print(f"  Recovery successful: {failure.recovery_successful}")
    
    # Example 2: Build partial solution
    print("\n📋 Example 2: Partial Solution")
    print("-" * 50)
    
    solved = [
        {"id": "move_1", "action": "Move CS101 to Room A"},
        {"id": "move_2", "action": "Move CS102 to Room B"},
    ]
    
    failed = [
        {"id": "move_3", "reason": "No available room with capacity > 100"},
        {"id": "move_4", "reason": "Faculty conflict cannot be resolved"},
    ]
    
    compromises = [
        Compromise(
            constraint_name="preferred_time",
            original_requirement="10 AM slot",
            compromised_to="2 PM slot",
            severity=0.3,
            impact_description="Students have longer lunch break",
            affected_entities=["CS101"]
        ),
        Compromise(
            constraint_name="same_building",
            original_requirement="Block A",
            compromised_to="Block B",
            severity=0.6,
            impact_description="5 minute walk between classes",
            affected_entities=["Dr. Smith"]
        )
    ]
    
    solution = handler.build_partial_solution(
        solution_id="opt_001",
        solved_items=solved,
        failed_items=failed,
        compromises=compromises,
        confidence=0.75
    )
    
    print(generate_degradation_report(solution))
    
    # Example 3: Escalation check
    print("\n📋 Example 3: Escalation Check")
    print("-" * 50)
    
    should_esc, action, reason = handler.should_escalate(solution=solution)
    print(f"  Should escalate: {should_esc}")
    print(f"  Action: {action.value}")
    print(f"  Reason: {reason}")
    
    # Summary
    print("\n📊 Failure Summary:")
    print("-" * 50)
    summary = handler.get_failure_summary()
    for k, v in summary.items():
        print(f"  {k}: {v}")
    
    print("\n" + "=" * 70)
