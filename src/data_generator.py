"""
Synthetic Data Generator - Creates realistic but intentionally inefficient schedules
This module generates the "Messy Reality" for the optimization engine to fix
"""
import random
import uuid
from datetime import datetime, timedelta
from typing import List, Dict, Tuple
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import TIME_SLOTS, DAYS, ROOM_TYPES, EQUIPMENT_OPTIONS
from src.database import DatabaseManager, db_manager


class CampusDataGenerator:
    """Generates synthetic campus data with intentional inefficiencies"""
    
    def __init__(self, db: DatabaseManager = None):
        self.db = db or db_manager
        self.buildings = []
        self.rooms = []
        self.faculty = []
        self.courses = []
        
    def generate_buildings(self, count: int = 5) -> List[dict]:
        """Generate campus buildings with locations"""
        building_names = [
            "Main Academic Block", "Science Complex", "Engineering Wing",
            "Computer Center", "Management Block", "Arts Building",
            "Research Center", "Library Complex"
        ]
        
        self.buildings = []
        for i in range(min(count, len(building_names))):
            building = {
                "id": f"BLD_{i+1:03d}",
                "name": building_names[i],
                "location_x": random.uniform(0, 100),
                "location_y": random.uniform(0, 100),
                "floors": random.randint(2, 5)
            }
            self.buildings.append(building)
            self.db.add_building(building)
        
        return self.buildings
    
    def generate_rooms(self, rooms_per_building: int = 8) -> List[dict]:
        """Generate rooms with varying capacities and types"""
        self.rooms = []
        
        room_configs = [
            # (type, min_cap, max_cap, equipment, energy_cost)
            ("Lecture Hall", 80, 150, ["Projector", "Audio System", "AC"], 25.0),
            ("Lecture Hall", 50, 80, ["Projector", "AC"], 18.0),
            ("Computer Lab", 30, 50, ["Projector", "Linux PCs", "AC"], 30.0),
            ("Computer Lab", 25, 40, ["Projector", "Windows PCs", "AC"], 28.0),
            ("Seminar Room", 20, 35, ["Projector", "Whiteboard", "AC"], 12.0),
            ("Tutorial Room", 15, 25, ["Whiteboard"], 8.0),
            ("Auditorium", 200, 500, ["Projector", "Audio System", "AC", "Smart Board"], 50.0),
        ]
        
        room_counter = 1
        for building in self.buildings:
            for i in range(rooms_per_building):
                config = random.choice(room_configs)
                room_type, min_cap, max_cap, equipment, energy_cost = config
                
                room = {
                    "id": f"ROOM_{room_counter:03d}",
                    "name": f"Room {building['id'][-1]}{i+1:02d}",
                    "building_id": building["id"],
                    "floor": random.randint(1, building["floors"]),
                    "capacity": random.randint(min_cap, max_cap),
                    "room_type": room_type,
                    "equipment": equipment.copy(),
                    "energy_cost_per_hour": energy_cost,
                    "is_active": True
                }
                self.rooms.append(room)
                self.db.add_room(room)
                room_counter += 1
        
        return self.rooms
    
    def generate_faculty(self, count: int = 25) -> List[dict]:
        """Generate faculty members with availability constraints"""
        first_names = ["Amit", "Priya", "Rahul", "Sneha", "Vikram", "Anita", "Suresh", 
                       "Kavita", "Rajesh", "Meera", "Arun", "Deepa", "Sanjay", "Neha",
                       "Prakash", "Sunita", "Manoj", "Rekha", "Vijay", "Pooja"]
        last_names = ["Sharma", "Verma", "Patel", "Gupta", "Singh", "Kumar", "Reddy",
                      "Iyer", "Nair", "Joshi", "Mehta", "Shah", "Rao", "Chopra", "Malhotra"]
        departments = ["Computer Science", "Electronics", "Mechanical", "Civil", 
                       "Mathematics", "Physics", "Management"]
        
        self.faculty = []
        for i in range(count):
            # Generate random unavailable slots
            unavailable = []
            num_unavailable = random.randint(2, 6)
            for _ in range(num_unavailable):
                day = random.choice(DAYS)
                slot = random.choice(TIME_SLOTS)
                unavailable.append(f"{day} {slot}")
            
            # Generate preferred slots
            preferred = []
            num_preferred = random.randint(3, 8)
            for _ in range(num_preferred):
                day = random.choice(DAYS)
                slot = random.choice(TIME_SLOTS[:6])  # Prefer morning slots
                preferred.append(f"{day} {slot}")
            
            faculty = {
                "id": f"FAC_{i+1:03d}",
                "name": f"Prof. {random.choice(first_names)} {random.choice(last_names)}",
                "department": random.choice(departments),
                "email": f"faculty{i+1}@college.edu",
                "unavailable_slots": list(set(unavailable)),
                "preferred_slots": list(set(preferred)),
                "max_hours_per_day": random.choice([4, 5, 6]),
                "office_building_id": random.choice(self.buildings)["id"] if self.buildings else None
            }
            self.faculty.append(faculty)
            self.db.add_faculty(faculty)
        
        return self.faculty
    
    def generate_courses(self, count: int = 40) -> List[dict]:
        """Generate courses with requirements"""
        course_templates = [
            # (prefix, name_template, room_type, is_lab, equipment)
            ("CS", "Data Structures", "Lecture Hall", False, ["Projector"]),
            ("CS", "Programming Lab", "Computer Lab", True, ["Linux PCs", "Projector"]),
            ("CS", "Database Systems", "Lecture Hall", False, ["Projector"]),
            ("CS", "Machine Learning", "Computer Lab", True, ["Linux PCs", "Projector"]),
            ("CS", "Web Development", "Computer Lab", True, ["Windows PCs", "Projector"]),
            ("EC", "Digital Electronics", "Lecture Hall", False, ["Projector"]),
            ("EC", "Signal Processing", "Lecture Hall", False, ["Projector"]),
            ("ME", "Thermodynamics", "Lecture Hall", False, ["Projector"]),
            ("ME", "Machine Design", "Seminar Room", False, ["Projector", "Whiteboard"]),
            ("MT", "Linear Algebra", "Lecture Hall", False, ["Whiteboard"]),
            ("MT", "Calculus", "Lecture Hall", False, ["Whiteboard"]),
            ("PH", "Quantum Physics", "Seminar Room", False, ["Projector"]),
            ("MG", "Marketing Management", "Seminar Room", False, ["Projector"]),
            ("MG", "Financial Accounting", "Tutorial Room", False, ["Whiteboard"]),
        ]
        
        self.courses = []
        course_counter = 1
        
        for i in range(count):
            template = random.choice(course_templates)
            prefix, name, room_type, is_lab, equipment = template
            
            # Vary student enrollment significantly to create optimization opportunities
            enrolled = random.choice([15, 20, 25, 30, 35, 40, 50, 60, 75, 90])
            
            course = {
                "id": f"CRS_{course_counter:03d}",
                "name": f"{name} {random.choice(['I', 'II', 'III', 'Advanced'])}",
                "code": f"{prefix}{100 + course_counter}",
                "department": {"CS": "Computer Science", "EC": "Electronics", 
                              "ME": "Mechanical", "MT": "Mathematics", 
                              "PH": "Physics", "MG": "Management"}.get(prefix, "General"),
                "enrolled_students": enrolled,
                "required_room_type": room_type,
                "required_equipment": equipment,
                "hours_per_week": random.choice([2, 3, 4]) if not is_lab else random.choice([3, 4]),
                "faculty_id": random.choice(self.faculty)["id"],
                "sections": random.randint(1, 2),
                "is_lab": is_lab,
                "can_be_merged": not is_lab and enrolled < 40
            }
            self.courses.append(course)
            self.db.add_course(course)
            course_counter += 1
        
        return self.courses
    
    def generate_bad_schedule(self) -> List[dict]:
        """
        Generate an intentionally inefficient schedule with problems:
        1. Small classes in large rooms
        2. Back-to-back classes in different buildings
        3. Low-attendance time slots used
        4. Poor capacity utilization
        """
        schedule_entries = []
        used_slots = {}  # {room_id: [(day, slot)]}
        faculty_schedule = {}  # {faculty_id: [(day, slot)]}
        
        entry_counter = 1
        
        for course in self.courses:
            hours_scheduled = 0
            target_hours = course["hours_per_week"]
            
            while hours_scheduled < target_hours:
                # Intentionally pick a room that's too big (inefficiency!)
                suitable_rooms = [r for r in self.rooms 
                                 if r["room_type"] == course["required_room_type"]]
                
                if not suitable_rooms:
                    suitable_rooms = self.rooms
                
                # BAD DECISION: Often pick the largest room available
                if random.random() < 0.6:  # 60% chance of inefficient allocation
                    room = max(suitable_rooms, key=lambda r: r["capacity"])
                else:
                    room = random.choice(suitable_rooms)
                
                # Find available slot
                attempts = 0
                scheduled = False
                
                while attempts < 50 and not scheduled:
                    day = random.choice(DAYS)
                    slot = random.choice(TIME_SLOTS)
                    
                    room_key = room["id"]
                    faculty_key = course["faculty_id"]
                    
                    # Check room availability
                    room_slots = used_slots.get(room_key, [])
                    if (day, slot) in room_slots:
                        attempts += 1
                        continue
                    
                    # Check faculty availability
                    fac_slots = faculty_schedule.get(faculty_key, [])
                    if (day, slot) in fac_slots:
                        attempts += 1
                        continue
                    
                    # Schedule it (even if inefficient)
                    start_time = slot.split("-")[0]
                    end_time = slot.split("-")[1]
                    
                    entry = {
                        "id": f"SCH_{entry_counter:04d}",
                        "course_id": course["id"],
                        "room_id": room["id"],
                        "faculty_id": course["faculty_id"],
                        "day": day,
                        "start_time": start_time,
                        "end_time": end_time,
                        "expected_attendance": course["enrolled_students"]
                    }
                    
                    schedule_entries.append(entry)
                    
                    # Update tracking
                    if room_key not in used_slots:
                        used_slots[room_key] = []
                    used_slots[room_key].append((day, slot))
                    
                    if faculty_key not in faculty_schedule:
                        faculty_schedule[faculty_key] = []
                    faculty_schedule[faculty_key].append((day, slot))
                    
                    hours_scheduled += 1
                    entry_counter += 1
                    scheduled = True
                    
                    attempts += 1
                
                if not scheduled:
                    break  # Couldn't find a slot
        
        # Bulk add to database
        self.db.bulk_add_schedule_entries(schedule_entries)
        
        return schedule_entries
    
    def generate_attendance_logs(self, weeks: int = 8) -> List[dict]:
        """
        Generate historical attendance data with patterns:
        - Friday afternoon: ~40% attendance
        - Monday morning: ~85% attendance
        - Regular days: ~70-80% attendance
        """
        schedule = self.db.get_schedule()
        attendance_logs = []
        
        base_date = datetime(2025, 8, 1)  # Start of semester
        
        for entry in schedule:
            for week in range(weeks):
                log_date = base_date + timedelta(weeks=week)
                
                # Determine attendance rate based on patterns
                expected = entry.expected_attendance
                
                # Friday afternoon effect
                if entry.day == "Friday" and entry.start_time >= "14:00":
                    attendance_rate = random.uniform(0.35, 0.50)
                # Monday morning effect
                elif entry.day == "Monday" and entry.start_time <= "10:00":
                    attendance_rate = random.uniform(0.80, 0.95)
                # Saturday effect
                elif entry.day == "Saturday":
                    attendance_rate = random.uniform(0.50, 0.70)
                # Late afternoon any day
                elif entry.start_time >= "16:00":
                    attendance_rate = random.uniform(0.55, 0.70)
                # Normal hours
                else:
                    attendance_rate = random.uniform(0.70, 0.85)
                
                # Add some randomness
                attendance_rate *= random.uniform(0.9, 1.1)
                attendance_rate = min(1.0, max(0.3, attendance_rate))
                
                actual = int(expected * attendance_rate)
                
                log = {
                    "schedule_entry_id": entry.id,
                    "date": log_date,
                    "expected_count": expected,
                    "actual_count": actual
                }
                attendance_logs.append(log)
                self.db.add_attendance_log(log)
        
        return attendance_logs
    
    def generate_complete_campus(self, 
                                 num_buildings: int = 5,
                                 rooms_per_building: int = 8,
                                 num_faculty: int = 25,
                                 num_courses: int = 40,
                                 weeks_of_attendance: int = 8) -> Dict:
        """Generate a complete campus with all data"""
        
        print("🏗️  Generating campus buildings...")
        self.generate_buildings(num_buildings)
        
        print("🚪 Generating rooms...")
        self.generate_rooms(rooms_per_building)
        
        print("👨‍🏫 Generating faculty...")
        self.generate_faculty(num_faculty)
        
        print("📚 Generating courses...")
        self.generate_courses(num_courses)
        
        print("📅 Generating (inefficient) schedule...")
        schedule = self.generate_bad_schedule()
        
        print("📊 Generating attendance logs...")
        attendance = self.generate_attendance_logs(weeks_of_attendance)
        
        print("✅ Campus generation complete!")
        
        return {
            "buildings": len(self.buildings),
            "rooms": len(self.rooms),
            "faculty": len(self.faculty),
            "courses": len(self.courses),
            "schedule_entries": len(schedule),
            "attendance_logs": len(attendance)
        }


def setup_sample_campus():
    """Convenience function to set up a sample campus"""
    db_manager.create_tables()
    
    # Clear existing data
    db_manager.drop_tables()
    db_manager.create_tables()
    
    generator = CampusDataGenerator(db_manager)
    stats = generator.generate_complete_campus()
    
    return stats


if __name__ == "__main__":
    stats = setup_sample_campus()
    print("\n📊 Generation Statistics:")
    for key, value in stats.items():
        print(f"  {key}: {value}")
