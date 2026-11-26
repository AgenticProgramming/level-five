# Architecture Standards

- Orchestration logic lives in `orchestration/`; scripts in `scripts/` stay thin entry points that parse arguments and hand control to orchestration.
- The Story Coordinator stays deterministic: no model calls inside coordinator logic, only in `agent_runner.py`.
- Agents cooperate through artifacts in the run directory; no agent reads another agent's conversational output.
- Workflow behavior changes belong in `workflows/` or `prompts/`, not hard-coded in Python.
- Every routing decision the coordinator makes must be reconstructable from `state.json` and `events.log`.
- Every operating-system difference is decided in the platform layer, the modules `orchestration/operating_system.py` names in `LAYER`, and nowhere else. No other module in `orchestration/`, `scripts/` or `hooks/` asks which system it is on, imports a module that exists on one system only, or names a process-creation setting only one system honours; it calls the layer, which acts for the running system. Each module of the layer takes the system it acts for as an argument defaulting to the running one, so its Windows half can be exercised on any machine by naming Windows, and its macOS and Linux half is the code it replaced, moved unchanged.
