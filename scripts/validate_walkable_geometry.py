"""Step 3D.2: obstacle-aware *candidate* routes from IFC mesh evidence.

Produces no approved airport scores. The script only certifies local plan-path
clearance *against extracted modeled obstacles*, NOT door operability, security
permissions, accessibility, overhead clearance, or completeness of BIM fit-out.

Run: python scripts/validate_walkable_geometry.py
"""
from __future__ import annotations
import argparse, hashlib, heapq, json, math, sys, traceback
from pathlib import Path
from collections import defaultdict
from shapely.geometry import Polygon, Point, LineString, MultiPolygon, GeometryCollection
from shapely.ops import unary_union

ROOT=Path(__file__).resolve().parents[1]
OBSTACLE_CLASSES=('IfcWall','IfcWallStandardCase','IfcColumn','IfcFurnishingElement','IfcBuildingElementProxy','IfcStair','IfcRamp')

def load(path): return json.loads(Path(path).read_text(encoding='utf-8'))
def save(path,obj):
 path=Path(path);path.parent.mkdir(exist_ok=True,parents=True)
 path.write_text(json.dumps(obj,indent=2,ensure_ascii=False),encoding='utf-8')

def pieces(geometry):
 if geometry.is_empty:return []
 if geometry.geom_type=='Polygon':return [geometry]
 return [p for g in getattr(geometry,'geoms',[]) for p in pieces(g)]

def extract_mesh_obstacles(ifc_path):
 """Project triangles of relevant IFC solid elements into XY, retaining real IFC IDs.

 Geometry is generated in world coordinates. Avoid assuming IFC local units or levels.
 For a true walkable floor, further checks of z, ramps and door swings are needed.
 """
 import ifcopenshell,ifcopenshell.geom
 model=ifcopenshell.open(str(ifc_path))
 settings=ifcopenshell.geom.settings();settings.set(settings.USE_WORLD_COORDS,True)
 found=[];failures=[];count=0
 for cls in OBSTACLE_CLASSES:
  for el in model.by_type(cls):
   count+=1
   try:
    sh=ifcopenshell.geom.create_shape(settings,el)
    verts=sh.geometry.verts; faces=sh.geometry.faces
    if not verts or not faces:raise ValueError('empty mesh')
    polygons=[]
    for i in range(0,len(faces),3):
     idx=faces[i:i+3]
     coords=[(float(verts[3*k]),float(verts[3*k+1]),float(verts[3*k+2])) for k in idx]
     # Only obstacles crossing the nominal 0--2m human height envelope.
     if min(z for _,_,z in coords)>2 or max(z for _,_,z in coords)<0: continue
     p=Polygon([(x,y) for x,y,_ in coords])
     if p.area>1e-9:polygons.append(p)
    if not polygons:continue
    geom=unary_union(polygons).buffer(0)
    if geom.is_empty:continue
    found.append({'id':el.id(),'guid':el.GlobalId if hasattr(el,'GlobalId') else None,'type':el.is_a(),'geometry':geom})
   except Exception as ex:failures.append({'id':el.id(),'type':el.is_a(),'error':str(ex)[:350]})
 return found,failures,count

