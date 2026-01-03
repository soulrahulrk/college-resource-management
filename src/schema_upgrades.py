"""
Database Schema Upgrades for Real-World Modeling

This module contains incremental schema upgrades that add:
1. Probabilistic attendance fields
2. Change cost tracking
3. Energy pricing tiers
4. Room reliability metrics
5. Decision trace storage
6. Temporal state management

DESIGN PRINCIPLE:
All upgrades are backward-compatible. Old code continues to work.
New fields have sensible defaults.
"""

from sqlalchemy import (
    Column, String, Integer, Float, Boolean, DateTime, JSON, 
    ForeignKey, Text, Enum as SQLEnum, create_engine
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime
import enum

Base = declarative_base()


# ============================================================================
# ENUMS FOR TYPE SAFETY
# ============================================================================

class CourseTypeEnum(str, enum.Enum):
    THEORY = "theory"
    LAB = "lab"
    TUTORIAL = "tutorial"
    SEMINAR = "seminar"
    WORKSHOP = "workshop"


class ExamProximityEnum(str, enum.Enum):
    NORMAL = "normal"
    PRE_INTERNAL = "pre_internal"
    INTERNAL_WEEK = "internal"
    PRE_EXTERNAL = "pre_external"
    POST_EXAM = "post_exam"
    POST_FEST = "post_fest"


class RoomHealthStatus(str, enum.Enum):
    OPERATIONAL = "operational"
    DEGRADED = "degraded"
    MAINTENANCE = "maintenance"
    FAILED = "failed"


class DecisionStatus(str, enum.Enum):
    PROPOSED = "proposed"
    APPROVED = "approved"
    APPLIED = "applied"
    REJECTED = "rejected"
    ROLLED_BACK = "rolled_back"


class EscalationLevel(str, enum.Enum):
    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


# ============================================================================
# UPGRADED TABLES
# ============================================================================

class AttendanceFactorConfig(Base):
    """
    Stores configurable attendance factors.
    Allows runtime calibration without code changes.
    """
    __tablename__ = 'attendance_factor_config'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    factor_type = Column(String(50), nullable=False)  # 'day', 'time', 'course_type', etc.
    factor_key = Column(String(50), nullable=False)   # 'Monday', '08:00-09:00', etc.
    factor_value = Column(Float, default=1.0)
    confidence = Column(Float, default=0.5)           # How confident in this factor
    data_points = Column(Integer, default=0)          # Historical data points used
    last_calibrated = Column(DateTime)
    notes = Column(Text)
    
    # Unique constraint on type + key
    __table_args__ = (
        {'sqlite_autoincrement': True},
    )


class FacultyAttendanceFactor(Base):
    """
    Faculty-specific attendance factors based on reputation/history.
    """
    __tablename__ = 'faculty_attendance_factors'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    faculty_id = Column(String(50), ForeignKey('faculty.id'), unique=True)
    attendance_factor = Column(Float, default=1.0)    # Multiplier
    sample_size = Column(Integer, default=0)          # Data points
    last_updated = Column(DateTime, default=datetime.utcnow)
    
    # Historical rates for trend analysis
    historical_rates = Column(JSON, default=list)     # Last N rates


class AttendancePredictionLog(Base):
    """
    Logs attendance predictions vs actuals for model calibration.
    """
    __tablename__ = 'attendance_prediction_logs'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    schedule_entry_id = Column(String(50), ForeignKey('schedule_entries.id'))
    prediction_date = Column(DateTime, default=datetime.utcnow)
    
    # Prediction
    predicted_attendance = Column(Float)
    predicted_std_dev = Column(Float)
    predicted_p10 = Column(Float)
    predicted_p90 = Column(Float)
    confidence_score = Column(Float)
    factors_used = Column(JSON)                       # Factor breakdown
    
    # Actual (filled after class)
    actual_attendance = Column(Integer)
    prediction_error = Column(Float)                  # actual - predicted
    within_confidence = Column(Boolean)               # Was actual within p10-p90?


# ============================================================================
# CHANGE COST MODELING
# ============================================================================

class ChangeCostConfig(Base):
    """
    Configuration for change cost calculations.
    Different institutions may weight these differently.
    """
    __tablename__ = 'change_cost_config'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    cost_type = Column(String(50), nullable=False)    # 'student_disruption', etc.
    
    # Base cost per unit
    base_cost = Column(Float, default=1.0)
    
    # Multipliers for different scenarios
    multipliers = Column(JSON, default=dict)          # {'same_day': 2.0, 'different_building': 1.5}
    
    # Thresholds
    min_threshold = Column(Float, default=0.0)        # Below this, cost is 0
    max_cap = Column(Float, default=100.0)            # Maximum cost cap
    
    description = Column(Text)
    is_active = Column(Boolean, default=True)


class ScheduleChangeLog(Base):
    """
    Tracks all schedule changes with full cost breakdown.
    """
    __tablename__ = 'schedule_change_logs'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    change_id = Column(String(50), unique=True)       # UUID for tracking
    timestamp = Column(DateTime, default=datetime.utcnow)
    
    # What changed
    schedule_entry_id = Column(String(50), ForeignKey('schedule_entries.id'))
    change_type = Column(String(20))                  # 'move', 'cancel', 'merge', 'split'
    
    # Before state
    from_room_id = Column(String(50))
    from_day = Column(String(20))
    from_time = Column(String(20))
    
    # After state
    to_room_id = Column(String(50))
    to_day = Column(String(20))
    to_time = Column(String(20))
    
    # Cost breakdown (structured, not LLM-generated)
    student_disruption_cost = Column(Float, default=0)
    faculty_inconvenience_cost = Column(Float, default=0)
    admin_overhead_cost = Column(Float, default=0)
    total_change_cost = Column(Float, default=0)
    
    # Benefit breakdown
    capacity_savings = Column(Float, default=0)
    energy_savings = Column(Float, default=0)
    conflict_resolution_value = Column(Float, default=0)
    total_benefit = Column(Float, default=0)
    
    # Net assessment
    net_benefit = Column(Float, default=0)            # benefit - cost
    recommendation = Column(String(20))               # 'proceed', 'caution', 'avoid', 'do_nothing'
    
    # Status
    status = Column(String(20), default='proposed')   # proposed, approved, applied, rejected
    applied_by = Column(String(100))
    applied_at = Column(DateTime)
    
    # Rollback support
    can_rollback = Column(Boolean, default=True)
    rollback_deadline = Column(DateTime)


# ============================================================================
# ENERGY PRICING MODEL
# ============================================================================

class EnergyTariff(Base):
    """
    Time-based energy pricing configuration.
    
    REAL-WORLD CONTEXT:
    Indian electricity boards charge different rates:
    - Peak hours (6-10 PM): Higher rates
    - Off-peak (night): Lower rates
    - Summer vs winter rates
    - Demand charges for large consumers
    """
    __tablename__ = 'energy_tariffs'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    tariff_name = Column(String(100), nullable=False)
    
    # Time-based rates (JSON: {"08:00": 5.0, "18:00": 8.0, ...})
    hourly_rates = Column(JSON, default=dict)
    
    # Day-based multipliers
    day_multipliers = Column(JSON, default=dict)      # {"Saturday": 0.8}
    
    # Seasonal adjustments
    season_multipliers = Column(JSON, default=dict)   # {"summer": 1.2, "winter": 0.9}
    
    # Room type multipliers
    room_type_multipliers = Column(JSON, default=dict)  # {"lab": 1.5, "lecture": 1.0}
    
    # Demand charge (for peak usage)
    demand_charge_threshold = Column(Float)           # kW threshold
    demand_charge_rate = Column(Float)                # Per kW above threshold
    
    # Validity
    effective_from = Column(DateTime)
    effective_to = Column(DateTime)
    is_active = Column(Boolean, default=True)


class RoomEnergyProfile(Base):
    """
    Room-specific energy consumption profile.
    """
    __tablename__ = 'room_energy_profiles'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    room_id = Column(String(50), ForeignKey('rooms.id'), unique=True)
    
    # Base consumption
    base_consumption_kwh = Column(Float, default=5.0)  # When unoccupied
    per_person_kwh = Column(Float, default=0.1)        # Additional per person
    
    # Equipment-based consumption
    equipment_consumption = Column(JSON, default=dict)  # {"projector": 0.3, "ac": 2.0}
    
    # HVAC characteristics
    hvac_startup_kwh = Column(Float, default=1.0)      # Startup surge
    hvac_cooldown_minutes = Column(Integer, default=15)
    
    # Efficiency rating
    efficiency_rating = Column(Float, default=1.0)     # 1.0 = normal, <1 = inefficient


# ============================================================================
# ROOM RELIABILITY MODEL
# ============================================================================

class RoomHealthRecord(Base):
    """
    Tracks room health and reliability over time.
    """
    __tablename__ = 'room_health_records'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    room_id = Column(String(50), ForeignKey('rooms.id'))
    recorded_at = Column(DateTime, default=datetime.utcnow)
    
    # Health metrics
    health_score = Column(Float, default=1.0)          # 0-1, 1 is perfect
    status = Column(String(20), default='operational') # operational, degraded, failed
    
    # Component status
    hvac_status = Column(String(20), default='ok')
    projector_status = Column(String(20), default='ok')
    lighting_status = Column(String(20), default='ok')
    network_status = Column(String(20), default='ok')
    
    # Issues
    active_issues = Column(JSON, default=list)         # List of current issues
    
    # Maintenance
    last_maintenance = Column(DateTime)
    next_scheduled_maintenance = Column(DateTime)
    maintenance_notes = Column(Text)


class RoomFailureLog(Base):
    """
    Logs room failures and their impact.
    """
    __tablename__ = 'room_failure_logs'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    room_id = Column(String(50), ForeignKey('rooms.id'))
    failure_start = Column(DateTime, nullable=False)
    failure_end = Column(DateTime)
    
    # Failure details
    failure_type = Column(String(50))                  # 'hvac', 'electrical', 'network'
    severity = Column(String(20))                      # 'minor', 'major', 'critical'
    description = Column(Text)
    
    # Impact
    classes_affected = Column(Integer, default=0)
    students_affected = Column(Integer, default=0)
    
    # Resolution
    resolution_type = Column(String(20))              # 'relocated', 'cancelled', 'delayed'
    resolution_notes = Column(Text)
    relocated_to_room_id = Column(String(50))


class MaintenanceWindow(Base):
    """
    Scheduled maintenance windows for rooms.
    """
    __tablename__ = 'maintenance_windows'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    room_id = Column(String(50), ForeignKey('rooms.id'))
    
    # Schedule
    start_time = Column(DateTime, nullable=False)
    end_time = Column(DateTime, nullable=False)
    
    # Type
    maintenance_type = Column(String(50))              # 'routine', 'repair', 'upgrade'
    priority = Column(String(20), default='normal')    # 'low', 'normal', 'high', 'emergency'
    
    # Details
    description = Column(Text)
    requires_room_empty = Column(Boolean, default=True)
    
    # Status
    status = Column(String(20), default='scheduled')   # scheduled, in_progress, completed, cancelled


# ============================================================================
# DECISION TRACE (CRITICAL FOR EXPLAINABILITY)
# ============================================================================

class DecisionTrace(Base):
    """
    Stores complete decision trace for EVERY optimization decision.
    
    CRITICAL: This enables structured explainability.
    LLMs can ONLY verbalize these traces, not invent reasons.
    """
    __tablename__ = 'decision_traces'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    decision_id = Column(String(50), unique=True, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow)
    
    # Context
    decision_type = Column(String(50))                 # 'schedule_move', 'merge', 'conflict_resolution'
    trigger = Column(String(100))                      # What triggered this decision
    
    # Constraints checked (structured)
    hard_constraints_checked = Column(JSON, default=list)  # [{"constraint": "room_free", "passed": true}]
    soft_constraints_checked = Column(JSON, default=list)
    
    # Alternatives evaluated
    alternatives_considered = Column(JSON, default=list)   # [{"option": "Room A", "score": 45, "rejected_reason": "..."}]
    
    # Penalties applied
    penalties_applied = Column(JSON, default=list)         # [{"penalty": "no_break", "value": 50}]
    
    # Scoring
    total_benefit_score = Column(Float)
    total_cost_score = Column(Float)
    total_penalty_score = Column(Float)
    final_score = Column(Float)
    
    # Final decision
    chosen_option = Column(String(100))
    decision_rationale = Column(JSON)                      # Structured rationale, not LLM text
    
    # Status
    status = Column(String(20), default='proposed')
    escalation_level = Column(String(20), default='none')
    escalation_reason = Column(Text)
    
    # Human review
    reviewed_by = Column(String(100))
    review_timestamp = Column(DateTime)
    review_decision = Column(String(20))                   # 'approved', 'modified', 'rejected'
    review_notes = Column(Text)


class ConstraintViolationLog(Base):
    """
    Logs when constraints are violated or compromised.
    """
    __tablename__ = 'constraint_violation_logs'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    decision_id = Column(String(50), ForeignKey('decision_traces.decision_id'))
    timestamp = Column(DateTime, default=datetime.utcnow)
    
    # Violation details
    constraint_type = Column(String(50))               # 'hard' or 'soft'
    constraint_name = Column(String(100))
    violation_severity = Column(Float)                 # 0-1, how badly violated
    
    # Context
    expected_value = Column(String(200))
    actual_value = Column(String(200))
    
    # Resolution
    resolution_type = Column(String(50))               # 'relaxed', 'overridden', 'escalated'
    resolution_justification = Column(Text)
    approved_by = Column(String(100))


# ============================================================================
# TEMPORAL STATE MANAGEMENT
# ============================================================================

class SystemState(Base):
    """
    Captures system state at discrete time points.
    Enables temporal evolution and feedback loops.
    """
    __tablename__ = 'system_states'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    state_id = Column(String(50), unique=True, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow)
    
    # State snapshot
    time_step = Column(Integer)                        # Discrete time step number
    
    # Key metrics at this state
    total_utilization = Column(Float)
    waste_score = Column(Float)
    conflict_count = Column(Integer)
    energy_consumption = Column(Float)
    
    # Goals and targets
    target_utilization = Column(Float)
    target_waste_score = Column(Float)
    
    # Optimization status
    optimization_needed = Column(Boolean, default=False)
    optimization_in_progress = Column(Boolean, default=False)
    last_optimization_step = Column(Integer)
    
    # Detailed metrics (JSON for flexibility)
    detailed_metrics = Column(JSON, default=dict)
    
    # State transition
    previous_state_id = Column(String(50))
    transition_trigger = Column(String(100))           # What caused state change


class OptimizationRun(Base):
    """
    Tracks optimization runs as discrete events.
    """
    __tablename__ = 'optimization_runs'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(50), unique=True, nullable=False)
    
    # Timing
    started_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime)
    
    # Trigger
    trigger_type = Column(String(50))                  # 'manual', 'scheduled', 'threshold_breach'
    trigger_details = Column(JSON)
    
    # Initial state
    initial_state_id = Column(String(50), ForeignKey('system_states.state_id'))
    initial_waste_score = Column(Float)
    initial_utilization = Column(Float)
    
    # Results
    final_state_id = Column(String(50))
    final_waste_score = Column(Float)
    final_utilization = Column(Float)
    
    # Actions taken
    decisions_made = Column(Integer, default=0)
    decisions_applied = Column(Integer, default=0)
    decisions_rejected = Column(Integer, default=0)
    
    # Termination
    termination_reason = Column(String(100))           # 'target_reached', 'no_improvement', 'max_iterations'
    iterations_run = Column(Integer)
    
    # Summary
    total_benefit_achieved = Column(Float)
    total_cost_incurred = Column(Float)
    net_improvement = Column(Float)


