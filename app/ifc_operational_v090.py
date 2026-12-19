"""Conservative geometry enrichment for the v0.9.0 operational model."""
import math,re
from shapely.geometry import Polygon,Point,LineString
from shapely.ops import unary_union
from .benchmark_v2 import kind
from .visibility import polygon_data

def enrich(model,spaces,settings,blockers,wall_complete,journeys):
 import ifcopenshell.geom
 import ifcopenshell.util.element as util
 from .geometry_v095 import shape as footprint_shape
 rooms={s['id']:footprint_shape(s) for s in spaces};rooms={i:p for i,p in rooms.items() if not p.is_empty}
 byguid={s.get('ifc_guid'):s for s in spaces};objects={};uncertain=False
 # Count explicit seating only; an assembly with unspecified multiple seats remains unknown.
 for entity in model.by_type('IfcSpace'):
  s=byguid.get(entity.GlobalId)
  if not s:continue
  try:
   ps=util.get_psets(entity);vals={re.sub('[^a-z0-9]','',k.lower()):v for d in ps.values() for k,v in d.items()}
   for k in ('clearcirculationwidth','clearwidthm','clearwidth'):
    v=vals.get(k)
    if isinstance(v,(int,float)) and v>0:s['clear_width_m']=v;break
   for k in ('designatedqueueaream2','queueaream2','netqueuearea'):
    v=vals.get(k)
    if isinstance(v,(int,float)) and v>=0:s['queue_area_m2']=v;break
   for k in ('seatcount','numberofseats','seatingcapacity'):
    v=vals.get(k)
    if isinstance(v,(int,float)) and v>=0 and int(v)==v:s['seat_quantity']=int(v);s['seat_source']='IFC explicit seating quantity';break
   v=vals.get('netusablepassengerarea')
   if isinstance(v,(int,float)) and v>=0:s['net_usable_area_m2']=v;s['area_source']='Explicit IFC net usable passenger area property'
  except Exception:pass
 for cls in ('IfcFurniture','IfcFurnishingElement','IfcFlowTerminal','IfcBuildingElementProxy'):
  for ent in model.by_type(cls):objects[ent.GlobalId]=ent
 deductions={i:[] for i in rooms};seating={};furniture_counts={};unknown_rooms=set();found=0
 for guid,ent in objects.items():
  label=' '.join(str(getattr(ent,k,'') or '').lower() for k in ('Name','ObjectType','Description'))
  seat=bool(re.search(r'\b(chair|seat|seating|bench|sofa)\b',label));multi=bool(re.search(r'\b(bench|sofa|row|seating|bank|assembly)\b',label))
  fixed=bool(re.search(r'\b(counter|desk|scanner|screening|equipment|cabinet|partition|kiosk|furniture)\b',label)) or ent.is_a('IfcFurniture') or ent.is_a('IfcFurnishingElement')
  if not seat and not fixed:continue
  if any(getattr(getattr(r,'RelatingObject',None),'GlobalId',None) in objects for r in getattr(ent,'Decomposes',()) or ()):continue
  try:
   geo=ifcopenshell.geom.create_shape(settings,ent).geometry;v=list(geo.verts);faces=list(geo.faces)
   triangles=[]
   for k in range(0,len(faces),3):
    p=Polygon([(v[3*faces[j]],v[3*faces[j]+1]) for j in (k,k+1,k+2)])
    if p.is_valid and p.area>1e-7:triangles.append(p)
   shape=unary_union(triangles);z=min(v[2::3]);found+=1
   for s in spaces:
    sid=s['id'];room=rooms.get(sid)
    if room is None or s.get('floor_z_m') is None or abs(s['floor_z_m']-z)>1.5:continue
    part=room.intersection(shape)
    if part.area<.01:continue
    furniture_counts[sid]=furniture_counts.get(sid,0)+1
    if seat and kind(s)=='holdroom':
     if multi:unknown_rooms.add(sid)
     else:seating[sid]=seating.get(sid,0)+1
    else:deductions[sid].append(part)
  except Exception:uncertain=True
 # Measured footprint minus union of actually modeled obstructions; if furniture is
 # not represented in this facility use 75% instead of claiming full usable area.
 for s in spaces:
  sid=s['id'];room=rooms.get(sid)
  if room is None:continue
  z=s.get('floor_z_m');on_floor=z is not None and abs(z-(sorted([x['floor_z_m'] for x in spaces if x.get('floor_z_m') is not None])[len([x for x in spaces if x.get('floor_z_m') is not None])//2]))<.5
  obs=unary_union(deductions[sid]+(blockers if on_floor else []));domain=room.difference(obs)
  if s.get('net_usable_area_m2') is None and wall_complete and on_floor and furniture_counts.get(sid,0) and not uncertain:
   s['net_usable_area_m2']=round(domain.area,3);s['area_source']='IFC modeled footprint minus obstruction union; seating included for holdrooms (provisional model completeness)'
  if 'seat_quantity' not in s and sid in seating and sid not in unknown_rooms and not uncertain:s['seat_quantity']=seating[sid];s['seat_source']='Identified single-seat IFC objects; completeness not certified'
  # Local perpendicular clearance samples along wall-checked route segments.
  # Sampled minimum width, not a certified door clear width.
  if kind(s) not in ('circulation','presecurity','postsecurity','pier','hall') or not on_floor or not wall_complete or 'clear_width_m' in s:continue
  widths=[]
  for r in journeys:
   if sid not in r.get('path',[]):continue
   pts=r.get('route_polyline_xy_m',[])
   for a,b in zip(pts,pts[1:]):
    ln=LineString([a,b]);length=ln.length
    if length<.3:continue
    vx=(b[0]-a[0])/length;vy=(b[1]-a[1])/length
    for f in (.25,.5,.75):
     p=ln.interpolate(f,normalized=True)
     if not domain.contains(p) or domain.boundary.distance(p)<.05:continue
     x,y=p.x,p.y;section=domain.intersection(LineString([(x-vy*200,y+vx*200),(x+vy*200,y-vx*200)]))
     parts=list(section.geoms) if hasattr(section,'geoms') else [section]
     widths.extend(g.length for g in parts if g.geom_type=='LineString' and g.distance(p)<.01 and g.length>.05)
  if widths:s['clear_width_m']=round(min(widths),3);s['width_source']='Minimum sampled perpendicular IFC route section, model obstructions only'
 return {'recognized_object_geometry':found,'some_geometry_missing':uncertain,'method':'Modeled footprint subtraction, seating count and sampled corridor section; fallback if incomplete'}
