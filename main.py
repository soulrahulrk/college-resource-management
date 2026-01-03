"""
Main entry point for the College Resource Management System
Run this to set up the database and generate sample data
"""
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from src.database import db_manager
from src.data_generator import setup_sample_campus
from src.utilization_monitor import UtilizationMonitor
from src.greedy_optimizer import GreedyOptimizer
from src.conflict_resolver import ConflictResolver


def main():
    """Main entry point"""
    print("=" * 60)
    print("🏫 College Resource Management System")
    print("=" * 60)
    
    # Setup database and generate data
    print("\n📦 Setting up database and generating sample data...")
    stats = setup_sample_campus()
    
    print("\n📊 Generation Statistics:")
    for key, value in stats.items():
        print(f"  ✓ {key}: {value}")
    
    # Run utilization analysis
    print("\n" + "=" * 60)
    print("📈 Running Utilization Analysis...")
    print("=" * 60)
    
    monitor = UtilizationMonitor()
    print(monitor.generate_waste_report())
    
    # Run conflict analysis
    print("\n" + "=" * 60)
    print("⚠️ Running Conflict Analysis...")
    print("=" * 60)
    
    resolver = ConflictResolver()
    print(resolver.generate_conflict_report())
    
    # Run optimization
    print("\n" + "=" * 60)
    print("🎯 Running Optimization...")
    print("=" * 60)
    
    optimizer = GreedyOptimizer()
    results = optimizer.run_optimization_pass(max_moves=5, apply=False)
    print(optimizer.get_optimization_report(results))
    
    print("\n" + "=" * 60)
    print("✅ Analysis Complete!")
    print("=" * 60)
    print("\n🚀 To launch the interactive dashboard, run:")
    print("   streamlit run streamlit_app/app.py")
    print()


if __name__ == "__main__":
    main()