class EscalationQueue(Base):
    """
    Queue for decisions requiring human review.
    """
    __tablename__ = 'escalation_queue'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    escalation_id = Column(String(50), unique=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Reference
    decision_id = Column(String(50), ForeignKey('decision_traces.decision_id'))
    
    # Escalation details
    level = Column(String(20))                         # 'low', 'medium', 'high', 'critical'
    reason = Column(Text)
    
    # Context
    context_summary = Column(JSON)                     # Key info for reviewer
    alternatives = Column(JSON)                        # Options for human to choose
    
    # Status
    status = Column(String(20), default='pending')     # pending, in_review, resolved
    assigned_to = Column(String(100))
    
    # Resolution
    resolution = Column(String(50))
    resolution_notes = Column(Text)
    resolved_at = Column(DateTime)
    resolved_by = Column(String(100))


# ============================================================================
# HELPER FUNCTION TO UPGRADE EXISTING DATABASE
# ============================================================================

def upgrade_database(engine):
    """
    Create new tables without affecting existing ones.
    Call this on application startup.
    """
    Base.metadata.create_all(engine, checkfirst=True)
    print("✅ Database schema upgraded with new tables")


if __name__ == "__main__":
    # Test table creation
    from sqlalchemy import create_engine
    
    engine = create_engine("sqlite:///:memory:")
    upgrade_database(engine)
    
    print("\nNew tables created:")
    for table in Base.metadata.sorted_tables:
        print(f"  • {table.name}")
