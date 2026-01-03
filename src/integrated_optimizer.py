"""
Integrated Optimization Engine

This module integrates all the upgraded components into a cohesive system:
1. Probabilistic Attendance Modeling
2. Change Cost Modeling  
3. Time-Based Energy Pricing
4. Room Reliability & Failure Simulation
5. Structured Decision Traces
6. Graceful Degradation
7. Temporal State & Feedback Loop

ARCHITECTURE:
┌─────────────────────────────────────────────────────────────┐
│                    CONTROL LOOP                              │
│  ┌─────────┐    ┌──────────┐    ┌─────────┐    ┌─────────┐  │
│  │ OBSERVE │───▶│ EVALUATE │───▶│ DECIDE  │───▶│   ACT   │  │
│  └────┬────┘    └────┬─────┘    └────┬────┘    └────┬────┘  │
│       │              │               │              │        │
│  ┌────▼────┐    ┌────▼─────┐    ┌────▼────┐    ┌────▼────┐  │
│  │ Metrics │    │  Goals   │    │ Decision │   │ Partial │  │
│  │ State   │    │  Gaps    │    │  Trace   │   │ Solution│  │
│  └─────────┘    └──────────┘    └──────────┘   └─────────┘  │
└─────────────────────────────────────────────────────────────┘
                           │
                           ▼ FEEDBACK
┌─────────────────────────────────────────────────────────────┐
│                 COMPONENT MODULES                            │
│                                                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐       │
│  │  Attendance  │  │ Change Cost  │  │   Energy     │       │
│  │  Predictor   │  │  Calculator  │  │   Pricing    │       │
│  └──────────────┘  └──────────────┘  └──────────────┘       │
│                                                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐       │
│  │    Room      │  │  Graceful    │  │  Decision    │       │
│  │ Reliability  │  │ Degradation  │  │   Trace      │       │
│  └──────────────┘  └──────────────┘  └──────────────┘       │
└─────────────────────────────────────────────────────────────┘

Usage:
    from src.integrated_optimizer import IntegratedOptimizer
    
    optimizer = IntegratedOptimizer.from_database(db_manager)
    result = optimizer.run_optimization_cycle()
    
    print(result.summary())
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime
import uuid
import sys
import os

# Handle imports for both module and standalone execution
try:
    from src.attendance_model import AttendancePredictor, get_probabilistic_attendance
    from src.change_cost_model import (
        ChangeCostCalculator, ChangeCostResult, ChangeType,
        quick_change_cost_check, estimate_notification_chain
    )
    from src.energy_pricing import (
        EnergyPricingCalculator, get_season_from_date,
        estimate_ambient_temperature
    )
    from src.room_reliability import (
        RoomReliabilityManager, RoomHealth, create_reliability_manager_from_rooms
    )
    from src.decision_trace import (
        DecisionTrace, DecisionTraceStore, DecisionType,
        generate_explanation_from_trace, EscalationLevel as TraceEscalation
    )
    from src.graceful_degradation import (
        GracefulDegradationHandler, PartialSolution, FailureType,
        DegradationLevel, generate_degradation_report
    )
    from src.temporal_state import (
        TemporalStateManager, StateMetrics, SystemState, ControlLoop,
        AcademicPeriod, OptimizationTrigger
    )
except ImportError:
    # Running as standalone script
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from src.attendance_model import AttendancePredictor, get_probabilistic_attendance
    from src.change_cost_model import (
        ChangeCostCalculator, ChangeCostResult, ChangeType,
        quick_change_cost_check, estimate_notification_chain
    )
    from src.energy_pricing import (
        EnergyPricingCalculator, get_season_from_date,
        estimate_ambient_temperature
    )
    from src.room_reliability import (
        RoomReliabilityManager, RoomHealth, create_reliability_manager_from_rooms
    )
    from src.decision_trace import (
        DecisionTrace, DecisionTraceStore, DecisionType,
        generate_explanation_from_trace, EscalationLevel as TraceEscalation
    )
    from src.graceful_degradation import (
        GracefulDegradationHandler, PartialSolution, FailureType,
        DegradationLevel, generate_degradation_report
    )
    from src.temporal_state import (
        TemporalStateManager, StateMetrics, SystemState, ControlLoop,
        AcademicPeriod, OptimizationTrigger
    )


@dataclass
class OptimizationContext:
    """
    Context for an optimization run.
    """
    run_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = field(default_factory=datetime.now)
    
    # Academic context
    academic_period: AcademicPeriod = AcademicPeriod.REGULAR
    is_exam_period: bool = False
    
    # Configuration
    do_nothing_threshold: float = 50.0
    max_changes_per_run: int = 10
    require_approval_above: int = 5  # Changes affecting >5 items need approval
    
    # Restrictions
    restricted_rooms: List[str] = field(default_factory=list)
    restricted_times: List[str] = field(default_factory=list)
    
    # Flags
    dry_run: bool = False  # If True, don't apply changes
    verbose: bool = True


@dataclass
class OptimizationResult:
    """
    Complete result of an optimization run.
    """
    run_id: str
    timestamp: datetime
    
    # Summary
    total_decisions: int = 0
    applied_decisions: int = 0
    rejected_decisions: int = 0
    escalated_decisions: int = 0
    
    # Quality
    degradation_level: DegradationLevel = DegradationLevel.OPTIMAL
    solution_quality: float = 1.0
    
    # Benefits achieved
    total_capacity_savings: float = 0
    total_energy_savings: float = 0
    total_cost_reduction: float = 0
    conflicts_resolved: int = 0
    
    # Costs incurred
    total_change_cost: float = 0
    total_disruption: float = 0
    
    # Net
    net_benefit: float = 0
    
    # Traces
    decision_traces: List[DecisionTrace] = field(default_factory=list)
    
    # Partial solution (if degraded)
    partial_solution: Optional[PartialSolution] = None
    
    # Warnings and notes
    warnings: List[str] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    
    def summary(self) -> str:
        """Generate human-readable summary."""
        lines = [
            "=" * 60,
            f"OPTIMIZATION RUN: {self.run_id[:8]}",
            "=" * 60,
            f"Timestamp: {self.timestamp.strftime('%Y-%m-%d %H:%M:%S')}",
            "",
            f"📊 **Decisions:**",
            f"   Total: {self.total_decisions}",
            f"   Applied: {self.applied_decisions}",
            f"   Rejected: {self.rejected_decisions}",
            f"   Escalated: {self.escalated_decisions}",
            "",
            f"📈 **Quality:**",
            f"   Level: {self.degradation_level.value}",
            f"   Score: {self.solution_quality:.0%}",
            "",
            f"💰 **Benefits:**",
            f"   Capacity Savings: {self.total_capacity_savings:.1f}",
            f"   Energy Savings: {self.total_energy_savings:.1f}",
            f"   Conflicts Resolved: {self.conflicts_resolved}",
            "",
            f"💸 **Costs:**",
            f"   Change Cost: {self.total_change_cost:.1f}",
            f"   Disruption: {self.total_disruption:.1f}",
            "",
            f"📊 **NET BENEFIT: {self.net_benefit:.1f}**",
            "=" * 60
        ]
        
        if self.warnings:
            lines.append("")
            lines.append("⚠️ **Warnings:**")
            for w in self.warnings:
                lines.append(f"   • {w}")
        
        return "\n".join(lines)


class IntegratedOptimizer:
    """
    The main integrated optimization engine.
    
    This brings together all the upgraded components into a single
    cohesive system that:
    1. Uses probabilistic attendance for realistic planning
    2. Considers change costs before recommending moves
    3. Accounts for time-based energy pricing
    4. Tracks room reliability and handles failures
    5. Creates structured decision traces for every decision
    6. Degrades gracefully when perfect solutions aren't possible
    7. Operates in a feedback loop for continuous improvement
    """
    
    def __init__(
        self,
        # Core data
        rooms: List[Dict],
        faculty: List[Dict],
        courses: List[Dict],
        schedule: List[Dict],
        
        # Upgraded components (optional - will create defaults)
        attendance_predictor: AttendancePredictor = None,
        change_cost_calculator: ChangeCostCalculator = None,
        energy_calculator: EnergyPricingCalculator = None,
        reliability_manager: RoomReliabilityManager = None,
        decision_store: DecisionTraceStore = None,
        degradation_handler: GracefulDegradationHandler = None,
        state_manager: TemporalStateManager = None
    ):
        # Store data
        self.rooms = {r.get("id", r.get("room_id")): r for r in rooms}
        self.faculty = {f.get("id", f.get("faculty_id")): f for f in faculty}
        self.courses = {c.get("id", c.get("course_id")): c for c in courses}
        self.schedule = schedule
        
        # Initialize components
        self.attendance = attendance_predictor or AttendancePredictor()
        self.change_cost = change_cost_calculator or ChangeCostCalculator()
        
        season = get_season_from_date()
        self.energy = energy_calculator or EnergyPricingCalculator(
            current_season=season,
            ambient_temperature=estimate_ambient_temperature(season)
        )
        
        self.reliability = reliability_manager or create_reliability_manager_from_rooms(rooms)
        self.decisions = decision_store or DecisionTraceStore()
        self.degradation = degradation_handler or GracefulDegradationHandler()
        self.state = state_manager or TemporalStateManager()
        
        # Internal state
        self._current_context: Optional[OptimizationContext] = None
    
    @classmethod
    def from_database(cls, db_manager) -> 'IntegratedOptimizer':
        """
        Create optimizer from database manager.
        
        Args:
            db_manager: DatabaseManager instance
        """
        # Fetch data from database
        rooms = db_manager.get_all_rooms()
        faculty = db_manager.get_all_faculty()
        courses = db_manager.get_all_courses()
        schedule = db_manager.get_schedule()
        
        return cls(
            rooms=[r.__dict__ if hasattr(r, '__dict__') else r for r in rooms],
            faculty=[f.__dict__ if hasattr(f, '__dict__') else f for f in faculty],
            courses=[c.__dict__ if hasattr(c, '__dict__') else c for c in courses],
            schedule=[s.__dict__ if hasattr(s, '__dict__') else s for s in schedule]
        )
    
    def run_optimization_cycle(
        self,
        context: OptimizationContext = None
    ) -> OptimizationResult:
        """
        Run a complete optimization cycle.
        
        This is the main entry point for optimization.
        """
        context = context or OptimizationContext()
        self._current_context = context
        
        result = OptimizationResult(
            run_id=context.run_id,
            timestamp=context.timestamp
        )
        
        try:
            # Step 1: Gather current metrics
            metrics = self._gather_metrics()
            
            # Step 2: Observe state
            state = self.state.observe(metrics)
            
            # Step 3: Check if optimization is needed
            should_optimize, reason = self.state.should_trigger_optimization()
            
            if not should_optimize and not context.dry_run:
                result.notes.append(f"No optimization needed: {reason}")
                return result
            
            # Step 4: Identify optimization opportunities
            opportunities = self._identify_opportunities()
            
            if not opportunities:
                result.notes.append("No optimization opportunities found")
                return result
            
            # Step 5: Evaluate each opportunity
            decisions = []
            for opp in opportunities[:context.max_changes_per_run]:
                trace = self._evaluate_opportunity(opp, context)
                decisions.append(trace)
                self.decisions.store(trace)
            
            result.decision_traces = decisions
            result.total_decisions = len(decisions)
            
            # Step 6: Apply decisions (if not dry run)
            if not context.dry_run:
                applied, rejected, escalated = self._apply_decisions(decisions, context)
                result.applied_decisions = applied
                result.rejected_decisions = rejected
                result.escalated_decisions = escalated
            
            # Step 7: Calculate totals
            self._calculate_result_totals(result, decisions)
            
            # Step 8: Determine quality
            self._assess_quality(result)
            
        except Exception as e:
            # Graceful degradation on error
            result.warnings.append(f"Error during optimization: {str(e)}")
            result.degradation_level = DegradationLevel.FAILED
            result.solution_quality = 0.0
        
        return result
    
    def _gather_metrics(self) -> StateMetrics:
        """Gather current system metrics."""
        metrics = StateMetrics()
        
        # Calculate utilization
        total_capacity = sum(r.get("capacity", 50) for r in self.rooms.values())
        total_attendance = 0
        
        for entry in self.schedule:
            course_id = entry.get("course_id")
            if course_id in self.courses:
                total_attendance += self.courses[course_id].get("enrolled", 40)
        
        metrics.overall_utilization = total_attendance / total_capacity if total_capacity > 0 else 0
        
        # Calculate waste
        waste_score = 0
        for entry in self.schedule:
            room = self.rooms.get(entry.get("room_id"))
            course = self.courses.get(entry.get("course_id"))
            
            if room and course:
                capacity = room.get("capacity", 50)
                enrolled = course.get("enrolled", 40)
                
                # Predict actual attendance
                prediction = self.attendance.predict(
                    enrolled_students=enrolled,
                    day=entry.get("day", "Monday"),
                    time_slot=entry.get("time_slot", "09:00-10:00")
                )
                
                # Waste = empty seats
                waste = capacity - prediction.expected
                if waste > 0:
                    waste_score += waste
        
        metrics.total_waste_score = waste_score
        
        # Count conflicts (simplified)
        metrics.hard_conflicts = 0
        metrics.soft_conflicts = 0
        
        # Room reliability
        at_risk = self.reliability.get_rooms_at_risk()
        metrics.rooms_at_risk = len(at_risk)
        
        return metrics
    
    def _identify_opportunities(self) -> List[Dict]:
        """Identify optimization opportunities."""
        opportunities = []
        
        for entry in self.schedule:
            room = self.rooms.get(entry.get("room_id"))
            course = self.courses.get(entry.get("course_id"))
            
            if not room or not course:
                continue
            
            capacity = room.get("capacity", 50)
            enrolled = course.get("enrolled", 40)
            
            # Get attendance prediction
            prediction = self.attendance.predict(
                enrolled_students=enrolled,
                day=entry.get("day", "Monday"),
                time_slot=entry.get("time_slot", "09:00-10:00")
            )
            
            expected_attendance = prediction.expected
            waste_percent = (capacity - expected_attendance) / capacity
            
            # Opportunity if significant waste
            if waste_percent > 0.4:  # >40% waste
                opportunities.append({
                    "entry": entry,
                    "room": room,
                    "course": course,
                    "waste_percent": waste_percent,
                    "expected_attendance": expected_attendance,
                    "capacity": capacity
                })
        
        # Sort by waste (worst first)
        opportunities.sort(key=lambda x: x["waste_percent"], reverse=True)
        
        return opportunities
    
    def _evaluate_opportunity(
        self,
        opportunity: Dict,
        context: OptimizationContext
    ) -> DecisionTrace:
        """
        Evaluate a single optimization opportunity.
        
        Creates a complete decision trace.
        """
        trace = DecisionTrace(
            decision_type=DecisionType.ROOM_CHANGE,
            trigger=f"High waste ({opportunity['waste_percent']:.0%})"
        )
        
        entry = opportunity["entry"]
        current_room = opportunity["room"]
        course = opportunity["course"]
        
        trace.schedule_entry_id = entry.get("id")
        trace.affected_courses = [course.get("id")]
        trace.affected_students_count = course.get("enrolled", 40)
        
        # Find alternative rooms
        alternatives = self._find_alternative_rooms(
            min_capacity=int(opportunity["expected_attendance"] * 1.1),  # 10% buffer
            current_room_id=current_room.get("id"),
            day=entry.get("day"),
            time_slot=entry.get("time_slot")
        )
        
        # Evaluate each alternative
        best_alternative = None
        best_net_benefit = -float('inf')
        
        for alt_room in alternatives:
            # Check hard constraints
            hard_passed = self._check_hard_constraints(
                trace, alt_room, entry, course
            )
            
            if not hard_passed:
                trace.add_alternative(
                    option_id=alt_room.get("id"),
                    description=f"{alt_room.get('name', 'Unknown')}",
                    score=-1,
                    rejection_reason="Hard constraint violation",
                    hard_violations=["constraint_failed"]
                )
                continue
            
            # Check soft constraints
            penalty = self._check_soft_constraints(
                trace, alt_room, entry, course, current_room
            )
            
            # Calculate benefit
            capacity_savings = current_room.get("capacity", 50) - alt_room.get("capacity", 50)
            energy_comparison = self.energy.compare_slot_costs(
                room_id=alt_room.get("id"),
                room_type=alt_room.get("type", "classroom"),
                expected_attendance=int(opportunity["expected_attendance"]),
                from_day=entry.get("day"),
                from_time=entry.get("time_slot"),
                to_day=entry.get("day"),
                to_time=entry.get("time_slot")
            )
            energy_savings = energy_comparison.get("savings", 0)
            
            # Calculate change cost
            change_result = self.change_cost.calculate_total_change_cost(
                change_type=ChangeType.ROOM_CHANGE,
                num_students=course.get("enrolled", 40),
                notice_days=7,
                resource_savings=capacity_savings * 2 + energy_savings,
                is_exam_period=context.is_exam_period
            )
            
            # Net benefit
            benefit = capacity_savings * 2 + energy_savings - penalty
            net_benefit = benefit - change_result.total_change_cost
            
            trace.add_alternative(
                option_id=alt_room.get("id"),
                description=f"{alt_room.get('name', 'Unknown')} (cap: {alt_room.get('capacity', 0)})",
                score=net_benefit,
                benefit_score=benefit,
                cost_score=change_result.total_change_cost,
                penalty_score=penalty,
                soft_penalties={"total": penalty}
            )
            
            if net_benefit > best_net_benefit:
                best_net_benefit = net_benefit
                best_alternative = alt_room
                trace.cost_benefit.capacity_savings = capacity_savings * 2
                trace.cost_benefit.energy_savings = energy_savings
                trace.cost_benefit.student_disruption_cost = change_result.student_disruption_cost
                trace.cost_benefit.admin_overhead_cost = change_result.admin_overhead_cost
        
        # Set cost benefit totals
        trace.cost_benefit.calculate_totals()
        
        # Make decision
        if best_alternative and best_net_benefit > context.do_nothing_threshold:
            trace.set_final_decision(
                option_id=best_alternative.get("id"),
                description=f"Move to {best_alternative.get('name', 'Unknown')}",
                confidence=min(0.95, 0.5 + best_net_benefit / 200)
            )
        else:
            trace.set_final_decision(
                option_id="no_action",
                description="No beneficial move found",
                confidence=0.9
            )
            trace.decision_type = DecisionType.NO_ACTION
        
        # Check for escalation
        if trace.affected_students_count > 100:
            trace.escalate(
                TraceEscalation.MEDIUM,
                f"Large class ({trace.affected_students_count} students)"
            )
        
        return trace
    
    def _find_alternative_rooms(
        self,
        min_capacity: int,
        current_room_id: str,
        day: str,
        time_slot: str
    ) -> List[Dict]:
        """Find alternative rooms meeting capacity requirements."""
        alternatives = []
        
        for room_id, room in self.rooms.items():
            if room_id == current_room_id:
                continue
            
            if room.get("capacity", 0) < min_capacity:
                continue
            
            # Check if room is available (simplified)
            is_free = True
            for entry in self.schedule:
                if (entry.get("room_id") == room_id and
                    entry.get("day") == day and
                    entry.get("time_slot") == time_slot):
                    is_free = False
                    break
            
            if is_free:
                alternatives.append(room)
        
        # Sort by capacity (smallest suitable first)
        alternatives.sort(key=lambda r: r.get("capacity", 0))
        
        return alternatives[:5]  # Top 5
    
    def _check_hard_constraints(
        self,
        trace: DecisionTrace,
        room: Dict,
        entry: Dict,
        course: Dict
    ) -> bool:
        """Check hard constraints and add to trace."""
        all_passed = True
        
        # Room available
        is_available = True  # Simplified - already checked in find_alternative_rooms
        trace.add_hard_constraint(
            "room_available",
            is_available,
            expected="Room free",
            actual="Available" if is_available else "Occupied"
        )
        all_passed = all_passed and is_available
        
        # Capacity sufficient
        capacity_ok = room.get("capacity", 0) >= course.get("enrolled", 40)
        trace.add_hard_constraint(
            "capacity_sufficient",
            capacity_ok,
            expected=course.get("enrolled", 40),
            actual=room.get("capacity", 0)
        )
        all_passed = all_passed and capacity_ok
        
        # Equipment match (simplified)
        equipment_ok = True
        trace.add_hard_constraint(
            "equipment_match",
            equipment_ok,
            expected="Required equipment",
            actual="Present"
        )
        
        return all_passed
    
    def _check_soft_constraints(
        self,
        trace: DecisionTrace,
        new_room: Dict,
        entry: Dict,
        course: Dict,
        current_room: Dict
    ) -> float:
        """Check soft constraints and return total penalty."""
        total_penalty = 0
        
        # Building change
        current_building = current_room.get("building_id", "")
        new_building = new_room.get("building_id", "")
        building_change = current_building != new_building
        
        if building_change:
            penalty = 15.0
            total_penalty += penalty
            trace.add_soft_constraint(
                "same_building",
                violated=True,
                penalty=penalty,
                details=f"{current_building} → {new_building}"
            )
        else:
            trace.add_soft_constraint("same_building", violated=False)
        
        # Floor change (simplified)
        floor_change = False  # Would need floor info
        if floor_change:
            penalty = 5.0
            total_penalty += penalty
            trace.add_soft_constraint(
                "same_floor",
                violated=True,
                penalty=penalty
            )
        
        return total_penalty
    
    def _apply_decisions(
        self,
        decisions: List[DecisionTrace],
        context: OptimizationContext
    ) -> Tuple[int, int, int]:
        """Apply approved decisions."""
        applied = 0
        rejected = 0
        escalated = 0
        
        for trace in decisions:
            if trace.decision_type == DecisionType.NO_ACTION:
                continue
            
            if trace.escalation_level in [TraceEscalation.HIGH, TraceEscalation.CRITICAL]:
                escalated += 1
                trace.status = "pending_approval"
                continue
            
            if trace.cost_benefit.net_benefit < context.do_nothing_threshold:
                rejected += 1
                trace.status = "rejected"
                continue
            
            # Would apply the change here
            applied += 1
            trace.status = "applied"
            trace.applied_at = datetime.now()
        
        return applied, rejected, escalated
    
    def _calculate_result_totals(
        self,
        result: OptimizationResult,
        decisions: List[DecisionTrace]
    ):
        """Calculate total benefits and costs."""
        for trace in decisions:
            if trace.status == "applied":
                result.total_capacity_savings += trace.cost_benefit.capacity_savings
                result.total_energy_savings += trace.cost_benefit.energy_savings
                result.total_change_cost += trace.cost_benefit.total_cost
        
        result.net_benefit = (
            result.total_capacity_savings +
            result.total_energy_savings -
            result.total_change_cost
        )
    
    def _assess_quality(self, result: OptimizationResult):
        """Assess solution quality."""
        if result.total_decisions == 0:
            result.degradation_level = DegradationLevel.OPTIMAL
            result.solution_quality = 1.0
            return
        
        success_rate = result.applied_decisions / result.total_decisions
        
        if success_rate >= 0.9:
            result.degradation_level = DegradationLevel.OPTIMAL
        elif success_rate >= 0.7:
            result.degradation_level = DegradationLevel.GOOD
        elif success_rate >= 0.5:
            result.degradation_level = DegradationLevel.ACCEPTABLE
        else:
            result.degradation_level = DegradationLevel.PARTIAL
        
        result.solution_quality = success_rate
    
    def get_decision_explanation(self, decision_id: str) -> str:
        """
        Get human-readable explanation for a decision.
        
        The LLM can ONLY use this structured explanation.
        """
        trace = self.decisions.get(decision_id)
        if not trace:
            return "Decision not found"
        
        return generate_explanation_from_trace(trace)


# ============================================================================
# USAGE EXAMPLE
# ============================================================================

if __name__ == "__main__":
    print("=" * 70)
    print("INTEGRATED OPTIMIZER - Demo")
    print("=" * 70)
    
    # Sample data
    rooms = [
        {"id": "LH101", "name": "Lecture Hall 101", "capacity": 150, "type": "lecture_hall", "building_id": "Main"},
        {"id": "CL201", "name": "Classroom 201", "capacity": 60, "type": "classroom", "building_id": "Block_A"},
        {"id": "CL202", "name": "Classroom 202", "capacity": 60, "type": "classroom", "building_id": "Block_A"},
    ]
    
    faculty = [
        {"id": "F001", "name": "Dr. Smith", "department": "CS"},
    ]
    
    courses = [
        {"id": "CS101", "name": "Intro to CS", "enrolled": 45, "faculty_id": "F001"},
    ]
    
    schedule = [
        {"id": "SE001", "course_id": "CS101", "room_id": "LH101", "day": "Monday", "time_slot": "09:00-10:00"},
    ]
    
    # Create optimizer
    optimizer = IntegratedOptimizer(
        rooms=rooms,
        faculty=faculty,
        courses=courses,
        schedule=schedule
    )
    
    # Run optimization
    print("\n🔄 Running optimization cycle...")
    context = OptimizationContext(verbose=True)
    result = optimizer.run_optimization_cycle(context)
    
    # Print results
    print("\n" + result.summary())
    
    # Print decision traces
    if result.decision_traces:
        print("\n📋 Decision Traces:")
        print("-" * 50)
        for trace in result.decision_traces:
            print(f"\nDecision: {trace.decision_id[:8]}")
            print(optimizer.get_decision_explanation(trace.decision_id))
    
    print("\n" + "=" * 70)
