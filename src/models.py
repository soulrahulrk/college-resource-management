"""
Database Models - Digital Twin Schema
Defines the mathematical model of the campus resources
"""
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, Field
from enum import Enum


class RoomType(str, Enum):
    LECTURE_HALL = "Lecture Hall"
    COMPUTER_LAB = "Computer Lab"
    SEMINAR_ROOM = "Seminar Room"
    AUDITORIUM = "Auditorium"
    TUTORIAL_ROOM = "Tutorial Room"


class Building(BaseModel):
    """Building entity in the campus"""
    id: str
    name: str
    location: tuple[float, float] = Field(description="(x, y) coordinates for travel time calculation")
    floors: int = 1


class Room(BaseModel):
    """Room entity - a schedulable space"""
    id: str
    name: str
    building_id: str
    floor: int
    capacity: int
    room_type: RoomType
    equipment: List[str] = []
    energy_cost_per_hour: float = 10.0  # Cost units per hour
    is_active: bool = True

    def matches_requirements(self, required_type: RoomType, required_equipment: List[str], min_capacity: int) -> bool:
        """Check if room meets course requirements"""
        if self.room_type != required_type:
            return False
        if self.capacity < min_capacity:
            return False
        if not all(eq in self.equipment for eq in required_equipment):
            return False
        return True


class Faculty(BaseModel):
    """Faculty member entity"""
    id: str
    name: str
    department: str
    email: Optional[str] = None
    unavailable_slots: List[str] = []  # Format: "Day HH:MM-HH:MM"
    preferred_slots: List[str] = []
    max_hours_per_day: int = 6
    office_building_id: Optional[str] = None

    def is_available(self, day: str, time_slot: str) -> bool:
        """Check if faculty is available at given slot"""
        slot_key = f"{day} {time_slot}"
        return slot_key not in self.unavailable_slots


class Course(BaseModel):
    """Course entity"""
    id: str
    name: str
    code: str
    department: str
    enrolled_students: int
    required_room_type: RoomType
    required_equipment: List[str] = []
    hours_per_week: int
    faculty_id: str
    sections: int = 1  # Number of sections
    is_lab: bool = False
    can_be_merged: bool = True  # Can sections be merged if attendance drops


class TimeSlot(BaseModel):
    """A specific time slot in the schedule"""
    day: str
    start_time: str
    end_time: str
    
    @property
    def slot_id(self) -> str:
        return f"{self.day}_{self.start_time}-{self.end_time}"
    
    def __hash__(self):
        return hash(self.slot_id)
    
    def __eq__(self, other):
        return self.slot_id == other.slot_id


class ScheduleEntry(BaseModel):
    """A single entry in the schedule - assignment of course to room at time"""
    id: str
    course_id: str
    room_id: str
    faculty_id: str
    time_slot: TimeSlot
    expected_attendance: int
    actual_attendance: Optional[int] = None
    
    @property
    def utilization(self) -> float:
        """Calculate capacity utilization based on actual or expected attendance"""
        attendance = self.actual_attendance or self.expected_attendance
        return attendance  # Will be divided by room capacity when needed


class AttendanceLog(BaseModel):
    """Historical attendance record"""
    schedule_entry_id: str
    date: datetime
    expected_count: int
    actual_count: int
    
    @property
    def attendance_rate(self) -> float:
        if self.expected_count == 0:
            return 0.0
        return self.actual_count / self.expected_count


class WasteReport(BaseModel):
    """Report on resource waste/inefficiency"""
    room_id: str
    time_slot: TimeSlot
    capacity: int
    avg_attendance: float
    utilization_rate: float
    energy_wasted: float
    waste_score: float  # Combined inefficiency score
    recommendation: Optional[str] = None


class OptimizationMove(BaseModel):
    """Represents a proposed schedule change"""
    course_id: str
    from_room_id: str
    to_room_id: str
    from_slot: TimeSlot
    to_slot: TimeSlot
    savings_score: float
    capacity_improvement: float
    energy_savings: float
    explanation: str
    conflicts: List[str] = []
    is_valid: bool = True
