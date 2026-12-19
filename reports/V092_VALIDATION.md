# Airport Intelligence v0.9.2 — revision and validation

Base: supplied v0.91 VS Code ZIP. Active application: `python run_app.py`.

## Revision log

1. Terminal type: shared scenario selects independently imported Domestic/International route variants; Mixed classifies gates or flights, with unclassified demand visible rather than silently assigned. Selected origin/gate retained across changes. Domestic hides passport equipment in the configuration; impossible routes remain unavailable. Older imports without domestic geometry require reimport. This does not manufacture a domestic route through a controlled passport area.
2. Connectivity: remove NOT SCORED and warning badge; preserve two main cards and reachability diagnostics. Eligible passenger graph excludes restricted/staff/technical/unclassified spaces.
3. Reachability: numerical reached/eligible percentage instead of binary score; same eligibility rules in report and plan.
4. Degree: average degree, component count and top space; four analytical explanations; no source sampling claim for degree.
5. Simplify centrality rankings and remove legacy journey/congestion tables. Active time views consume one scenario result. Preserve exact raw ranking values in expandable details. Per-space delays use assigned demand/capacity, not arbitrary centrality minutes.
6. Betweenness: metric-specific interpretation and relative rankings, no duplicate legacy operational panels.
7. Closeness: UI name simplified, harmonic metric retained internally; four analytical explanations across graph modes except Travel Distance (user requested no assessment limits there).
8. Checkpoint sequence diagram and validation table, updating with selected route and terminal type. Only verified ordered routes marked fulfilled.
9. Independent entrance/gate dropdowns in both workspaces, mixed route type selection where necessary; shared selected hour/route.
10. Distance: longest segment, segment count and longest-first rank among valid measured journeys, no threshold; top-left total banner outside plan.
11. Travel Time: individual segment durations include movement, assigned circulation delay and destination checkpoint service/queue; node cumulative labels removed. Top-left total banner; per-space added time and total row. Full-precision internal totals. Each circulation space assigned once to its route leg, not all before first checkpoint. Arrival-time FIFO queue approximation evaluated at expected checkpoint arrival. Queue details disclose equipment, queue at start of arrival bin, prior-day backlog, capacity and arrival flow. Historical 7-minute/462 m references remain only in legacy diagnostics, archived knowledge and regression data, not active scoring.
12. VGA: rank spaces by mean finite sampled/interpolated visual connectivity; unknown values excluded; two main cards, cache revision 4, selected-room highlight in 2D, technical values retained in result. No artificial enhancement.
13. Passenger Journeys: clickable entrance series vs gate line chart, benchmark and detailed scale views; route description and ranking; gaps for unavailable times.
14. Same shared journey time breakdown, totals, space details and dynamic conclusion on both travel views.
15. Performance: wide plan left, compact time/demand and KPI panel right; daily line graph with arithmetic route averages and metric selection; concise critical checkpoint and area-deficiency summaries, coverage and unassigned demand. Scores remain 60/40; distance unscored.

## Test evidence

- `python -m pytest -q`: 117 passed (113 previous plus 4 new regression tests covering segment/space total conservation and downstream corridor allocation, Domestic/Mixed route selection and flight conservation, unsupported domestic routes, VGA finite room rankings).
- `node --check`: app.js, scenario090.js, viewer3d.js passed.
- Chromium smoke test, synthetic model against actual local HTTP API via inline HTML/JS bridge (direct navigation restricted in environment). Confirmed live International → Domestic → Mixed, classification of a gate, route selection fields, comparison points, shared Travel Time output, checkpoint sequence, connectivity card removal, reachability percentage, degree ranking, VGA summary, Performance layout and daily metric selection. No JS page errors observed.
- Bundled sample and historical evaluation assets retained; synthetic test workspace removed from distribution.

## Limits / required user-machine validation

IfcOpenShell and TopologicPy are not installed here. The actual Airport 02 IFCs are bundled, but their extraction and route variants, 63 grid components, disconnected spaces, five missing routes, visibility extrema and displayed 188.05-minute passport queue could not be rerun in this environment. Reimport the current IFC in v0.9.2, configure actual processing quantities, and inspect the queue details. Large estimates may reflect persistent overload and carryover; do not cap or silently erase them. The design-day warm-up and 5-minute deterministic fluid assumptions remain uncalibrated. A complete overall score is withheld when demand or facility coverage is incomplete. 3D viewer syntax checked; actual IFC 3D visualization not visually validated. Movement uses measured leg length proportions (equal-leg fallback) and assisted movement is allocated proportionally; reported segment times are estimates. Corridor flow is an entrance-hour proxy, not observed pedestrian density. No regulatory security or accessibility certification. The default daily demand profile is provisional. These limitations matter for thesis interpretation.
