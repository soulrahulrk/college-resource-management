"""
Test suite for the optimization engine
"""
import pytest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from src.database import DatabaseManager
from src.data_generator import CampusDataGenerator
from src.utilization_monitor import UtilizationMonitor
from src.slot_swapper import SlotSwapper
from src.greedy_optimizer import GreedyOptimizer
from src.conflict_resolver import ConflictResolver


class TestDatabaseSetup:
    """Test database operations"""
    
    def setup_method(self):
        """Set up test database"""
        self.db = DatabaseManager("sqlite:///:memory:")
        self.db.create_tables()
        
    def test_create_tables(self):
        """Test that tables are created"""
        session = self.db.get_session()
        # Should not raise an error
        session.close()
        
    def test_add_building(self):
        """Test adding a building"""
        building_data = {
            "id": "BLD_001",
            "name": "Test Building",
            "location_x": 10.0,
            "location_y": 20.0,
            "floors": 3
        }
        result = self.db.add_building(building_data)
        assert result == "BLD_001"
        
    def test_add_room(self):
        """Test adding a room"""
        # First add building
        self.db.add_building({
            "id": "BLD_001",
            "name": "Test Building",
            "location_x": 0,
            "location_y": 0,
            "floors": 1
        })
        
        room_data = {
            "id": "ROOM_001",
            "name": "Test Room",
            "building_id": "BLD_001",
            "floor": 1,
            "capacity": 50,
            "room_type": "Lecture Hall",
            "equipment": ["Projector"],
            "energy_cost_per_hour": 15.0
        }
        result = self.db.add_room(room_data)
        assert result == "ROOM_001"
        

class TestDataGenerator:
    """Test synthetic data generation"""
    
    def setup_method(self):
        """Set up test environment"""
        self.db = DatabaseManager("sqlite:///:memory:")
        self.db.create_tables()
        self.generator = CampusDataGenerator(self.db)
        
    def test_generate_buildings(self):
        """Test building generation"""
        buildings = self.generator.generate_buildings(3)
        assert len(buildings) == 3
        assert all("id" in b for b in buildings)
        
    def test_generate_rooms(self):
        """Test room generation"""
        self.generator.generate_buildings(2)
        rooms = self.generator.generate_rooms(5)
        assert len(rooms) == 10  # 2 buildings * 5 rooms each
        
    def test_generate_faculty(self):
        """Test faculty generation"""
        faculty = self.generator.generate_faculty(10)
        assert len(faculty) == 10
        assert all("unavailable_slots" in f for f in faculty)
        
    def test_generate_courses(self):
        """Test course generation"""
        self.generator.generate_faculty(5)
        courses = self.generator.generate_courses(10)
        assert len(courses) == 10


class TestSlotSwapper:
    """Test schedule move validation"""
    
    def setup_method(self):
        """Set up test environment with data"""
        self.db = DatabaseManager("sqlite:///:memory:")
        self.db.create_tables()
        
        generator = CampusDataGenerator(self.db)
        generator.generate_buildings(2)
        generator.generate_rooms(4)
        generator.generate_faculty(5)
        generator.generate_courses(10)
        generator.generate_bad_schedule()
        
        self.swapper = SlotSwapper(self.db)
        
    def test_find_available_slots(self):
        """Test finding available slots"""
        schedule = self.db.get_schedule()
        if schedule:
            entry = schedule[0]
            available = self.swapper.find_available_slots(entry.id)
            assert isinstance(available, list)
            

class TestUtilizationMonitor:
    """Test utilization analysis"""
    
    def setup_method(self):
        """Set up test environment"""
        self.db = DatabaseManager("sqlite:///:memory:")
        self.db.create_tables()
        
        generator = CampusDataGenerator(self.db)
        generator.generate_buildings(2)
        generator.generate_rooms(4)
        generator.generate_faculty(5)
        generator.generate_courses(10)
        generator.generate_bad_schedule()
        
        self.monitor = UtilizationMonitor(self.db)
        
    def test_get_schedule_dataframe(self):
        """Test schedule dataframe generation"""
        df = self.monitor.get_schedule_dataframe()
        assert not df.empty
        assert "room_capacity" in df.columns
        assert "expected_attendance" in df.columns
        
    def test_analyze_schedule(self):
        """Test schedule analysis"""
        df, summary = self.monitor.analyze_schedule()
        assert "total_entries" in summary
        assert "avg_utilization" in summary
        
    def test_get_top_wasteful(self):
        """Test identifying wasteful allocations"""
        waste = self.monitor.get_top_wasteful_allocations(5)
        assert len(waste) <= 5


class TestConflictResolver:
    """Test conflict detection"""
    
    def setup_method(self):
        """Set up test environment"""
        self.db = DatabaseManager("sqlite:///:memory:")
        self.db.create_tables()
        
        generator = CampusDataGenerator(self.db)
        generator.generate_buildings(2)
        generator.generate_rooms(4)
        generator.generate_faculty(5)
        generator.generate_courses(10)
        generator.generate_bad_schedule()
        
        self.resolver = ConflictResolver(self.db)
        
    def test_detect_conflicts(self):
        """Test conflict detection"""
        conflicts = self.resolver.detect_all_conflicts()
        assert isinstance(conflicts, list)
        
    def test_get_conflict_summary(self):
        """Test conflict summary"""
        summary = self.resolver.get_conflict_summary()
        assert "total_conflicts" in summary
        assert "hard_conflicts" in summary
        assert "soft_conflicts" in summary


class TestGreedyOptimizer:
    """Test optimization engine"""
    
    def setup_method(self):
        """Set up test environment"""
        self.db = DatabaseManager("sqlite:///:memory:")
        self.db.create_tables()
        
        generator = CampusDataGenerator(self.db)
        generator.generate_buildings(2)
        generator.generate_rooms(4)
        generator.generate_faculty(5)
        generator.generate_courses(10)
        generator.generate_bad_schedule()
        
        self.optimizer = GreedyOptimizer(self.db)
        
    def test_identify_wasteful(self):
        """Test wasteful allocation identification"""
        wasteful = self.optimizer.identify_top_wasteful(5)
        assert len(wasteful) <= 5
        
    def test_run_optimization_pass(self):
        """Test optimization pass"""
        results = self.optimizer.run_optimization_pass(max_moves=3, apply=False)
        assert isinstance(results, list)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
