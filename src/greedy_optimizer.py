"""
Greedy Optimizer Agent
Uses heuristic approach to find near-optimal schedule improvements
"""
from typing import List, Dict, Optional, Tuple
from dataclasses import dataclass, field
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from config import OPTIMIZATION_WEIGHTS, PENALTIES
from src.database import DatabaseManager, db_manager
from src.utilization_monitor import UtilizationMonitor, WasteMetric
from src.slot_swapper import SlotSwapper, MoveValidation


@dataclass
class OptimizationResult:
    """Container for optimization results"""
    original_entry_id: str
    course_code: str
    course_name: str
    from_room: str
    to_room: str
    from_slot: str
    to_slot: str
    capacity_improvement: float
    energy_savings: float
    savings_score: float
    explanation: str
    conflicts_resolved: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


class GreedyOptimizer:
    """
    Greedy optimization agent that iteratively improves the schedule.
    
    Strategy:
    1. Identify most wasteful allocations
    2. For each, find the best available alternative
    3. Apply moves that maximize savings
    4. Repeat until no improvement possible
    """
    
    def __init__(self, db: DatabaseManager = None):
        self.db = db or db_manager
        self.monitor = UtilizationMonitor(self.db)
        self.swapper = SlotSwapper(self.db)
        self.optimization_history = []
        
    def identify_top_wasteful(self, top_n: int = 10) -> List[WasteMetric]:
        """Get the most wasteful allocations to optimize"""
        return self.monitor.get_top_wasteful_allocations(top_n)
    
    def find_best_move(self, entry_id: str) -> Optional[Dict]:
        """
        Find the best possible move for a given schedule entry.
        Returns the move with highest savings score.
        """
        available_slots = self.swapper.find_available_slots(entry_id)
        
        if not available_slots:
            return None
        
        # Calculate savings for each available slot
        best_move = None
        best_score = -float('inf')
        
        for slot in available_slots[:20]:  # Limit search for performance
            savings = self.swapper.calculate_move_savings(
                entry_id,
                slot["room_id"],
                slot["day"],
                slot["start_time"]
            )
            
            if "error" in savings:
                continue
            
            # Combine savings score with penalty
            total_score = savings["savings_score"] - slot["penalty_score"]
            
            if total_score > best_score:
                best_score = total_score
                best_move = {
                    **slot,
                    **savings,
                    "total_score": total_score
                }
        
        return best_move
    
    def optimize_single(self, entry_id: str, 
                       apply: bool = False) -> Optional[OptimizationResult]:
        """Optimize a single schedule entry"""
        best_move = self.find_best_move(entry_id)
        
        if not best_move or best_move["total_score"] <= 0:
            return None
        
        # Get course details
        session = self.db.get_session()
        try:
            from src.database import ScheduleEntryDB, CourseDB
            
            entry = session.query(ScheduleEntryDB).filter(
                ScheduleEntryDB.id == entry_id
            ).first()
            
            if not entry:
                return None
            
            course = session.query(CourseDB).filter(
                CourseDB.id == entry.course_id
            ).first()
            
            result = OptimizationResult(
                original_entry_id=entry_id,
                course_code=course.code if course else "Unknown",
                course_name=course.name if course else "Unknown",
                from_room=best_move["current_room"],
                to_room=best_move["new_room"],
                from_slot=f"{entry.day} {entry.start_time}-{entry.end_time}",
                to_slot=f"{best_move['day']} {best_move['start_time']}-{best_move['end_time']}",
                capacity_improvement=best_move["capacity_improvement"],
                energy_savings=best_move["energy_savings"],
                savings_score=best_move["total_score"],
                explanation=self._generate_explanation(best_move, course),
                warnings=best_move.get("warnings", [])
            )
            
            if apply:
                self.swapper.execute_move(
                    entry_id,
                    best_move["room_id"],
                    best_move["day"],
                    best_move["start_time"],
                    best_move["end_time"]
                )
            
            return result
            
        finally:
            session.close()
    
    def _generate_explanation(self, move: Dict, course) -> str:
        """Generate human-readable explanation for the move"""
        explanations = []
        
        # Capacity explanation
        if move["capacity_improvement"] > 0.2:
            explanations.append(
                f"Improves capacity utilization from {move['current_utilization']:.0%} "
                f"to {move['new_utilization']:.0%}"
            )
        
        # Energy savings
        if move["energy_savings"] > 0:
            explanations.append(
                f"Saves {move['energy_savings']:.1f} energy units per hour"
            )
        
        # Large room freed
        if move.get("large_room_freed"):
            explanations.append(
                f"Frees up {move['current_room']} (capacity {move['current_capacity']}) "
                "for larger events"
            )
        
        # Better room match
        if move["new_capacity"] < move["current_capacity"]:
            explanations.append(
                f"Better room size match: {move['new_capacity']} seats "
                f"for {move['expected_attendance']} students"
            )
        
        if not explanations:
            explanations.append("Minor schedule optimization")
        
        return ". ".join(explanations) + "."
    
    def run_optimization_pass(self, 
                              max_moves: int = 10,
                              apply: bool = False,
                              min_savings: float = 5.0) -> List[OptimizationResult]:
        """
        Run a single optimization pass.
        
        Args:
            max_moves: Maximum number of moves to propose
            apply: Whether to apply the changes
            min_savings: Minimum savings score to consider a move
            
        Returns:
            List of optimization results
        """
        results = []
        
        # Get wasteful allocations
        wasteful = self.identify_top_wasteful(max_moves * 2)
        
        moves_made = 0
        processed_entries = set()
        
        for waste in wasteful:
            if moves_made >= max_moves:
                break
            
            # Get entry ID for this wasteful allocation
            df, _ = self.monitor.analyze_schedule()
            matching = df[
                (df["room_id"] == waste.room_id) &
                (df["day"] == waste.day) &
                (df["time_slot"] == waste.time_slot)
            ]
            
            if matching.empty:
                continue
            
            entry_id = matching.iloc[0]["entry_id"]
            
            if entry_id in processed_entries:
                continue
            
            result = self.optimize_single(entry_id, apply=apply)
            
            if result and result.savings_score >= min_savings:
                results.append(result)
                processed_entries.add(entry_id)
                moves_made += 1
        
        self.optimization_history.extend(results)
        
        return results
    
    def run_full_optimization(self,
                              max_iterations: int = 5,
                              max_moves_per_iteration: int = 10,
                              apply: bool = False) -> Dict:
        """
        Run multiple optimization passes until no improvement.
        
        Returns summary of all optimizations made.
        """
        all_results = []
        
        for iteration in range(max_iterations):
            results = self.run_optimization_pass(
                max_moves=max_moves_per_iteration,
                apply=apply
            )
            
            if not results:
                break
            
            all_results.extend(results)
            
            # Re-analyze if we applied changes
            if apply:
                # Give time for changes to propagate
                pass
        
        # Calculate summary
        summary = {
            "total_moves": len(all_results),
            "total_capacity_improvement": sum(r.capacity_improvement for r in all_results),
            "total_energy_savings": sum(r.energy_savings for r in all_results),
            "total_savings_score": sum(r.savings_score for r in all_results),
            "iterations": iteration + 1,
            "results": all_results
        }
        
        return summary
    
    def get_optimization_report(self, results: List[OptimizationResult]) -> str:
        """Generate a formatted report of optimization results"""
        if not results:
            return "No optimization opportunities found."
        
        report = f"""
╔══════════════════════════════════════════════════════════════════╗
║              OPTIMIZATION RECOMMENDATIONS                         ║
╚══════════════════════════════════════════════════════════════════╝

Total Proposed Changes: {len(results)}
Total Savings Score: {sum(r.savings_score for r in results):.1f}
Total Energy Savings: {sum(r.energy_savings for r in results):.1f} units/hour

───────────────────────────────────────────────────────────────────
PROPOSED MOVES
───────────────────────────────────────────────────────────────────
"""
        
        for i, result in enumerate(results, 1):
            report += f"""
{i}. {result.course_code} - {result.course_name}
   From: {result.from_room} @ {result.from_slot}
   To:   {result.to_room} @ {result.to_slot}
   
   📊 Savings Score: {result.savings_score:.1f}
   ⚡ Energy Savings: {result.energy_savings:.1f} units/hour
   📈 Capacity Improvement: {result.capacity_improvement:+.1%}
   
   💡 {result.explanation}
"""
            if result.warnings:
                report += f"   ⚠️  Warnings: {', '.join(result.warnings)}\n"
        
        return report


# Create default instance
greedy_optimizer = GreedyOptimizer()


if __name__ == "__main__":
    optimizer = GreedyOptimizer()
    results = optimizer.run_optimization_pass(max_moves=5, apply=False)
    print(optimizer.get_optimization_report(results))
