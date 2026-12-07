# UI/UX & Design System — NeuroRoute Developer Console

## 1. Design Philosophy & Aesthetic

- **Theme:** Minimalist, high-contrast dark mode (`#09090B` background, `#111114` elevated cards, `#27272A` 1px borders).
- **Typography:** `Inter` for UI labels, `JetBrains Mono` for latency timers, token counts, model IDs, and JSON traces.
- **Semantic Colors:**
  - Easy / Fast Tier: Emerald (`#10B981`)
  - Moderate / RAG Tier: Amber (`#F59E0B`)
  - High-Risk / Escalated Tier: Rose (`#F43F5E`)
  - Active Execution Node: Electric Blue (`#3B82F6`)

## 2. Core Screens & Layout

1. **Live Inference Playground (Left/Top Panel):**
   - Prompt input box with preset test chips (`Easy: Math/Greeting`, `Moderate: Docs RAG`, `High-Risk: Multi-step Logic/Code`), budget slider (latency/cost cap), and "Run Adaptive vs. Fixed" toggle.
2. **Dynamic Pathway Visualizer (Center Canvas):**
   - Interactive node-edge graph showing the exact path taken: `Input -> Complexity Estimator -> [Selected Nodes] -> Confidence Gate -> [Escalation Loop if triggered] -> Output`.
   - Each node displays badge status (`Skipped`, `Executed`, `Escalated`), latency (`ms`), and model/tool name.
3. **Benchmark & Savings Analytics (Bottom/Right Panel):**
   - Live KPI cards: **Avg Latency Saved (%)**, **Total Cost Saved (%)**, **Escalation Rate (%)**, **Avg Confidence Score**.
   - Comparison bar chart: Fixed Pipeline vs. NeuroRoute across Easy, Moderate, and High-Risk workloads.
   - Expandable Request Trace Log table.
