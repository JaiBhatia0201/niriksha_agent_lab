# `niriksha_agent_lab` — Pillar 1 Agentic Template Studio

Clean-room sandbox for testing and verifying **Loop-Engineered (`Act → Observe → Decide → Repeat`)** accreditation template & pre-qualifier extraction before integrating back into `EkamVistar_Niriksha`.

## Quick Start (Test Each Stage in the UI!)

1. **Configure your RunPod `.env` (optional for Stage 0 Preview, required for Full Agentic Loop):**
   ```powershell
   Copy-Item .env.example .env
   # Edit .env and fill LLM_BASE_URL and LLM_API_KEY
   ```

2. **Run the automated offline test suite (verifies every module):**
   ```powershell
   .\.venv\Scripts\pytest -v
   ```

3. **Start the Document Gateway Studio UI (`http://localhost:8090`):**
   ```powershell
   .\.venv\Scripts\python -m src.cli serve
   ```
   - First try **Stage 0 Preview (0 LLM calls)** on the pre-selected **Real NBA PDF** with pages **`6,14,35`** to visually inspect borderless table regions (`Table A9`, `Sec 2.2`, `Sec 5.3`).
   - Once `.env` has your RunPod key, switch to **Full Agentic Loop (30B Vision)** and watch all 4 tabs populate (**Semantic Contract**, **Tables & Formula Lab**, **Loop & Tool Trace**, **Override & Export**).
