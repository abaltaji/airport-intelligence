"""Shared floor footprint contract; old candidates retain legacy exterior rings."""
from shapely.geometry import Polygon, MultiPolygon
from shapely.ops import unary_union

def polygons(g):
    if g.geom_type=='Polygon':
        if not g.is_empty:yield g
    elif hasattr(g,'geoms'):
        for p in g.geoms:yield from polygons(p)

def encode(g):
    def ring(r):return [[round(x,6),round(y,6)] for x,y in list(r.coords)[:-1]]
    return [{'outer':ring(p.exterior),'holes':[ring(h) for h in p.interiors]} for p in polygons(g)]

def shape(s):
    parts=s.get('footprint_parts') or []
    if parts:g=unary_union([Polygon(p['outer'],p.get('holes',[])) for p in parts])
    else:g=Polygon(s.get('polygon') or [],s.get('polygon_holes') or [])
    return g if g.is_valid else g.buffer(0)

def mesh_footprint(v,fs):
    triangles=[]
    for k in range(0,len(fs),3):
        t=Polygon([(v[3*fs[j]],v[3*fs[j]+1]) for j in range(k,k+3)])
        if t.area>1e-8:triangles.append(t)
    return unary_union(triangles).buffer(0) if triangles else Polygon()

EXCLUDED={'restricted','staff','technical','unclassified'}


def decode_parts(parts):
    """Preserve holes in serialized obstacle masks; accept legacy exterior rings."""
    result=[]
    for part in parts or []:
        try:
            p=Polygon(part['outer'],part.get('holes',[])) if isinstance(part,dict) else Polygon(part)
            if not p.is_valid:p=p.buffer(0)
            result.extend(polygons(p))
        except (ValueError,TypeError,KeyError):continue
    return result
