"""
Utilization Monitor Agent
Analyzes current schedule and generates waste/inefficiency reports
"""
import pandas as pd
import numpy as np
from typing import List, Dict, Tuple
from dataclasses import dataclass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import TIME_SLOTS, DAYS, MIN_CAPACITY_UTILIZATION, LOW_ATTENDANCE_THRESHOLD
from src.database import DatabaseManager, db_manager


@dataclass
class WasteMetric:
    """Container for waste analysis metrics"""
    room_id: str
    room_name: str
    day: str
    time_slot: str
    capacity: int
    expected_attendance: int
    avg_actual_attendance: float
    utilization_rate: float
    energy_cost: float
    energy_wasted: float
    waste_score: float
    waste_type: str
    recommendation: str


class UtilizationMonitor:
    """Agent that monitors and analyzes resource utilization"""
    
    def __init__(self, db: DatabaseManager = None):
        self.db = db or db_manager
        
    def get_schedule_dataframe(self) -> pd.DataFrame:
        """Convert schedule to pandas DataFrame for analysis"""
        schedule = self.db.get_schedule()
        rooms = {r.id: r for r in self.db.get_all_rooms()}
        courses = {c.id: c for c in self.db.get_all_courses()}
        faculty = {f.id: f for f in self.db.get_all_faculty()}
        
        data = []
        for entry in schedule:
            room = rooms.get(entry.room_id)
            course = courses.get(entry.course_id)
            fac = faculty.get(entry.faculty_id)
            
            if not room or not course:
                continue
                
            # Get average attendance for this entry
            avg_attendance = self.db.get_average_attendance_rate(entry.id)
            actual_avg = entry.expected_attendance * avg_attendance
            
            data.append({
                "entry_id": entry.id,
                "course_id": entry.course_id,
                "course_name": course.name if course else "Unknown",
                "course_code": course.code if course else "N/A",
                "room_id": entry.room_id,
                "room_name": room.name if room else "Unknown",
                "room_type": room.room_type if room else "Unknown",
                "room_capacity": room.capacity if room else 0,
                "building_id": room.building_id if room else "Unknown",
                "faculty_id": entry.faculty_id,
                "faculty_name": fac.name if fac else "Unknown",
                "day": entry.day,
                "start_time": entry.start_time,
                "end_time": entry.end_time,
                "time_slot": f"{entry.start_time}-{entry.end_time}",
                "expected_attendance": entry.expected_attendance,
                "avg_actual_attendance": actual_avg,
                "attendance_rate": avg_attendance,
                "energy_cost": room.energy_cost_per_hour if room else 0,
                "enrolled_students": course.enrolled_students if course else 0
            })
        
        return pd.DataFrame(data)
    
    def calculate_utilization(self, df: pd.DataFrame) -> pd.DataFrame:
        """Add utilization metrics to the dataframe"""
        df = df.copy()
        
        # Capacity utilization based on expected attendance
        df["expected_utilization"] = df["expected_attendance"] / df["room_capacity"]
        
        # Actual utilization based on real attendance
        df["actual_utilization"] = df["avg_actual_attendance"] / df["room_capacity"]
        
        # Waste calculations
        df["unused_capacity"] = df["room_capacity"] - df["avg_actual_attendance"]
        df["capacity_waste_pct"] = 1 - df["actual_utilization"]
        
        # Energy waste (proportional to unused capacity)
        df["energy_wasted"] = df["energy_cost"] * df["capacity_waste_pct"]
        
        # Combined waste score (0-100, higher = more wasteful)
        df["waste_score"] = (
            (1 - df["actual_utilization"]) * 40 +  # Capacity waste
            (1 - df["attendance_rate"]) * 30 +      # Attendance waste
            (df["energy_wasted"] / df["energy_cost"].max()) * 30  # Energy waste
        ).clip(0, 100)
        
        return df
    
    def identify_waste_type(self, row: pd.Series) -> str:
        """Categorize the type of waste"""
        if row["actual_utilization"] < 0.3:
            return "SEVERE_UNDERUTILIZATION"
        elif row["actual_utilization"] < MIN_CAPACITY_UTILIZATION:
            return "MODERATE_UNDERUTILIZATION"
        elif row["attendance_rate"] < LOW_ATTENDANCE_THRESHOLD:
            return "LOW_ATTENDANCE_SLOT"
        elif row["room_capacity"] > row["expected_attendance"] * 2:
            return "OVERSIZED_ROOM"
        else:
            return "ACCEPTABLE"
    
    def generate_recommendation(self, row: pd.Series) -> str:
        """Generate a recommendation based on waste type"""
        waste_type = self.identify_waste_type(row)
        
        recommendations = {
            "SEVERE_UNDERUTILIZATION": f"Move {row['course_code']} to a smaller room (~{int(row['avg_actual_attendance'] * 1.2)} capacity)",
            "MODERATE_UNDERUTILIZATION": f"Consider consolidating {row['course_code']} with similar courses or relocating to smaller room",
            "LOW_ATTENDANCE_SLOT": f"Reschedule {row['course_code']} from {row['day']} {row['time_slot']} to a better time slot",
            "OVERSIZED_ROOM": f"Room {row['room_name']} (cap: {row['room_capacity']}) is too large for {row['course_code']} ({int(row['expected_attendance'])} students)",
            "ACCEPTABLE": "Current allocation is acceptable"
        }
        
        return recommendations.get(waste_type, "Review allocation")
    
    def analyze_schedule(self) -> Tuple[pd.DataFrame, Dict]:
        """Perform complete schedule analysis"""
        df = self.get_schedule_dataframe()
        
        if df.empty:
            return df, {"error": "No schedule data found"}
        
        # Calculate utilization metrics
        df = self.calculate_utilization(df)
        
        # Add waste type and recommendations
        df["waste_type"] = df.apply(self.identify_waste_type, axis=1)
        df["recommendation"] = df.apply(self.generate_recommendation, axis=1)
        
        # Summary statistics
        summary = {
            "total_entries": len(df),
            "avg_utilization": df["actual_utilization"].mean(),
            "avg_waste_score": df["waste_score"].mean(),
            "total_energy_wasted": df["energy_wasted"].sum(),
            "severe_waste_count": (df["waste_type"] == "SEVERE_UNDERUTILIZATION").sum(),
            "moderate_waste_count": (df["waste_type"] == "MODERATE_UNDERUTILIZATION").sum(),
            "low_attendance_count": (df["waste_type"] == "LOW_ATTENDANCE_SLOT").sum(),
            "oversized_room_count": (df["waste_type"] == "OVERSIZED_ROOM").sum(),
            "acceptable_count": (df["waste_type"] == "ACCEPTABLE").sum()
        }
        
        return df, summary
    
    def get_room_heatmap_data(self) -> pd.DataFrame:
        """Generate data for room utilization heatmap"""
        df = self.get_schedule_dataframe()
        df = self.calculate_utilization(df)
        
        # Pivot to create heatmap: rooms vs time slots
        heatmap_data = []
        
        for day in DAYS:
            for slot in TIME_SLOTS:
                day_slot_data = df[(df["day"] == day) & (df["time_slot"] == slot)]
                
                if day_slot_data.empty:
                    # No class scheduled
                    heatmap_data.append({
                        "day": day,
                        "time_slot": slot,
                        "avg_utilization": 0,
                        "num_rooms_used": 0,
                        "total_waste": 0
                    })
                else:
                    heatmap_data.append({
                        "day": day,
                        "time_slot": slot,
                        "avg_utilization": day_slot_data["actual_utilization"].mean(),
                        "num_rooms_used": len(day_slot_data),
                        "total_waste": day_slot_data["waste_score"].sum()
                    })
        
        return pd.DataFrame(heatmap_data)
    
    def get_top_wasteful_allocations(self, top_n: int = 10) -> List[WasteMetric]:
        """Get the most wasteful allocations for optimization"""
        df, _ = self.analyze_schedule()
        
        if df.empty:
            return []
        
        # Sort by waste score and get top N
        df_sorted = df.sort_values("waste_score", ascending=False).head(top_n)
        
        waste_metrics = []
        for _, row in df_sorted.iterrows():
            metric = WasteMetric(
                room_id=row["room_id"],
                room_name=row["room_name"],
                day=row["day"],
                time_slot=row["time_slot"],
                capacity=int(row["room_capacity"]),
                expected_attendance=int(row["expected_attendance"]),
                avg_actual_attendance=float(row["avg_actual_attendance"]),
                utilization_rate=float(row["actual_utilization"]),
                energy_cost=float(row["energy_cost"]),
                energy_wasted=float(row["energy_wasted"]),
                waste_score=float(row["waste_score"]),
                waste_type=row["waste_type"],
                recommendation=row["recommendation"]
            )
            waste_metrics.append(metric)
        
        return waste_metrics
    
    def get_room_utilization_summary(self) -> pd.DataFrame:
        """Get per-room utilization summary"""
        df = self.get_schedule_dataframe()
        df = self.calculate_utilization(df)
        
        if df.empty:
            return pd.DataFrame()
        
        room_summary = df.groupby(["room_id", "room_name", "room_capacity"]).agg({
            "actual_utilization": "mean",
            "waste_score": "mean",
            "energy_wasted": "sum",
            "entry_id": "count"
        }).reset_index()
        
        room_summary.columns = ["room_id", "room_name", "capacity", 
                                "avg_utilization", "avg_waste_score", 
                                "total_energy_wasted", "num_classes"]
        
        return room_summary.sort_values("avg_waste_score", ascending=False)
    
    def get_day_wise_analysis(self) -> pd.DataFrame:
        """Analyze utilization patterns by day"""
        df = self.get_schedule_dataframe()
        df = self.calculate_utilization(df)
        
        if df.empty:
            return pd.DataFrame()
        
        day_analysis = df.groupby("day").agg({
            "actual_utilization": "mean",
            "attendance_rate": "mean",
            "waste_score": "mean",
            "entry_id": "count"
        }).reset_index()
        
        day_analysis.columns = ["day", "avg_utilization", "avg_attendance_rate", 
                                "avg_waste_score", "num_classes"]
        
        # Order by day
        day_order = {day: i for i, day in enumerate(DAYS)}
        day_analysis["day_order"] = day_analysis["day"].map(day_order)
        day_analysis = day_analysis.sort_values("day_order").drop("day_order", axis=1)
        
        return day_analysis
    
    def generate_waste_report(self) -> str:
        """Generate a text summary of the waste analysis"""
        df, summary = self.analyze_schedule()
        
        if "error" in summary:
            return summary["error"]
        
        report = f"""
╔══════════════════════════════════════════════════════════════════╗
║           CAMPUS RESOURCE UTILIZATION REPORT                      ║
╚══════════════════════════════════════════════════════════════════╝

📊 OVERALL STATISTICS
─────────────────────
Total Schedule Entries: {summary['total_entries']}
Average Utilization:    {summary['avg_utilization']:.1%}
Average Waste Score:    {summary['avg_waste_score']:.1f}/100
Total Energy Wasted:    {summary['total_energy_wasted']:.1f} units/hour

⚠️  PROBLEM AREAS
─────────────────
🔴 Severe Underutilization:     {summary['severe_waste_count']} classes
🟠 Moderate Underutilization:   {summary['moderate_waste_count']} classes
🟡 Low Attendance Slots:        {summary['low_attendance_count']} classes
🟣 Oversized Room Allocations:  {summary['oversized_room_count']} classes
🟢 Acceptable Allocations:      {summary['acceptable_count']} classes

📈 TOP RECOMMENDATIONS
─────────────────────
"""
        
        # Add top 5 recommendations
        top_waste = self.get_top_wasteful_allocations(5)
        for i, waste in enumerate(top_waste, 1):
            report += f"""
{i}. {waste.room_name} ({waste.day} {waste.time_slot})
   Waste Score: {waste.waste_score:.1f} | Utilization: {waste.utilization_rate:.1%}
   ➤ {waste.recommendation}
"""
        
        return report


# Create a default monitor instance
utilization_monitor = UtilizationMonitor()


if __name__ == "__main__":
    # Test the monitor
    monitor = UtilizationMonitor()
    print(monitor.generate_waste_report())
