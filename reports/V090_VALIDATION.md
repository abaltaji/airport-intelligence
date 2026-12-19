# Airport Intelligence v0.9.0 — release validation

Base release: v0.8.9.17. Active application: `python run_app.py`.

## Tests performed

- Python regression suite: 109 tests passed (including eight new v0.9.0 scenario tests).
- New tests cover revised scoring, queue sensitivity and carryover behavior, missing/zero equipment, passenger conservation in flight mode, domestic and mixed routing, invalid route handling, travelator overlap, and the fixed-grid visibility result.
- JavaScript syntax checks for the main UI and scenario UI passed; Python compilation passed.
- Chromium browser smoke test using a synthetic terminal and the actual local HTTP API passed, with no reported JavaScript errors. Tested shared parameter edits across Parameters and Passenger Journeys, equipment changes, Performance hour selection, scenario persistence, Methodology and Visibility. HTML was loaded inline with a local API proxy due to sandbox browser navigation restrictions.

## Not validated on this host

IfcOpenShell and TopologicPy are unavailable in the build environment, and installation was unavailable. Real IFC reimport, geometric quantity extraction, actual Airport 01/02 routes and installed TopologicPy calculations require validation in the local VS Code environment. No real airport performance score is asserted by this release report. Reimport IFCs rather than relying on older cached outputs.

The normalized hourly profile is illustrative rather than empirically calibrated. Arrival lead time, processing rates, width and area fallbacks, corridor delay, and fixed holdroom dwell are documented modeling assumptions. Access and unfamiliar checkpoint sequencing may be inferred; incomplete routes and required quantities must be flagged. The model estimates aggregate queues, not pedestrian trajectories or flight-specific boarding. See README and the active v3 benchmark and scoring registers for limitations.
