"""
Slot Swapper - Core scheduling logic for trying moves
Implements the try_move() function that validates schedule changes
"""
from typing import Optional, List, Tuple, Dict
from dataclasses import dataclass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import TIME_SLOTS, DAYS, PENALTIES
from src.database import DatabaseManager, db_manager
from src.models import TimeSlot, OptimizationMove


@dataclass
class MoveValidation:
    """Result of move validation"""
    is_valid: bool
    room_free: bool
    faculty_free: bool
    capacity_ok: bool
    equipment_ok: bool
    conflicts: List[str]
    warnings: List[str]
    penalty_score: float


class SlotSwapper:
    """
    Handles the core logic for scheduling moves.
    Validates and executes schedule changes.
    """
    
    def __init__(self, db: DatabaseManager = None):
        self.db = db or db_manager
        
    def try_move(self, 
                 entry_id: str,
                 new_room_id: str,
                 new_day: str,
                 new_start_time: str,
                 new_end_time: str) -> MoveValidation:
        """
        Try to move a course to a new slot/room.
        
        Checks:
        1. Is the room free at the new time?
        2. Is the faculty free at the new time?
        3. Does the room capacity fit the student count?
        4. Does the room have required equipment?
        
        Returns MoveValidation with detailed results.
        """
        conflicts = []
        warnings = []
        penalty = 0.0
        
        # Get current entry details
        session = self.db.get_session()
        try:
            from src.database import ScheduleEntryDB, RoomDB, CourseDB, FacultyDB
            
            entry = session.query(ScheduleEntryDB).filter(
                ScheduleEntryDB.id == entry_id
            ).first()
            
            if not entry:
                return MoveValidation(
                    is_valid=False,
                    room_free=False,
                    faculty_free=False,
                    capacity_ok=False,
                    equipment_ok=False,
                    conflicts=["Schedule entry not found"],
                    warnings=[],
                    penalty_score=100.0
                )
            
            new_room = session.query(RoomDB).filter(RoomDB.id == new_room_id).first()
            if not new_room:
                return MoveValidation(
                    is_valid=False,
                    room_free=False,
                    faculty_free=False,
                    capacity_ok=False,
                    equipment_ok=False,
                    conflicts=["New room not found"],
                    warnings=[],
                    penalty_score=100.0
                )
            
            course = session.query(CourseDB).filter(CourseDB.id == entry.course_id).first()
            faculty = session.query(FacultyDB).filter(FacultyDB.id == entry.faculty_id).first()
            
            # Check 1: Is the room free?
            room_free = self.db.is_room_free(
                new_room_id, new_day, new_start_time, new_end_time, 
                exclude_entry_id=entry_id
            )
            if not room_free:
                conflicts.append(f"Room {new_room.name} is not free at {new_day} {new_start_time}")
            
            # Check 2: Is the faculty free?
            faculty_free = self.db.is_faculty_free(
                entry.faculty_id, new_day, new_start_time, new_end_time,
                exclude_entry_id=entry_id
            )
            if not faculty_free:
                conflicts.append(f"Faculty {faculty.name if faculty else 'Unknown'} is not free at {new_day} {new_start_time}")
            
            # Check 3: Does room capacity fit?
            capacity_ok = new_room.capacity >= entry.expected_attendance
            if not capacity_ok:
                conflicts.append(f"Room capacity ({new_room.capacity}) is less than expected attendance ({entry.expected_attendance})")
            
            # Check 4: Equipment match
            required_equipment = course.required_equipment if course else []
            room_equipment = new_room.equipment if new_room.equipment else []
            equipment_ok = all(eq in room_equipment for eq in required_equipment)
            if not equipment_ok:
                missing = [eq for eq in required_equipment if eq not in room_equipment]
                conflicts.append(f"Room is missing required equipment: {', '.join(missing)}")
            
            # Soft constraint checks (warnings & penalties)
            
            # Check for back-to-back with no break
            if faculty:
                penalty += self._check_faculty_break(
                    session, entry.faculty_id, new_day, new_start_time, entry_id
                )
            
            # Friday afternoon penalty
            if new_day == "Friday" and new_start_time >= "14:00":
                warnings.append("Friday afternoon slot typically has lower attendance")
                penalty += PENALTIES["late_friday_penalty"]
            
            # Late slot penalty
            if new_start_time >= "16:00":
                warnings.append("Late afternoon slots typically have lower attendance")
                penalty += PENALTIES["low_attendance_slot"] * 0.5
            
            # Check if different building from current (travel time)
            current_room = session.query(RoomDB).filter(RoomDB.id == entry.room_id).first()
            if current_room and current_room.building_id != new_room.building_id:
                # Check for back-to-back in different buildings
                has_adjacent = self._check_adjacent_building_conflict(
                    session, entry.faculty_id, new_day, new_start_time, 
                    new_room.building_id, entry_id
                )
                if has_adjacent:
                    warnings.append("Faculty has adjacent class in different building")
                    penalty += PENALTIES["back_to_back_buildings"]
            
            is_valid = room_free and faculty_free and capacity_ok and equipment_ok
            
            return MoveValidation(
                is_valid=is_valid,
                room_free=room_free,
                faculty_free=faculty_free,
                capacity_ok=capacity_ok,
                equipment_ok=equipment_ok,
                conflicts=conflicts,
                warnings=warnings,
                penalty_score=penalty
            )
            
        finally:
            session.close()
    
    def _check_faculty_break(self, session, faculty_id: str, day: str, 
                              start_time: str, exclude_id: str) -> float:
        """Check if faculty would have no break for extended period"""
        from src.database import ScheduleEntryDB
        
        # Get all faculty classes on that day
        faculty_classes = session.query(ScheduleEntryDB).filter(
            ScheduleEntryDB.faculty_id == faculty_id,
            ScheduleEntryDB.day == day,
            ScheduleEntryDB.id != exclude_id
        ).all()
        
        if not faculty_classes:
            return 0.0
        
        # Count consecutive hours
        all_times = [fc.start_time for fc in faculty_classes] + [start_time]
        all_times = sorted(set(all_times))
        
        # Simple check: if more than 5 consecutive slots
        consecutive = 0
        time_slots_sorted = sorted(TIME_SLOTS, key=lambda x: x.split("-")[0])
        
        for i, slot in enumerate(time_slots_sorted):
            slot_start = slot.split("-")[0]
            if slot_start in all_times:
                consecutive += 1
            else:
                consecutive = 0
            
            if consecutive >= 6:
                return PENALTIES["no_break_penalty"]
        
        return 0.0
    
    def _check_adjacent_building_conflict(self, session, faculty_id: str, 
                                          day: str, start_time: str,
                                          building_id: str, exclude_id: str) -> bool:
        """Check if faculty has adjacent class in different building"""
        from src.database import ScheduleEntryDB, RoomDB
        
        # Get time slot index
        time_slots_sorted = sorted(TIME_SLOTS, key=lambda x: x.split("-")[0])
        try:
            slot_idx = next(i for i, s in enumerate(time_slots_sorted) 
                          if s.split("-")[0] == start_time)
        except StopIteration:
            return False
        
        # Check adjacent slots
        adjacent_starts = []
        if slot_idx > 0:
            adjacent_starts.append(time_slots_sorted[slot_idx - 1].split("-")[0])
        if slot_idx < len(time_slots_sorted) - 1:
            adjacent_starts.append(time_slots_sorted[slot_idx + 1].split("-")[0])
        
        # Check if faculty has class at adjacent time in different building
        for adj_start in adjacent_starts:
            entry = session.query(ScheduleEntryDB).filter(
                ScheduleEntryDB.faculty_id == faculty_id,
                ScheduleEntryDB.day == day,
                ScheduleEntryDB.start_time == adj_start,
                ScheduleEntryDB.id != exclude_id
            ).first()
            
            if entry:
                room = session.query(RoomDB).filter(RoomDB.id == entry.room_id).first()
                if room and room.building_id != building_id:
                    return True
        
        return False
    
    def find_available_slots(self, entry_id: str) -> List[Dict]:
        """Find all available slots for a schedule entry"""
        session = self.db.get_session()
        try:
            from src.database import ScheduleEntryDB, RoomDB, CourseDB
            
            entry = session.query(ScheduleEntryDB).filter(
                ScheduleEntryDB.id == entry_id
            ).first()
            
            if not entry:
                return []
            
            course = session.query(CourseDB).filter(
                CourseDB.id == entry.course_id
            ).first()
            
            # Get suitable rooms
            suitable_rooms = session.query(RoomDB).filter(
                RoomDB.is_active == True,
                RoomDB.capacity >= entry.expected_attendance,
                RoomDB.room_type == course.required_room_type if course else True
            ).all()
            
            available_slots = []
            
            for room in suitable_rooms:
                for day in DAYS:
                    for slot in TIME_SLOTS:
                        start_time = slot.split("-")[0]
                        end_time = slot.split("-")[1]
                        
                        validation = self.try_move(
                            entry_id, room.id, day, start_time, end_time
                        )
                        
                        if validation.is_valid:
                            available_slots.append({
                                "room_id": room.id,
                                "room_name": room.name,
                                "room_capacity": room.capacity,
                                "day": day,
                                "start_time": start_time,
                                "end_time": end_time,
                                "penalty_score": validation.penalty_score,
                                "warnings": validation.warnings
                            })
            
            # Sort by penalty score (lower is better)
            available_slots.sort(key=lambda x: x["penalty_score"])
            
            return available_slots
            
        finally:
            session.close()
    
    def execute_move(self, entry_id: str, new_room_id: str, 
                     new_day: str, new_start_time: str, new_end_time: str) -> bool:
        """Execute a validated move"""
        # First validate
        validation = self.try_move(entry_id, new_room_id, new_day, 
                                   new_start_time, new_end_time)
        
        if not validation.is_valid:
            return False
        
        session = self.db.get_session()
        try:
            from src.database import ScheduleEntryDB
            
            entry = session.query(ScheduleEntryDB).filter(
                ScheduleEntryDB.id == entry_id
            ).first()
            
            if entry:
                entry.room_id = new_room_id
                entry.day = new_day
                entry.start_time = new_start_time
                entry.end_time = new_end_time
                session.commit()
                return True
            return False
        except Exception as e:
            session.rollback()
            return False
        finally:
            session.close()
    
    def calculate_move_savings(self, entry_id: str, 
                               new_room_id: str,
                               new_day: str,
                               new_start_time: str) -> Dict:
        """Calculate the savings from a potential move"""
        session = self.db.get_session()
        try:
            from src.database import ScheduleEntryDB, RoomDB
            
            entry = session.query(ScheduleEntryDB).filter(
                ScheduleEntryDB.id == entry_id
            ).first()
            
            if not entry:
                return {"error": "Entry not found"}
            
            current_room = session.query(RoomDB).filter(
                RoomDB.id == entry.room_id
            ).first()
            
            new_room = session.query(RoomDB).filter(
                RoomDB.id == new_room_id
            ).first()
            
            if not current_room or not new_room:
                return {"error": "Room not found"}
            
            # Capacity improvement
            current_util = entry.expected_attendance / current_room.capacity
            new_util = entry.expected_attendance / new_room.capacity
            capacity_improvement = new_util - current_util
            
            # Energy savings
            energy_savings = current_room.energy_cost_per_hour - new_room.energy_cost_per_hour
            
            # Calculate if large room is freed
            large_room_freed = (
                current_room.capacity > new_room.capacity * 1.5 and 
                current_room.capacity >= 80
            )
            
            return {
                "current_room": current_room.name,
                "new_room": new_room.name,
                "current_capacity": current_room.capacity,
                "new_capacity": new_room.capacity,
                "expected_attendance": entry.expected_attendance,
                "current_utilization": current_util,
                "new_utilization": new_util,
                "capacity_improvement": capacity_improvement,
                "energy_savings": energy_savings,
                "large_room_freed": large_room_freed,
                "savings_score": (
                    capacity_improvement * 40 +
                    (energy_savings / 10) * 30 +
                    (30 if large_room_freed else 0)
                )
            }
            
        finally:
            session.close()


# Create default instance
slot_swapper = SlotSwapper()
