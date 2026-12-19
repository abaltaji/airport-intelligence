# Airport Intelligence v0.9.7 — Travelator and adaptive grid release

## Run in VS Code
1. Extract this ZIP into a new folder. Use the Python environment that already runs your IFC application (Python 3.11 or 3.12 recommended). Install requirements if needed: `python -m pip install -r requirements.txt`.
2. Run `python run_app.py` and open http://127.0.0.1:8765 (or `/index.html` to go directly to the workspace).
3. Reimport Airport 02 and the included `data/inputs/AIRPORT_05.1.ifc` from Projects → Analyze. Do not copy older candidate geometry as a replacement for reimport. Previously analyzed geometry masks need rebuilding for this revision.
4. Edit the airport configuration in Passenger Journeys. Results are saved per airport automatically; use Reset to Default or Reset to Recommended Equipment as needed. Switching analyzed airports, selecting a route or hour, and comparing stored designs do not rerun the operational model.
5. Review route coverage and geometry diagnostics before presenting. The Techo file contains 19 gates (12, 13 and 21 absent), giving 57 potential journeys for its 3 entrances.

See [V096_VALIDATION.md](reports/V096_VALIDATION.md) for changes, test results and limitations. The real IFC import and new-wing routes remain untested in the packaging environment because required geometry libraries are unavailable. This is a candidate release for local acceptance, not calibrated airport certification. The bundled historical sample is not a verified operational airport. Prior reports are retained for provenance.

Active assumptions: 1.5 m analytical grid; 1.1 m/s base speed; fixed processing 2 / 8.75 / 2 / 3 minutes as applicable; dynamic FIFO waiting; 45-minute journey reference; 60% journey efficiency / 40% spatial comfort. No distance benchmark or independent centrality time penalty. Results using default equipment or geometric fallback are explicitly provisional. Missing essential inputs remain unavailable or partial.
