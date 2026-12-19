"""Weighted, wall-clipped 1.5m grid with explicit physical portal connectors."""
from collections import deque, defaultdict
from math import ceil, hypot
from heapq import heappop, heappush
from shapely.geometry import Point, LineString, Polygon
from shapely.ops import unary_union
from shapely.prepared import prep
from shapely.strtree import STRtree
from .geometry_v095 import shape, encode, EXCLUDED, decode_parts
from .visibility import polygon_data
GRID_STEP=1.0 # legacy API default; active UI/server always use 1.5 m
MAX_NODES=30000

def passenger_space(s):return s.get('type') not in EXCLUDED and bool(s.get('polygon'))

def sample_grid(candidate,step=GRID_STEP,max_nodes=MAX_NODES):
    if not 1<=step<=20:raise ValueError('Grid spacing must be between 1 and 20 metres')
    if not 1<=max_nodes<=MAX_NODES:raise ValueError('Invalid grid node limit')
    rooms=[s for s in candidate.get('spaces',[]) if passenger_space(s)]
    if not rooms:return {'status':'NO_GEOMETRY','reason':'No eligible floor polygons','nodes':[]}
    levels=[float(s.get('floor_z_m') or 0) for s in rooms]
    floor=max(levels,key=lambda z:sum(abs(z-q)<.5 for q in levels))
    rooms=[s for s in rooms if abs(float(s.get('floor_z_m') or 0)-floor)<.5]
    shapes=[(s,shape(s)) for s in rooms];shapes=[(s,p) for s,p in shapes if not p.is_empty]
    if not shapes:return {'status':'NO_GEOMETRY','reason':'No valid polygons','nodes':[]}
    vis=(candidate.get('model3d') or {}).get('visibility') or {}
    raw=candidate.get('pedestrian_blocker_parts') if 'pedestrian_blocker_parts' in candidate else candidate.get('pedestrian_blockers_xy_m') or vis.get('opaque_parts') or vis.get('opaque_polygons_xy_m',[])
    obstacles=decode_parts(raw)
    excluded=[shape(s) for s in candidate.get('spaces',[]) if s.get('type') in EXCLUDED and s.get('polygon') and abs(float(s.get('floor_z_m') or 0)-floor)<.5]
    blocked=unary_union(obstacles+excluded);domain=unary_union([p for _,p in shapes]).difference(blocked).buffer(0)
    if domain.is_empty:return {'status':'NO_GEOMETRY','reason':'Obstacle masking removed domain','nodes':[]}
    minx,miny,maxx,maxy=domain.bounds;nx=ceil((maxx-minx)/step)+1;ny=ceil((maxy-miny)/step)+1
    if nx*ny>500000:return {'status':'OVER_LIMIT','reason':'Grid extent exceeds limit','nodes':[]}
    prepared=prep(domain);nodes=[];indexes={};adj=[];edges=[];weights={};room_nodes=defaultdict(list);tree=STRtree([p for _,p in shapes])
    def add(x,y,sid,portal=False):
        i=len(nodes);nodes.append({'x':float(x),'y':float(y),'space_id':sid,'portal':portal});adj.append([]);room_nodes[sid].append(i);return i
    def link(a,b):
        if a==b or (a,b) in weights:return
        w=max(1e-6,hypot(nodes[a]['x']-nodes[b]['x'],nodes[a]['y']-nodes[b]['y']));weights[a,b]=weights[b,a]=w;adj[a].append(b);adj[b].append(a);edges.append((a,b))
    for ix in range(nx):
      for iy in range(ny):
        x=minx+(ix+.5)*step;y=miny+(iy+.5)*step;pt=Point(x,y)
        if not prepared.covers(pt):continue
        matches=tree.query(pt,predicate='covered_by')
        if not len(matches):continue
        if len(nodes)>=max_nodes:return {'status':'OVER_LIMIT','reason':'Grid point limit exceeded','nodes':[]}
        indexes[ix,iy]=add(x,y,shapes[int(min(matches))][0]['id'])
    for (ix,iy),a in indexes.items():
      for ij in ((ix+1,iy),(ix,iy+1)):
        b=indexes.get(ij)
        if b is not None and prepared.covers(LineString([(nodes[a]['x'],nodes[a]['y']),(nodes[b]['x'],nodes[b]['y'])])):link(a,b)
    # Narrow gate/connector rooms can contain no 1.5 m cell centers. Seed
    # each otherwise unsampled free component at an actual interior point.
    from .geometry_v095 import polygons
    for room,poly in shapes:
        sid=room['id']
        for piece in polygons(poly.difference(blocked)):
            if any(piece.covers(Point(nodes[v]['x'],nodes[v]['y'])) for v in room_nodes[sid]):continue
            if len(nodes)>=max_nodes:return {'status':'OVER_LIMIT','reason':'Grid and seed point limit exceeded','nodes':[]}
            q=piece.representative_point();add(q.x,q.y,sid,True)
    # Physically accepted door/open passage endpoints attach to nearby visible
    # cells; the exact opening segment bridges room-boundary gaps only.
    byshape={s['id']:p.difference(blocked) for s,p in shapes};portal_nodes={};unresolved=[]
    for portal in candidate.get('verified_portals',[]):
        a,b=portal['a'],portal['b'];pts=portal.get('points',[])
        if a not in byshape or b not in byshape or len(pts)!=2:continue
        line=LineString(pts)
        if not blocked.is_empty and blocked.intersection(line).length>1e-6:continue
        ends=[]
        for sid,xy in zip((a,b),pts):
            key=(sid,*xy)
            if not byshape[sid].buffer(.015).covers(Point(xy)):break
            if key not in portal_nodes:
                if len(nodes)>=max_nodes:return {'status':'OVER_LIMIT','reason':'Grid and portal point limit exceeded','nodes':[]}
                u=add(*xy,sid,True);portal_nodes[key]=u
                nearby=sorted((hypot(nodes[v]['x']-xy[0],nodes[v]['y']-xy[1]),v) for v in room_nodes[sid] if v!=u)
                # Connect across narrow regions even if the nearest grid cell is distant;
                # every edge stays in the same free space polygon.
                accepted=0
                for d,v in nearby:
                    if d>step*3 and accepted:break
                    if byshape[sid].buffer(.01).covers(LineString([xy,(nodes[v]['x'],nodes[v]['y'])])):
                        link(u,v);accepted+=1
                        if accepted>=4:break
            ends.append(portal_nodes[key])
        if len(ends)==2:link(*ends)
        else:unresolved.append({'a':a,'b':b,'reason':'portal endpoints not in walkable floor'})
    # Connect portal nodes inside narrow rooms that have no ordinary grid cells.
    for sid,ixs in room_nodes.items():
        pp=[v for v in ixs if nodes[v]['portal']]
        for i,a in enumerate(pp):
            for b in pp[i+1:]:
                if byshape[sid].buffer(.01).covers(LineString([(nodes[a]['x'],nodes[a]['y']),(nodes[b]['x'],nodes[b]['y'])])):link(a,b)
    complete=bool((candidate.get('diagnostics') or {}).get('wall_geometry',{}).get('complete',vis.get('complete')))
    return {'status':'OK','nodes':nodes,'adj':adj,'edges':edges,'weights':weights,'step':step,'floor_z_m':floor,'obstacles_available':bool(obstacles),'geometry_complete':complete,'walkable_parts':{sid:encode(p) for sid,p in byshape.items()},'unresolved_portals':unresolved,'missing_grid_spaces':[s.get('name',s['id']) for s,p in shapes if not room_nodes[s['id']]]}

