"""
Source package initialization
"""
from src.database import db_manager, DatabaseManager
from src.models import Room, Faculty, Course, TimeSlot, ScheduleEntry
from src.data_generator import CampusDataGenerator, setup_sample_campus
from src.utilization_monitor import UtilizationMonitor, utilization_monitor
from src.slot_swapper import SlotSwapper, slot_swapper
from src.greedy_optimizer import GreedyOptimizer, greedy_optimizer
from src.conflict_resolver import ConflictResolver, conflict_resolver
from src.nl_generator import NLExplanationGenerator, nl_generator

__all__ = [
    # Database
    'db_manager', 'DatabaseManager',
    
    # Models
    'Room', 'Faculty', 'Course', 'TimeSlot', 'ScheduleEntry',
    
    # Data Generation
    'CampusDataGenerator', 'setup_sample_campus',
    
    # Analysis & Optimization
    'UtilizationMonitor', 'utilization_monitor',
    'SlotSwapper', 'slot_swapper',
    'GreedyOptimizer', 'greedy_optimizer',
    'ConflictResolver', 'conflict_resolver',
    
    # NL Generation
    'NLExplanationGenerator', 'nl_generator'
]
