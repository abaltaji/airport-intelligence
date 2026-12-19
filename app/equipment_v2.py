"""Conservative service-position recognition. Unknown quantities remain absent."""
import re, math
PATTERNS={'checkin':r'\b(?:check\s*in|ticketing) (?:counter|desk|position)\b','kiosk':r'\b(?:self service|check in|cuss) kiosk\b','bagdrop':r'\bbag(?:gage)? drop (?:counter|desk|position)\b','security':r'\b(?:security|screening) lane\b','passport':r'\b(?:passport|immigration|border control) (?:desk|booth|counter)\b','egate':r'\b(?:e gate|egate|abc gate|automated border gate)\b'}
PROP_KEYS={'checkin':('checkincountercount','numberofcheckincounters','checkincounters','servicepositioncount'),'kiosk':('kioskcount','numberofkiosks','servicepositioncount'),'bagdrop':('bagdropcountercount','numberofbagdropcounters','servicepositioncount'),'security':('screeninglanecount','securitylanecount','numberofscreeninglanes','numberofsecuritylanes','servicepositioncount'),'passport':('passportdeskcount','numberofpassportdesks','passportboothcount','servicepositioncount')}
def role(room):return 'security' if room.get('type')=='security_screening' else room.get('type')
def norm(x):return re.sub(r'[^a-z0-9]+',' ',str(x or '').lower()).strip()
def countval(x):return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x) and x>=0 and int(x)==x

def extract_equipment(model,spaces,geom_settings=None):
 by_guid={s.get('ifc_guid'):s for s in spaces}; seen=set();found=[];unassigned=[]
 try:
  import ifcopenshell.util.element as util
 except ImportError:util=None
 # An explicit quantity property on the actual processing space takes precedence.
 if util:
  for entity in model.by_type('IfcSpace'):
   room=by_guid.get(getattr(entity,'GlobalId',None))
   if not room:continue
   values=[]
   try:
    for ps in util.get_psets(entity).values():
     for key,value in ps.items():
      if norm(key).replace(' ','') in PROP_KEYS.get(role(room),()) and countval(value):values.append(int(value))
   except Exception:pass
   if values and len(set(values))==1:room['equipment_quantity']=values[0];room['equipment_source']='IFC explicit service-position count property'
 # Only full functional positions, not separate scanner / X-ray / belt components.
 for obj in model.by_type('IfcElement'):
  guid=getattr(obj,'GlobalId',None)
  if not guid or guid in seen:continue
  labels=[getattr(obj,k,None) for k in ('Name','ObjectType','Description')]
  if util:
   try:
    typ=util.get_type(obj)
    if typ:labels.extend([getattr(typ,'Name',None),getattr(typ,'ElementType',None)])
   except Exception:pass
  name=' '.join(norm(x) for x in labels if x)
  matches=[k for k,p in PATTERNS.items() if re.search(p,name)]
  if len(matches)!=1:continue
  found.append((obj,guid,matches[0]))
 # Avoid counting a named assembly and its named components twice.
 named={g for _,g,_ in found}
 for obj,guid,typ in found:
  if any(getattr(getattr(rel,'RelatingObject',None),'GlobalId',None) in named for rel in getattr(obj,'Decomposes',()) or ()):continue
  expected='passport' if typ=='egate' else typ; room=None;method='IFC direct space containment'
  for rel in getattr(obj,'ContainedInStructure',()) or ():
   candidate=by_guid.get(getattr(rel.RelatingStructure,'GlobalId',None))
   if candidate and role(candidate)==expected:room=candidate;break
  if room is None and geom_settings is not None:
   # Storey-contained furniture: use unique room polygon coverage and floor elevation.
   try:
    import ifcopenshell.geom
    from shapely.geometry import Point,Polygon
    v=list(ifcopenshell.geom.create_shape(geom_settings,obj).geometry.verts)
    x=(min(v[0::3])+max(v[0::3]))/2;y=(min(v[1::3])+max(v[1::3]))/2;z=min(v[2::3]);point=Point(x,y)
    candidates=[s for s in spaces if role(s)==expected and s.get('polygon') and s.get('floor_z_m') is not None and abs(s['floor_z_m']-z)<1.5 and Polygon(s['polygon']).covers(point)]
    if len(candidates)==1:room=candidates[0];method='IFC geometry, unique space and floor association'
   except Exception:pass
  if not room:unassigned.append(guid);continue
  seen.add(guid);room.setdefault('equipment_by_type',{}).setdefault(typ,[]).append(guid)
  if typ=='egate':room['automated_border_gate_quantity']=len(room['equipment_by_type'][typ]);continue
  if room.get('equipment_source')=='IFC explicit service-position count property':continue
  room['equipment_ids']=room['equipment_by_type'][typ];room['equipment_quantity']=len(room['equipment_ids']);room['equipment_source']=method
 return {'recognized_positions':len(seen),'unassigned_position_guids':unassigned}
