"""Airport Intelligence v0.8.8 — IFC-derived planar visibility analysis.

Methods: exact Shapely line-of-sight in free polygonal floor geometry;
critical-angle radial isovist sampling; optional TopologicPy TGraph integration.
The primary 2D visible-area output is not a volumetric eye-level rendering.
Never substitute a universal benchmark or assume transparent glazing.
"""
from __future__ import annotations
import math, hashlib, json
from collections import OrderedDict, deque
from threading import RLock
from shapely.geometry import Point, Polygon, LineString, MultiPoint
from shapely.ops import unary_union


def polygon_data(p):
    try:
        x=Polygon(p)
        if not x.is_valid:x=x.buffer(0)
        return x if x.area>1e-6 else None
    except Exception:return None


def iter_polygons(geom):
    if geom.is_empty:return
    if geom.geom_type=='Polygon':yield geom
    elif hasattr(geom,'geoms'):
        for p in geom.geoms:yield from iter_polygons(p)


def serialize(geom):
    return [[[round(x,3),round(y,3)] for x,y in list(poly.exterior.coords)[:-1]] for poly in iter_polygons(geom) if poly.area>=.001]


# Reusing Shapely polygon unions during interactive viewpoint moves avoids
# rebuilding hundreds of IFC room and wall polygons on every mouse movement.
_PREPARED = OrderedDict()
_PREPARED_LOCK = RLock()