def _components(adj):
    comp=[-1]*len(adj);count=0
    for v in range(len(adj)):
        if comp[v]>=0:continue
        comp[v]=count;q=deque([v])
        while q:
            for w in adj[q.popleft()]:
                if comp[w]<0:comp[w]=count;q.append(w)
        count+=1
    return comp,count

def _brandes_sample(adj,sources,weights=None):
    n=len(adj);score=[0.]*n;weights=weights or {}
    for s in sources:
        dist=[float('inf')]*n;dist[s]=0.;sig=[0.]*n;sig[s]=1.;pred=[[] for _ in adj];stack=[];q=[(0.,s)]
        while q:
            d,v=heappop(q)
            if d>dist[v]+1e-9:continue
            stack.append(v)
            for w in adj[v]:
                nd=d+weights.get((v,w),1.)
                if nd<dist[w]-1e-9:dist[w]=nd;sig[w]=sig[v];pred[w]=[v];heappush(q,(nd,w))
                elif abs(nd-dist[w])<=1e-9:sig[w]+=sig[v];pred[w].append(v)
        dep=[0.]*n
        for w in reversed(stack):
            for v in pred[w]:dep[v]+=sig[v]/sig[w]*(1+dep[w])
            if w!=s:score[w]+=dep[w]
    factor=n/max(1,len(sources))/max(1,(n-1)*(n-2))
    return [min(1.,max(0.,x*factor)) for x in score]

