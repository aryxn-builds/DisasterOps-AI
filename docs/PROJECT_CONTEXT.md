# Project context

DisasterOps AI is the software for the research project **Agentic AI-Driven Disaster Response and Emergency Resource Allocation**. The simulator audience is a researcher, student or invited reviewer. It studies how changes in road access, capacity, resource availability and evidence affect allocation strategies.

Run the same synthetic scenario through nearest reachable, optimizer-only and agent-assisted modes. Compare outcomes under the same scenario, seed and constraints. Keep failures and unserved demand visible. The project is local-first, uses synthetic information and targets zero new spend.

The active code starts in [server.py](../server.py) and [disasterops/simulator](../disasterops/simulator). The initial milestone is a validated JSON fixture and reproducible input contract. Simulation, models, reporting and optionally hosted persistence follow the [active roadmap](ROADMAP.md). The [working SOS prototype](legacy/README.md) is recoverable from its Git archive; phone, account and carrier prerequisites do not apply to the simulator.
