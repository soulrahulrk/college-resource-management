"""
Temporal State & Feedback Loop Module

CRITICAL CONCEPT:
The system is NOT a one-shot optimizer. It operates in DISCRETE TIME STEPS.

Each step:
1. OBSERVE current state (utilization, conflicts, attendance)
2. EVALUATE against goals (target utilization, max waste)
3. DECIDE if optimization is needed
4. ACT if decision is yes
5. FEEDBACK from results to improve future decisions

This creates a CONTROL LOOP that:
- Tracks state evolution over time
- Learns from prediction errors
- Adjusts thresholds based on outcomes
- Maintains history for analysis

TIME SCALE:
- Micro: Per-class feedback (attendance vs prediction)
- Daily: Utilization reports, conflict counts
- Weekly: Optimization cycles, trend analysis
- Semester: Model recalibration, policy updates

INDIAN ACADEMIC CALENDAR AWARENESS:
- Pre-exam periods: Restrict changes
- Post-exam: Good time for optimization
- Festival weeks: Low attendance expected
- Vacation: Maintenance window
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Tuple, Callable
from datetime import datetime, timedelta
from enum import Enum
import uuid
import statistics
import json


class TimeStep(Enum):
    """Granularity of time steps."""
    CLASS = "class"           # Individual class period
    DAY = "day"               # Daily aggregation
    WEEK = "week"             # Weekly cycle
    MONTH = "month"           # Monthly review
    SEMESTER = "semester"     # Semester-level


class AcademicPeriod(Enum):
    """Academic calendar periods (Indian context)."""
    REGULAR = "regular"                # Normal classes
    PRE_INTERNAL = "pre_internal"      # Week before internal exams
    INTERNAL_EXAM = "internal_exam"    # Internal exam week
    POST_INTERNAL = "post_internal"    # Week after internals
    PRE_EXTERNAL = "pre_external"      # Before university exams
    EXTERNAL_EXAM = "external_exam"    # University exam period
    VACATION = "vacation"              # Holiday period
    FESTIVAL = "festival"              # Festival week
    ORIENTATION = "orientation"        # New semester start


class OptimizationTrigger(Enum):
    """What triggers an optimization run."""
    SCHEDULED = "scheduled"            # Regular scheduled run
    THRESHOLD_BREACH = "threshold"     # Metric exceeded threshold
    MANUAL = "manual"                  # User-initiated
    EMERGENCY = "emergency"            # Room failure, etc.
    FEEDBACK_DRIVEN = "feedback"       # Learning-based trigger


@dataclass
class StateMetrics:
    """
    Metrics that define system state at a point in time.
    """
    timestamp: datetime = field(default_factory=datetime.now)
    time_step: int = 0
    
    # Utilization metrics
    overall_utilization: float = 0.0        # 0-1
    room_utilization: Dict[str, float] = field(default_factory=dict)
    
    # Waste metrics
    total_waste_score: float = 0.0
    capacity_waste: float = 0.0             # Unused seats
    energy_waste: float = 0.0               # Unnecessary energy
    
    # Conflict metrics
    hard_conflicts: int = 0
    soft_conflicts: int = 0
    conflict_details: List[Dict] = field(default_factory=list)
    
    # Attendance metrics
    avg_attendance_rate: float = 0.0
    attendance_prediction_error: float = 0.0  # MAE of predictions
    
    # Energy metrics
    total_energy_kwh: float = 0.0
    energy_cost: float = 0.0
    
    # Health metrics
    rooms_at_risk: int = 0
    avg_room_health: float = 1.0
    
    def to_dict(self) -> Dict:
        return {
            "timestamp": self.timestamp.isoformat(),
            "time_step": self.time_step,
            "utilization": {
                "overall": self.overall_utilization,
                "by_room": self.room_utilization
            },
            "waste": {
                "total": self.total_waste_score,
                "capacity": self.capacity_waste,
                "energy": self.energy_waste
            },
            "conflicts": {
                "hard": self.hard_conflicts,
                "soft": self.soft_conflicts
            },
            "attendance": {
                "avg_rate": self.avg_attendance_rate,
                "prediction_error": self.attendance_prediction_error
            },
            "energy": {
                "kwh": self.total_energy_kwh,
                "cost": self.energy_cost
            },
            "health": {
                "rooms_at_risk": self.rooms_at_risk,
                "avg_health": self.avg_room_health
            }
        }


@dataclass
class Goal:
    """
    A goal the system is trying to achieve.
    """
    goal_id: str
    name: str
    metric_name: str
    target_value: float
    direction: str = "minimize"  # 'minimize', 'maximize', 'target'
    priority: float = 1.0        # Higher = more important
    tolerance: float = 0.05      # Acceptable deviation
    
    # For trend tracking
    historical_values: List[Tuple[datetime, float]] = field(default_factory=list)
    
    def is_met(self, current_value: float) -> bool:
        """Check if goal is currently met."""
        if self.direction == "minimize":
            return current_value <= self.target_value * (1 + self.tolerance)
        elif self.direction == "maximize":
            return current_value >= self.target_value * (1 - self.tolerance)
        else:  # target
            return abs(current_value - self.target_value) / self.target_value <= self.tolerance
    
    def get_gap(self, current_value: float) -> float:
        """Get gap between current and target."""
        if self.direction == "minimize":
            return max(0, current_value - self.target_value)
        elif self.direction == "maximize":
            return max(0, self.target_value - current_value)
        else:
            return abs(current_value - self.target_value)
    
    def track_value(self, value: float, timestamp: datetime = None):
        """Track historical value."""
        if timestamp is None:
            timestamp = datetime.now()
        self.historical_values.append((timestamp, value))
        # Keep last 100 values
        if len(self.historical_values) > 100:
            self.historical_values = self.historical_values[-100:]
    
    def get_trend(self) -> str:
        """Get trend direction based on recent values."""
        if len(self.historical_values) < 3:
            return "insufficient_data"
        
        recent = [v for _, v in self.historical_values[-10:]]
        older = [v for _, v in self.historical_values[-20:-10]] if len(self.historical_values) > 10 else recent
        
        recent_avg = statistics.mean(recent)
        older_avg = statistics.mean(older) if older else recent_avg
        
        change = (recent_avg - older_avg) / older_avg if older_avg != 0 else 0
        
        if abs(change) < 0.05:
            return "stable"
        elif change > 0:
            return "increasing" if self.direction == "maximize" else "worsening"
        else:
            return "decreasing" if self.direction == "minimize" else "worsening"


@dataclass
class SystemState:
    """
    Complete system state at a discrete time step.
    """
    state_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    time_step: int = 0
    timestamp: datetime = field(default_factory=datetime.now)
    
    # Metrics
    metrics: StateMetrics = field(default_factory=StateMetrics)
    
    # Academic context
    academic_period: AcademicPeriod = AcademicPeriod.REGULAR
    
    # Goal status
    goals_met: Dict[str, bool] = field(default_factory=dict)
    goal_gaps: Dict[str, float] = field(default_factory=dict)
    
    # Optimization status
    optimization_needed: bool = False
    optimization_trigger: Optional[OptimizationTrigger] = None
    last_optimization_step: Optional[int] = None
    
    # Transition info
    previous_state_id: Optional[str] = None
    transition_reason: str = ""
    
    def to_dict(self) -> Dict:
        return {
            "state_id": self.state_id,
            "time_step": self.time_step,
            "timestamp": self.timestamp.isoformat(),
            "metrics": self.metrics.to_dict(),
            "academic_period": self.academic_period.value,
            "goals": {
                "met": self.goals_met,
                "gaps": self.goal_gaps
            },
            "optimization": {
                "needed": self.optimization_needed,
                "trigger": self.optimization_trigger.value if self.optimization_trigger else None,
                "last_step": self.last_optimization_step
            },
            "transition": {
                "from": self.previous_state_id,
                "reason": self.transition_reason
            }
        }


@dataclass
class FeedbackRecord:
    """
    Record of feedback from actual outcomes vs predictions.
    """
    timestamp: datetime = field(default_factory=datetime.now)
    feedback_type: str = ""  # 'attendance', 'utilization', 'conflict', etc.
    
    # Prediction vs actual
    predicted_value: float = 0.0
    actual_value: float = 0.0
    error: float = 0.0
    
    # Context
    context: Dict[str, Any] = field(default_factory=dict)
    
    # Learning
    adjustment_made: bool = False
    adjustment_details: str = ""
    
    def calculate_error(self):
        """Calculate prediction error."""
        self.error = self.actual_value - self.predicted_value


class TemporalStateManager:
    """
    Manages system state evolution over time.
    
    This is the CORE of the feedback loop:
    1. Track state transitions
    2. Evaluate goal progress
    3. Trigger optimizations when needed
    4. Learn from feedback
    """
    
    def __init__(self):
        self.current_step: int = 0
        self.current_state: Optional[SystemState] = None
        self.state_history: List[SystemState] = []
        
        # Goals
        self.goals: Dict[str, Goal] = {}
        self._initialize_default_goals()
        
        # Feedback
        self.feedback_history: List[FeedbackRecord] = []
        
        # Configuration
        self.optimization_cooldown_steps: int = 5  # Min steps between optimizations
        self.feedback_window_size: int = 20        # Feedback records to consider
        
        # Learning parameters (adjustable based on feedback)
        self.attendance_factor_adjustment_rate: float = 0.1
        self.threshold_adjustment_rate: float = 0.05
        
        # Academic calendar (simplified)
        self.academic_calendar: Dict[Tuple[int, int], AcademicPeriod] = {}
        self._initialize_academic_calendar()
    
    def _initialize_default_goals(self):
        """Set up default optimization goals."""
        self.goals = {
            "utilization": Goal(
                goal_id="util_target",
                name="Room Utilization",
                metric_name="overall_utilization",
                target_value=0.75,
                direction="maximize",
                priority=1.0
            ),
            "waste": Goal(
                goal_id="waste_target",
                name="Minimize Waste",
                metric_name="total_waste_score",
                target_value=100,  # Arbitrary scale
                direction="minimize",
                priority=0.9
            ),
            "conflicts": Goal(
                goal_id="conflict_target",
                name="Zero Hard Conflicts",
                metric_name="hard_conflicts",
                target_value=0,
                direction="minimize",
                priority=1.0
            ),
            "energy": Goal(
                goal_id="energy_target",
                name="Energy Efficiency",
                metric_name="energy_waste",
                target_value=50,
                direction="minimize",
                priority=0.7
            ),
            "prediction_accuracy": Goal(
                goal_id="accuracy_target",
                name="Prediction Accuracy",
                metric_name="attendance_prediction_error",
                target_value=5.0,  # Mean absolute error
                direction="minimize",
                priority=0.6
            )
        }
    
    def _initialize_academic_calendar(self):
        """
        Initialize academic calendar (Indian semester pattern).
        Month-week -> Period mapping.
        """
        # Odd semester (Jul-Dec)
        self.academic_calendar[(7, 1)] = AcademicPeriod.ORIENTATION
        self.academic_calendar[(7, 2)] = AcademicPeriod.REGULAR
        self.academic_calendar[(8, 3)] = AcademicPeriod.PRE_INTERNAL
        self.academic_calendar[(8, 4)] = AcademicPeriod.INTERNAL_EXAM
        self.academic_calendar[(9, 1)] = AcademicPeriod.POST_INTERNAL
        self.academic_calendar[(10, 4)] = AcademicPeriod.FESTIVAL  # Diwali week
        self.academic_calendar[(11, 3)] = AcademicPeriod.PRE_INTERNAL
        self.academic_calendar[(11, 4)] = AcademicPeriod.INTERNAL_EXAM
        self.academic_calendar[(12, 1)] = AcademicPeriod.PRE_EXTERNAL
        self.academic_calendar[(12, 2)] = AcademicPeriod.EXTERNAL_EXAM
        self.academic_calendar[(12, 4)] = AcademicPeriod.VACATION
        
        # Even semester (Jan-Jun)
        self.academic_calendar[(1, 2)] = AcademicPeriod.REGULAR
        self.academic_calendar[(2, 4)] = AcademicPeriod.PRE_INTERNAL
        self.academic_calendar[(3, 1)] = AcademicPeriod.INTERNAL_EXAM
        self.academic_calendar[(3, 3)] = AcademicPeriod.FESTIVAL  # Holi
        self.academic_calendar[(4, 3)] = AcademicPeriod.PRE_INTERNAL
        self.academic_calendar[(4, 4)] = AcademicPeriod.INTERNAL_EXAM
        self.academic_calendar[(5, 2)] = AcademicPeriod.PRE_EXTERNAL
        self.academic_calendar[(5, 3)] = AcademicPeriod.EXTERNAL_EXAM
        self.academic_calendar[(6, 1)] = AcademicPeriod.VACATION
    
    def get_academic_period(self, date: datetime = None) -> AcademicPeriod:
        """Get academic period for a date."""
        if date is None:
            date = datetime.now()
        
        month = date.month
        week = (date.day - 1) // 7 + 1
        
        return self.academic_calendar.get(
            (month, week),
            AcademicPeriod.REGULAR
        )
    
    def observe(
        self,
        metrics: StateMetrics,
        date: datetime = None
    ) -> SystemState:
        """
        Observe current state and create new state snapshot.
        
        This is the first step in the control loop.
        """
        date = date or datetime.now()
        self.current_step += 1
        
        # Create new state
        new_state = SystemState(
            time_step=self.current_step,
            timestamp=date,
            metrics=metrics,
            academic_period=self.get_academic_period(date),
            previous_state_id=self.current_state.state_id if self.current_state else None,
            transition_reason="time_step_advance"
        )
        
        # Evaluate goals
        self._evaluate_goals(new_state)
        
        # Determine if optimization needed
        self._check_optimization_needed(new_state)
        
        # Update tracking
        self.state_history.append(new_state)
        self.current_state = new_state
        
        # Track goal values
        for goal_id, goal in self.goals.items():
            metric_value = self._get_metric_value(metrics, goal.metric_name)
            if metric_value is not None:
                goal.track_value(metric_value, date)
        
        return new_state
    
    def _get_metric_value(self, metrics: StateMetrics, metric_name: str) -> Optional[float]:
        """Get metric value by name."""
        mapping = {
            "overall_utilization": metrics.overall_utilization,
            "total_waste_score": metrics.total_waste_score,
            "capacity_waste": metrics.capacity_waste,
            "energy_waste": metrics.energy_waste,
            "hard_conflicts": metrics.hard_conflicts,
            "soft_conflicts": metrics.soft_conflicts,
            "attendance_prediction_error": metrics.attendance_prediction_error,
            "avg_attendance_rate": metrics.avg_attendance_rate,
            "energy_cost": metrics.energy_cost,
        }
        return mapping.get(metric_name)
    
    def _evaluate_goals(self, state: SystemState):
        """Evaluate all goals against current state."""
        for goal_id, goal in self.goals.items():
            current_value = self._get_metric_value(state.metrics, goal.metric_name)
            if current_value is not None:
                state.goals_met[goal_id] = goal.is_met(current_value)
                state.goal_gaps[goal_id] = goal.get_gap(current_value)
    
    def _check_optimization_needed(self, state: SystemState):
        """Determine if optimization should be triggered."""
        # Don't optimize during certain periods
        if state.academic_period in [
            AcademicPeriod.INTERNAL_EXAM,
            AcademicPeriod.EXTERNAL_EXAM,
            AcademicPeriod.VACATION
        ]:
            state.optimization_needed = False
            return
        
        # Check cooldown
        if state.last_optimization_step is not None:
            steps_since = state.time_step - state.last_optimization_step
            if steps_since < self.optimization_cooldown_steps:
                state.optimization_needed = False
                return
        
        # Check if goals are not met
        unmet_high_priority = [
            goal_id for goal_id, met in state.goals_met.items()
            if not met and self.goals[goal_id].priority >= 0.8
        ]
        
        if unmet_high_priority:
            state.optimization_needed = True
            state.optimization_trigger = OptimizationTrigger.THRESHOLD_BREACH
            return
        
        # Check if waste is significant
        if state.metrics.total_waste_score > 200:  # Threshold
            state.optimization_needed = True
            state.optimization_trigger = OptimizationTrigger.THRESHOLD_BREACH
            return
        
        # Check conflicts
        if state.metrics.hard_conflicts > 0:
            state.optimization_needed = True
            state.optimization_trigger = OptimizationTrigger.THRESHOLD_BREACH
            return
        
        state.optimization_needed = False
    
    def record_feedback(
        self,
        feedback_type: str,
        predicted: float,
        actual: float,
        context: Dict = None
    ) -> FeedbackRecord:
        """
        Record feedback from actual outcomes.
        
        This enables learning and model calibration.
        """
        feedback = FeedbackRecord(
            feedback_type=feedback_type,
            predicted_value=predicted,
            actual_value=actual,
            context=context or {}
        )
        feedback.calculate_error()
        
        self.feedback_history.append(feedback)
        
        # Trim history
        if len(self.feedback_history) > 1000:
            self.feedback_history = self.feedback_history[-1000:]
        
        return feedback
    
    def get_learning_adjustments(self) -> Dict[str, float]:
        """
        Analyze recent feedback and suggest parameter adjustments.
        
        This is the LEARNING part of the feedback loop.
        """
        if len(self.feedback_history) < self.feedback_window_size:
            return {}
        
        recent = self.feedback_history[-self.feedback_window_size:]
        adjustments = {}
        
        # Group by feedback type
        by_type = {}
        for f in recent:
            if f.feedback_type not in by_type:
                by_type[f.feedback_type] = []
            by_type[f.feedback_type].append(f)
        
        # Analyze attendance predictions
        if "attendance" in by_type:
            att_feedback = by_type["attendance"]
            avg_error = statistics.mean([f.error for f in att_feedback])
            
            # If consistently under-predicting, increase attendance factor
            if avg_error > 5:  # Actual > Predicted by 5+ students
                adjustments["attendance_base_factor"] = 0.05  # Increase by 5%
            elif avg_error < -5:  # Over-predicting
                adjustments["attendance_base_factor"] = -0.05
        
        # Analyze utilization
        if "utilization" in by_type:
            util_feedback = by_type["utilization"]
            avg_error = statistics.mean([f.error for f in util_feedback])
            
            if avg_error > 0.1:  # Under-utilizing
                adjustments["utilization_target"] = -0.05
            elif avg_error < -0.1:  # Over-utilizing (rare)
                adjustments["utilization_target"] = 0.05
        
        return adjustments
    
    def apply_learning(self, adjustments: Dict[str, float]):
        """Apply learned adjustments to system parameters."""
        for param, adjustment in adjustments.items():
            if param == "attendance_base_factor":
                # Would adjust attendance prediction model
                pass  # Integration point
            elif param == "utilization_target":
                if "utilization" in self.goals:
                    current = self.goals["utilization"].target_value
                    self.goals["utilization"].target_value = min(0.95, max(0.5, current + adjustment))
    
    def get_state_summary(self) -> Dict:
        """Get summary of current state and trends."""
        if not self.current_state:
            return {"status": "no_state"}
        
        summary = {
            "current_step": self.current_step,
            "timestamp": self.current_state.timestamp.isoformat(),
            "academic_period": self.current_state.academic_period.value,
            "optimization_needed": self.current_state.optimization_needed,
            "goals": {}
        }
        
        for goal_id, goal in self.goals.items():
            summary["goals"][goal_id] = {
                "name": goal.name,
                "target": goal.target_value,
                "met": self.current_state.goals_met.get(goal_id, False),
                "gap": self.current_state.goal_gaps.get(goal_id, 0),
                "trend": goal.get_trend()
            }
        
        return summary
    
    def get_trend_report(self) -> str:
        """Generate trend report for analysis."""
        if len(self.state_history) < 5:
            return "Insufficient data for trend analysis"
        
        lines = ["📈 **Trend Report**\n"]
        
        for goal_id, goal in self.goals.items():
            trend = goal.get_trend()
            trend_emoji = {
                "improving": "📈",
                "worsening": "📉",
                "stable": "➡️",
                "increasing": "⬆️",
                "decreasing": "⬇️",
                "insufficient_data": "❓"
            }
            
            emoji = trend_emoji.get(trend, "•")
            met = "✅" if self.current_state.goals_met.get(goal_id, False) else "❌"
            
            lines.append(f"{emoji} {goal.name}: {met} (trend: {trend})")
        
        return "\n".join(lines)
    
    def should_trigger_optimization(self) -> Tuple[bool, str]:
        """
        Decision function for whether to run optimization.
        
        Returns:
            (should_optimize, reason)
        """
        if not self.current_state:
            return False, "No current state"
        
        if self.current_state.optimization_needed:
            trigger = self.current_state.optimization_trigger
            return True, f"Triggered by: {trigger.value if trigger else 'unknown'}"
        
        return False, "Goals are being met"


# ============================================================================
# CONTROL LOOP ORCHESTRATOR
# ============================================================================

class ControlLoop:
    """
    Main control loop that ties everything together.
    
    Usage:
        loop = ControlLoop()
        
        while True:
            # Get current metrics from system
            metrics = gather_system_metrics()
            
            # Run one iteration of the control loop
            action = loop.step(metrics)
            
            # Execute action if any
            if action:
                result = execute_action(action)
                loop.record_outcome(action, result)
    """
    
    def __init__(
        self,
        state_manager: TemporalStateManager = None,
        optimizer_callback: Optional[Callable] = None
    ):
        self.state_manager = state_manager or TemporalStateManager()
        self.optimizer_callback = optimizer_callback
        
        self.actions_taken: List[Dict] = []
        self.iteration_count: int = 0
    
    def step(self, metrics: StateMetrics) -> Optional[Dict]:
        """
        Execute one step of the control loop.
        
        Returns action to take (or None).
        """
        self.iteration_count += 1
        
        # 1. OBSERVE
        state = self.state_manager.observe(metrics)
        
        # 2. EVALUATE + DECIDE
        should_optimize, reason = self.state_manager.should_trigger_optimization()
        
        # 3. ACT (if needed)
        if should_optimize:
            action = {
                "type": "optimize",
                "reason": reason,
                "state_id": state.state_id,
                "step": self.iteration_count,
                "timestamp": datetime.now().isoformat()
            }
            
            # Execute optimization if callback provided
            if self.optimizer_callback:
                result = self.optimizer_callback(state)
                action["result"] = result
            
            self.actions_taken.append(action)
            
            # Update state
            state.last_optimization_step = state.time_step
            
            return action
        
        return None
    
    def record_outcome(
        self,
        action: Dict,
        outcome: Dict
    ):
        """Record the outcome of an action for learning."""
        # Record feedback
        if "predicted_improvement" in outcome and "actual_improvement" in outcome:
            self.state_manager.record_feedback(
                feedback_type="optimization",
                predicted=outcome["predicted_improvement"],
                actual=outcome["actual_improvement"],
                context=action
            )
        
        # Apply learning periodically
        if self.iteration_count % 10 == 0:
            adjustments = self.state_manager.get_learning_adjustments()
            if adjustments:
                self.state_manager.apply_learning(adjustments)


# ============================================================================
# USAGE EXAMPLE
# ============================================================================

if __name__ == "__main__":
    print("=" * 70)
    print("TEMPORAL STATE & FEEDBACK LOOP - Example")
    print("=" * 70)
    
    # Create state manager
    manager = TemporalStateManager()
    
    # Simulate a few time steps
    print("\n📊 Simulating 5 Time Steps...")
    print("-" * 50)
    
    for i in range(5):
        # Simulate metrics (would come from real system)
        metrics = StateMetrics(
            overall_utilization=0.65 + (i * 0.03),  # Slowly improving
            total_waste_score=150 - (i * 10),
            hard_conflicts=max(0, 2 - i),
            soft_conflicts=5 - i,
            avg_attendance_rate=0.78,
            attendance_prediction_error=8 - (i * 0.5),
            energy_cost=5000 - (i * 100)
        )
        
        state = manager.observe(metrics)
        
        print(f"\nStep {state.time_step}:")
        print(f"  Utilization: {state.metrics.overall_utilization:.1%}")
        print(f"  Waste: {state.metrics.total_waste_score:.0f}")
        print(f"  Hard Conflicts: {state.metrics.hard_conflicts}")
        print(f"  Optimization Needed: {state.optimization_needed}")
        
        # Record some feedback
        manager.record_feedback(
            "attendance",
            predicted=45,
            actual=48 + i,
            context={"course": "CS101"}
        )
    
    # Get summary
    print("\n📋 State Summary:")
    print("-" * 50)
    summary = manager.get_state_summary()
    print(f"  Current Step: {summary['current_step']}")
    print(f"  Academic Period: {summary['academic_period']}")
    print(f"  Optimization Needed: {summary['optimization_needed']}")
    
    print("\n  Goals:")
    for goal_id, info in summary["goals"].items():
        status = "✅" if info["met"] else "❌"
        print(f"    {status} {info['name']}: target={info['target']}, gap={info['gap']:.2f}, trend={info['trend']}")
    
    # Trend report
    print(f"\n{manager.get_trend_report()}")
    
    # Learning adjustments
    print("\n🧠 Learning Adjustments:")
    print("-" * 50)
    adjustments = manager.get_learning_adjustments()
    if adjustments:
        for param, adj in adjustments.items():
            print(f"  {param}: {adj:+.2%}")
    else:
        print("  No adjustments needed")
    
    print("\n" + "=" * 70)
