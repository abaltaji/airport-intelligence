"""Airport Intelligence: Phase 1 IFC + TopologicPy environment smoke test.
Run: python validate_environment.py "departure_test(1).ifc"
This tests library imports, IFC reading, and a sample geometric shape; it does NOT certify routes.
"""
import json
import sys
import importlib.metadata
from pathlib import Path


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path('departure_test(1).ifc')
    report = {'ifc_path': str(path.resolve()), 'checks': {}, 'limitations': [
        'IFC doors/openings do not establish passenger permissions.',
        'This smoke test does not verify traversable routes or walking distances.'
    ]}
    try:
        import ifcopenshell
        import ifcopenshell.geom
        report['checks']['ifcopenshell_import'] = 'PASS'
        report['ifcopenshell_version'] = getattr(ifcopenshell, 'version', 'unknown')
    except Exception as exc:
        report['checks']['ifcopenshell_import'] = f'FAIL: {exc}'
        print(json.dumps(report, indent=2)); return 1

    try:
        from topologicpy.TGraph import TGraph
        from topologicpy.IFC import IFC
        report['checks']['topologicpy_import'] = 'PASS'
        report['topologicpy_version'] = importlib.metadata.version('topologicpy')
        report['checks']['tgraph_present'] = callable(getattr(TGraph, 'ByVerticesEdges', None))
        report['checks']['ifc_access_graph_method_present'] = callable(getattr(IFC, 'AccessGraphByPath', None))
    except Exception as exc:
        report['checks']['topologicpy_import'] = f'FAIL: {exc}'

    try:
        if not path.is_file():
            raise FileNotFoundError(path)
        model = ifcopenshell.open(str(path))
        report['checks']['ifc_open'] = 'PASS'
        report['ifc_schema'] = model.schema
        report['counts'] = {k: len(model.by_type(k)) for k in
                            ['IfcSpace', 'IfcDoor', 'IfcOpeningElement', 'IfcRelSpaceBoundary', 'IfcBuildingStorey']}
        spaces = model.by_type('IfcSpace')
        report['spaces'] = [{'guid': s.GlobalId, 'name': s.Name} for s in spaces]
    except Exception as exc:
        report['checks']['ifc_open'] = f'FAIL: {exc}'
        print(json.dumps(report, indent=2)); return 1

    try:
        settings = ifcopenshell.geom.settings()
        tested = 0
        successful = 0
        errors = []
        for element in (model.by_type('IfcSpace') + model.by_type('IfcWall') + model.by_type('IfcDoor')):
            if element.Representation is None:
                continue
            tested += 1
            try:
                shape = ifcopenshell.geom.create_shape(settings, element)
                if shape.geometry:
                    successful += 1
                    break
            except Exception as exc:
                errors.append(f'{element.is_a()} {element.GlobalId}: {exc}')
            if tested >= 10:
                break
        report['checks']['sample_geometry'] = 'PASS' if successful else 'NOT_VERIFIED'
        report['geometry_attempts'] = tested
        report['geometry_errors'] = errors[:3]
    except Exception as exc:
        report['checks']['sample_geometry'] = f'FAIL: {exc}'

    output = Path('reports/environment_validation_report.json')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding='utf-8')
    print(json.dumps(report, indent=2, ensure_ascii=False))
    print(f'\nSaved report: {output.resolve()}')
    return 0 if all(v == 'PASS' for k, v in report['checks'].items() if k in ['ifcopenshell_import', 'topologicpy_import', 'ifc_open']) else 1


if __name__ == '__main__':
    raise SystemExit(main())