def local_route(room,obstacles,start,end,clearance=0.25):
 """Find shortest planar polyline in polygon minus buffered interior obstacles.
 Visibility graph is built from obstacle corner points. No straight-line fallback.
 """
 room=room.buffer(0)
 safe=room.buffer(-clearance,join_style=2)
 if safe.is_empty:return {'status':'NO_USABLE_ROOM_AFTER_CLEARANCE'}
 inside=unary_union(obstacles).buffer(clearance,join_style=2) if obstacles else Polygon()
 free=safe.difference(inside).buffer(0)
 if free.is_empty:return {'status':'NO_FREE_SPACE'}
 # Door points on the room boundary should be projected to the nearest reachable
 # interior point; those projections are explicit modeling approximations.
 pts=[];projections=[]
 for point in (Point(start),Point(end)):
  if free.covers(point):p=point
  else:
   from shapely.ops import nearest_points
   p=nearest_points(free,point)[0]
   if point.distance(p)>1.0:return {'status':'PORTAL_TOO_FAR_FROM_CLEAR_INTERIOR','offset_m':round(point.distance(p),3)}
  pts.append((float(p.x),float(p.y)));projections.append(round(float(point.distance(p)),3))
 verts=[pts[0],pts[1]]
 # Use inset vertices of free-space polygon obstacles & indented room boundary.
 for poly in pieces(free):
  for ring in [poly.exterior]+list(poly.interiors):
   for x,y in list(ring.coords)[:-1]:
    verts.append((float(x),float(y)))
 # Deduplicate and avoid overlarge graphs for densely tessellated IFC models.
 verts=list(dict.fromkeys((round(x,5),round(y,5)) for x,y in verts))
 if len(verts)>550:return {'status':'GEOMETRY_TOO_COMPLEX','vertex_count':len(verts)}
 p0,p1=verts[0],verts[1]
 if not any(p.covers(Point(p0)) and p.covers(Point(p1)) for p in pieces(free)):
  return {'status':'DISCONNECTED_FREE_SPACE'}
 # small tolerance buffers are exclusively for numerical boundary precision.
 tol=1e-6;adj=defaultdict(list)
 for i in range(len(verts)):
  for j in range(i+1,len(verts)):
   line=LineString([verts[i],verts[j]])
   if free.buffer(tol).covers(line):
    w=line.length;adj[i].append((j,w));adj[j].append((i,w))
 pq=[(0.,0)];ds={0:0.};parent={}
 while pq:
  d,u=heapq.heappop(pq)
  if d>ds[u]+1e-9:continue
  if u==1:break
  for v,w in adj[u]:
   nd=d+w
   if nd<ds.get(v,float('inf'))-1e-9:ds[v]=nd;parent[v]=u;heapq.heappush(pq,(nd,v))
 if 1 not in ds:return {'status':'NO_CLEAR_ROUTE'}
 route=[1];cur=1
 while cur!=0:cur=parent[cur];route.append(cur)
 route.reverse();points=[list(verts[i]) for i in route]
 return {'status':'CLEAR_AGAINST_MODELED_PLAN_OBSTACLES','interior_length_m':round(ds[1],3),
         'portal_offset_m':[round(x,3) for x in projections], 'polyline_xy_m':points,
         'routing_vertices_checked':len(verts)}

def compute(geom,doors,obstacles,failures,examined,clearance):
 spaces={x['space_id']:x for x in geom['spaces']}
 polys={sid:Polygon([(s['bounds_m'][0],s['bounds_m'][1]),(s['bounds_m'][2],s['bounds_m'][1]),(s['bounds_m'][2],s['bounds_m'][3]),(s['bounds_m'][0],s['bounds_m'][3])]) for sid,s in spaces.items()}
 byspace={}
 for sid,poly in polys.items():
  parts=[];contributors=[]
  for o in obstacles:
   g=o['geometry'].intersection(poly)
   if g.area>0.0001:parts.extend(pieces(g));contributors.append(o['id'])
  byspace[sid]={'geometries':parts,'obstacle_ids':contributors}
 # Only door-side locations that we can tie to a particular room boundary.
 portals=defaultdict(list)
 for d in doors['connections']:
  if d['status']!='GEOMETRICALLY_SUPPORTED_PAIR_UNVERIFIED_TRAVERSAL':continue
  xy=d['door_origin_m'][:2]
  for s in d['space_candidates']:
   sid=s['space_id'];p=polys[sid]
   from shapely.ops import nearest_points
   near=nearest_points(p.boundary,Point(xy))[0]
   portals[sid].append({'door_id':d['door_ifc_id'],'xy':[round(near.x,5),round(near.y,5)]})
 route_rows=[];state_counts=defaultdict(int)
 for sid,room in polys.items():
  ps=portals[sid];p=[{'key':'anchor','xy':spaces[sid]['centroid_m']}]+[{'key':str(d['door_id']),'xy':d['xy']} for d in ps]
  for i,a in enumerate(p):
   for b in p[i+1:]:
    r=local_route(room,byspace[sid]['geometries'],a['xy'],b['xy'],clearance)
    r.update(space_id=sid,from_point=a['key'],to_point=b['key'],obstacle_ifc_ids=byspace[sid]['obstacle_ids'])
    route_rows.append(r);state_counts[r['status']]+=1
 return {'source':'IFC_WORLD_GEOMETRY_MESH_AND_HASH_MATCHED_SPACE_FOOTPRINTS',
         'status':'OBSTACLE_AWARE_GEOMETRY_DIAGNOSTIC',
         'obstacle_entities_examined':examined,'obstacle_meshes_extracted':len(obstacles),
         'obstacle_extraction_failures':failures,'clearance_radius_m':clearance,
         'room_count':len(spaces),'door_candidate_count':len(doors['connections']),
         'room_route_pairs':len(route_rows),'route_status_counts':dict(state_counts),
         'room_routes':route_rows,'benchmark_score_allowed':False,
         'limitations':['Room footprints use previously extracted bounding rectangles; complex room boundaries may be approximated.',
                        'Wall/column/furniture mesh extraction is checked only where represented in IFC.',
                        'Clear local paths do not certify door operability or pedestrian permissions.',
                        'Door portal projection and floor elevation require independent verification.',
                        'A nominal 0–2m obstacle mesh filter is not full 3D wheelchair or luggage clearance validation.',
                        'No journey-time, queue or corridor-throughput benchmark scoring is authorized.']}