def geometry_digest(candidate):
    """Fingerprint only geometry used by visibility; equipment edits do not invalidate it."""
    payload={"visibility":(candidate.get('model3d') or {}).get('visibility'),
             "spaces":[{k:r.get(k) for k in ('id','type','polygon','footprint_parts','floor_z_m')} for r in candidate.get('spaces',[])],
             "connections":[{k:e.get(k) for k in ('a','b','door_xy','evidence')} for e in candidate.get('connections',[])]}
    return hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def prepare(candidate,eye_height=1.6,allow_partial=False,allow_footprint_preview=False):
    """Calculate accessible horizontal domain and opaque wall/column masks.

    Only level-matched rooms and reliably extracted eye-height barriers qualify.
    Gaps between adjacent IFC space footprints are connected locally at declared
    door portals by a narrow bridge; this does not validate door open state.
    """
    model=candidate.get('model3d') or {}
    visible=model.get('visibility') or {}
    partial=not visible.get('complete')
    if partial and (not allow_partial or (not (visible.get('opaque_parts') or visible.get('opaque_polygons_xy_m')) and not allow_footprint_preview)):
        return None,{'status':'UNVERIFIED','reason':'No usable eye-height obstruction polygons: cannot compute an evidence-based visibility graph. Reimport IFC with wall geometry.'}
    if abs(float(eye_height)-float(visible.get('eye_height_m',1.6)))>.01:
        return None,{'status':'UNVERIFIED','reason':'Only the extracted 1.60 m eye-height slice is verified in this release; select 1.60 m or reprocess IFC geometry.'}
    key=(geometry_digest(candidate),float(eye_height),bool(allow_partial),bool(allow_footprint_preview))
    with _PREPARED_LOCK:
        if key in _PREPARED:
            value=_PREPARED.pop(key);_PREPARED[key]=value
            return value
    rooms=[s for s in candidate.get('spaces',[]) if s.get('type')!='restricted' and s.get('polygon') and (s.get('floor_z_m') is not None or allow_footprint_preview)]
    if not rooms:return None,{'status':'UNVERIFIED','reason':'No usable passenger-floor footprints found.'}
    floor_z=sorted(float(s.get('floor_z_m') or 0) for s in rooms)[len(rooms)//2]
    rooms=[s for s in rooms if abs(float(s.get('floor_z_m') or 0)-floor_z)<.5]
    from .geometry_v095 import shape,EXCLUDED,decode_parts
    rooms=[s for s in rooms if s['type'] not in EXCLUDED]
    floors=[shape(s) for s in rooms];floors=[p for p in floors if not p.is_empty]
    if not floors:return None,{'status':'UNVERIFIED','reason':'Passenger footprint polygons are unavailable.'}
    # Bridge only modelled connections between passenger rooms; the eye-height
    # barriers continue to occlude any wall not actually opened in the IFC.
    room_ids={s['id'] for s in rooms}
    bridges=[]
    for edge in candidate.get('connections',[]):
        if edge.get('a') not in room_ids or edge.get('b') not in room_ids:continue
        for ev in (edge.get('evidence') or [edge]):
            xy=ev.get('door_xy') or edge.get('door_xy')
            if xy and len(xy)==2:bridges.append(Point(*xy).buffer(.22,resolution=6))
    for portal in candidate.get('verified_portals',[]):
        if portal.get('a') in room_ids and portal.get('b') in room_ids and len(portal.get('points',[]))==2:
            bridges.append(LineString(portal['points']).buffer(.035))
    area=unary_union(floors+bridges).buffer(.004)
    blockers=decode_parts(visible.get('opaque_parts',visible.get('opaque_polygons_xy_m',[])))
    blocked=unary_union(blockers) if blockers else Polygon()
    excluded=[shape(s) for s in candidate.get('spaces',[]) if s.get('type') in EXCLUDED and s.get('polygon') and abs(float(s.get('floor_z_m') or 0)-floor_z)<.5]
    domain=area.difference(unary_union([blocked,*excluded])).buffer(0)
    if domain.is_empty:return None,{'status':'UNVERIFIED','reason':'Opaque barriers remove the eligible passenger-floor domain.'}
    if partial and not blockers:
        evidence_reason='FOOTPRINT-ONLY PREVIEW: no eye-height wall evidence. Sightlines are constrained by available floor boundaries only and may overstate visibility. Reimport with wall geometry for validation.'
    elif partial:
        evidence_reason=f'PARTIAL IFC EYE-HEIGHT GEOMETRY: only {visible.get("wall_slices","unknown")} of {visible.get("wall_elements","unknown")} walls sliced. Visibility is an illustrative LOWER-EVIDENCE preview and may OVERSTATE sightlines; not verified.'
    else:
        evidence_reason='IFC-derived eye-height solid sections; modeled door openings. Unmodeled furniture, door state and transparent glazing are not verified.'
    output=({'domain':domain,'floor':unary_union(floors),'blocked':blocked,'rooms':rooms,'eye':eye_height}, {'status':'PROVISIONAL_2D' if partial else 'GEOMETRIC_2D','reason':evidence_reason})
    with _PREPARED_LOCK:
        _PREPARED[key]=output
        while len(_PREPARED)>3:_PREPARED.popitem(last=False)
    return output


def isovist(candidate,xy,eye_height=1.6,allow_partial=False,allow_footprint_preview=False):
    data,meta=prepare(candidate,eye_height,allow_partial=allow_partial,allow_footprint_preview=allow_footprint_preview)
    if not data:return meta
    p=Point(float(xy[0]),float(xy[1]));domain=data['domain']
    if not domain.covers(p):
        return {'status':'INVALID_POINT','reason':'Select a passenger-accessible, unobstructed location on the floor plan.','viewpoint_xy_m':[float(xy[0]),float(xy[1])]}
    # Restrict to selected connected polygon: sight cannot traverse isolated
    # walkable components via pure nonphysical line-of-sight.
    component=next((x for x in iter_polygons(domain) if x.covers(p)),None)
    if component is None:return {'status':'INVALID_POINT','reason':'Point is outside usable walkable polygon.'}
    minx,miny,maxx,maxy=component.bounds
    radius=math.hypot(maxx-minx,maxy-miny)+5
    angles={2*math.pi*i/360 for i in range(360)}
    boundaries=[component.exterior,*component.interiors]
    for ring in boundaries:
        for x,y in list(ring.coords)[:-1]:
            base=math.atan2(y-p.y,x-p.x)
            for jitter in (-.00002,0,.00002):angles.add((base+jitter)%(2*math.pi))
    # Use the Shapely nearest ray intersection with actual free-domain boundary.
    hits=[]
    for angle in sorted(angles):
        endpoint=(p.x+radius*math.cos(angle),p.y+radius*math.sin(angle))
        ray=LineString([(p.x,p.y),endpoint])
        boundary=ray.intersection(component.boundary)
        nearest=radius
        def scan(g):
            nonlocal nearest
            if g.is_empty:return
            if g.geom_type=='Point':nearest=min(nearest,p.distance(g))
            elif g.geom_type in ('LineString','LinearRing'):
                nearest=min(nearest,p.distance(Point(g.coords[0])),p.distance(Point(g.coords[-1])))
            elif hasattr(g,'geoms'):
                for child in g.geoms:scan(child)
        scan(boundary)
        nearest=max(0,nearest-1e-5)
        hits.append((p.x+nearest*math.cos(angle),p.y+nearest*math.sin(angle)))
    result=Polygon(hits)
    if not result.is_valid:result=result.buffer(0)
    result=result.intersection(component).intersection(data['floor'])
    return {'status':meta['status'],'method':'IFC_EYE_HEIGHT_LOS_RADIAL','viewpoint_xy_m':[round(p.x,3),round(p.y,3)],'eye_height_m':eye_height,'visible_area_m2':round(result.area,2),'passenger_floor_area_m2':round(data['floor'].area,2),'coverage_pct':round(100*result.area/max(data['floor'].area,.001),1),'visible_polygons_xy_m':serialize(result),'reason':meta['reason'],'note':'Horizontal 360° sightline estimate of passenger-floor footprint; no camera simulation or signage recognition.'}


def vga(candidate,eye_height=1.6,spacing=8.0,max_points=150,allow_partial=False,full_grid=False,allow_footprint_preview=False):
    """Sample passenger floor; join each pair only when full segment is visible.

    O(n²) conservative VGA; cap samples to protect local HTTP response times.
    """
    data,meta=prepare(candidate,eye_height,allow_partial=allow_partial,allow_footprint_preview=allow_footprint_preview)
    if not data:return meta
    domain=data['domain'];minx,miny,maxx,maxy=domain.bounds
    # Avoid unbounded grids in massive airports. Increasing spacing preserves
    # approximate regular samples and caps candidate pair count.
    max_points=max(10,min(300 if full_grid else 160,int(max_points)))
    spacing=float(spacing) if full_grid else max(float(spacing),math.sqrt((maxx-minx)*(maxy-miny)/max_points),1.)
    samples=[]
    nx=int((maxx-minx)/spacing)+1;ny=int((maxy-miny)/spacing)+1
    if nx*ny>500000:return {"status":"OVER_LIMIT","reason":"Fixed grid extent exceeds safe limit; no coarser grid substituted."}
    if not full_grid:nx=min(200,nx);ny=min(200,ny)
    for i in range(nx+1):
        for j in range(ny+1):
            x=minx+(i+.5)*spacing;y=miny+(j+.5)*spacing
            if domain.covers(Point(x,y)):
                samples.append((x,y))
                if full_grid and len(samples)>30000:return {'status':'OVER_LIMIT','reason':'Grid exceeds 30,000 points'}
    # Thin piers may be missed by a bounding-box grid. Add legitimate
    # observation points from actual eligible rooms, not from invented space.
    # Sample actual room interiors as well as a sparse grid, especially narrow piers.
    if not full_grid and len(samples)<max_points:
        for room in data['rooms']:
            polygon=polygon_data(room['polygon'])
            if polygon is None:continue
            p=polygon.representative_point()
            if domain.covers(p) and all(math.hypot(p.x-x,p.y-y)>max(.5,spacing*.4) for x,y in samples):
                samples.append((p.x,p.y))
                if len(samples)>=max_points:break
    grid=list(samples)
    if full_grid and len(grid)>30000:return {'status':'OVER_LIMIT','reason':'Fixed grid exceeds 30,000 points; simplify floor or model.'}
    if len(samples)>max_points:
        if full_grid:
            # Spatially distributed deterministic farthest-point sampling rather than
            # stepping through a column-ordered list (which can stripe the grid).
            import numpy as np
            coords=np.asarray(grid); chosen=[int(np.argmin(np.sum((coords-coords.mean(axis=0))**2,axis=1)))];nearest=np.sum((coords-coords[chosen[0]])**2,axis=1)
            for _ in range(1,max_points):
                j=int(np.argmax(nearest));chosen.append(j);nearest=np.minimum(nearest,np.sum((coords-coords[j])**2,axis=1))
            samples=[grid[j] for j in chosen]
        else:samples=samples[::math.ceil(len(samples)/max_points)][:max_points]
    if not samples:return {'status':'UNVERIFIED','reason':'VGA grid produced no valid passenger observation points.'}
    from shapely.prepared import prep
    prepared=prep(domain)
    counts=[0]*len(samples);links=[]; neighbors=[set() for _ in samples]
    for i in range(len(samples)):
        for j in range(i+1,len(samples)):
            if prepared.covers(LineString([samples[i],samples[j]])):
                counts[i]+=1;counts[j]+=1
                links.append([i,j]);neighbors[i].add(j);neighbors[j].add(i)
    topologic_status='UNAVAILABLE'
    # Preserve an actual TopologicPy TGraph representation when its dependency
    # is installed; LOS geometry is evaluated by shapely before graph creation.
    try:
        from topologicpy.TGraph import TGraph
        topograph=TGraph.ByEdgeIndexPairs(order=len(samples),edgeIndexPairs=[tuple(e) for e in links],directed=False)
        topologic_status='BUILT' if topograph is not None else 'GRAPH_UNAVAILABLE'
    except Exception as exc:topologic_status='BACKEND_UNAVAILABLE: '+str(exc)[:100]
    scale=max(1,len(samples)-1)
    metrics=[]
    for i, adjacent in enumerate(neighbors):
        depths={i:0}; queue=deque([i])
        while queue:
            v=queue.popleft()
            for w in neighbors[v]:
                if w not in depths:depths[w]=depths[v]+1;queue.append(w)
        ds=[d for j,d in depths.items() if j!=i]
        k=len(adjacent)
        triangles=sum(1 for a in adjacent for b in neighbors[a] & adjacent)//2
        metrics.append({'xy_m':[round(samples[i][0],2),round(samples[i][1],2)],
            'visible_points':counts[i],'connectivity_ratio':counts[i]/scale,
            'visual_mean_depth':round(sum(ds)/len(ds),4) if ds else None,
            'visual_harmonic_integration':round(sum(1/d for d in ds)/scale,4),
            'visual_clustering_coefficient':round(2*triangles/(k*(k-1)),4) if k>1 else None,
            'reachable_fraction':round(len(ds)/scale,4)})
    grid_values=[]
    if full_grid:
        import numpy as np
        coords=np.asarray(samples); sample_lookup={p:i for i,p in enumerate(samples)}
        for point in grid:
            xy=[round(point[0],2),round(point[1],2)]
            if point in sample_lookup:
                grid_values.append({**metrics[sample_lookup[point]],'provenance':'SAMPLED'});continue
            distance=np.sum((coords-np.asarray(point))**2,axis=1)
            near=np.argsort(distance)[:min(24,len(samples))];good=[]
            for j in near:
                j=int(j)
                if prepared.covers(LineString([point,samples[j]])):
                    good.append((j,1/max(.001,math.sqrt(float(distance[j])))))
                    if len(good)==3:break
            value=sum(metrics[j]['connectivity_ratio']*w for j,w in good)/sum(w for j,w in good) if good else None
            grid_values.append({'xy_m':xy,'connectivity_ratio':value if value is not None else None,'estimated_visible_sample_points':value*scale if value is not None else None,'provenance':'INTERPOLATED' if good else 'UNAVAILABLE'})
    mapped=[p['connectivity_ratio'] for p in (grid_values if full_grid else metrics) if p.get('connectivity_ratio') is not None]
    color_range={'min':min(mapped),'max':max(mapped),'mean':sum(mapped)/len(mapped),'uniform':max(mapped)-min(mapped)<1e-12} if mapped else None
    # Aggregate actual finite VGA values by eligible IFC room footprint.
    from .geometry_v095 import shape
    rankings=[]
    for room in data['rooms']:
        poly=shape(room)
        if poly is None or poly.is_empty:continue
        bounds=poly.bounds; values=[]; eligible=0
        for point in (grid_values if full_grid else metrics):
            x,y=point['xy_m']
            if bounds[0]<=x<=bounds[2] and bounds[1]<=y<=bounds[3] and poly.covers(Point(x,y)):
                eligible+=1
                if point.get('connectivity_ratio') is not None:values.append(point['connectivity_ratio'])
        if values:rankings.append({'id':room['id'],'name':room.get('name',room['id']),'mean_ratio':sum(values)/len(values),'evaluated_points':len(values),'eligible_points':eligible})
    rankings.sort(key=lambda x:(-x['mean_ratio'],x['name']))
    return {'space_rankings':rankings,'color_range':color_range,'color_metric':'visible sampled viewpoints / (sample count - 1)','sample_count_range':[min(counts),max(counts)],'grid_points':grid_values,'grid_point_count':len(grid) if full_grid else len(samples),'interpolated_count':sum(p['provenance']=='INTERPOLATED' for p in grid_values),'unavailable_count':sum(p['provenance']=='UNAVAILABLE' for p in grid_values),'status':meta['status'],'method':'IFC_EYE_HEIGHT_VGA_LINE_OF_SIGHT','eye_height_m':eye_height,'grid_spacing_m':round(spacing,2),'point_count':len(samples),'sample_points':metrics,'links_preview':links[:400],'edge_count':len(links),'mean_visible_points':round(sum(counts)/len(counts),2),'topologicpy_graph':topologic_status,'reason':meta['reason'],'note':('Fixed grid, spatially distributed up to 300 sampled points; up to 3 of the nearest 24 line-of-sight samples interpolate remaining cells. ' if full_grid else 'VGA samples are limited to 160. ')+'Mean depth uses reachable nodes; integration is normalized harmonic centrality (not RRA/HH); clustering is undefined below degree 2. All metrics use the complete LOS graph, not the preview edges. VGA is not crowd density or verified wayfinding.'}
