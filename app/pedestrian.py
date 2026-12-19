"""Geometry-constrained, door-portal pedestrian graph (2D design-stage pilot).

Shapely verifies each segment against the *exported room floor polygons*.
TopologicPy's IFC access graph is extracted separately by the importer for
connectivity cross-check; the checkpoint-state Dijkstra search lives here.
This does NOT certify walls, furniture, access permissions, or accessibility.
"""
import heapq
import math
from collections import defaultdict
from .geometry_v095 import shape, polygons, encode, EXCLUDED
from .engine import processing_stage, has_stage_roles, stage_match, stage_transition_allowed, stage_cost_advance

SPEED_MPS = 1.1

def path_length(points):
    return sum(math.dist(a,b) for a,b in zip(points,points[1:]))

def build_routes(spaces, connections, walking_speed_mps=SPEED_MPS, wall_blockers=None, strict_walls=False, wall_evidence_complete=False, stages=None, route_first=False):
    from shapely.geometry import Polygon, Point, LineString
    from shapely.ops import nearest_points
    ids={s['id']:s for s in spaces}
    wall_blockers=wall_blockers or []
    # These are actual horizontal IFC wall-solid slices, including openings
    # where those holes are present in exported wall body geometry.
    from shapely.ops import unary_union
    blockers=unary_union(wall_blockers) if wall_blockers else None
    has_wall_evidence=bool(wall_blockers) and wall_evidence_complete
    blocker_buffer=blockers.buffer(.005) if blockers is not None else None
    def walkable_segment(p,q,polygon=None):
        segment=LineString([p[:2],q[:2]])
        if polygon is not None and not polygon.buffer(.015).covers(segment):return False
        if blockers is not None and not blockers.is_empty:
            # Small numerical tolerance, NOT an accessibility clearance.
            if blocker_buffer.intersects(segment):return False
        return True
    valid={}; errors=[]
    for s in spaces:
        if s['type'] in EXCLUDED:continue
        if not s.get('polygon') or len(s['polygon'])<3:
            errors.append(f"{s['name']}: no floor polygon")
            continue
        poly=shape(s)
        if not poly.is_valid:poly=poly.buffer(0)
        if poly.is_empty or poly.geom_type not in ('Polygon','MultiPolygon'):
            errors.append(f"{s['name']}: invalid polygon")
            continue
        valid[s['id']]=poly
    if not valid:return [], {'status':'UNVERIFIED','reason':'No reliable IFC room-floor polygons were extracted','issues':errors}

    nodes={}; adj=defaultdict(list); byspace=defaultdict(list); crossings=[];verified_portals=[]
    forbidden=unary_union([shape(s) for s in spaces if s['type'] in EXCLUDED and s.get('polygon')])
    allowed_floor=unary_union(list(valid.values())).difference(forbidden)
    def add_node(key,xy,room):
        nodes[key]=(float(xy[0]),float(xy[1]),room)
        byspace[room].append(key)
    def add_edge(a,b,portal=False):
        if a==b:return False
        p,q=nodes[a],nodes[b]
        if not walkable_segment(p,q):return False
        if not forbidden.is_empty and forbidden.intersection(LineString([p[:2],q[:2]])).length>1e-5:return False
        if portal and ids[p[2]].get('floor_z_m') is not None and ids[q[2]].get('floor_z_m') is not None and abs(ids[p[2]]['floor_z_m']-ids[q[2]]['floor_z_m'])>.35:return False
        cost=max(1e-6,math.hypot(p[0]-q[0],p[1]-q[1]))
        adj[a].append((b,cost));adj[b].append((a,cost))
        return True
    def inside_point(poly, point):
        # Move from a doorway to a position inside the space; use the actual
        # floor polygon rather than bounding rectangles.
        # IMPORTANT: a long irregular room may have its representative point
        # on a completely different wing of the polygon. A vector toward that
        # point can leave the polygon at the door (observed in AIRPORT_O1:
        # PASS-01 / PIER-01). Find a *local* interior point instead.
        xy=(float(point[0]),float(point[1]))
        local=Point(xy)
        inner=poly.buffer(-.025)
        if not inner.is_empty and inner.covers(local):
            return xy
        for radius in (.3,.5,.8,1.2,2.0):
            nearby=[]
            for i in range(32):
                theta=2*math.pi*i/32
                x=xy[0]+radius*math.cos(theta)
                y=xy[1]+radius*math.sin(theta)
                candidate=Point(x,y)
                if inner.covers(candidate):
                    # Prefer the most comfortably interior direction at the
                    # first available local radius. Do not jump across wings.
                    nearby.append((candidate.distance(poly.boundary),x,y))
            if nearby:
                _,x,y=max(nearby)
                return (x,y)
        # Fallback is used only when the geometry is too narrow for local
        # sampling; the collision validator can still reject invalid portals.
        nearest=nearest_points(local,inner if not inner.is_empty else poly)[1]
        return (nearest.x,nearest.y)

    for s in spaces:
        sid=s['id'];poly=valid.get(sid)
        if poly is None:continue
        anchor=poly.centroid if poly.contains(poly.centroid) else poly.representative_point()
        if blockers is not None and (blocker_buffer.covers(anchor) or not poly.contains(anchor)):
            clear=poly.difference(blockers.buffer(.025))
            if not clear.is_empty:anchor=clear.representative_point()
        add_node(('anchor',sid),(anchor.x,anchor.y),sid)
    free={sid:p.difference(blockers.buffer(.006)) if blockers is not None else p for sid,p in valid.items()}
    # Door crossing must reference a physical extracted IfcDoor and two rooms.
    for e in connections:
        a,b=e['a'],e['b']
        if a not in valid or b not in valid:continue
        # Room graph deduplicates parallel doors; pedestrian graph must not.
        is_open=e.get('method')=='OPEN_PLAN_GEOMETRY_PROXY'
        if is_open:
            # The shared open boundary is not a mandatory door waypoint.
            # Direct anchor-to-anchor segments must stay inside the combined
            # co-planar room footprints and avoid all wall slices.
            aa,bb=('anchor',a),('anchor',b)
            union=valid[a].buffer(.025).union(valid[b].buffer(.025)).buffer(.05)
            if walkable_segment(nodes[aa],nodes[bb],union) and add_edge(aa,bb,portal=True):
                if math.dist(nodes[aa][:2],nodes[bb][:2])<=4:verified_portals.append({'a':a,'b':b,'points':[list(nodes[aa][:2]),list(nodes[bb][:2])],'kind':'open'})
        portals=[(e['id'],e.get('door_xy'))]
        for evidence in e.get('evidence',[]):
            point=evidence.get('door_xy') or evidence.get('sample_xy_m')
            if point and all(point!=p for _,p in portals):
                portals.append((e['id']+'_'+str(len(portals)),point))
        for portal_id,point in portals:
            if not point:
                errors.append(f"Portal {portal_id}: no opening point")
                continue
            ka=('door',portal_id,a);kb=('door',portal_id,b)
            # Try paired interior points near the actual opening, rather than
            # selecting unrelated deepest points on either side of the wall.
            if free[a].is_empty or free[b].is_empty:
                errors.append(f"Portal {portal_id}: no free-space endpoint");continue
            pa,pb=inside_point(free[a],point),inside_point(free[b],point)
            # An inferred open passage already has an approved crossing: reuse it.
            if e.get('method')=='OPEN_PLAN_GEOMETRY_PROXY':
                crossing=next((z.get('crossing_xy_m') for z in e.get('evidence',[]) if z.get('crossing_xy_m') and z.get('sample_xy_m')==point),None)
                if crossing:
                    for x,y in (crossing,list(reversed(crossing))):
                        if valid[a].buffer(.025).covers(Point(x)) and valid[b].buffer(.025).covers(Point(y)) and walkable_segment(x,y):pa,pb=x,y;break
            def portal_clear(x,y):
                line=LineString([x,y]);return line.length<=4 and walkable_segment(x,y) and forbidden.intersection(line).length<1e-5 and line.difference(allowed_floor.buffer(.02)).length <= (0.12 if is_open else 1.0)
            if not portal_clear(pa,pb):
                def samples(poly):
                    inner=poly.buffer(-.025);out=[]
                    for radius in (.04,.08,.15,.3,.5,.8,1.2,1.6):
                        for i in range(32):
                            t=2*math.pi*i/32
                            xy=(point[0]+radius*math.cos(t),point[1]+radius*math.sin(t))
                            if inner.covers(Point(xy)) and (blocker_buffer is None or not blocker_buffer.covers(Point(xy))):out.append(xy)
                        if len(out)>=24:break
                    return out[:64]
                pairs=sorted(((math.dist(x,y),x,y) for x in samples(free[a]) for y in samples(free[b])),key=lambda x:x[0])
                alternative=next(((x,y) for _,x,y in pairs if portal_clear(x,y)),None)
                if alternative:pa,pb=alternative
            add_node(ka,pa,a);add_node(kb,pb,b)
            if portal_clear(pa,pb) and add_edge(ka,kb,portal=True):
                crossings.append(portal_id);verified_portals.append({'a':a,'b':b,'points':[list(pa),list(pb)],'kind':'open' if is_open else 'door'})
            else:errors.append(f"Door {portal_id}: portal line intersects wall or solid geometry")

    # Visibility corners are perturbed just inside boundaries so paths are
    # contained in the actual floor-space polygon. Additional holes are kept.
    for sid,poly in valid.items():
        pts=[]
        for ring in [r for piece in polygons(poly) for r in [piece.exterior,*piece.interiors]]:
            coords=list(ring.coords)[:-1]
            if len(coords)>160:
                # Simplification is only for candidate vertices; every edge
                # is still checked against the original polygon and wall slices.
                simplified=LineString(ring.coords).simplify(.05,preserve_topology=True)
                coords=list(simplified.coords)[:-1]
                if len(coords)>160:coords=coords[::math.ceil(len(coords)/160)]
            pts.extend(coords)
        # Add obstacle corners from the room's actual free-space boundary.
        if blockers is not None and blockers.intersects(poly):
            clear=poly.difference(blockers.buffer(.025))
            pieces=[clear] if clear.geom_type=='Polygon' else [g for g in getattr(clear,'geoms',[]) if g.geom_type=='Polygon']
            for piece in pieces:
                for ring in [piece.exterior,*piece.interiors]:
                    coords=list(LineString(ring.coords).simplify(.05).coords)[:-1]
                    pts.extend(coords[::max(1,math.ceil(len(coords)/160))])
        for i,(x,y) in enumerate(pts):
            # A global representative point is NOT a safe inset direction
            # for re-entrant corners in irregular terminal spaces.
            inset=poly.buffer(-.012)
            for radius in (.075,.15,.25):
                local=[]
                for j in range(32):
                    angle=2*math.pi*j/32
                    p=Point(x+radius*math.cos(angle),y+radius*math.sin(angle))
                    if inset.covers(p) and (blockers is None or not blocker_buffer.covers(p)):local.append((p.distance(poly.boundary),p.x,p.y))
                if local:
                    _,px,py=max(local)
                    add_node(('corner',sid,i),(px,py),sid)
                    break
        # Seed every clear component, including narrow gate pockets.
        for i,piece in enumerate(polygons(free[sid])):
            q=piece.representative_point()
            if not any(piece.covers(Point(nodes[k][:2])) for k in byspace[sid]):
                add_node(('component',sid,i),(q.x,q.y),sid)
        lst=byspace[sid]
        safe=poly.buffer(.025)
        # Each edge has geometric evidence: it is wholly inside its room.
        for i,a in enumerate(lst):
            p=nodes[a]
            for b in lst[i+1:]:
                q=nodes[b]
                if walkable_segment(p,q,safe):
                    add_edge(a,b)

    # Optional TopologicPy graph creation for the pedestrian graph; failure
    # does not change the verified geometry-based search results.
    topo={'status':'NOT_TESTED'}
    try:
        from topologicpy.TGraph import TGraph
        index={k:i for i,k in enumerate(nodes)}
        vs=[{'id':str(i),'x':p[0],'y':p[1],'z':0.,'dictionary':{'space_id':str(p[2])}} for i,p in enumerate(nodes.values())]
        es=[];seen=set()
        for a,neighbors in adj.items():
            for b,w in neighbors:
                edge=tuple(sorted((index[a],index[b])))
                if edge not in seen:
                    seen.add(edge);es.append({'src':edge[0],'dst':edge[1],'dictionary':{'length_m':w}})
        graph=TGraph.ByVerticesEdges(vertices=vs,edges=es,directed=False,allowSelfLoops=False,allowParallelEdges=False)
        topo={'status':'CREATED' if graph is not None else 'UNAVAILABLE','vertices':len(vs),'edges':len(es)}
    except Exception as ex:topo={'status':'UNAVAILABLE','reason':str(ex)[:120]}

    typemap=defaultdict(list)
    for s in spaces:typemap[processing_stage(s['type'])].append(s)
    if not typemap['entrance'] or not typemap['gate']:
        return [], {'status':'UNVERIFIED','reason':'Entrance or gate classification missing','issues':errors,'topologicpy':topo}
    stages=tuple(stages or ('checkin','security','passport'))
    strict_roles=has_stage_roles(spaces,stages)
    search_stages=() if route_first else stages
    missing=[typ for typ in stages if not typemap[typ]]
    if strict_roles:missing=[f'{typ}:{k}' for k,typ in enumerate(stages) if not any(stage_match(x,stages,k,strict=True) for x in spaces)]
    journeys=[]
    # One staged Dijkstra per entrance yields routes to every gate without
    # repeating the expensive pedestrian-graph construction fifty times.
    for entrance in typemap['entrance']:
        start=entrance['id'];st=('anchor',start)
        initial=(st,0,'');dist={initial:(0.,)};prev={};ties=defaultdict(list);queue=[((0.,),0,initial)];seq=0
        if st in nodes and (route_first or not missing):
            while queue:
                cost,_,state=heapq.heappop(queue)
                u,k,first_security=state
                if cost!=dist.get(state):continue
                room=nodes[u][2];room_type=processing_stage(ids[room]['type'])
                if room_type=='gate' and u==('anchor',room):continue
                if u==('anchor',room) and stage_match(ids[room],search_stages,k,first_security,strict_roles):
                    key=(u,k+1,first_security or (room if room_type=='security' else ''))
                    newcost=stage_cost_advance(cost,k,strict_roles)
                    if key not in dist or newcost<dist[key]:
                        dist[key]=newcost;prev[key]=state;ties[key]=[state];seq+=1;heapq.heappush(queue,(newcost,seq,key))
                    elif abs(newcost[-1]-dist[key][-1])<1e-7 and state not in ties[key]:ties[key].append(state)
                    continue
                for v,w in adj[u]:
                    sid=nodes[v][2];vtype=processing_stage(ids[sid]['type'])
                    if not stage_transition_allowed(ids[room],ids[sid],search_stages,k,first_security,strict_roles and not route_first):continue
                    if room!=sid and not route_first and stage_match(ids[room],search_stages,k,first_security,strict_roles):continue
                    if room!=sid and not route_first and vtype in ('checkin','security','passport') and not stage_match(ids[sid],search_stages,k,first_security,strict_roles):continue
                    key=(v,k,first_security);nd=cost[:-1]+(cost[-1]+w,)
                    if key not in dist or nd[-1]<dist[key][-1]-1e-7:
                        dist[key]=nd;prev[key]=state;ties[key]=[state];seq+=1;heapq.heappush(queue,(nd,seq,key))
                    elif abs(nd[-1]-dist[key][-1])<1e-7 and state not in ties[key]:ties[key].append(state)
        for gate in typemap['gate']:
            dest=gate['id'];goal=('anchor',dest)
            goals=[(cost,state) for state,cost in dist.items() if state[0]==goal and state[1]==len(search_stages)]
            selected=min(goals) if goals else None;path=[];states=[]
            if selected:
                cursor=selected[1];states=[cursor]
                while cursor in prev:
                    cursor=prev[cursor];states.append(cursor)
                states.reverse();path=[state[0] for state in states]
            # Preserve each room transition and each required checkpoint anchor.
            # Within one room, remove sampled corners whenever the shortcut is
            # covered by its polygon and wall-clear. Never smooth through a wall.
            if path:
                compact=[];i=0
                while i<len(path):
                    end=i
                    while end+1<len(path) and nodes[path[end+1]][2]==nodes[path[i]][2]:end+=1
                    cursor=i;compact.append(path[cursor])
                    while cursor<end:
                        mandatory=next((t for t in range(cursor+1,end+1) if path[t][0]=='anchor'),end)
                        target=mandatory
                        while target>cursor+1 and not walkable_segment(nodes[path[cursor]],nodes[path[target]],valid[nodes[path[cursor]][2]]):target-=1
                        compact.append(path[target]);cursor=target
                    i=end+1
                path=compact
            xy=[];rooms=[]
            for key in path:
                x,y,sid=nodes[key]
                if not xy or math.dist((x,y),xy[-1])>1e-6:xy.append([round(x,3),round(y,3)])
                if not rooms or rooms[-1]!=sid:rooms.append(sid)
            checkpoint_ids=[nodes[states[i][0]][2] for i in range(1,len(states)) if states[i][1]>states[i-1][1]]
            if route_first:
                from .engine import evaluate_route_checkpoints
                checkpoint_info=evaluate_route_checkpoints(rooms,spaces,stages)
                checkpoint_ids=checkpoint_info['checkpoint_ids']
            else:
                checkpoint_info={'checkpoint_valid':len(checkpoint_ids)==len(stages),'missing_checkpoint_stages':list(stages[len(checkpoint_ids):])}
                if strict_roles:
                    from .engine import evaluate_route_checkpoints
                    checked=evaluate_route_checkpoints(rooms,spaces,stages)
                    checkpoint_info['checkpoint_valid']=checkpoint_info['checkpoint_valid'] and checked['checkpoint_valid'] and checked['checkpoint_ids']==checkpoint_ids
            success=bool(path) and (route_first or checkpoint_info['checkpoint_valid'])
            measured=path_length(xy) if xy and success else None
            waypoints=[('anchor',sid) for sid in [start,*checkpoint_ids,dest] if sid]
            legs=[]
            if success and (not route_first or checkpoint_info['checkpoint_valid']):
                indices=[];cursor=0
                for wp in waypoints:
                    ix=next((i for i in range(cursor,len(path)) if path[i]==wp),None)
                    indices.append(ix)
                    if ix is not None:cursor=ix
                for k in range(len(indices)-1):
                    i1,i2=indices[k:k+2]
                    if i1 is None or i2 is None or i2<i1:continue
                    vertices=[]
                    for key in path[i1:i2+1]:
                        point=[round(nodes[key][0],3),round(nodes[key][1],3)]
                        if not vertices or point!=vertices[-1]:vertices.append(point)
                    legs.append({'from_space':ids[waypoints[k][1]]['name'],
                                 'to_space':ids[waypoints[k+1][1]]['name'],
                                 'length_m':round(path_length(vertices),2),
                                 'polyline_xy_m':vertices})
            verified=success and (not strict_walls or has_wall_evidence)
            alternatives=[];truncated=False
            if verified and not route_first:
                # Enumerate a bounded number of equal-cost paths in the staged predecessor DAG.
                # All lengths checked by the same physical graph, never fabricated alternatives.
                stack=[(g,[g]) for c,g in goals if abs(c[-1]-selected[0][-1])<1e-7]
                seen_paths=set();limit=32;visits=0
                while stack and len(alternatives)<limit and visits<100000:
                    u,rev=stack.pop();visits+=1
                    if u==initial:
                        seqstates=list(reversed(rev));coords=[];rids=[];cps=[]
                        for i,stt in enumerate(seqstates):
                            p=nodes[stt[0]];xy0=[round(p[0],3),round(p[1],3)]
                            if not coords or coords[-1]!=xy0:coords.append(xy0)
                            if not rids or rids[-1]!=p[2]:rids.append(p[2])
                            if i and stt[1]>seqstates[i-1][1]:cps.append(p[2])
                        key=(tuple(LineString(coords).simplify(1e-6).coords),tuple(cps)) if len(coords)>1 else (tuple(map(tuple,coords)),tuple(cps))
                        if key not in seen_paths:
                            seen_paths.add(key)
                            altlegs=[];stops=[0]+[i for i in range(1,len(seqstates)) if seqstates[i][1]>seqstates[i-1][1]]+[len(seqstates)-1]
                            for u0,u1 in zip(stops,stops[1:]):
                                leg=[]
                                for st0 in seqstates[u0:u1+1]:
                                    q0=[round(q,3) for q in nodes[st0[0]][:2]]
                                    if not leg or leg[-1]!=q0:leg.append(q0)
                                altlegs.append({'from_space':ids[nodes[seqstates[u0][0]][2]]['name'],'to_space':ids[nodes[seqstates[u1][0]][2]]['name'],'length_m':round(path_length(leg),2),'polyline_xy_m':leg})
                            alternatives.append({'polyline':coords,'path':rids,'checkpoint_ids':cps,'route_leg_details':altlegs,'distance_m':round(path_length(coords),2)})
                    else:
                        for parent in ties.get(u,[]):
                            if parent not in rev:stack.append((parent,rev+[parent]))
                truncated=bool(stack)
            reached_stage=max((k for (u,k,f) in dist),default=0)
            failure_detail= ('Next required stage: '+str(stages[reached_stage]) if reached_stage<len(stages) else 'All stages reachable; selected gate connection failed') if not success else ('Incomplete IFC wall-slice evidence' if not verified else None)
            journeys.append({'id':'departure_'+entrance['name'].lower().replace(' ','_')+'__'+gate['name'].lower().replace(' ','_'),
                             'name':entrance['name']+' → '+gate['name'],
                             'origin_id':start,'destination_id':dest,
                             'path':rooms if verified else [],
                             'distance_m':round(measured,2) if verified else None,
                             'time_min':round(measured/walking_speed_mps/60,2) if verified else None,
                             'walking_speed_mps':walking_speed_mps,
                             'checkpoints':[ids[r]['name'] for r in checkpoint_ids if r],
                             'checkpoint_stages':list(stages),'checkpoint_ids':checkpoint_ids,
                             'checkpoint_valid':checkpoint_info['checkpoint_valid'] if verified else False,
                             'failure_detail':failure_detail,'equal_shortest_paths':alternatives,'equal_paths_truncated':truncated,
                             'missing_checkpoint_stages':checkpoint_info['missing_checkpoint_stages'],
                             'status':('PASS' if checkpoint_info['checkpoint_valid'] else 'WARNING') if verified else ('WARNING' if strict_walls else 'FAIL'),
                             'explanation':(('Shortest wall-checked walkable route; checkpoint sequence '+('PASS' if checkpoint_info['checkpoint_valid'] else 'INCOMPLETE')+'; permissions and clear widths remain unverified.') if route_first else 'Minimum total-distance wall-checked route through ordered checkpoints; operating permissions and clear widths still unverified.') if verified else ('Required checkpoint type missing: '+', '.join(missing) if missing else 'No complete geometry-verified route through ordered checkpoints. '+str(failure_detail)+'. No distance substituted.'),
                             'route_polyline_xy_m':xy if verified else [],
                             'route_leg_details':legs if verified else [],
                             'distance_method':'IFC_WALL_SLICE_POLYGON_PORTAL' if verified and strict_walls else 'POLYGON_PORTAL_VISIBILITY_PATH' if verified else 'NOT_VERIFIED',
                             'origin_anchor_edges':len(adj.get(st,[])),'destination_anchor_edges':len(adj.get(goal,[])),
                             'geometry_status':'WALL_SLICE_COLLISION_CHECKED_PORTAL_ASSUMED' if verified and strict_walls else 'ROOM_POLYGON_ONLY' if verified else 'NOT_VERIFIED'})
    gate_diagnostics=[]
    for gate in typemap['gate']:
        sid=gate['id'];incident=[e for e in connections if sid in (e['a'],e['b'])]
        gate_diagnostics.append({'gate':gate['name'],'space_id':sid,'anchor_xy_m':list(nodes[('anchor',sid)][:2]) if ('anchor',sid) in nodes else None,'anchor_edges':len(adj.get(('anchor',sid),[])),'incident_connections':[{'id':e['id'],'other_space':ids[e['b'] if e['a']==sid else e['a']]['name'],'method':e.get('method'),'accepted_portal_count':sum(1 for c in crossings if c==e['id'] or c.startswith(e['id']+'_'))} for e in incident],'measured_routes':sum(j['destination_id']==sid and j['distance_m'] is not None for j in journeys)})
    # Reachability is physical graph traversal, not a room-centroid proxy.
    seen=set();todo=[('anchor',s['id']) for s in typemap['entrance'] if ('anchor',s['id']) in nodes]
    while todo:
        u=todo.pop()
        if u in seen:continue
        seen.add(u);todo.extend(v for v,_ in adj[u] if v not in seen)
    reach={s['id']:('excluded' if s['type'] in EXCLUDED else 'unverified' if not has_wall_evidence or ('anchor',s['id']) not in nodes else 'reachable' if ('anchor',s['id']) in seen else 'unreachable') for s in spaces}
    reachable_floor={}
    if has_wall_evidence:
        for sid,poly in valid.items():
            domain=poly.difference(forbidden)
            if blockers is not None:domain=domain.difference(blockers)
            seeds=[Point(*nodes[u][:2]) for u in byspace[sid] if u in seen]
            pieces=[part for part in polygons(domain) if any(part.buffer(.001).covers(p) for p in seeds)]
            if pieces:reachable_floor[sid]=encode(unary_union(pieces))
    anchors={sid:list(nodes['anchor',sid][:2]) for sid in valid if ('anchor',sid) in nodes}
    if strict_walls and not has_wall_evidence:
        errors.append('IFC wall-slice coverage incomplete: route lengths withheld')
    return journeys, {'status':'GENERATED_WITH_LIMITATIONS' if any(x['route_polyline_xy_m'] for x in journeys) else 'UNVERIFIED',
                      'issues':errors,'verified_portals':verified_portals if wall_blockers else [],'geometry_reachability':reach,'reachable_floor_parts':reachable_floor,'anchors_xy_m':anchors,'gate_diagnostics':gate_diagnostics,'topologicpy':topo,'graph_nodes':len(nodes),'physical_portals':len(crossings),
                      'wall_evidence_complete':has_wall_evidence,'wall_blocker_count':len(wall_blockers),'rejected_portals':len([x for x in errors if 'portal line intersects' in x]),'limitations':['Wall horizontal slices are sampled at one standing height, not a complete 3D or accessibility validation; IFC openings and door clear widths still require review.','Checkpoint service anchors use representative interior positions until specific service locations are provided.']}
