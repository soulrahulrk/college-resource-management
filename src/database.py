"""
Database Layer - SQLite operations using SQLAlchemy
"""
from sqlalchemy import create_engine, Column, String, Integer, Float, Boolean, DateTime, JSON, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, relationship
from datetime import datetime
import json
from pathlib import Path
import sys

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import DATABASE_URL, DATA_DIR

Base = declarative_base()


class BuildingDB(Base):
    __tablename__ = 'buildings'
    
    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    location_x = Column(Float, default=0.0)
    location_y = Column(Float, default=0.0)
    floors = Column(Integer, default=1)
    
    rooms = relationship("RoomDB", back_populates="building")


class RoomDB(Base):
    __tablename__ = 'rooms'
    
    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    building_id = Column(String, ForeignKey('buildings.id'))
    floor = Column(Integer, default=1)
    capacity = Column(Integer, nullable=False)
    room_type = Column(String, nullable=False)
    equipment = Column(JSON, default=list)
    energy_cost_per_hour = Column(Float, default=10.0)
    is_active = Column(Boolean, default=True)
    
    building = relationship("BuildingDB", back_populates="rooms")
    schedule_entries = relationship("ScheduleEntryDB", back_populates="room")


class FacultyDB(Base):
    __tablename__ = 'faculty'
    
    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    department = Column(String, nullable=False)
    email = Column(String)
    unavailable_slots = Column(JSON, default=list)
    preferred_slots = Column(JSON, default=list)
    max_hours_per_day = Column(Integer, default=6)
    office_building_id = Column(String, ForeignKey('buildings.id'))
    
    courses = relationship("CourseDB", back_populates="faculty")
    schedule_entries = relationship("ScheduleEntryDB", back_populates="faculty")


class CourseDB(Base):
    __tablename__ = 'courses'
    
    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    code = Column(String, nullable=False)
    department = Column(String, nullable=False)
    enrolled_students = Column(Integer, nullable=False)
    required_room_type = Column(String, nullable=False)
    required_equipment = Column(JSON, default=list)
    hours_per_week = Column(Integer, nullable=False)
    faculty_id = Column(String, ForeignKey('faculty.id'))
    sections = Column(Integer, default=1)
    is_lab = Column(Boolean, default=False)
    can_be_merged = Column(Boolean, default=True)
    
    faculty = relationship("FacultyDB", back_populates="courses")
    schedule_entries = relationship("ScheduleEntryDB", back_populates="course")


class ScheduleEntryDB(Base):
    __tablename__ = 'schedule_entries'
    
    id = Column(String, primary_key=True)
    course_id = Column(String, ForeignKey('courses.id'))
    room_id = Column(String, ForeignKey('rooms.id'))
    faculty_id = Column(String, ForeignKey('faculty.id'))
    day = Column(String, nullable=False)
    start_time = Column(String, nullable=False)
    end_time = Column(String, nullable=False)
    expected_attendance = Column(Integer)
    
    course = relationship("CourseDB", back_populates="schedule_entries")
    room = relationship("RoomDB", back_populates="schedule_entries")
    faculty = relationship("FacultyDB", back_populates="schedule_entries")
    attendance_logs = relationship("AttendanceLogDB", back_populates="schedule_entry")


class AttendanceLogDB(Base):
    __tablename__ = 'attendance_logs'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    schedule_entry_id = Column(String, ForeignKey('schedule_entries.id'))
    date = Column(DateTime, default=datetime.utcnow)
    expected_count = Column(Integer)
    actual_count = Column(Integer)
    
    schedule_entry = relationship("ScheduleEntryDB", back_populates="attendance_logs")


class OptimizationHistoryDB(Base):
    __tablename__ = 'optimization_history'
    
    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, default=datetime.utcnow)
    changes_made = Column(JSON)
    total_savings = Column(Float)
    explanation = Column(String)
    applied = Column(Boolean, default=False)