def analyze_grid(candidate,step=GRID_STEP,max_nodes=MAX_NODES,exact=False):
    data=sample_grid(candidate,step,max_nodes)
    if data['status']!='OK':return data
    nodes=data['nodes'];adj=data['adj'];n=len(nodes);comp,count=_components(adj)
    # Exact for small graphs, disclosed deterministic approximation for large terminals.
    sample_count=n if exact or n<=1200 else min(128,n)
    sources=list(range(n)) if sample_count==n else sorted({round(i*(n-1)/(sample_count-1)) for i in range(sample_count)})
    bet=_brandes_sample(adj,sources,data['weights']);sizes=defaultdict(int)
    for i in comp:sizes[i]+=1
    entry_ids={s['id'] for s in candidate['spaces'] if s['type']=='entrance'};entry_comps={comp[i] for i,v in enumerate(nodes) if v['space_id'] in entry_ids};main=max(sizes,key=sizes.get) if sizes else -1
    connected=lambda i:comp[i] in entry_comps if entry_comps else comp[i]==main
    byid={s['id']:s for s in candidate['spaces']};groups=defaultdict(list)
    for i,p in enumerate(nodes):groups[p['space_id']].append(i)
    spaces=[]
    for sid,inds in groups.items():
        good=[i for i in inds if connected(i)];s=byid[sid];spaces.append({'id':sid,'name':s.get('name',sid),'type':s['type'],'nodes':len(inds),'mean_betweenness':sum(bet[i] for i in good)/len(good) if good else None,'max_betweenness':max((bet[i] for i in good),default=None),'disconnected_points':len(inds)-len(good),'components':sorted({comp[i] for i in inds})})
    return {'status':'GEOMETRY_2D' if data['geometry_complete'] else 'PROVISIONAL_2D','method':'WEIGHTED_BRANDES_WITH_VERIFIED_PORTALS','grid_step_m':step,'point_count':n,'edge_count':len(data['edges']),'component_count':count,'component_sizes':dict(sizes),'betweenness_source_count':len(sources),'betweenness_approximate':len(sources)<n,'obstacles_available':data['obstacles_available'],'floor_z_m':data['floor_z_m'],'points':[{**z,'betweenness':bet[i],'component':comp[i],'connected':connected(i),'geometry_verified':data['geometry_complete']} for i,z in enumerate(nodes)],'spaces':spaces,'missing_grid_spaces':data['missing_grid_spaces'],'unresolved_portals':data['unresolved_portals'],'walkable_parts':data['walkable_parts'],'note':'Length-weighted normalized Brandes. Disconnected components are separately identified; incomplete geometry is provisional. Large graphs use deterministic sampled sources.'}

def demand_memberships(candidate,grid):
    """Sparse OD-to-cell dependency, based only on verified ordered paths.

    Cell membership is a spatial projection of navigation paths, not a new
    shortest-path search on a coarser grid. Equal eligible geometric paths
    share OD demand; a cell is counted at most once per path.
    """
    from shapely.geometry import box
    pts=grid.get('points',[]);step=grid.get('grid_step_m',1.5)
    if not pts:return {}
    tree=STRtree([box(p['x']-step/2,p['y']-step/2,p['x']+step/2,p['y']+step/2) for p in pts])
    out={}
    for terminal,routes in [('International',candidate.get('journeys',[])),('Domestic',candidate.get('domestic_journeys',[]))]:
        for r in routes:
            if not r.get('checkpoint_valid') or r.get('distance_method')!='IFC_WALL_SLICE_POLYGON_PORTAL':continue
            alts=r.get('equal_shortest_paths') or [{'polyline':r.get('route_polyline_xy_m',[]),'path':r.get('path',[])}]
            unique={}
            for a in alts:
                if len(a.get('polyline',[]))<2:continue
                ln=LineString(a['polyline']).simplify(1e-6,preserve_topology=True)
                unique[(tuple(ln.coords),tuple(a.get('checkpoint_ids',r.get('checkpoint_ids',[]))))]=(ln,set(a.get('path',[])))
            if not unique:continue
            weights=defaultdict(float);spaces=defaultdict(float)
            for ln,rooms in unique.values():
                f=1/len(unique)
                for i in set(map(int,tree.query(ln,predicate='intersects'))):
                    if pts[i]['space_id'] in rooms and pts[i].get('connected'):weights[i]+=f
                for sid in rooms:spaces[sid]+=f
            rid=r['origin_id']+'__'+r['destination_id']+'__'+terminal
            out[rid]={'points':[[i,w] for i,w in weights.items()],'spaces':dict(spaces),'alternatives':len(unique),'truncated':bool(r.get('equal_paths_truncated'))}
    return out
