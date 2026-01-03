# College Resource Management - Workspace Instructions

## Project Overview
This is an AI-powered campus resource optimization system for scheduling and room management.

## Tech Stack
- Python 3.10+
- pandas, numpy for data processing
- SQLite + SQLAlchemy for database
- Streamlit for dashboard
- OpenAI GPT-4o-mini for natural language explanations (optional)
- Plotly for visualizations

## Key Components

### Source Modules (`src/`)
- `models.py` - Pydantic data models for Room, Faculty, Course, Schedule
- `database.py` - SQLAlchemy ORM and database operations
- `data_generator.py` - Synthetic "bad schedule" generator
- `utilization_monitor.py` - Waste analysis and heatmap generation
- `slot_swapper.py` - Move validation (try_move function)
- `greedy_optimizer.py` - Heuristic optimization engine
- `conflict_resolver.py` - Hard/soft conflict detection
- `nl_generator.py` - GPT-powered explanations
- `what_if_simulator.py` - Scenario simulation

### Dashboard (`streamlit_app/`)
- Main application with multiple views
- Diff view for optimization proposals
- What-If scenario analysis
- Hero scenario demonstration

## Running the Project

```bash
# Install dependencies
pip install -r requirements.txt

# Generate sample data and run analysis
python main.py

# Launch dashboard
streamlit run streamlit_app/app.py
```

## Key Algorithms

### try_move() Validation
Checks: room free, faculty free, capacity OK, equipment match

### Greedy Optimization
1. Identify wasteful allocations
2. Find best alternatives for each
3. Apply moves exceeding savings threshold
4. Repeat until no improvement

## Configuration
- Edit `config.py` for time slots, days, weights
- Set `OPENAI_API_KEY` in `.env` for NL explanations
