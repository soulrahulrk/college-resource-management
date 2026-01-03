# 🏫 College Resource Management System

An AI-powered campus resource optimization system that uses intelligent scheduling algorithms and natural language explanations to maximize room utilization, reduce energy waste, and resolve scheduling conflicts.

## 🎯 Project Overview

This system acts as a **Digital Twin** of a campus, modeling rooms, faculty, courses, and schedules to:
- **Monitor** resource utilization and identify waste
- **Optimize** schedules using greedy heuristic algorithms
- **Resolve** both hard and soft scheduling conflicts
- **Explain** recommendations in natural language (powered by GPT-4o-mini)
- **Simulate** "What-If" scenarios for planning

## 🛠️ Tech Stack

| Component | Technology |
|-----------|------------|
| **Language** | Python 3.10+ |
| **Data Processing** | pandas, numpy |
| **Optimization** | Google OR-Tools (optional), Custom Greedy Solver |
| **Database** | SQLite + SQLAlchemy |
| **Frontend** | Streamlit |
| **Visualization** | Plotly |
| **LLM** | OpenAI GPT-4o-mini |

## 📁 Project Structure

```
clg resource management/
├── config.py                 # Configuration settings
├── requirements.txt          # Python dependencies
├── .env.example             # Environment variables template
├── README.md                # This file
│
├── src/                     # Core source code
│   ├── __init__.py
│   ├── models.py            # Pydantic data models
│   ├── database.py          # SQLAlchemy database layer
│   ├── data_generator.py    # Synthetic data generator
│   ├── utilization_monitor.py  # Waste analysis agent
│   ├── slot_swapper.py      # Schedule move validation
│   ├── greedy_optimizer.py  # Optimization engine
│   ├── conflict_resolver.py # Conflict detection & resolution
│   ├── nl_generator.py      # Natural language explanations
│   └── what_if_simulator.py # Scenario simulation
│
├── streamlit_app/           # Dashboard application
│   ├── __init__.py
│   └── app.py              # Main Streamlit app
│
├── data/                    # Generated data (auto-created)
│   └── campus.db           # SQLite database
│
└── tests/                   # Unit tests
    └── test_optimization.py
```

## 🚀 Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Configure Environment

```bash
# Copy the example environment file
cp .env.example .env

# Edit .env and add your OpenAI API key (optional, for NL explanations)
# OPENAI_API_KEY=your_key_here
```

### 3. Generate Sample Data

```bash
python -c "from src.data_generator import setup_sample_campus; setup_sample_campus()"
```

### 4. Run the Dashboard

```bash
streamlit run streamlit_app/app.py
```

The dashboard will open at `http://localhost:8501`

## 📊 Features

### Phase 1: Digital Twin & Monitoring

- **Campus Model**: Buildings, Rooms, Faculty, Courses
- **Synthetic Data Generator**: Creates realistic but intentionally inefficient schedules
- **Utilization Monitor**: Generates waste scores and heatmaps

### Phase 2: Optimization Engine

- **Slot Swapper**: Validates schedule moves against constraints
- **Greedy Optimizer**: Finds near-optimal improvements iteratively
- **Conflict Resolver**: Detects and resolves hard/soft conflicts

### Phase 3: Explainability

- **Natural Language Generator**: Converts optimization results to management-friendly explanations
- **Interactive Dashboard**: Side-by-side diff view of proposed changes

### Phase 4: Simulation

- **What-If Analysis**: Simulate attendance changes, room unavailability, special events
- **Hero Scenario**: Demonstrates complex multi-course optimization

## 🎮 Dashboard Views

| View | Description |
|------|-------------|
| **📊 Dashboard** | Key metrics, waste distribution, utilization heatmap |
| **📅 Current Schedule** | Browse and filter the current schedule |
| **🎯 Optimization** | Run optimization and view proposed changes with diff |
| **⚠️ Conflicts** | View and resolve scheduling conflicts |
| **🔮 What-If Analysis** | Simulate scenarios and see recommendations |
| **📚 Hero Scenario** | Showcase complex optimization capability |

## 🧪 Key Algorithms

### try_move() - Move Validation
```python
def try_move(entry_id, new_room, new_day, new_time):
    # Check hard constraints:
    # 1. Is room free?
    # 2. Is faculty free?
    # 3. Does room capacity fit?
    # 4. Does room have required equipment?
    
    # Check soft constraints (penalties):
    # - Faculty has no break for 6+ hours
    # - Back-to-back classes in different buildings
    # - Friday afternoon (low attendance)
```

### Greedy Optimization Loop
```python
def optimize():
    while improvements_possible:
        wasteful = identify_top_wasteful_allocations()
        for allocation in wasteful:
            best_move = find_best_alternative(allocation)
            if best_move.savings > threshold:
                apply_move(best_move)
```

## 📈 Metrics Tracked

| Metric | Description |
|--------|-------------|
| **Capacity Utilization** | actual_attendance / room_capacity |
| **Waste Score** | Combined metric (0-100) based on capacity, attendance, energy |
| **Energy Waste** | energy_cost × (1 - utilization) |
| **Savings Score** | Improvement potential from optimization |

## 🎓 For Examiners

### Key Talking Points

1. **Constraint Satisfaction**: The system handles both hard constraints (room conflicts) and soft constraints (faculty preferences)

2. **Heuristic Optimization**: Uses greedy approach with look-ahead for practical near-optimal solutions

3. **Explainable AI**: Every recommendation comes with a natural language explanation

4. **What-If Capability**: Demonstrates agentic behavior by adapting to scenario changes

5. **Hero Scenario**: Shows cascading optimization that humans would miss

### Sample Question Responses

**Q: Why not fill every room to 100%?**
> The system targets 80-95% utilization to leave buffer for late arrivals, equipment setup, and student comfort. Over-optimization leads to real-world failures.

**Q: How does it handle conflicting constraints?**
> Hard constraints (double-booking) are never violated. Soft constraints (preferences) are assigned penalty scores that the optimizer minimizes.

**Q: What makes this different from a simple scheduler?**
> This system doesn't just create a schedule—it monitors, optimizes, explains, and adapts. It's a closed-loop intelligent agent.

## 📝 License

MIT License - Feel free to use for academic purposes.

## 🤝 Contributing

This is an academic project. For any questions, please open an issue.

---

Built with ❤️ for efficient campus resource management
