"""
Time-Based Energy Pricing Module

REAL-WORLD CONTEXT:
Indian electricity tariffs are NOT flat. Colleges pay different rates based on:
1. Time of day (peak vs off-peak)
2. Season (summer AC load = higher rates)
3. Demand charges (penalty for exceeding contracted load)
4. Room type (labs with heavy equipment vs classrooms)

This module provides realistic energy cost modeling that affects optimization decisions.

TYPICAL INDIAN TARIFF STRUCTURE (LT-II Commercial):
- Off-peak (22:00-06:00): ₹4.5/kWh
- Normal (06:00-18:00):   ₹6.5/kWh  
- Peak (18:00-22:00):     ₹9.0/kWh
- Demand charge: ₹150/kVA above contracted load

Moving a class from 6 PM to 10 AM can save 38% on electricity for that hour!
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from datetime import datetime, time, timedelta
from enum import Enum
import math


class TariffPeriod(Enum):
    """Electricity tariff periods."""
    OFF_PEAK = "off_peak"     # Night hours - lowest rates
    NORMAL = "normal"         # Standard working hours
    PEAK = "peak"             # Evening peak demand
    SUPER_PEAK = "super_peak" # Extreme demand periods (rare)


class Season(Enum):
    """Seasonal variations affecting energy costs."""
    SUMMER = "summer"       # Apr-Jun: High AC load
    MONSOON = "monsoon"     # Jul-Sep: Moderate
    POST_MONSOON = "post_monsoon"  # Oct-Nov
    WINTER = "winter"       # Dec-Feb: Heating in North India


@dataclass
class HourlyTariff:
    """Tariff for a specific hour."""
    hour: int
    period: TariffPeriod
    base_rate: float  # ₹/kWh
    demand_charge_rate: float = 0  # Additional demand charges


@dataclass
class EnergyTariffConfig:
    """
    Complete energy tariff configuration for an institution.
    
    Based on typical Indian commercial/institutional tariff structures.
    """
    # Base hourly rates (₹/kWh)
    hourly_rates: Dict[int, float] = field(default_factory=lambda: {
        # Off-peak (22:00-06:00): ₹4.5/kWh
        22: 4.5, 23: 4.5, 0: 4.5, 1: 4.5, 2: 4.5, 3: 4.5, 4: 4.5, 5: 4.5,
        
        # Normal (06:00-18:00): ₹6.5/kWh
        6: 6.0, 7: 6.0, 8: 6.5, 9: 6.5, 10: 6.5, 11: 6.5,
        12: 7.0, 13: 7.0, 14: 7.0, 15: 6.5, 16: 6.5, 17: 7.0,
        
        # Peak (18:00-22:00): ₹9.0/kWh
        18: 8.5, 19: 9.0, 20: 9.0, 21: 8.5,
    })
    
    # Period definitions
    period_hours: Dict[TariffPeriod, List[int]] = field(default_factory=lambda: {
        TariffPeriod.OFF_PEAK: [22, 23, 0, 1, 2, 3, 4, 5],
        TariffPeriod.NORMAL: [6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17],
        TariffPeriod.PEAK: [18, 19, 20, 21],
    })
    
    # Seasonal multipliers
    seasonal_multipliers: Dict[Season, float] = field(default_factory=lambda: {
        Season.SUMMER: 1.25,       # 25% higher in summer (AC load)
        Season.MONSOON: 1.0,       # Baseline
        Season.POST_MONSOON: 0.95,
        Season.WINTER: 0.9,        # Lower in winter (no AC in most of India)
    })
    
    # Day type multipliers
    day_multipliers: Dict[str, float] = field(default_factory=lambda: {
        "Monday": 1.0,
        "Tuesday": 1.0,
        "Wednesday": 1.0,
        "Thursday": 1.0,
        "Friday": 1.0,
        "Saturday": 0.9,   # Lower rates on weekends (less demand)
        "Sunday": 0.85,
    })
    
    # Demand charges
    contracted_load_kw: float = 500.0  # Typical college contracted load
    demand_charge_per_kw: float = 150.0  # ₹/kW above contracted
    
    # Fixed charges
    monthly_fixed_charge: float = 5000.0


@dataclass
class RoomEnergyProfile:
    """
    Energy consumption profile for a room.
    
    REAL-WORLD VARIATION:
    - Lecture hall: Low base, scales with occupancy
    - Computer lab: High base (always-on computers)
    - Workshop: Very high during operation
    - Auditorium: High base (AC, lighting, AV)
    """
    room_id: str
    room_type: str
    
    # Base consumption (kWh per hour when room is operational)
    base_kwh: float = 2.0
    
    # Per-person consumption (kWh per hour per person)
    per_person_kwh: float = 0.05
    
    # Equipment-based consumption
    equipment_kwh: Dict[str, float] = field(default_factory=dict)
    
    # HVAC characteristics
    hvac_kwh: float = 3.0           # AC consumption
    hvac_temp_factor: float = 0.1  # Additional per degree above 25°C
    hvac_startup_surge: float = 1.5  # Multiplier for first 15 min
    
    # Minimum operational consumption (even if empty)
    min_operational_kwh: float = 1.0


# Default room type profiles
DEFAULT_ROOM_PROFILES = {
    "lecture_hall": RoomEnergyProfile(
        room_id="", room_type="lecture_hall",
        base_kwh=3.0, per_person_kwh=0.03, hvac_kwh=5.0
    ),
    "classroom": RoomEnergyProfile(
        room_id="", room_type="classroom",
        base_kwh=2.0, per_person_kwh=0.04, hvac_kwh=3.0
    ),
    "computer_lab": RoomEnergyProfile(
        room_id="", room_type="computer_lab",
        base_kwh=8.0, per_person_kwh=0.15,  # Computers!
        equipment_kwh={"computers": 5.0, "servers": 2.0},
        hvac_kwh=4.0
    ),
    "workshop": RoomEnergyProfile(
        room_id="", room_type="workshop",
        base_kwh=5.0, per_person_kwh=0.02,
        equipment_kwh={"machines": 10.0, "tools": 3.0},
        hvac_kwh=2.0  # Often naturally ventilated
    ),
    "seminar_hall": RoomEnergyProfile(
        room_id="", room_type="seminar_hall",
        base_kwh=4.0, per_person_kwh=0.05,
        equipment_kwh={"av_system": 1.5, "projector": 0.5},
        hvac_kwh=6.0
    ),
    "auditorium": RoomEnergyProfile(
        room_id="", room_type="auditorium",
        base_kwh=10.0, per_person_kwh=0.02,
        equipment_kwh={"av_system": 5.0, "stage_lighting": 8.0},
        hvac_kwh=15.0
    ),
}


class EnergyPricingCalculator:
    """
    Calculate energy costs for schedule allocations.
    
    This calculator provides:
    1. Cost for a specific room-time allocation
    2. Cost comparison between two allocations
    3. Daily/weekly energy cost summaries
    4. Optimization recommendations based on energy savings
    """
    
    def __init__(
        self,
        tariff: EnergyTariffConfig = None,
        room_profiles: Dict[str, RoomEnergyProfile] = None,
        current_season: Season = Season.MONSOON,
        ambient_temperature: float = 28.0  # Average temperature °C
    ):
        self.tariff = tariff or EnergyTariffConfig()
        self.room_profiles = room_profiles or {}
        self.current_season = current_season
        self.ambient_temperature = ambient_temperature
    
    def get_room_profile(self, room_id: str, room_type: str) -> RoomEnergyProfile:
        """Get or create room profile."""
        if room_id in self.room_profiles:
            return self.room_profiles[room_id]
        
        # Use default for room type
        if room_type in DEFAULT_ROOM_PROFILES:
            profile = RoomEnergyProfile(
                room_id=room_id,
                room_type=room_type,
                **{k: v for k, v in DEFAULT_ROOM_PROFILES[room_type].__dict__.items()
                   if k not in ['room_id', 'room_type']}
            )
            return profile
        
        # Fallback to classroom defaults
        return RoomEnergyProfile(room_id=room_id, room_type=room_type)
    
    def get_hourly_rate(self, hour: int, day: str) -> float:
        """Get effective rate for specific hour and day."""
        base_rate = self.tariff.hourly_rates.get(hour, 6.5)
        
        # Apply seasonal multiplier
        seasonal_mult = self.tariff.seasonal_multipliers.get(
            self.current_season, 1.0
        )
        
        # Apply day multiplier
        day_mult = self.tariff.day_multipliers.get(day, 1.0)
        
        return base_rate * seasonal_mult * day_mult
    
    def get_period_for_hour(self, hour: int) -> TariffPeriod:
        """Determine tariff period for given hour."""
        for period, hours in self.tariff.period_hours.items():
            if hour in hours:
                return period
        return TariffPeriod.NORMAL
    
    def calculate_slot_energy(
        self,
        room_id: str,
        room_type: str,
        expected_attendance: int,
        duration_hours: float = 1.0,
        equipment_in_use: List[str] = None,
        is_hvac_startup: bool = False
    ) -> Tuple[float, Dict]:
        """
        Calculate energy consumption for a time slot.
        
        Returns:
            (total_kwh, breakdown_dict)
        """
        profile = self.get_room_profile(room_id, room_type)
        breakdown = {}
        
        # Base consumption
        base = profile.base_kwh * duration_hours
        breakdown["base_consumption"] = base
        
        # Per-person consumption
        per_person = profile.per_person_kwh * expected_attendance * duration_hours
        breakdown["per_person_consumption"] = per_person
        
        # Equipment consumption
        equipment_total = 0
        if equipment_in_use:
            for equip in equipment_in_use:
                if equip in profile.equipment_kwh:
                    equipment_total += profile.equipment_kwh[equip] * duration_hours
        breakdown["equipment_consumption"] = equipment_total
        
        # HVAC consumption
        hvac = profile.hvac_kwh * duration_hours
        
        # Temperature factor
        if self.ambient_temperature > 25:
            temp_factor = 1 + (self.ambient_temperature - 25) * profile.hvac_temp_factor
            hvac *= temp_factor
            breakdown["temperature_factor"] = temp_factor
        
        # Startup surge
        if is_hvac_startup:
            startup_energy = profile.hvac_kwh * 0.25 * (profile.hvac_startup_surge - 1)
            hvac += startup_energy
            breakdown["hvac_startup_surge"] = startup_energy
        
        breakdown["hvac_consumption"] = hvac
        
        # Total
        total = base + per_person + equipment_total + hvac
        total = max(total, profile.min_operational_kwh * duration_hours)
        breakdown["total_kwh"] = total
        
        return total, breakdown
    
    def calculate_slot_cost(
        self,
        room_id: str,
        room_type: str,
        day: str,
        time_slot: str,  # e.g., "09:00-10:00"
        expected_attendance: int,
        equipment_in_use: List[str] = None,
        is_hvac_startup: bool = False
    ) -> Tuple[float, Dict]:
        """
        Calculate energy cost for a specific slot allocation.
        
        Returns:
            (total_cost_rupees, breakdown_dict)
        """
        # Parse time slot
        start_hour = int(time_slot.split("-")[0].split(":")[0])
        
        # Get energy consumption
        energy_kwh, energy_breakdown = self.calculate_slot_energy(
            room_id=room_id,
            room_type=room_type,
            expected_attendance=expected_attendance,
            duration_hours=1.0,
            equipment_in_use=equipment_in_use,
            is_hvac_startup=is_hvac_startup
        )
        
        # Get tariff rate
        rate = self.get_hourly_rate(start_hour, day)
        
        # Calculate cost
        cost = energy_kwh * rate
        
        breakdown = {
            "energy_kwh": energy_kwh,
            "energy_breakdown": energy_breakdown,
            "tariff_rate_per_kwh": rate,
            "tariff_period": self.get_period_for_hour(start_hour).value,
            "day_multiplier": self.tariff.day_multipliers.get(day, 1.0),
            "seasonal_multiplier": self.tariff.seasonal_multipliers.get(
                self.current_season, 1.0
            ),
            "total_cost": cost
        }
        
        return cost, breakdown
    
    def compare_slot_costs(
        self,
        room_id: str,
        room_type: str,
        expected_attendance: int,
        from_day: str,
        from_time: str,
        to_day: str,
        to_time: str,
        equipment_in_use: List[str] = None
    ) -> Dict:
        """
        Compare energy costs between two slots.
        
        This is the KEY function for optimization decisions.
        """
        # Calculate current slot cost
        from_cost, from_breakdown = self.calculate_slot_cost(
            room_id=room_id,
            room_type=room_type,
            day=from_day,
            time_slot=from_time,
            expected_attendance=expected_attendance,
            equipment_in_use=equipment_in_use,
            is_hvac_startup=True  # Assume current slot has startup cost
        )
        
        # Calculate proposed slot cost
        to_cost, to_breakdown = self.calculate_slot_cost(
            room_id=room_id,
            room_type=room_type,
            day=to_day,
            time_slot=to_time,
            expected_attendance=expected_attendance,
            equipment_in_use=equipment_in_use,
            is_hvac_startup=True
        )
        
        # Calculate savings
        savings = from_cost - to_cost
        savings_percent = (savings / from_cost * 100) if from_cost > 0 else 0
        
        return {
            "from_slot": {
                "day": from_day,
                "time": from_time,
                "cost": from_cost,
                "breakdown": from_breakdown
            },
            "to_slot": {
                "day": to_day,
                "time": to_time,
                "cost": to_cost,
                "breakdown": to_breakdown
            },
            "savings": savings,
            "savings_percent": savings_percent,
            "recommendation": self._get_recommendation(savings, savings_percent)
        }
    
    def _get_recommendation(self, savings: float, savings_percent: float) -> str:
        """Get recommendation based on savings."""
        if savings_percent >= 20:
            return "strongly_recommended"
        elif savings_percent >= 10:
            return "recommended"
        elif savings_percent >= 5:
            return "marginal_benefit"
        elif savings_percent >= -5:
            return "neutral"
        else:
            return "not_recommended"
    
    def calculate_daily_cost(
        self,
        allocations: List[Dict]  # List of {room_id, room_type, day, time_slot, attendance}
    ) -> Tuple[float, Dict]:
        """
        Calculate total daily energy cost for a set of allocations.
        """
        total_cost = 0
        by_period = {p.value: 0 for p in TariffPeriod}
        by_room = {}
        
        for alloc in allocations:
            cost, breakdown = self.calculate_slot_cost(
                room_id=alloc["room_id"],
                room_type=alloc["room_type"],
                day=alloc["day"],
                time_slot=alloc["time_slot"],
                expected_attendance=alloc.get("attendance", 50),
                equipment_in_use=alloc.get("equipment", [])
            )
            
            total_cost += cost
            
            # By period
            period = breakdown["tariff_period"]
            by_period[period] += cost
            
            # By room
            if alloc["room_id"] not in by_room:
                by_room[alloc["room_id"]] = 0
            by_room[alloc["room_id"]] += cost
        
        return total_cost, {
            "total_cost": total_cost,
            "by_tariff_period": by_period,
            "by_room": by_room,
            "num_allocations": len(allocations)
        }
    
    def get_cheapest_slot(
        self,
        room_id: str,
        room_type: str,
        day: str,
        available_slots: List[str],
        expected_attendance: int
    ) -> Tuple[str, float]:
        """
        Find the cheapest available slot for a given room and day.
        
        Returns:
            (best_slot, cost)
        """
        best_slot = None
        best_cost = float('inf')
        
        for slot in available_slots:
            cost, _ = self.calculate_slot_cost(
                room_id=room_id,
                room_type=room_type,
                day=day,
                time_slot=slot,
                expected_attendance=expected_attendance
            )
            
            if cost < best_cost:
                best_cost = cost
                best_slot = slot
        
        return best_slot, best_cost


# ============================================================================
# INTEGRATION HELPERS
# ============================================================================

def get_season_from_date(date: datetime = None) -> Season:
    """Determine season from date (Indian calendar)."""
    if date is None:
        date = datetime.now()
    
    month = date.month
    
    if month in [4, 5, 6]:
        return Season.SUMMER
    elif month in [7, 8, 9]:
        return Season.MONSOON
    elif month in [10, 11]:
        return Season.POST_MONSOON
    else:  # 12, 1, 2, 3
        return Season.WINTER


def estimate_ambient_temperature(season: Season) -> float:
    """Estimate typical ambient temperature for season (Central India)."""
    temps = {
        Season.SUMMER: 38.0,
        Season.MONSOON: 30.0,
        Season.POST_MONSOON: 28.0,
        Season.WINTER: 22.0
    }
    return temps.get(season, 28.0)


# ============================================================================
# USAGE EXAMPLE
# ============================================================================

if __name__ == "__main__":
    print("=" * 70)
    print("TIME-BASED ENERGY PRICING - Demonstration")
    print("=" * 70)
    
    # Create calculator with current season
    season = get_season_from_date()
    calculator = EnergyPricingCalculator(
        current_season=season,
        ambient_temperature=estimate_ambient_temperature(season)
    )
    
    print(f"\n📊 Current Settings:")
    print(f"   Season: {season.value}")
    print(f"   Ambient Temperature: {calculator.ambient_temperature}°C")
    
    # Example 1: Compare morning vs evening slot
    print("\n" + "-" * 50)
    print("📋 Example 1: Morning vs Evening Slot Comparison")
    print("-" * 50)
    
    comparison = calculator.compare_slot_costs(
        room_id="CS_LAB_101",
        room_type="computer_lab",
        expected_attendance=45,
        from_day="Monday",
        from_time="18:00-19:00",  # Evening peak
        to_day="Monday", 
        to_time="09:00-10:00",   # Morning normal
        equipment_in_use=["computers"]
    )
    
    print(f"\n   Current Slot: {comparison['from_slot']['day']} {comparison['from_slot']['time']}")
    print(f"   Cost: ₹{comparison['from_slot']['cost']:.2f}")
    print(f"   Tariff Period: {comparison['from_slot']['breakdown']['tariff_period']}")
    print(f"   Rate: ₹{comparison['from_slot']['breakdown']['tariff_rate_per_kwh']:.2f}/kWh")
    
    print(f"\n   Proposed Slot: {comparison['to_slot']['day']} {comparison['to_slot']['time']}")
    print(f"   Cost: ₹{comparison['to_slot']['cost']:.2f}")
    print(f"   Tariff Period: {comparison['to_slot']['breakdown']['tariff_period']}")
    print(f"   Rate: ₹{comparison['to_slot']['breakdown']['tariff_rate_per_kwh']:.2f}/kWh")
    
    print(f"\n   💰 SAVINGS: ₹{comparison['savings']:.2f} ({comparison['savings_percent']:.1f}%)")
    print(f"   📊 Recommendation: {comparison['recommendation'].replace('_', ' ').upper()}")
    
    # Example 2: Weekday vs Weekend
    print("\n" + "-" * 50)
    print("📋 Example 2: Weekday vs Weekend (Same Time)")
    print("-" * 50)
    
    comparison2 = calculator.compare_slot_costs(
        room_id="LH_201",
        room_type="lecture_hall",
        expected_attendance=120,
        from_day="Wednesday",
        from_time="10:00-11:00",
        to_day="Saturday",
        to_time="10:00-11:00"
    )
    
    print(f"\n   Wednesday Cost: ₹{comparison2['from_slot']['cost']:.2f}")
    print(f"   Saturday Cost: ₹{comparison2['to_slot']['cost']:.2f}")
    print(f"   Savings: ₹{comparison2['savings']:.2f} ({comparison2['savings_percent']:.1f}%)")
    
    # Example 3: Tariff breakdown
    print("\n" + "-" * 50)
    print("📋 Example 3: Hourly Tariff Rates (Monday)")
    print("-" * 50)
    
    print(f"\n   Hour  | Rate (₹/kWh) | Period")
    print("   " + "-" * 35)
    for hour in [6, 8, 10, 12, 14, 16, 18, 20, 22]:
        rate = calculator.get_hourly_rate(hour, "Monday")
        period = calculator.get_period_for_hour(hour)
        print(f"   {hour:02d}:00 | ₹{rate:.2f}        | {period.value}")
    
    print("\n" + "=" * 70)
