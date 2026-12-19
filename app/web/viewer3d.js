/* Airport Intelligence v0.8.7 — local dependency-free IFC triangulated model viewer.
 * Renders real IFC element meshes extracted by IfcOpenShell, with the exact
 * selected graph/route coordinates. Not a fake model or a 3D certified route.
 */
(function(){
  const JOURNEY_COLOR='#9B8FD6';
  const SHORTEST_COLOR='#F0535B',TIME_COLOR='#F2B01E';
  const palette={wall:'#8293a7',floor:'#48535f',column:'#adb3ba',door:'#5FB3A6',stair:'#9aa5b3'};
  let projectedSpaces=[];
  const geom={yaw:-0.7,elev:0.85,zoom:1,panX:0,panY:0};
  // Screen Y increases downward; negate the projected world Y/Z contribution.
  // This keeps the IFC world-XY handedness consistent with the 2D plan.
  function draw(){
    const canvas=document.getElementById('drawing3d');if(!canvas)return;
    const candidate=window.ai3dCandidate?.();if(!candidate)return;
    const meshData=candidate.model3d;
    if(!meshData?.meshes?.length){canvas.replaceWith(Object.assign(document.createElement('div'),{className:'empty',textContent:'No IFC 3D mesh data is available for this candidate. Reimport the IFC with v0.9.2 to generate its 3D model.'}));return;}
    const mode=window.ai3dAnalysis?.()||'connectivity',j=window.ai3dJourney?.()||{}, view=canvas.getBoundingClientRect();
    const W=Math.max(400,view.width||1024),H=Math.max(350,view.height||550);
    const scaleDpr=Math.min(window.devicePixelRatio||1,2);
    canvas.width=Math.round(W*scaleDpr);canvas.height=Math.round(H*scaleDpr);
    const ctx=canvas.getContext('2d');ctx.setTransform(scaleDpr,0,0,scaleDpr,0,0);
    ctx.fillStyle='#141518';ctx.fillRect(0,0,W,H);
    const pts=[];
    for(const mesh of meshData.meshes){const v=mesh.vertices;for(let i=0;i<v.length;i+=3)pts.push([v[i],v[i+1],v[i+2]])}
    if(!pts.length)return;
    let min=[Infinity,Infinity,Infinity],max=[-Infinity,-Infinity,-Infinity];
    for(const p of pts)for(let k=0;k<3;k++){min[k]=Math.min(min[k],p[k]);max[k]=Math.max(max[k],p[k])}
    const middle=min.map((v,k)=>(v+max[k])/2),extent=Math.max(max[0]-min[0],max[1]-min[1],(max[2]-min[2])*1.3,1);
    const scale=Math.min(W,H)*0.84/extent*geom.zoom;
    const ca=Math.cos(geom.yaw),sa=Math.sin(geom.yaw),se=Math.sin(geom.elev),ce=Math.cos(geom.elev);
    function project(p){const x=p[0]-middle[0],y=p[1]-middle[1],z=p[2]-middle[2];const a=x*ca-y*sa,b=x*sa+y*ca;return {x:W/2+geom.panX+a*scale,y:H/2+geom.panY-(b*se+z*ce)*scale,depth:b*ce-z*se}}
    const tris=[];const muted=mode==='checkpoint'||mode==='shortest'||mode==='time';
    for(const mesh of meshData.meshes){
      const v=mesh.vertices,f=mesh.faces,kind=mesh.kind;
      for(let i=0;i<f.length;i+=3){
        const a=project(v.slice(3*f[i],3*f[i]+3)),b=project(v.slice(3*f[i+1],3*f[i+1]+3)),c=project(v.slice(3*f[i+2],3*f[i+2]+3));
        tris.push({a,b,c,d:(a.depth+b.depth+c.depth)/3,color:palette[kind]||'#8a909a',kind});
      }
    }
    tris.sort((a,b)=>a.d-b.d);
    for(const t of tris){
      ctx.beginPath();ctx.moveTo(t.a.x,t.a.y);ctx.lineTo(t.b.x,t.b.y);ctx.lineTo(t.c.x,t.c.y);ctx.closePath();
      ctx.fillStyle=t.color;
      ctx.globalAlpha=t.kind==='wall'?(muted?.11:.16):t.kind==='floor'?.12:t.kind==='door'?.30:.17;
      ctx.fill();ctx.globalAlpha=t.kind==='floor'?.13:.22;ctx.strokeStyle=t.color;ctx.lineWidth=.45;ctx.stroke();
    }
    ctx.globalAlpha=1;
    const spaces=candidate.spaces||[],smap=new Map(spaces.map(s=>[s.id,s]));
    const zp=space=>Number(space?.floor_z_m??middle[2])+.9;
    const highlightPath=['connectivity','reachability','visibility'].includes(mode)?[]:mode==='checkpoint'?(j.path?.length?j.path:(j.compliant_topological_path||j.topological_path||[])):(j.path?.length?j.path:(j.topological_path||[]));const routeIds=new Set(highlightPath),start=j.origin_id||highlightPath[0],end=j.destination_id;
    const restricted=s=>['restricted','staff','technical','unclassified'].includes(s?.type),amenity=s=>s?.type==='amenity'||s?.type==='lounge';
    const reachable=new Set();const queue=spaces.filter(s=>s.type==='entrance').map(s=>s.id);
    for(const n of queue)reachable.add(n);
    for(let head=0;head<queue.length;head++)for(const e of candidate.connections||[]){const n=e.a===queue[head]?e.b:e.b===queue[head]?e.a:null;if(n&&!restricted(smap.get(n))&&!reachable.has(n)){reachable.add(n);queue.push(n)}}
    function strokeLine(coords,color,width,dash=[]){if(coords.length<2)return;ctx.beginPath();for(let i=0;i<coords.length;i++){const p=project(coords[i]);if(!i)ctx.moveTo(p.x,p.y);else ctx.lineTo(p.x,p.y)}ctx.strokeStyle=color;ctx.lineWidth=width;ctx.setLineDash(dash);ctx.lineJoin='round';ctx.lineCap='round';ctx.stroke();ctx.setLineDash([])}
    // Categorical access overlay: each space is clipped to its IFC footprint.
    // Gradients give an abstract view without implying observed density or congestion.
    if(mode==='reachability'){
      for(const s of spaces){if(restricted(s)||!reachable.has(s.id)||!s.polygon?.length)continue;
        const vertices=s.polygon.map(pt=>project([pt[0],pt[1],Number(s.floor_z_m??middle[2])+.12]));
        if(vertices.length<3)continue;
        ctx.save();ctx.beginPath();vertices.forEach((p,i)=>i?ctx.lineTo(p.x,p.y):ctx.moveTo(p.x,p.y));ctx.closePath();ctx.clip();
        const center=project([s.xy[0],s.xy[1],Number(s.floor_z_m??middle[2])+.12]);
        const radius=Math.max(36,...vertices.map(v=>Math.hypot(v.x-center.x,v.y-center.y)));
        const gradient=ctx.createRadialGradient(center.x,center.y,2,center.x,center.y,radius);
        gradient.addColorStop(0,'rgba(240,83,91,.60)');gradient.addColorStop(.55,'rgba(240,83,91,.29)');gradient.addColorStop(1,'rgba(240,83,91,.10)');
        ctx.fillStyle=gradient;ctx.fillRect(0,0,W,H);
        ctx.restore();
      }
    }
    // The 3D footprint is the same computed eye-height isovist/VGA data
    // shown in 2D. Viewpoint selection is performed in the 2D floor plan.
    if(mode==='visibility'){
      const result=window.ai3dVisibility?.();
      if(['GEOMETRIC_2D','PROVISIONAL_2D'].includes(result?.status)&&window.ai3dVisibilityMode?.()==='isovist'){
        for(const ring of result.visible_polygons_xy_m||[]){if(ring.length<3)continue;
          const projected=ring.map(pt=>project([pt[0],pt[1],Number(candidate.model3d?.visibility?.slice_elevation_m||0)-1.48]));
          ctx.beginPath();projected.forEach((p,i)=>i?ctx.lineTo(p.x,p.y):ctx.moveTo(p.x,p.y));ctx.closePath();
          ctx.fillStyle='rgba(95,179,166,.27)';ctx.fill();ctx.strokeStyle='#5FB3A6';ctx.lineWidth=1.4;ctx.stroke();
        }
        const xy=result.viewpoint_xy_m;if(xy){const pt=project([xy[0],xy[1],Number(candidate.model3d?.visibility?.slice_elevation_m||0)]);ctx.beginPath();ctx.arc(pt.x,pt.y,6,0,Math.PI*2);ctx.fillStyle='#F2B01E';ctx.fill();}
      } else if(['GEOMETRIC_2D','PROVISIONAL_2D'].includes(result?.status)&&window.ai3dVisibilityMode?.()==='vga'){
        const z=Number(candidate.model3d?.visibility?.slice_elevation_m||0)-1.48;
        for(const pt of (result.grid_points?.length?result.grid_points:result.sample_points)||[]){const proj=project([pt.xy_m[0],pt.xy_m[1],z]),r=result.color_range,v=pt.connectivity_ratio;ctx.beginPath();ctx.arc(proj.x,proj.y,2.2,0,Math.PI*2);ctx.fillStyle=v==null?'#65636C':centralityColor(r?.uniform?0.5:r&&r.max>r.min?(v-r.min)/(r.max-r.min):v);ctx.fill()}
      }
    }
    const drawNetwork=(mode==='connectivity'||mode==='reachability'||mode==='checkpoint')&&window.ai3dShowEdges?.()!==false;
    if(drawNetwork){
      const routePairs=new Set(highlightPath.slice(1).map((id,i)=>[id,highlightPath[i]].sort().join('|')));
      for(const edge of candidate.connections||[]){const a=smap.get(edge.a),b=smap.get(edge.b);if(!a?.xy||!b?.xy)continue;
        const emphasized=false;
        strokeLine([[...a.xy,zp(a)],[...b.xy,zp(b)]],emphasized?JOURNEY_COLOR:'#77747b',emphasized?2.8:1.1)}
    }
    if(['shortest','time'].includes(mode)&&!j.route_polyline_xy_m?.length&&(j.topological_path||[]).length>1){
      const vertices=(j.topological_path||[]).map(id=>smap.get(id)).filter(n=>n?.xy).map(n=>[n.xy[0],n.xy[1],zp(n)]);
      strokeLine(vertices,'#b0a7b9',2,[5,7]);
      ctx.fillStyle='#F2B01E';ctx.font='11px Consolas,monospace';
      ctx.fillText('ROOM GRAPH ONLY · WALKING PATH NOT VERIFIED',18,56);
    }
    if(mode==='checkpoint'&&(!j.route_polyline_xy_m?.length||j.checkpoint_valid!==true)){const ids=j.compliant_topological_path?.length?j.compliant_topological_path:j.topological_path||[];const pts=ids.map(id=>smap.get(id)).filter(n=>n?.xy).map(n=>[n.xy[0],n.xy[1],zp(n)]);strokeLine(pts,JOURNEY_COLOR,2.8,[6,5]);}
    if(j.route_polyline_xy_m?.length>=2&&['shortest','time','checkpoint','overview'].includes(mode)&&(mode!=='checkpoint'||j.checkpoint_valid===true)){
      const z=zp(smap.get(start));const points=j.route_polyline_xy_m.map(p=>[p[0],p[1],z]);
      const col=mode==='shortest'?SHORTEST_COLOR:mode==='time'?TIME_COLOR:JOURNEY_COLOR;strokeLine(points,'#161619',6);strokeLine(points,col,3.5);
      if((mode==='shortest'||mode==='time')&&window.ai3dShowDistances?.()){
        const legs=j.route_leg_details||[];
        for(const leg of legs){const ps=leg.polyline_xy_m||[];if(!ps.length)continue;const at=ps[Math.floor(ps.length/2)],p=project([at[0],at[1],z]);ctx.font='bold 11px Consolas,monospace';const seg=j.segments?.[legs.indexOf(leg)];const text=mode==='time'?(seg?.duration_min==null?'—':Number(seg.duration_min).toFixed(2)+' min'):`${leg.length_m.toFixed(1)}m`;
          const width=ctx.measureText(text).width+14;ctx.fillStyle='#171719';ctx.fillRect(p.x-width/2,p.y-19,width,19);ctx.strokeStyle=mode==='time'?'#F2B01E':col;ctx.strokeRect(p.x-width/2,p.y-19,width,19);ctx.fillStyle='#f1e9e4';ctx.fillText(text,p.x-width/2+7,p.y-6);
        }
      }
    }
    projectedSpaces=spaces.filter(s=>s.xy).map(s=>({x:project([...s.xy,zp(s)]).x,y:project([...s.xy,zp(s)]).y,space:s}));
    if(window.ai3dLabels?.()!==false||mode==='checkpoint'){
      const shown=spaces.filter(s=>mode!=='visibility'&&s.xy&&(mode!=='overview'||s.id===start||s.id===end||['checkin','security','security_screening','passport','amenity','lounge','restricted'].includes(s.type)));const dense=spaces.length>50,labelsPlaced=[],checkpointDraw=[];const labelFont=dense?'9px Consolas,monospace':'11px Consolas,monospace';
      for(const s of [...shown].sort((a,b)=>{const rank=x=>x.id===start||x.id===end?0:['entrance','gate','security_screening','checkin','passport'].includes(x.type)?1:2;return rank(a)-rank(b)})){const p=project([...s.xy,zp(s)]);let color='#ede6de';
        if(restricted(s))color='#8799C7';else if(amenity(s))color='#F2B01E';
        if(s.id===start||s.id===end)color='#5FB3A6';else if(mode==='reachability')color=restricted(s)?'#8799C7':!reachable.has(s.id)?'#F2B01E':'#5FB3A6';else if(mode==='connectivity'&&routeIds.has(s.id))color=JOURNEY_COLOR;else if(mode==='checkpoint'&&(j.checkpoints||[]).includes(s.name))color=JOURNEY_COLOR;
        else if(muted&&!routeIds.has(s.id))color='#727078';
        ctx.beginPath();ctx.arc(p.x,p.y,5,0,Math.PI*2);ctx.fillStyle=color;ctx.fill();ctx.strokeStyle='#121214';ctx.lineWidth=2;ctx.stroke();
        if(mode==='checkpoint'){
          const ordered=window.ai3dCheckpointIds?.()||[];
          const idx=ordered.indexOf(s.id);
          if(idx>=0){
            const name=s.type==='entrance'?'Entrance':s.type==='checkin'?'Check-in':(s.type==='security'||s.type==='security_screening')?'Security Screening':s.type==='passport'?'Passport Control':s.type==='gate'?s.name:s.display_name||s.name;
            const label=`${String(idx+1).padStart(2,'0')} · ${name}${s.type==='gate'?'':' ('+s.name+')'}`;ctx.font='11px Consolas,monospace';const boxW=ctx.measureText(label).width+20;
            const boxX=Math.max(4,Math.min(W-boxW-4,p.x+(idx%2===0?16:-boxW-16)));
            const boxY=Math.max(40,p.y-88-(idx%3)*9);
            labelsPlaced.push([boxX,boxY,boxX+boxW,boxY+26]);checkpointDraw.push(()=>{ctx.font='11px Consolas,monospace';ctx.beginPath();ctx.moveTo(p.x,p.y-7);ctx.lineTo(p.x,boxY+29);ctx.lineTo(boxX+boxW/2,boxY+29);ctx.strokeStyle=JOURNEY_COLOR;ctx.lineWidth=1.4;ctx.stroke();
            ctx.fillStyle='#1B1B22';ctx.fillRect(boxX,boxY,boxW,26);ctx.strokeStyle=JOURNEY_COLOR;ctx.strokeRect(boxX,boxY,boxW,26);
            ctx.fillStyle='#EDE6DE';ctx.fillText(label,boxX+10,boxY+17);});
          }
        }
        if(window.ai3dLabels?.()!==false&&(mode!=='checkpoint'||!((window.ai3dCheckpointIds?.()||[]).includes(s.id)))){
          {ctx.font=labelFont;const wid=ctx.measureText(s.name).width;
            const lx=Math.max(3,Math.min(W-wid-3,p.x+8));
            const ly=Math.max(15,Math.min(H-5,p.y-8));
            const rect=[lx-3,ly-13,lx+wid+3,ly+3];
            if(labelsPlaced.some(b=>rect[0]<b[2]&&rect[2]>b[0]&&rect[1]<b[3]&&rect[3]>b[1]))continue;
            labelsPlaced.push(rect);
            ctx.strokeStyle='#121214';ctx.lineWidth=2.5;ctx.strokeText(s.name,lx,ly);
            ctx.fillStyle=mode==='checkpoint'?'rgba(129,128,135,.28)':color==='#727078'?'#818087':'#f1ebe5';ctx.fillText(s.name,lx,ly)}
        }
      }
      checkpointDraw.forEach(draw=>draw());
    }
    
    ctx.fillText('RIGHT DRAG TO ORBIT · LEFT DRAG TO PAN · WHEEL TO ZOOM',18,H-20);
  }
  function attach(){const c=document.getElementById('drawing3d');if(!c)return;
    let drag=null;
    c.addEventListener('contextmenu',e=>e.preventDefault());
    c.addEventListener('pointerdown',e=>{if(e.button!==0&&e.button!==2)return;e.preventDefault();drag={x:e.clientX,y:e.clientY,px:geom.panX,py:geom.panY,yaw:geom.yaw,elev:geom.elev,pan:e.button===0};c.setPointerCapture(e.pointerId)});
    c.addEventListener('pointermove',e=>{if(!drag)return;const dx=e.clientX-drag.x,dy=e.clientY-drag.y;if(drag.pan){geom.panX=drag.px+dx;geom.panY=drag.py+dy}else{geom.yaw=drag.yaw+dx*.008;geom.elev=Math.max(.12,Math.min(1.5,drag.elev+dy*.006))}draw()});
    // Dense models keep nodes identifiable on hover even when labels are suppressed.
    c.addEventListener('mousemove',e=>{if(drag)return;const r=c.getBoundingClientRect();const x=e.clientX-r.left,y=e.clientY-r.top;let best=null,dist=Infinity;for(const p of projectedSpaces){const d=Math.hypot(x-p.x,y-p.y);if(d<dist){dist=d;best=p}}if(best&&dist<12){const s=best.space;c.title=`${s.name}${s.display_name&&s.display_name!==s.name?' — '+s.display_name:''} | ${s.function_label||s.type}`;c.style.cursor='help'}else{c.title='';c.style.cursor='move'}});
    c.addEventListener('pointerup',()=>drag=null);c.addEventListener('pointercancel',()=>drag=null);
    c.addEventListener('wheel',e=>{e.preventDefault();geom.zoom=Math.max(.25,Math.min(7,geom.zoom*(e.deltaY>0?.90:1.1)));draw()},{passive:false});
    window.requestAnimationFrame(draw);
  }
  window.initIfc3dViewer=attach;
  window.drawIfc3d=draw;
})();
