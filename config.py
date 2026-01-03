"""
Configuration settings for the College Resource Management System
"""
import os
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Base paths
BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(exist_ok=True)

# Database
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{DATA_DIR}/campus.db")

# Groq API (for NL explanations)
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = "llama-3.3-70b-versatile"  # Fast and capable model

# Time slots configuration
TIME_SLOTS = [
    "08:00-09:00", "09:00-10:00", "10:00-11:00", "11:00-12:00",
    "12:00-13:00", "13:00-14:00", "14:00-15:00", "15:00-16:00",
    "16:00-17:00", "17:00-18:00"
]

DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]

# Room types
ROOM_TYPES = ["Lecture Hall", "Computer Lab", "Seminar Room", "Auditorium", "Tutorial Room"]

# Equipment options
EQUIPMENT_OPTIONS = ["Projector", "Whiteboard", "Linux PCs", "Windows PCs", "AC", "Smart Board", "Audio System"]

# Optimization weights
OPTIMIZATION_WEIGHTS = {
    "capacity_match": 0.3,      # Weight for matching room capacity to class size
    "equipment_match": 0.2,     # Weight for equipment requirements
    "faculty_preference": 0.15, # Weight for faculty preferences
    "energy_savings": 0.2,      # Weight for energy efficiency
    "travel_time": 0.15         # Weight for minimizing travel between buildings
}

# Penalty scores for soft constraints
PENALTIES = {
    "no_break_penalty": 50,           # Faculty has no break for 6+ hours
    "late_friday_penalty": 30,        # Classes after 4 PM on Friday
    "back_to_back_buildings": 25,     # Different buildings back-to-back
    "low_attendance_slot": 20         # Historically low attendance slots
}

# Thresholds
MIN_CAPACITY_UTILIZATION = 0.5  # Minimum acceptable capacity utilization
MAX_CAPACITY_UTILIZATION = 0.95 # Maximum capacity (leave buffer)
LOW_ATTENDANCE_THRESHOLD = 0.6  # Consider slot as low attendance if below this