class DatabaseManager:
    """Manager class for database operations"""
    
    def __init__(self, db_url: str = DATABASE_URL):
        self.engine = create_engine(db_url, echo=False)
        self.Session = sessionmaker(bind=self.engine)
        
    def create_tables(self):
        """Create all tables in the database"""
        Base.metadata.create_all(self.engine)
        
    def drop_tables(self):
        """Drop all tables - use with caution!"""
        Base.metadata.drop_all(self.engine)
        
    def get_session(self):
        """Get a new database session"""
        return self.Session()
    
    # Building operations
    def add_building(self, building_data: dict):
        session = self.get_session()
        try:
            building = BuildingDB(**building_data)
            session.add(building)
            session.commit()
            return building.id
        finally:
            session.close()
    
    def get_all_buildings(self):
        session = self.get_session()
        try:
            return session.query(BuildingDB).all()
        finally:
            session.close()
    
    # Room operations
    def add_room(self, room_data: dict):
        session = self.get_session()
        try:
            room = RoomDB(**room_data)
            session.add(room)
            session.commit()
            return room.id
        finally:
            session.close()
    
    def get_all_rooms(self):
        session = self.get_session()
        try:
            return session.query(RoomDB).filter(RoomDB.is_active == True).all()
        finally:
            session.close()
    
    def get_room_by_id(self, room_id: str):
        session = self.get_session()
        try:
            return session.query(RoomDB).filter(RoomDB.id == room_id).first()
        finally:
            session.close()
    
    # Faculty operations
    def add_faculty(self, faculty_data: dict):
        session = self.get_session()
        try:
            faculty = FacultyDB(**faculty_data)
            session.add(faculty)
            session.commit()
            return faculty.id
        finally:
            session.close()
    
    def get_all_faculty(self):
        session = self.get_session()
        try:
            return session.query(FacultyDB).all()
        finally:
            session.close()
    
    def get_faculty_by_id(self, faculty_id: str):
        session = self.get_session()
        try:
            return session.query(FacultyDB).filter(FacultyDB.id == faculty_id).first()
        finally:
            session.close()
    
    # Course operations
    def add_course(self, course_data: dict):
        session = self.get_session()
        try:
            course = CourseDB(**course_data)
            session.add(course)
            session.commit()
            return course.id
        finally:
            session.close()
    
    def get_all_courses(self):
        session = self.get_session()
        try:
            return session.query(CourseDB).all()
        finally:
            session.close()
    
    # Schedule operations
    def add_schedule_entry(self, entry_data: dict):
        session = self.get_session()
        try:
            entry = ScheduleEntryDB(**entry_data)
            session.add(entry)
            session.commit()
            return entry.id
        finally:
            session.close()
    
    def get_schedule(self):
        session = self.get_session()
        try:
            return session.query(ScheduleEntryDB).all()
        finally:
            session.close()
    
    def get_room_schedule(self, room_id: str):
        session = self.get_session()
        try:
            return session.query(ScheduleEntryDB).filter(
                ScheduleEntryDB.room_id == room_id
            ).all()
        finally:
            session.close()
    
    def get_faculty_schedule(self, faculty_id: str):
        session = self.get_session()
        try:
            return session.query(ScheduleEntryDB).filter(
                ScheduleEntryDB.faculty_id == faculty_id
            ).all()
        finally:
            session.close()
    
    def is_room_free(self, room_id: str, day: str, start_time: str, end_time: str, exclude_entry_id: str = None):
        """Check if a room is free at the given time slot"""
        session = self.get_session()
        try:
            query = session.query(ScheduleEntryDB).filter(
                ScheduleEntryDB.room_id == room_id,
                ScheduleEntryDB.day == day,
                ScheduleEntryDB.start_time == start_time
            )
            if exclude_entry_id:
                query = query.filter(ScheduleEntryDB.id != exclude_entry_id)
            return query.first() is None
        finally:
            session.close()
    
    def is_faculty_free(self, faculty_id: str, day: str, start_time: str, end_time: str, exclude_entry_id: str = None):
        """Check if faculty is free at the given time slot"""
        session = self.get_session()
        try:
            # Check schedule entries
            query = session.query(ScheduleEntryDB).filter(
                ScheduleEntryDB.faculty_id == faculty_id,
                ScheduleEntryDB.day == day,
                ScheduleEntryDB.start_time == start_time
            )
            if exclude_entry_id:
                query = query.filter(ScheduleEntryDB.id != exclude_entry_id)
            
            if query.first() is not None:
                return False
            
            # Check unavailable slots
            faculty = self.get_faculty_by_id(faculty_id)
            if faculty:
                slot_key = f"{day} {start_time}-{end_time}"
                if slot_key in faculty.unavailable_slots:
                    return False
            
            return True
        finally:
            session.close()
    
    # Attendance operations
    def add_attendance_log(self, log_data: dict):
        session = self.get_session()
        try:
            log = AttendanceLogDB(**log_data)
            session.add(log)
            session.commit()
            return log.id
        finally:
            session.close()
    
    def get_attendance_for_entry(self, entry_id: str):
        session = self.get_session()
        try:
            return session.query(AttendanceLogDB).filter(
                AttendanceLogDB.schedule_entry_id == entry_id
            ).all()
        finally:
            session.close()
    
    def get_average_attendance_rate(self, entry_id: str) -> float:
        """Get average attendance rate for a schedule entry"""
        logs = self.get_attendance_for_entry(entry_id)
        if not logs:
            return 1.0  # Assume full attendance if no data
        
        total_expected = sum(log.expected_count for log in logs)
        total_actual = sum(log.actual_count for log in logs)
        
        if total_expected == 0:
            return 1.0
        return total_actual / total_expected
    
    # Optimization history
    def save_optimization_result(self, changes: list, total_savings: float, explanation: str):
        session = self.get_session()
        try:
            history = OptimizationHistoryDB(
                changes_made=changes,
                total_savings=total_savings,
                explanation=explanation
            )
            session.add(history)
            session.commit()
            return history.id
        finally:
            session.close()
    
    def get_optimization_history(self, limit: int = 10):
        session = self.get_session()
        try:
            return session.query(OptimizationHistoryDB).order_by(
                OptimizationHistoryDB.timestamp.desc()
            ).limit(limit).all()
        finally:
            session.close()
    
    # Bulk operations
    def bulk_add_schedule_entries(self, entries: list):
        session = self.get_session()
        try:
            for entry_data in entries:
                entry = ScheduleEntryDB(**entry_data)
                session.add(entry)
            session.commit()
        finally:
            session.close()
    
    def clear_schedule(self):
        """Clear all schedule entries"""
        session = self.get_session()
        try:
            session.query(AttendanceLogDB).delete()
            session.query(ScheduleEntryDB).delete()
            session.commit()
        finally:
            session.close()


# Create a default database manager instance
db_manager = DatabaseManager()
