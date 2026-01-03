"""
Room Reliability & Failure Simulation Module

REAL-WORLD PROBLEM:
Rooms fail. ACs break down. Projectors stop working. Networks go down.
A naive optimizer assumes perfect availability. A REAL optimizer must:
1. Track room health scores over time
2. Predict failure probability
3. Account for maintenance windows
4. Have fallback plans when rooms fail mid-semester

This module models:
- Component-level health (HVAC, projector, network, lighting)
- Failure probability based on age, usage, maintenance history
- Maintenance window scheduling
- Automatic fallback recommendations when rooms fail

INDIAN COLLEGE REALITY:
- HVAC failures spike in summer (May-June)
- Projector bulbs die without warning
- Network issues during exam weeks (high load)
- Monsoon causes electrical issues
- Emergency maintenance during vacation periods
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from datetime import datetime, timedelta
from enum import Enum
import random
import math


class ComponentType(Enum):
    """Room components that can fail."""
    HVAC = "hvac"
    PROJECTOR = "projector"
    LIGHTING = "lighting"
    NETWORK = "network"
    ELECTRICAL = "electrical"
    FURNITURE = "furniture"      # Rare but happens
    AUDIO_SYSTEM = "audio_system"
    SMART_BOARD = "smart_board"


class ComponentStatus(Enum):
    """Status of individual components."""
    OPERATIONAL = "operational"   # Working normally
    DEGRADED = "degraded"         # Working but not optimal
    FAILING = "failing"           # About to fail
    FAILED = "failed"             # Not working
    MAINTENANCE = "maintenance"   # Under repair


class RoomStatus(Enum):
    """Overall room status."""
    AVAILABLE = "available"       # Fully operational
    LIMITED = "limited"           # Some limitations
    BACKUP_ONLY = "backup_only"   # Use only if no alternative
    UNAVAILABLE = "unavailable"   # Cannot be used
    MAINTENANCE = "maintenance"   # Scheduled maintenance


class FailureSeverity(Enum):
    """Severity of failure for impact assessment."""
    MINOR = "minor"       # Can continue with workaround
    MODERATE = "moderate" # Significant inconvenience
    MAJOR = "major"       # Class severely impacted
    CRITICAL = "critical" # Must relocate immediately


@dataclass
class ComponentHealth:
    """Health status of a room component."""
    component_type: ComponentType
    status: ComponentStatus = ComponentStatus.OPERATIONAL
    health_score: float = 1.0     # 0.0 to 1.0
    age_months: int = 0           # Months since installation/replacement
    usage_hours: int = 0          # Total usage hours
    last_maintenance: Optional[datetime] = None
    next_scheduled_maintenance: Optional[datetime] = None
    failure_probability: float = 0.0  # Per-day probability
    notes: str = ""
    
    def update_failure_probability(self):
        """
        Calculate failure probability based on component characteristics.
        
        Formula incorporates:
        - Age degradation (bathtub curve)
        - Usage wear
        - Maintenance status
        - Current health score
        """
        # Base failure rates per 1000 hours of operation
        base_rates = {
            ComponentType.HVAC: 0.005,
            ComponentType.PROJECTOR: 0.008,      # Bulbs fail often
            ComponentType.LIGHTING: 0.002,
            ComponentType.NETWORK: 0.003,
            ComponentType.ELECTRICAL: 0.001,
            ComponentType.FURNITURE: 0.0001,
            ComponentType.AUDIO_SYSTEM: 0.004,
            ComponentType.SMART_BOARD: 0.006,
        }
        
        base_rate = base_rates.get(self.component_type, 0.003)
        
        # Age factor (bathtub curve: high early, low middle, high late)
        if self.age_months < 3:
            age_factor = 1.5  # Infant mortality
        elif self.age_months < 36:
            age_factor = 1.0  # Normal operation
        elif self.age_months < 60:
            age_factor = 1.5  # Wear-out begins
        else:
            age_factor = 2.5  # High failure region
        
        # Usage factor
        expected_lifetime_hours = {
            ComponentType.HVAC: 15000,
            ComponentType.PROJECTOR: 5000,       # Bulb life
            ComponentType.LIGHTING: 20000,
            ComponentType.NETWORK: 30000,
            ComponentType.ELECTRICAL: 50000,
            ComponentType.AUDIO_SYSTEM: 10000,
            ComponentType.SMART_BOARD: 8000,
        }
        lifetime = expected_lifetime_hours.get(self.component_type, 15000)
        usage_factor = 1 + (self.usage_hours / lifetime) ** 2
        
        # Maintenance factor
        if self.last_maintenance:
            days_since_maintenance = (datetime.now() - self.last_maintenance).days
            if days_since_maintenance > 180:
                maintenance_factor = 1.5
            elif days_since_maintenance > 90:
                maintenance_factor = 1.2
            else:
                maintenance_factor = 1.0
        else:
            maintenance_factor = 1.3  # Never maintained
        
        # Health factor (low health = high failure prob)
        health_factor = 2.0 - self.health_score  # 1.0 to 2.0
        
        # Calculate daily failure probability
        hourly_prob = base_rate * age_factor * usage_factor * maintenance_factor * health_factor
        self.failure_probability = 1 - (1 - hourly_prob) ** 8  # Assume 8 hours/day
        
        return self.failure_probability


@dataclass
class RoomHealth:
    """
    Comprehensive room health model.
    """
    room_id: str
    room_name: str
    building_id: str
    room_type: str
    
    # Component health
    components: Dict[ComponentType, ComponentHealth] = field(default_factory=dict)
    
    # Overall metrics
    overall_health_score: float = 1.0
    overall_status: RoomStatus = RoomStatus.AVAILABLE
    
    # Historical data
    failure_history: List[Dict] = field(default_factory=list)
    maintenance_history: List[Dict] = field(default_factory=list)
    
    # Operational constraints
    max_capacity_operational: int = 0      # Current max capacity
    max_capacity_nominal: int = 0          # Design capacity
    
    # Flags
    has_active_issues: bool = False
    active_issues: List[str] = field(default_factory=list)
    
    def __post_init__(self):
        """Initialize default components if not provided."""
        if not self.components:
            self._initialize_default_components()
    
    def _initialize_default_components(self):
        """Create default component set based on room type."""
        # All rooms have these
        base_components = [
            ComponentType.LIGHTING,
            ComponentType.ELECTRICAL,
            ComponentType.FURNITURE,
        ]
        
        # Type-specific components
        type_components = {
            "lecture_hall": [ComponentType.HVAC, ComponentType.PROJECTOR, 
                           ComponentType.AUDIO_SYSTEM, ComponentType.NETWORK],
            "classroom": [ComponentType.HVAC, ComponentType.PROJECTOR],
            "computer_lab": [ComponentType.HVAC, ComponentType.NETWORK],
            "seminar_hall": [ComponentType.HVAC, ComponentType.PROJECTOR, 
                           ComponentType.AUDIO_SYSTEM, ComponentType.SMART_BOARD],
            "workshop": [ComponentType.ELECTRICAL],  # Heavy-duty electrical
            "auditorium": [ComponentType.HVAC, ComponentType.PROJECTOR,
                         ComponentType.AUDIO_SYSTEM, ComponentType.LIGHTING],
        }
        
        components_needed = base_components + type_components.get(
            self.room_type, [ComponentType.HVAC]
        )
        
        for comp_type in set(components_needed):
            self.components[comp_type] = ComponentHealth(
                component_type=comp_type,
                age_months=random.randint(6, 48),
                usage_hours=random.randint(1000, 10000)
            )
    
    def calculate_overall_health(self) -> float:
        """
        Calculate overall room health from component health.
        
        Uses weighted average where critical components have higher weight.
        """
        if not self.components:
            return 1.0
        
        # Component weights (critical components weighted higher)
        weights = {
            ComponentType.HVAC: 0.25,
            ComponentType.PROJECTOR: 0.15,
            ComponentType.LIGHTING: 0.15,
            ComponentType.NETWORK: 0.15,
            ComponentType.ELECTRICAL: 0.20,
            ComponentType.FURNITURE: 0.05,
            ComponentType.AUDIO_SYSTEM: 0.10,
            ComponentType.SMART_BOARD: 0.10,
        }
        
        total_weight = 0
        weighted_health = 0
        
        for comp_type, comp_health in self.components.items():
            weight = weights.get(comp_type, 0.1)
            total_weight += weight
            weighted_health += weight * comp_health.health_score
        
        self.overall_health_score = weighted_health / total_weight if total_weight > 0 else 1.0
        
        # Update status based on health
        self._update_status()
        
        return self.overall_health_score
    
    def _update_status(self):
        """Update room status based on health score and component failures."""
        # Check for any failed critical components
        critical_failed = any(
            comp.status == ComponentStatus.FAILED
            for comp_type, comp in self.components.items()
            if comp_type in [ComponentType.ELECTRICAL, ComponentType.HVAC]
        )
        
        if critical_failed:
            self.overall_status = RoomStatus.UNAVAILABLE
        elif self.overall_health_score < 0.3:
            self.overall_status = RoomStatus.UNAVAILABLE
        elif self.overall_health_score < 0.5:
            self.overall_status = RoomStatus.BACKUP_ONLY
        elif self.overall_health_score < 0.7:
            self.overall_status = RoomStatus.LIMITED
        else:
            self.overall_status = RoomStatus.AVAILABLE
        
        # Update capacity based on status
        if self.overall_status == RoomStatus.UNAVAILABLE:
            self.max_capacity_operational = 0
        elif self.overall_status == RoomStatus.BACKUP_ONLY:
            self.max_capacity_operational = int(self.max_capacity_nominal * 0.5)
        elif self.overall_status == RoomStatus.LIMITED:
            self.max_capacity_operational = int(self.max_capacity_nominal * 0.8)
        else:
            self.max_capacity_operational = self.max_capacity_nominal
    
    def get_failure_probability(self) -> float:
        """Get probability of any failure in next day."""
        # Update component probabilities
        component_probs = []
        for comp in self.components.values():
            comp.update_failure_probability()
            component_probs.append(comp.failure_probability)
        
        # Any-failure probability = 1 - P(none fail)
        none_fail_prob = 1.0
        for p in component_probs:
            none_fail_prob *= (1 - p)
        
        return 1 - none_fail_prob
    
    def simulate_failure(self) -> Optional[Dict]:
        """
        Simulate whether a failure occurs.
        
        Returns failure details if failure occurs, None otherwise.
        """
        for comp_type, comp in self.components.items():
            if random.random() < comp.failure_probability:
                # Failure occurred!
                severity = self._determine_severity(comp_type, comp)
                
                failure_record = {
                    "timestamp": datetime.now(),
                    "component": comp_type.value,
                    "severity": severity.value,
                    "previous_health": comp.health_score,
                    "description": f"{comp_type.value} failure in {self.room_name}"
                }
                
                # Update component status
                comp.status = ComponentStatus.FAILED
                comp.health_score = 0.0
                
                # Add to history
                self.failure_history.append(failure_record)
                self.has_active_issues = True
                self.active_issues.append(f"{comp_type.value}: Failed")
                
                # Recalculate overall health
                self.calculate_overall_health()
                
                return failure_record
        
        return None
    
    def _determine_severity(
        self, 
        comp_type: ComponentType, 
        comp: ComponentHealth
    ) -> FailureSeverity:
        """Determine failure severity based on component type."""
        critical_components = [ComponentType.ELECTRICAL, ComponentType.HVAC]
        major_components = [ComponentType.NETWORK, ComponentType.PROJECTOR]
        
        if comp_type in critical_components:
            return FailureSeverity.CRITICAL
        elif comp_type in major_components:
            return FailureSeverity.MAJOR
        elif comp_type == ComponentType.FURNITURE:
            return FailureSeverity.MINOR
        else:
            return FailureSeverity.MODERATE
    
    def repair_component(
        self, 
        comp_type: ComponentType,
        repair_quality: float = 0.9  # 0.0 to 1.0
    ):
        """
        Repair a failed component.
        """
        if comp_type in self.components:
            comp = self.components[comp_type]
            comp.status = ComponentStatus.OPERATIONAL
            comp.health_score = repair_quality
            comp.last_maintenance = datetime.now()
            
            # Update active issues
            issue_text = f"{comp_type.value}: Failed"
            if issue_text in self.active_issues:
                self.active_issues.remove(issue_text)
            
            self.has_active_issues = len(self.active_issues) > 0
            
            # Add to maintenance history
            self.maintenance_history.append({
                "timestamp": datetime.now(),
                "component": comp_type.value,
                "type": "repair",
                "health_after": repair_quality
            })
            
            # Recalculate overall health
            self.calculate_overall_health()


@dataclass
class MaintenanceWindow:
    """Scheduled maintenance window."""
    room_id: str
    start_time: datetime
    end_time: datetime
    maintenance_type: str  # 'routine', 'repair', 'upgrade'
    components_affected: List[ComponentType]
    priority: str = "normal"  # 'low', 'normal', 'high', 'emergency'
    requires_room_empty: bool = True
    description: str = ""
    status: str = "scheduled"  # 'scheduled', 'in_progress', 'completed', 'cancelled'


class RoomReliabilityManager:
    """
    Manager for room reliability across campus.
    
    This is the main interface for:
    1. Tracking room health
    2. Predicting failures
    3. Managing maintenance schedules
    4. Finding fallback rooms when failures occur
    """
    
    def __init__(self):
        self.rooms: Dict[str, RoomHealth] = {}
        self.maintenance_schedule: List[MaintenanceWindow] = []
        
        # Configuration
        self.health_warning_threshold = 0.6
        self.health_critical_threshold = 0.4
        
        # Seasonal factors (Indian context)
        self.seasonal_risk_multipliers = {
            "summer": 1.5,      # AC overload, power issues
            "monsoon": 1.3,     # Electrical issues, leaks
            "post_monsoon": 1.0,
            "winter": 0.9,      # Generally stable
        }
    
    def add_room(
        self, 
        room_id: str, 
        room_name: str,
        building_id: str,
        room_type: str,
        capacity: int
    ) -> RoomHealth:
        """Add a room to tracking."""
        room = RoomHealth(
            room_id=room_id,
            room_name=room_name,
            building_id=building_id,
            room_type=room_type,
            max_capacity_nominal=capacity,
            max_capacity_operational=capacity
        )
        room.calculate_overall_health()
        self.rooms[room_id] = room
        return room
    
    def get_room_health(self, room_id: str) -> Optional[RoomHealth]:
        """Get health status for a room."""
        return self.rooms.get(room_id)
    
    def get_available_rooms(
        self,
        min_capacity: int = 0,
        required_components: List[ComponentType] = None,
        exclude_rooms: List[str] = None
    ) -> List[RoomHealth]:
        """
        Get list of available rooms meeting criteria.
        
        Used for finding fallback rooms.
        """
        available = []
        exclude_rooms = exclude_rooms or []
        required_components = required_components or []
        
        for room_id, room in self.rooms.items():
            if room_id in exclude_rooms:
                continue
            
            if room.overall_status in [RoomStatus.UNAVAILABLE, RoomStatus.MAINTENANCE]:
                continue
            
            if room.max_capacity_operational < min_capacity:
                continue
            
            # Check required components
            has_required = True
            for comp_type in required_components:
                if comp_type in room.components:
                    comp = room.components[comp_type]
                    if comp.status in [ComponentStatus.FAILED, ComponentStatus.MAINTENANCE]:
                        has_required = False
                        break
            
            if has_required:
                available.append(room)
        
        # Sort by health score (healthiest first)
        available.sort(key=lambda r: r.overall_health_score, reverse=True)
        
        return available
    
    def find_fallback_room(
        self,
        failed_room_id: str,
        min_capacity: int,
        required_components: List[ComponentType] = None,
        preferred_building: str = None
    ) -> Tuple[Optional[RoomHealth], str]:
        """
        Find a fallback room when one fails.
        
        Returns:
            (fallback_room, reason) - room may be None if no fallback available
        """
        available = self.get_available_rooms(
            min_capacity=min_capacity,
            required_components=required_components,
            exclude_rooms=[failed_room_id]
        )
        
        if not available:
            return None, "No available rooms meet capacity requirements"
        
        # Prefer same building
        if preferred_building:
            same_building = [r for r in available if r.building_id == preferred_building]
            if same_building:
                return same_building[0], f"Same building fallback: {same_building[0].room_name}"
        
        # Return healthiest available room
        return available[0], f"Best available: {available[0].room_name} (health: {available[0].overall_health_score:.2f})"
    
    def schedule_maintenance(
        self,
        room_id: str,
        start_time: datetime,
        end_time: datetime,
        maintenance_type: str,
        components: List[ComponentType],
        priority: str = "normal",
        description: str = ""
    ) -> MaintenanceWindow:
        """Schedule a maintenance window."""
        window = MaintenanceWindow(
            room_id=room_id,
            start_time=start_time,
            end_time=end_time,
            maintenance_type=maintenance_type,
            components_affected=components,
            priority=priority,
            description=description
        )
        self.maintenance_schedule.append(window)
        return window
    
    def get_rooms_at_risk(self) -> List[Tuple[RoomHealth, str]]:
        """
        Get list of rooms at risk of failure.
        
        Returns:
            List of (room, risk_reason) tuples
        """
        at_risk = []
        
        for room_id, room in self.rooms.items():
            room.calculate_overall_health()
            
            if room.overall_health_score < self.health_critical_threshold:
                at_risk.append((room, f"Critical health score: {room.overall_health_score:.2f}"))
            elif room.overall_health_score < self.health_warning_threshold:
                at_risk.append((room, f"Low health score: {room.overall_health_score:.2f}"))
            else:
                # Check individual high-risk components
                failure_prob = room.get_failure_probability()
                if failure_prob > 0.1:  # >10% daily failure probability
                    at_risk.append((room, f"High failure probability: {failure_prob:.1%}"))
        
        # Sort by health (worst first)
        at_risk.sort(key=lambda x: x[0].overall_health_score)
        
        return at_risk
    
    def simulate_day(
        self,
        season: str = "monsoon"
    ) -> List[Dict]:
        """
        Simulate one day of operations.
        
        Returns list of failures that occurred.
        """
        failures = []
        risk_mult = self.seasonal_risk_multipliers.get(season, 1.0)
        
        for room_id, room in self.rooms.items():
            # Adjust failure probability by season
            for comp in room.components.values():
                comp.update_failure_probability()
                comp.failure_probability *= risk_mult
            
            # Simulate
            failure = room.simulate_failure()
            if failure:
                failure["room_id"] = room_id
                failure["room_name"] = room.room_name
                failures.append(failure)
        
        return failures
    
    def get_maintenance_conflicts(
        self,
        start_time: datetime,
        end_time: datetime
    ) -> List[MaintenanceWindow]:
        """Get maintenance windows that conflict with a time period."""
        conflicts = []
        
        for window in self.maintenance_schedule:
            if window.status == "cancelled":
                continue
            
            # Check overlap
            if window.start_time < end_time and window.end_time > start_time:
                conflicts.append(window)
        
        return conflicts


# ============================================================================
# INTEGRATION HELPERS
# ============================================================================

def create_reliability_manager_from_rooms(rooms_list: List[Dict]) -> RoomReliabilityManager:
    """
    Create a reliability manager from existing room data.
    
    Args:
        rooms_list: List of dicts with room_id, name, building_id, type, capacity
    """
    manager = RoomReliabilityManager()
    
    for room in rooms_list:
        manager.add_room(
            room_id=room.get("room_id", room.get("id")),
            room_name=room.get("name", room.get("room_name")),
            building_id=room.get("building_id", "default"),
            room_type=room.get("type", room.get("room_type", "classroom")),
            capacity=room.get("capacity", 50)
        )
    
    return manager


# ============================================================================
# USAGE EXAMPLE
# ============================================================================

if __name__ == "__main__":
    print("=" * 70)
    print("ROOM RELIABILITY & FAILURE SIMULATION")
    print("=" * 70)
    
    # Create manager
    manager = RoomReliabilityManager()
    
    # Add some rooms
    rooms = [
        {"id": "LH101", "name": "Lecture Hall 101", "building": "Main", "type": "lecture_hall", "capacity": 150},
        {"id": "LH102", "name": "Lecture Hall 102", "building": "Main", "type": "lecture_hall", "capacity": 150},
        {"id": "CL201", "name": "Classroom 201", "building": "Block A", "type": "classroom", "capacity": 60},
        {"id": "LAB301", "name": "Computer Lab 301", "building": "Block B", "type": "computer_lab", "capacity": 40},
    ]
    
    for r in rooms:
        manager.add_room(r["id"], r["name"], r["building"], r["type"], r["capacity"])
    
    print("\n📊 Room Health Status:")
    print("-" * 50)
    for room_id, room in manager.rooms.items():
        room.calculate_overall_health()
        fail_prob = room.get_failure_probability()
        print(f"  {room.room_name}:")
        print(f"    Health: {room.overall_health_score:.2%}")
        print(f"    Status: {room.overall_status.value}")
        print(f"    Daily Failure Prob: {fail_prob:.2%}")
    
    # Rooms at risk
    print("\n⚠️ Rooms at Risk:")
    print("-" * 50)
    at_risk = manager.get_rooms_at_risk()
    if at_risk:
        for room, reason in at_risk:
            print(f"  {room.room_name}: {reason}")
    else:
        print("  No rooms currently at risk")
    
    # Simulate a failure
    print("\n🎲 Simulating Summer Day (high AC load)...")
    print("-" * 50)
    failures = manager.simulate_day(season="summer")
    if failures:
        for f in failures:
            print(f"  ❌ FAILURE in {f['room_name']}: {f['component']} ({f['severity']})")
            
            # Find fallback
            room = manager.rooms[f['room_id']]
            fallback, reason = manager.find_fallback_room(
                failed_room_id=f['room_id'],
                min_capacity=room.max_capacity_nominal,
                preferred_building=room.building_id
            )
            if fallback:
                print(f"     ✅ Fallback: {reason}")
            else:
                print(f"     ⚠️ No fallback: {reason}")
    else:
        print("  ✅ No failures today")
    
    print("\n" + "=" * 70)
