# Airport Intelligence 0.9.7

- Travelator pins retain the selected route direction, snap within 1 m, and validate the requested belt against clear circulation. Opposite-direction routes receive no assistance. The physical belt is drawn even when the selected route does not use it.
- Actual leg and corridor overlap is used when measured leg polylines exist; older routes retain a proportional fallback. Walking speed remains 1.1 m/s plus 0.5 m/s on the belt. Queue and congestion simulation is rerun. Free-flow savings are displayed separately from total journey time.
- Betweenness and VGA retry at 2.75 m if 1.5 m exceeds the grid limit. Both remain bounded at 30,000 points. Larger models may still exceed the limit. VGA is sampled/interpolated, not exhaustive.
- Added clear-component seeds for narrow pedestrian spaces. Existing gate diagnostics and wall checks are preserved. Airport O1 actual IFC reimport was not tested because IfcOpenShell is unavailable in the build environment. No claim that all gates are now reachable.
- Existing 45-minute benchmark and 60/40 weighting are unchanged. Reimport IFC models to regenerate pedestrian geometry; existing cached operational results are invalidated by revision.

Validation: 8 tests in test_v097_release and test_v096_review passed; 15 geometry, centrality and queue tests passed; 5 targeted prior grid/travelator tests passed (overlap with the 8-test run). Python compilation and JS syntax checks passed. No browser or IFC integration test performed.
