# Reusable OpenCode Feature Prompts — NeuroRoute

- **Build Core Estimator:**
  `Read @AGENTS.md, @docs/ARCHITECTURE.md, and @docs/PLAN.md. Implement backend/app/core/estimator.py with sub-30ms heuristic + small-LLM classification returning complexity_tier, needs_rag, needs_tool, and needs_verifier.`
- **Build LangGraph Dynamic Router:**
  `Read @AGENTS.md, @docs/ARCHITECTURE.md, and @docs/API.md. Implement backend/app/core/graph.py with conditional pathway construction, confidence gating, and automatic escalation bounded by budget.`
- **Build Dashboard Visualizer:**
  `Read @AGENTS.md, @docs/DESIGN.md, and @docs/API.md. Build the React DAG Pathway Visualizer and Fixed vs. Adaptive benchmark comparison cards.`
