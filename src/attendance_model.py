"""
Probabilistic Attendance Modeling

REAL-WORLD CONTEXT:
In Indian engineering colleges, attendance varies significantly based on:
- Time of day (8 AM classes have lower attendance)
- Day of week (Friday afternoon is notorious)
- Course type (labs have mandatory attendance)
- Proximity to exams (attendance spikes before internals)
- Faculty reputation (some professors draw crowds)
- Seasonal factors (winter mornings, festival seasons)

This module provides:
1. Attendance distribution estimation (not point estimates)
2. Confidence scores for predictions
3. Factor-based decomposition for explainability
4. Historical calibration support

DESIGN PRINCIPLES:
- All factors are configurable, not hardcoded
- Distributions, not constants
- Every prediction includes uncertainty
- Factors are multiplicative (can be traced)
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple
from enum import Enum
import math
from datetime import datetime, date
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))


class CourseType(str, Enum):
    """Course types with different attendance behaviors"""
    THEORY = "theory"
    LAB = "lab"
    TUTORIAL = "tutorial"
    SEMINAR = "seminar"
    WORKSHOP = "workshop"


class ExamProximity(str, Enum):
    """Proximity to examination periods"""
    NORMAL = "normal"              # Regular days
    PRE_INTERNAL = "pre_internal"  # 1 week before internal exams
    INTERNAL_WEEK = "internal"     # During internal exams
    PRE_EXTERNAL = "pre_external"  # 2 weeks before finals
    POST_EXAM = "post_exam"        # Just after exams (attendance drops)
    POST_FEST = "post_fest"        # After college fest


@dataclass
class AttendanceFactors:
    """
    Configurable attendance factors based on real-world observations.
    
    Each factor is a multiplier (1.0 = no effect).
    Factors are multiplicative: final_rate = base_rate * f1 * f2 * f3 * ...
    
    These defaults are based on observations from multiple Indian engineering
    colleges. They should be calibrated with actual historical data.
    """
    
    # Day of week factors (Monday = 0, Saturday = 5)
    # Reality: Monday morning struggle, Friday afternoon exodus
    day_factors: Dict[str, float] = field(default_factory=lambda: {
        "Monday": 0.85,     # Students struggle to wake up after weekend
        "Tuesday": 0.95,    # Normal day
        "Wednesday": 1.00,  # Peak attendance mid-week
        "Thursday": 0.95,   # Normal day
        "Friday": 0.80,     # Weekend exodus begins
        "Saturday": 0.70,   # Minimal attendance for Saturday classes
    })
    
    # Time slot factors
    # Reality: 8 AM is brutal, post-lunch is sleepy, evening is exodus
    time_factors: Dict[str, float] = field(default_factory=lambda: {
        "08:00-09:00": 0.75,  # Early morning - very low
        "09:00-10:00": 0.85,  # Morning - improving
        "10:00-11:00": 0.95,  # Late morning - good
        "11:00-12:00": 1.00,  # Pre-lunch - peak
        "12:00-13:00": 0.90,  # Lunch hour - some skip
        "13:00-14:00": 0.85,  # Post-lunch - food coma
        "14:00-15:00": 0.90,  # Afternoon - recovering
        "15:00-16:00": 0.85,  # Late afternoon - declining
        "16:00-17:00": 0.75,  # Evening - exodus begins
        "17:00-18:00": 0.65,  # Late evening - minimal
    })
    
    # Course type factors
    # Reality: Labs are mandatory (attendance tracked), theory is optional for many
    course_type_factors: Dict[str, float] = field(default_factory=lambda: {
        "theory": 0.85,     # Optional for many students
        "lab": 1.10,        # Mandatory, graded attendance
        "tutorial": 0.80,   # Often skipped
        "seminar": 0.70,    # Very optional
        "workshop": 0.95,   # Usually engaging
    })
    
    # Exam proximity factors
    # Reality: Students appear before exams, disappear after
    exam_factors: Dict[str, float] = field(default_factory=lambda: {
        "normal": 1.00,
        "pre_internal": 1.15,   # 1-2 weeks before internals
        "internal": 0.50,       # During exam week (only exam classes)
        "pre_external": 1.20,   # Before finals - everyone shows up
        "post_exam": 0.60,      # Post-exam slump
        "post_fest": 0.55,      # After college fest - recovery mode
    })
    
    # Base attendance rate (before factors)
    # This represents the "average" attendance under neutral conditions
    base_rate: float = 0.75
    
    # Variance parameters
    # Higher variance = less predictable attendance
    base_variance: float = 0.10  # Standard deviation as fraction of mean
    
    # Minimum attendance floor (even worst case has some attendance)
    min_attendance_rate: float = 0.20
    
    # Maximum attendance ceiling (rarely 100% even in best conditions)
    max_attendance_rate: float = 0.95


@dataclass
class AttendancePrediction:
    """
    Probabilistic attendance prediction with full uncertainty quantification.
    
    This is NOT a single number - it's a distribution.
    """
    # Point estimates
    expected: float          # Mean expected attendance (number of students)
    std_dev: float          # Standard deviation
    
    # Distribution percentiles (for planning)
    p10: float              # 10th percentile - pessimistic scenario
    p50: float              # Median - typical scenario  
    p90: float              # 90th percentile - optimistic scenario
    
    # Confidence and reliability
    confidence: float       # 0-1, how confident we are in this prediction
    data_points: int        # Number of historical observations used
    
    # Factor decomposition (for explainability)
    factors_applied: Dict[str, float] = field(default_factory=dict)
    base_rate_used: float = 0.75
    
    # Metadata
    enrolled_students: int = 0
    effective_rate: float = 0.0  # Final attendance rate after all factors
    
    def to_dict(self) -> Dict:
        """Convert to dictionary for storage/display"""
        return {
            "expected": round(self.expected, 1),
            "std_dev": round(self.std_dev, 1),
            "p10": round(self.p10, 1),
            "p50": round(self.p50, 1),
            "p90": round(self.p90, 1),
            "confidence": round(self.confidence, 2),
            "data_points": self.data_points,
            "factors": self.factors_applied,
            "effective_rate": round(self.effective_rate, 3),
        }
    
    def get_planning_attendance(self, risk_tolerance: str = "medium") -> float:
        """
        Get attendance figure for planning purposes based on risk tolerance.
        
        Args:
            risk_tolerance: "conservative" (p10), "medium" (p50), "aggressive" (p90)
        
        Returns:
            Attendance figure to use for room sizing
        """
        if risk_tolerance == "conservative":
            return self.p90  # Plan for high attendance
        elif risk_tolerance == "aggressive":
            return self.p10  # Plan for low attendance
        else:
            return self.p50  # Plan for median


class AttendancePredictor:
    """
    Predicts attendance distribution based on multiple factors.
    
    USAGE:
        predictor = AttendancePredictor()
        prediction = predictor.predict(
            enrolled_students=60,
            day="Friday",
            time_slot="16:00-17:00",
            course_type="theory",
            exam_proximity="normal"
        )
        
        # Use for room planning
        room_needed_for = prediction.get_planning_attendance("conservative")
    
    CALIBRATION:
        The predictor can be calibrated with historical data:
        predictor.calibrate_from_history(attendance_logs)
    """
    
    def __init__(self, factors: AttendanceFactors = None):
        self.factors = factors or AttendanceFactors()
        self.faculty_factors: Dict[str, float] = {}  # Faculty ID -> factor
        self.course_factors: Dict[str, float] = {}   # Course ID -> factor
        self.historical_accuracy: float = 0.0        # Tracked prediction accuracy
    
    def predict(self,
                enrolled_students: int,
                day: str,
                time_slot: str,
                course_type: str = "theory",
                exam_proximity: str = "normal",
                faculty_id: Optional[str] = None,
                course_id: Optional[str] = None,
                historical_rate: Optional[float] = None) -> AttendancePrediction:
        """
        Predict attendance distribution for a class.
        
        Args:
            enrolled_students: Total enrolled students
            day: Day of week ("Monday", "Tuesday", etc.)
            time_slot: Time slot ("08:00-09:00", etc.)
            course_type: Type of course ("theory", "lab", etc.)
            exam_proximity: Exam period status
            faculty_id: Optional faculty ID for reputation factor
            course_id: Optional course ID for course-specific factor
            historical_rate: Optional historical attendance rate to anchor prediction
        
        Returns:
            AttendancePrediction with full distribution
        """
        factors_applied = {}
        
        # Start with base rate
        rate = self.factors.base_rate
        factors_applied["base"] = self.factors.base_rate
        
        # Apply day factor
        day_factor = self.factors.day_factors.get(day, 1.0)
        rate *= day_factor
        factors_applied["day"] = day_factor
        
        # Apply time factor
        time_factor = self.factors.time_factors.get(time_slot, 1.0)
        rate *= time_factor
        factors_applied["time"] = time_factor
        
        # Apply course type factor
        type_factor = self.factors.course_type_factors.get(course_type, 1.0)
        rate *= type_factor
        factors_applied["course_type"] = type_factor
        
        # Apply exam proximity factor
        exam_factor = self.factors.exam_factors.get(exam_proximity, 1.0)
        rate *= exam_factor
        factors_applied["exam_proximity"] = exam_factor
        
        # Apply faculty factor if available
        if faculty_id and faculty_id in self.faculty_factors:
            fac_factor = self.faculty_factors[faculty_id]
            rate *= fac_factor
            factors_applied["faculty"] = fac_factor
        
        # Apply course-specific factor if available
        if course_id and course_id in self.course_factors:
            course_factor = self.course_factors[course_id]
            rate *= course_factor
            factors_applied["course_specific"] = course_factor
        
        # Blend with historical rate if available (weighted average)
        data_points = 0
        if historical_rate is not None:
            # Weight historical data more heavily if we have it
            rate = 0.3 * rate + 0.7 * historical_rate
            factors_applied["historical_blend"] = historical_rate
            data_points = 1  # Will be updated with actual count
        
        # Clamp to valid range
        rate = max(self.factors.min_attendance_rate, 
                   min(self.factors.max_attendance_rate, rate))
        
        # Calculate expected attendance
        expected = enrolled_students * rate
        
        # Calculate variance
        # Variance increases when:
        # - We have less historical data
        # - Multiple uncertain factors combine
        # - Rate is in the middle (more uncertainty than extremes)
        variance_factor = self.factors.base_variance
        
        # More uncertainty in middle ranges
        if 0.4 < rate < 0.7:
            variance_factor *= 1.2
        
        # Less certainty without historical data
        if historical_rate is None:
            variance_factor *= 1.3
        
        std_dev = expected * variance_factor
        
        # Calculate percentiles (assuming roughly normal distribution)
        # Using z-scores: p10 ≈ -1.28σ, p50 = mean, p90 ≈ +1.28σ
        p10 = max(0, expected - 1.28 * std_dev)
        p50 = expected
        p90 = min(enrolled_students, expected + 1.28 * std_dev)
        
        # Calculate confidence score
        # Higher confidence when:
        # - Historical data available
        # - Factors are well-defined
        # - Low variance
        confidence = self._calculate_confidence(
            has_historical=historical_rate is not None,
            variance_factor=variance_factor,
            factors_count=len(factors_applied)
        )
        
        return AttendancePrediction(
            expected=expected,
            std_dev=std_dev,
            p10=p10,
            p50=p50,
            p90=p90,
            confidence=confidence,
            data_points=data_points,
            factors_applied=factors_applied,
            base_rate_used=self.factors.base_rate,
            enrolled_students=enrolled_students,
            effective_rate=rate
        )
    
    def _calculate_confidence(self, 
                              has_historical: bool,
                              variance_factor: float,
                              factors_count: int) -> float:
        """Calculate confidence score for prediction"""
        confidence = 0.5  # Base confidence
        
        if has_historical:
            confidence += 0.3  # Historical data adds confidence
        
        # More factors = more uncertainty
        confidence -= (factors_count - 3) * 0.02
        
        # Lower variance = higher confidence
        confidence += (0.15 - variance_factor) * 2
        
        return max(0.1, min(0.95, confidence))
    
    def calibrate_faculty_factor(self, faculty_id: str, 
                                  historical_rates: List[float],
                                  baseline_rate: float = 0.75) -> float:
        """
        Calibrate faculty reputation factor from historical data.
        
        If a faculty consistently gets higher/lower attendance than baseline,
        we adjust their factor accordingly.
        """
        if not historical_rates:
            return 1.0
        
        avg_rate = sum(historical_rates) / len(historical_rates)
        factor = avg_rate / baseline_rate
        
        # Clamp to reasonable range (0.7 to 1.3)
        factor = max(0.7, min(1.3, factor))
        
        self.faculty_factors[faculty_id] = factor
        return factor
    
    def calibrate_from_history(self, attendance_logs: List[Dict]) -> Dict:
        """
        Calibrate all factors from historical attendance data.
        
        Args:
            attendance_logs: List of dicts with keys:
                - faculty_id
                - course_id  
                - day
                - time_slot
                - enrolled
                - actual
        
        Returns:
            Calibration report with updated factors
        """
        # Group by faculty
        faculty_rates = {}
        for log in attendance_logs:
            fac_id = log.get("faculty_id")
            if fac_id:
                if fac_id not in faculty_rates:
                    faculty_rates[fac_id] = []
                if log.get("enrolled", 0) > 0:
                    rate = log["actual"] / log["enrolled"]
                    faculty_rates[fac_id].append(rate)
        
        # Calibrate each faculty
        for fac_id, rates in faculty_rates.items():
            if len(rates) >= 5:  # Need enough data
                self.calibrate_faculty_factor(fac_id, rates)
        
        return {
            "faculty_factors_updated": len(self.faculty_factors),
            "total_logs_processed": len(attendance_logs)
        }
    
    def get_factor_explanation(self, prediction: AttendancePrediction) -> str:
        """
        Generate structured explanation of factors affecting prediction.
        
        This is STRUCTURED data, not LLM-generated.
        """
        lines = []
        lines.append(f"Attendance Prediction: {prediction.expected:.0f} students")
        lines.append(f"(Range: {prediction.p10:.0f} - {prediction.p90:.0f}, "
                     f"Confidence: {prediction.confidence:.0%})")
        lines.append("")
        lines.append("Factor Breakdown:")
        
        for factor_name, factor_value in prediction.factors_applied.items():
            if factor_name == "base":
                lines.append(f"  • Base rate: {factor_value:.0%}")
            elif factor_name == "historical_blend":
                lines.append(f"  • Historical adjustment: {factor_value:.0%}")
            else:
                direction = "↑" if factor_value > 1 else "↓" if factor_value < 1 else "→"
                impact = abs(factor_value - 1) * 100
                lines.append(f"  • {factor_name.replace('_', ' ').title()}: "
                           f"{direction} {impact:.1f}% (factor: {factor_value:.2f})")
        
        lines.append("")
        lines.append(f"Final effective rate: {prediction.effective_rate:.1%}")
        
        return "\n".join(lines)


# Default predictor instance
attendance_predictor = AttendancePredictor()


# ============================================================================
# INTEGRATION WITH EXISTING SYSTEM
# ============================================================================

def get_probabilistic_attendance(enrolled_students: int,
                                  day: str,
                                  time_slot: str,
                                  course_type: str = "theory",
                                  faculty_id: str = None,
                                  historical_rate: float = None) -> Dict:
    """
    Drop-in replacement for fixed attendance calculations.
    
    Returns dict compatible with existing utilization calculations:
    {
        "expected": float,      # Use this for backward compatibility
        "distribution": {...},  # Full distribution for advanced use
    }
    """
    prediction = attendance_predictor.predict(
        enrolled_students=enrolled_students,
        day=day,
        time_slot=time_slot,
        course_type=course_type,
        faculty_id=faculty_id,
        historical_rate=historical_rate
    )
    
    return {
        "expected": prediction.expected,
        "std_dev": prediction.std_dev,
        "p10": prediction.p10,
        "p50": prediction.p50,
        "p90": prediction.p90,
        "confidence": prediction.confidence,
        "effective_rate": prediction.effective_rate,
        "distribution": prediction.to_dict()
    }


if __name__ == "__main__":
    # Test the predictor
    predictor = AttendancePredictor()
    
    print("=" * 60)
    print("ATTENDANCE PREDICTION TEST")
    print("=" * 60)
    
    # Test case 1: Friday 4 PM theory class
    pred1 = predictor.predict(
        enrolled_students=60,
        day="Friday",
        time_slot="16:00-17:00",
        course_type="theory"
    )
    print("\nCase 1: Friday 4 PM Theory Class (60 enrolled)")
    print(predictor.get_factor_explanation(pred1))
    
    # Test case 2: Monday 8 AM lab
    pred2 = predictor.predict(
        enrolled_students=40,
        day="Monday", 
        time_slot="08:00-09:00",
        course_type="lab"
    )
    print("\nCase 2: Monday 8 AM Lab (40 enrolled)")
    print(predictor.get_factor_explanation(pred2))
    
    # Test case 3: Wednesday 11 AM theory (best case)
    pred3 = predictor.predict(
        enrolled_students=50,
        day="Wednesday",
        time_slot="11:00-12:00",
        course_type="theory"
    )
    print("\nCase 3: Wednesday 11 AM Theory (50 enrolled)")
    print(predictor.get_factor_explanation(pred3))
