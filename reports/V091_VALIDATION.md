# Airport Intelligence v0.91 — revision validation

Base: v0.9.0. All six user comments addressed in the active web app.

1. Overview includes detailed research methodology, benchmarks, references and assumptions; the methodology button scrolls to this section. No separate sidebar page.
2. Passenger Journeys is the single configuration/results workspace, with collapsible configuration and shared scenario state, save/reset and live calculations.
3. Spatial Intelligence has one sidebar item and an internal analysis dropdown; existing graph options retained.
4. Projects has one IFC picker, no visible JSON/sidecar inputs or technical note; Analyze imports and opens Passenger Journeys. Historical internal JSON compatibility is retained.
5. Legacy graph travel-time comparison and total label are replaced by active scenario results. Plan displays elapsed time at each checkpoint and at the gate; incomplete results are not zero. The active target is 45 min, with 60/40 weights and no distance benchmark. Historical legacy registers/outputs remain for old regression tests, not active scoring.
6. VGA uses actual model-specific finite-value normalization, spatially distributed sample selection, numerical legend and provenance. Old VGA cache is invalidated. A uniform result remains uniform. The metric is sampled connectivity, not an exhaustive full-grid count.

## Tests

- Python regression suite: 113 passed (4 additional tests for cumulative checkpoint timing, missing equipment, model-specific VGA ranges, uniform room visibility, deterministic sampling and provenance). Historical visibility-label test updated to reflect the precise sampled-viewpoint terminology.
- JavaScript syntax checks: app.js, scenario090.js, viewer3d.js.
- Chromium smoke test: synthetic terminal and actual local API via an inline HTML HTTP proxy (direct browser navigation blocked by environment). Verified 6 sidebar entries; research anchor; merged editable journey page and collapse; live check-in change 40 to 15 changed total from 5.16 to 63.77 min; matching graph travel time and 45-min reference; six distinct VGA colors for the obstructed synthetic floor; Performance; IFC-only Projects UI; no JS errors.

## Limitations

IfcOpenShell and TopologicPy are not installed in this environment. Actual Airport 02 IFC extraction, installed TopologicPy integration, and the screenshot's real-model visibility distribution were not verified here. The VGA correction is supported by synthetic geometry and source inspection, not by a rerun of Airport 02. Reimport the IFC in the local application; check visibility geometry status and coverage. The 3D rendering change was syntax-checked, not visually tested. Intermediate timeline uses proportional movement allocation across route legs (equal-leg fallback when details missing); circulation allowance is applied before first checkpoint in the aggregate representative journey. The fixed demand curve and congestion assumptions remain provisional, as previously documented. No regulatory compliance or observed waiting time is claimed.