def make_graph_and_routes(report,geom,doors):
 """Sidecar for an obstacle-aware waypoint graph; crossings remain PROVISIONAL."""
 nodes={};edges=[]
 for s in geom['spaces']:
  n='ANCHOR_'+s['space_id'];nodes[n]={'id':n,'space_id':s['space_id'],'xy_m':s['centroid_m'],'type':'SPACE_ANCHOR'}
 for d in doors['connections']:
  for c in d['space_candidates']:
   sid=c['space_id'];n=f"DOOR_{d['door_ifc_id']}_{sid}"
   nodes[n]={'id':n,'space_id':sid,'xy_m':d['door_origin_m'][:2],'type':'DOOR_SIDE_PROXY'}
  a,b=[f"DOOR_{d['door_ifc_id']}_{c['space_id']}" for c in d['space_candidates']]
  # Wall thickness proxy; not a validated passage length.
  edges.append({'id':f"CROSS_{d['door_ifc_id']}",'from':a,'to':b,
                'length_m':round(math.dist(nodes[a]['xy_m'],nodes[b]['xy_m']),3),
                'type':'DOOR_CROSSING','status':'UNVERIFIED_DOOR_PASSABILITY',
                'score_eligible':False})
 for r in report['room_routes']:
  if r['status']!='CLEAR_AGAINST_MODELED_PLAN_OBSTACLES':continue
  sid=r['space_id'];dn=lambda k: 'ANCHOR_'+sid if k=='anchor' else f'DOOR_{k}_{sid}'
  edges.append({'id':f"LOCAL_{sid}_{r['from_point']}_{r['to_point']}",
                'from':dn(r['from_point']),'to':dn(r['to_point']),
                'length_m':r['interior_length_m'],'type':'ROOM_INTERIOR_OBSTACLE_AWARE',
                'status':'CLEAR_AGAINST_MODELED_PLAN_OBSTACLES','polyline_xy_m':r['polyline_xy_m'],
                'score_eligible':False})
 return {'graph_type':'OBSTACLE_AWARE_WAYPOINT_NETWORK_WITH_UNVERIFIED_DOOR_CROSSINGS',
         'nodes':list(nodes.values()),'edges':edges,'score_eligible':False,
         'note':'Room interior segments checked against available IFC obstruction meshes; door traversability remains unverified.'}

def main():
 p=argparse.ArgumentParser();p.add_argument('--ifc',type=Path,default=ROOT/'data/inputs/departure_test.ifc');p.add_argument('--geometry',type=Path,default=ROOT/'reports/geometry_diagnostics.json');p.add_argument('--doors',type=Path,default=ROOT/'reports/door_space_connections.json');p.add_argument('--out',type=Path,default=ROOT/'outputs/step3d2');p.add_argument('--clearance',type=float,default=0.25);args=p.parse_args()
 if args.clearance<=0:raise ValueError('Clearance must be positive')
 geo=load(args.geometry);doors=load(args.doors)
 sha=hashlib.sha256(args.ifc.read_bytes()).hexdigest()
 if geo['sha256']!=sha:raise ValueError('IFC has changed; old space footprints are not reusable')
 obs,failures,examined=extract_mesh_obstacles(args.ifc)
 report=compute(geo,doors,obs,failures,examined,args.clearance)
 report['ifc_sha256']=sha
 report['status']='EXTRACTION_INCOMPLETE' if failures else report['status']
 save(args.out/'walkable_geometry_report.json',report)
 save(args.out/'obstacle_aware_waypoint_graph.json',make_graph_and_routes(report,geo,doors))
 print(json.dumps({k:v for k,v in report.items() if k not in ('room_routes','limitations','obstacle_extraction_failures')},indent=2))
 if failures:print('WARNING:',len(failures),'IFC obstacle meshes could not be processed')
 print('Saved:',args.out/'walkable_geometry_report.json')

if __name__=='__main__':
 try:main()
 except Exception as ex:
  print('STEP 3D.2 FAILED:',type(ex).__name__,str(ex),file=sys.stderr)
  traceback.print_exc();sys.exit(1)
