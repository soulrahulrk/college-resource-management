"""
Conflict Resolver
Handles soft constraints and detects scheduling conflicts
"""
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass
from datetime import datetime, timedelta
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import TIME_SLOTS, DAYS, PENALTIES
from src.database import DatabaseManager, db_manager


@dataclass
class Conflict:
    """Represents a scheduling conflict"""
    conflict_type: str
    severity: str  # "HARD" or "SOFT"
    involved_entries: List[str]
    description: str
    penalty_score: float
    resolution_suggestion: str


class ConflictResolver:
    """
    Detects and helps resolve scheduling conflicts.
    
    Hard Conflicts (must be resolved):
    - Double booking (room or faculty)
    - Capacity overflow
    - Missing equipment
    
    Soft Conflicts (penalized but allowed):
    - No break for faculty (6+ hours straight)
    - Back-to-back in different buildings
    - Low-attendance time slots
    - Friday afternoon classes
    """
    
    def __init__(self, db: DatabaseManager = None):
        self.db = db or db_manager
    
    def detect_all_conflicts(self) -> List[Conflict]:
        """Detect all conflicts in the current schedule"""
        conflicts = []
        
        # Hard conflicts
        conflicts.extend(self._detect_double_bookings())
        conflicts.extend(self._detect_capacity_overflows())
        conflicts.extend(self._detect_equipment_mismatches())
        
        # Soft conflicts
        conflicts.extend(self._detect_faculty_no_break())
        conflicts.extend(self._detect_building_conflicts())
        conflicts.extend(self._detect_low_attendance_slots())
        
        return conflicts
    
    def _detect_double_bookings(self) -> List[Conflict]:
        """Detect room and faculty double bookings"""
        conflicts = []
        session = self.db.get_session()
        
        try:
            from src.database import ScheduleEntryDB
            
            entries = session.query(ScheduleEntryDB).all()
            
            # Group by room and time
            room_slots = {}
            faculty_slots = {}
            
            for entry in entries:
                # Room check
                room_key = (entry.room_id, entry.day, entry.start_time)
                if room_key in room_slots:
                    conflicts.append(Conflict(
                        conflict_type="ROOM_DOUBLE_BOOKING",
                        severity="HARD",
                        involved_entries=[room_slots[room_key], entry.id],
                        description=f"Room {entry.room_id} double-booked on {entry.day} at {entry.start_time}",
                        penalty_score=100.0,
                        resolution_suggestion="Move one class to a different room or time slot"
                    ))
                else:
                    room_slots[room_key] = entry.id
                
                # Faculty check
                faculty_key = (entry.faculty_id, entry.day, entry.start_time)
                if faculty_key in faculty_slots:
                    conflicts.append(Conflict(
                        conflict_type="FACULTY_DOUBLE_BOOKING",
                        severity="HARD",
                        involved_entries=[faculty_slots[faculty_key], entry.id],
                        description=f"Faculty {entry.faculty_id} double-booked on {entry.day} at {entry.start_time}",
                        penalty_score=100.0,
                        resolution_suggestion="Reschedule one class to a different time"
                    ))
                else:
                    faculty_slots[faculty_key] = entry.id
                    
        finally:
            session.close()
        
        return conflicts
    
    def _detect_capacity_overflows(self) -> List[Conflict]:
        """Detect classes that exceed room capacity"""
        conflicts = []
        session = self.db.get_session()
        
        try:
            from src.database import ScheduleEntryDB, RoomDB
            
            entries = session.query(ScheduleEntryDB).all()
            
            for entry in entries:
                room = session.query(RoomDB).filter(RoomDB.id == entry.room_id).first()
                if room and entry.expected_attendance > room.capacity:
                    conflicts.append(Conflict(
                        conflict_type="CAPACITY_OVERFLOW",
                        severity="HARD",
                        involved_entries=[entry.id],
                        description=f"Class expects {entry.expected_attendance} students but room {room.name} only holds {room.capacity}",
                        penalty_score=80.0,
                        resolution_suggestion=f"Move to a room with capacity >= {entry.expected_attendance}"
                    ))
                    
        finally:
            session.close()
        
        return conflicts
    
    def _detect_equipment_mismatches(self) -> List[Conflict]:
        """Detect courses in rooms without required equipment"""
        conflicts = []
        session = self.db.get_session()
        
        try:
            from src.database import ScheduleEntryDB, RoomDB, CourseDB
            
            entries = session.query(ScheduleEntryDB).all()
            
            for entry in entries:
                room = session.query(RoomDB).filter(RoomDB.id == entry.room_id).first()
                course = session.query(CourseDB).filter(CourseDB.id == entry.course_id).first()
                
                if room and course and course.required_equipment:
                    room_eq = room.equipment or []
                    missing = [eq for eq in course.required_equipment if eq not in room_eq]
                    
                    if missing:
                        conflicts.append(Conflict(
                            conflict_type="EQUIPMENT_MISMATCH",
                            severity="HARD",
                            involved_entries=[entry.id],
                            description=f"Room {room.name} missing required equipment: {', '.join(missing)}",
                            penalty_score=60.0,
                            resolution_suggestion=f"Move to a room with: {', '.join(missing)}"
                        ))
                    
        finally:
            session.close()
        
        return conflicts
    
    def _detect_faculty_no_break(self) -> List[Conflict]:
        """Detect faculty with no break for extended periods"""
        conflicts = []
        session = self.db.get_session()
        
        try:
            from src.database import ScheduleEntryDB, FacultyDB
            
            faculty_list = session.query(FacultyDB).all()
            
            for faculty in faculty_list:
                # Get all entries for this faculty
                entries = session.query(ScheduleEntryDB).filter(
                    ScheduleEntryDB.faculty_id == faculty.id
                ).all()
                
                # Group by day
                by_day = {}
                for entry in entries:
                    if entry.day not in by_day:
                        by_day[entry.day] = []
                    by_day[entry.day].append(entry)
                
                # Check each day for consecutive classes
                for day, day_entries in by_day.items():
                    # Sort by start time
                    sorted_entries = sorted(day_entries, key=lambda x: x.start_time)
                    
                    if len(sorted_entries) < 5:
                        continue
                    
                    # Check for 6+ consecutive hours
                    start_times = [e.start_time for e in sorted_entries]
                    time_slots_sorted = sorted(TIME_SLOTS, key=lambda x: x.split("-")[0])
                    slot_starts = [s.split("-")[0] for s in time_slots_sorted]
                    
                    # Count consecutive slots
                    consecutive = 0
                    consecutive_entries = []
                    
                    for i, slot_start in enumerate(slot_starts):
                        if slot_start in start_times:
                            consecutive += 1
                            entry = next(e for e in sorted_entries if e.start_time == slot_start)
                            consecutive_entries.append(entry.id)
                        else:
                            if consecutive >= 6:
                                conflicts.append(Conflict(
                                    conflict_type="FACULTY_NO_BREAK",
                                    severity="SOFT",
                                    involved_entries=consecutive_entries.copy(),
                                    description=f"Faculty {faculty.name} has {consecutive} consecutive hours on {day} without a break",
                                    penalty_score=PENALTIES["no_break_penalty"],
                                    resolution_suggestion="Consider moving one class to create a break"
                                ))
                            consecutive = 0
                            consecutive_entries = []
                    
                    # Check at end of day
                    if consecutive >= 6:
                        conflicts.append(Conflict(
                            conflict_type="FACULTY_NO_BREAK",
                            severity="SOFT",
                            involved_entries=consecutive_entries,
                            description=f"Faculty {faculty.name} has {consecutive} consecutive hours on {day} without a break",
                            penalty_score=PENALTIES["no_break_penalty"],
                            resolution_suggestion="Consider moving one class to create a break"
                        ))
                    
        finally:
            session.close()
        
        return conflicts
    
    def _detect_building_conflicts(self) -> List[Conflict]:
        """Detect back-to-back classes in different buildings"""
        conflicts = []
        session = self.db.get_session()
        
        try:
            from src.database import ScheduleEntryDB, FacultyDB, RoomDB
            
            faculty_list = session.query(FacultyDB).all()
            time_slots_sorted = sorted(TIME_SLOTS, key=lambda x: x.split("-")[0])
            slot_starts = [s.split("-")[0] for s in time_slots_sorted]
            
            for faculty in faculty_list:
                entries = session.query(ScheduleEntryDB).filter(
                    ScheduleEntryDB.faculty_id == faculty.id
                ).all()
                
                # Group by day
                by_day = {}
                for entry in entries:
                    if entry.day not in by_day:
                        by_day[entry.day] = []
                    by_day[entry.day].append(entry)
                
                for day, day_entries in by_day.items():
                    # Sort by start time
                    sorted_entries = sorted(day_entries, key=lambda x: x.start_time)
                    
                    for i in range(len(sorted_entries) - 1):
                        current = sorted_entries[i]
                        next_entry = sorted_entries[i + 1]
                        
                        # Check if consecutive
                        try:
                            current_idx = slot_starts.index(current.start_time)
                            next_idx = slot_starts.index(next_entry.start_time)
                        except ValueError:
                            continue
                        
                        if next_idx - current_idx == 1:
                            # They are consecutive
                            current_room = session.query(RoomDB).filter(
                                RoomDB.id == current.room_id
                            ).first()
                            next_room = session.query(RoomDB).filter(
                                RoomDB.id == next_entry.room_id
                            ).first()
                            
                            if (current_room and next_room and 
                                current_room.building_id != next_room.building_id):
                                conflicts.append(Conflict(
                                    conflict_type="BUILDING_TRAVEL",
                                    severity="SOFT",
                                    involved_entries=[current.id, next_entry.id],
                                    description=f"Faculty {faculty.name} has back-to-back classes in different buildings on {day}",
                                    penalty_score=PENALTIES["back_to_back_buildings"],
                                    resolution_suggestion="Consider moving one class to the same building or adding a break"
                                ))
                    
        finally:
            session.close()
        
        return conflicts
    
    def _detect_low_attendance_slots(self) -> List[Conflict]:
        """Detect classes scheduled in low-attendance time slots"""
        conflicts = []
        session = self.db.get_session()
        
        try:
            from src.database import ScheduleEntryDB, CourseDB
            
            entries = session.query(ScheduleEntryDB).all()
            
            for entry in entries:
                # Friday afternoon
                if entry.day == "Friday" and entry.start_time >= "14:00":
                    course = session.query(CourseDB).filter(
                        CourseDB.id == entry.course_id
                    ).first()
                    
                    # Only flag important courses
                    if course and course.enrolled_students >= 30:
                        conflicts.append(Conflict(
                            conflict_type="LOW_ATTENDANCE_SLOT",
                            severity="SOFT",
                            involved_entries=[entry.id],
                            description=f"Course {course.code} with {course.enrolled_students} students scheduled Friday afternoon (typical 40% attendance)",
                            penalty_score=PENALTIES["late_friday_penalty"],
                            resolution_suggestion="Consider moving to a morning slot or earlier in the week"
                        ))
                
                # Late evening any day
                elif entry.start_time >= "17:00":
                    conflicts.append(Conflict(
                        conflict_type="LOW_ATTENDANCE_SLOT",
                        severity="SOFT",
                        involved_entries=[entry.id],
                        description=f"Late evening class at {entry.start_time} on {entry.day}",
                        penalty_score=PENALTIES["low_attendance_slot"],
                        resolution_suggestion="Consider moving to an earlier time slot"
                    ))
                    
        finally:
            session.close()
        
        return conflicts
    
    def get_conflict_summary(self) -> Dict:
        """Get a summary of all conflicts"""
        conflicts = self.detect_all_conflicts()
        
        hard_conflicts = [c for c in conflicts if c.severity == "HARD"]
        soft_conflicts = [c for c in conflicts if c.severity == "SOFT"]
        
        by_type = {}
        for c in conflicts:
            if c.conflict_type not in by_type:
                by_type[c.conflict_type] = 0
            by_type[c.conflict_type] += 1
        
        return {
            "total_conflicts": len(conflicts),
            "hard_conflicts": len(hard_conflicts),
            "soft_conflicts": len(soft_conflicts),
            "total_penalty": sum(c.penalty_score for c in conflicts),
            "by_type": by_type,
            "conflicts": conflicts
        }
    
    def generate_conflict_report(self) -> str:
        """Generate a formatted conflict report"""
        summary = self.get_conflict_summary()
        
        report = f"""
╔══════════════════════════════════════════════════════════════════╗
║                    CONFLICT ANALYSIS REPORT                       ║
╚══════════════════════════════════════════════════════════════════╝

📊 SUMMARY
─────────────────
Total Conflicts:    {summary['total_conflicts']}
  🔴 Hard (Critical): {summary['hard_conflicts']}
  🟡 Soft (Warnings): {summary['soft_conflicts']}
Total Penalty Score: {summary['total_penalty']:.1f}

📋 CONFLICTS BY TYPE
─────────────────────
"""
        
        for ctype, count in summary['by_type'].items():
            icon = "🔴" if "DOUBLE" in ctype or "OVERFLOW" in ctype or "MISMATCH" in ctype else "🟡"
            report += f"  {icon} {ctype}: {count}\n"
        
        if summary['hard_conflicts'] > 0:
            report += "\n🚨 CRITICAL CONFLICTS (Must Resolve)\n"
            report += "─" * 40 + "\n"
            
            for c in [c for c in summary['conflicts'] if c.severity == "HARD"][:10]:
                report += f"""
  • {c.conflict_type}
    {c.description}
    ➤ {c.resolution_suggestion}
"""
        
        if summary['soft_conflicts'] > 0:
            report += "\n⚠️  SOFT CONFLICTS (Recommended to Review)\n"
            report += "─" * 40 + "\n"
            
            for c in [c for c in summary['conflicts'] if c.severity == "SOFT"][:10]:
                report += f"""
  • {c.conflict_type}
    {c.description}
    ➤ {c.resolution_suggestion}
"""
        
        return report
    
    def resolve_conflicts(self, apply: bool = False) -> List[Dict]:
        """Attempt to automatically resolve conflicts"""
        from src.slot_swapper import SlotSwapper
        from src.greedy_optimizer import GreedyOptimizer
        
        conflicts = self.detect_all_conflicts()
        hard_conflicts = [c for c in conflicts if c.severity == "HARD"]
        
        resolutions = []
        swapper = SlotSwapper(self.db)
        
        for conflict in hard_conflicts:
            if conflict.conflict_type == "CAPACITY_OVERFLOW":
                # Try to find a bigger room
                entry_id = conflict.involved_entries[0]
                available = swapper.find_available_slots(entry_id)
                
                if available:
                    best = available[0]  # Already sorted by penalty
                    resolutions.append({
                        "conflict": conflict,
                        "resolution": f"Move to {best['room_name']} ({best['room_capacity']} capacity)",
                        "move": best,
                        "applied": apply
                    })
                    
                    if apply:
                        swapper.execute_move(
                            entry_id,
                            best["room_id"],
                            best["day"],
                            best["start_time"],
                            best["end_time"]
                        )
        
        return resolutions


# Create default instance
conflict_resolver = ConflictResolver()


if __name__ == "__main__":
    resolver = ConflictResolver()
    print(resolver.generate_conflict_report())
