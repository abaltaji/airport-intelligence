"""IFC building geometry for wall-slice collision checking and 3D preview.

A wall slice is reconstructed from the actual triangulated IFC solid at a
pedestrian height. No fabricated walls or clearance-certified openings.
"""
from __future__ import annotations
from collections import defaultdict
from math import hypot


def slice_mesh_xy(vertices, faces, height, epsilon=1e-7):
    """Polygonize a horizontal cross-section of a closed triangulated solid."""
    from shapely.geometry import LineString
    from shapely.ops import polygonize, unary_union
    segments=[]
    for i in range(0,len(faces),3):
        ix=faces[i:i+3]
        if len(ix)!=3:continue
        pts=[vertices[3*j:3*j+3] for j in ix]
        crossed=[]
        for a,b in ((0,1),(1,2),(2,0)):
            p,q=pts[a],pts[b]
            delta=q[2]-p[2]
            if abs(delta)<epsilon:continue
            t=(height-p[2])/delta
            if -epsilon<=t<=1+epsilon:
                crossed.append((round(p[0]+t*(q[0]-p[0]),6),round(p[1]+t*(q[1]-p[1]),6)))
        if len(crossed)>=2 and hypot(crossed[0][0]-crossed[1][0],crossed[0][1]-crossed[1][1])>epsilon:
            segments.append(LineString(crossed[:2]))
    if not segments:return []
    polygons=list(polygonize(unary_union(segments)))
    if not polygons:
        # Rejoin numerical tessellation seams (≤0.1 mm); do not bridge doors.
        from shapely import set_precision
        polygons=list(polygonize(unary_union([set_precision(s,.0001) for s in segments])))
    # polygonize can emit both a ring-bearing solid and an additional polygon
    # for its empty inner ring. Exclude that inner phantom geometry so exported
    # door voids are not accidentally converted to solid wall obstacles.
    from shapely.geometry import Polygon
    holes=[Polygon(ring) for poly in polygons for ring in poly.interiors]
    return [p for p in polygons if p.is_valid and p.area>=0.005
            and not any(h.covers(p.representative_point()) for h in holes)]


def extract_ifc_visual_and_walls(model, geom_settings, space_z_m, max_triangles=25000):
    """Use actual IfcWall/Slab/Door/etc shape meshes in world coordinates.

    The visualization is a lightweight, locally rendered mesh, not an IFC
    semantic editor. Walls remain authoritative for strict route collisions.
    """
    import ifcopenshell.geom
    kinds=[('IfcSlab','floor'),('IfcWall','wall'),('IfcColumn','column'),('IfcDoor','door'),('IfcStair','stair')]
    meshes=[]; blockers=[]; issues=[]; faces_seen=0; wall_count=0; wall_sliced=0
    excluded_wall_elevations=0; opening_cuts=0; opening_issues=[]
    visibility_solids=[];visibility_issues=[];visibility_walls=0;visibility_sliced=0
    typical_z=sorted(space_z_m)[len(space_z_m)//2] if space_z_m else 0.
    # Only pedestrian-height solid geometry can obstruct the route on this
    # plan level. Clamping the slice to each wall's arbitrary elevation made
    # remote upper/lower-storey walls block the active-floor navigation.
    pedestrian_z=typical_z+1.0
    eye_z=typical_z+1.6
    for ifc_type,kind in kinds:
        for element in model.by_type(ifc_type):
            try:
                shape=ifcopenshell.geom.create_shape(geom_settings,element)
                verts=list(shape.geometry.verts)
                faces=list(shape.geometry.faces)
                if not verts or not faces:raise ValueError('Missing triangulated geometry')
                z_min=min(verts[2::3]);z_max=max(verts[2::3])
                if kind=='wall':
                    # A wall that does not intersect the sampled walkable
                    # storey is not missing evidence for this particular level.
                    if not (z_min+.01 < pedestrian_z < z_max-.01):
                        excluded_wall_elevations+=1
                    else:
                        wall_count+=1
                        polygons=slice_mesh_xy(verts,faces,pedestrian_z)
                        if polygons:
                            wall_sliced+=1
                            from shapely.ops import unary_union
                            solid=unary_union(polygons)
                            # IFC voids are authoritative openings. Reconstruct
                            # these explicitly when the wall triangulation lacks
                            # the boolean cut, but do not invent door gaps.
                            cuts=[]
                            for relation in (getattr(element,'HasOpenings',None) or []):
                                opening=getattr(relation,'RelatedOpeningElement',None)
                                if opening is None:continue
                                try:
                                    oshape=ifcopenshell.geom.create_shape(geom_settings,opening)
                                    ov=list(oshape.geometry.verts)
                                    of=list(oshape.geometry.faces)
                                    if ov and of and min(ov[2::3])+.001 < pedestrian_z < max(ov[2::3])-.001:
                                        cuts.extend(slice_mesh_xy(ov,of,pedestrian_z))
                                except Exception as opening_error:
                                    opening_issues.append({'wall':element.GlobalId,'opening':getattr(opening,'GlobalId','?'),'reason':str(opening_error)[:100]})
                            if cuts:
                                before=solid.area
                                solid=solid.difference(unary_union(cuts).buffer(.005))
                                if before-solid.area>1e-6:opening_cuts+=1
                            if not solid.is_empty:
                                if solid.geom_type=='Polygon':blockers.append(solid)
                                elif hasattr(solid,'geoms'):
                                    blockers.extend(g for g in solid.geoms if g.geom_type=='Polygon' and g.area>1e-7)
                        else:issues.append({'element':element.GlobalId,'type':kind,'reason':'No closed pedestrian-height wall cross-section'})
                if kind=='column' and z_min+.01 < pedestrian_z < z_max-.01:
                    col=slice_mesh_xy(verts,faces,pedestrian_z)
                    if col:blockers.extend(col)
                    else:issues.append({'element':element.GlobalId,'type':'column','reason':'No closed column section'})
                # Separate IFC-derived eye-level opaque slices for v0.8.8
                # visibility. Do not use decimated preview meshes for occlusion.
                if kind in ('wall','column') and z_min+.01 < eye_z < z_max-.01:
                    if kind=='wall':visibility_walls+=1
                    polys=slice_mesh_xy(verts,faces,eye_z)
                    if polys:
                        if kind=='wall':visibility_sliced+=1
                        from shapely.ops import unary_union
                        opaque=unary_union(polys)
                        if kind=='wall':
                            eyes=[]
                            for rel in getattr(element,'HasOpenings',None) or []:
                                opening=getattr(rel,'RelatedOpeningElement',None)
                                if opening is None:continue
                                try:
                                    sh=ifcopenshell.geom.create_shape(geom_settings,opening)
                                    ov=list(sh.geometry.verts);of=list(sh.geometry.faces)
                                    if ov and of and min(ov[2::3])+.001<eye_z<max(ov[2::3])-.001:
                                        eyes.extend(slice_mesh_xy(ov,of,eye_z))
                                except Exception as error:
                                    visibility_issues.append({'element':element.GlobalId,'reason':'eye-height opening: '+str(error)[:100]})
                            if eyes:opaque=opaque.difference(unary_union(eyes).buffer(.005))
                        if not opaque.is_empty:
                            if opaque.geom_type=='Polygon':visibility_solids.append(opaque)
                            elif hasattr(opaque,'geoms'):
                                visibility_solids.extend(p for p in opaque.geoms if p.geom_type=='Polygon' and p.area>.00001)
                    elif kind=='wall':visibility_issues.append({'element':element.GlobalId,'reason':'No eye-height wall section'})
                # Decimate preview triangles, but never collision meshes.
                if faces_seen>=max_triangles:continue
                tri_count=len(faces)//3
                stride=max(1,(tri_count+(max_triangles-faces_seen)-1)//max(1,max_triangles-faces_seen))
                preview_faces=[];used=set()
                for tri in range(0,tri_count,stride):
                    inds=faces[tri*3:tri*3+3]
                    preview_faces.extend(inds);used.update(inds)
                index={idx:i for i,idx in enumerate(sorted(used))}
                compact_verts=[]
                for idx in sorted(used):compact_verts.extend(round(float(c),3) for c in verts[idx*3:idx*3+3])
                meshes.append({'guid':element.GlobalId,'name':element.Name or kind,
                               'kind':kind,'vertices':compact_verts,
                               'faces':[index[i] for i in preview_faces]})
                faces_seen+=len(preview_faces)//3
            except Exception as exc:
                issues.append({'element':getattr(element,'GlobalId','?'),'type':kind,'reason':str(exc)[:140]})
    from .visibility import serialize
    from .geometry_v095 import encode
    from shapely.ops import unary_union
    eye_complete=visibility_walls>0 and visibility_walls==visibility_sliced and not visibility_issues and not any(i['type']=='wall' for i in issues)
    visibility={'status':'IFC_EYE_HEIGHT_SECTIONS' if eye_complete else 'INCOMPLETE',
                'eye_height_m':1.6,'slice_elevation_m':eye_z,
                'complete':eye_complete,'wall_elements':visibility_walls,
                'wall_slices':visibility_sliced,'opaque_polygons_xy_m':serialize(unary_union(visibility_solids)) if visibility_solids else [],
                'opaque_parts':encode(unary_union(visibility_solids)) if visibility_solids else [],'issues':visibility_issues[:30]}
    return {'source':'IFC_TRIANGULATED_ELEMENT_MESH','meshes':meshes,'triangles':faces_seen,'visibility':visibility,
            'wall_elements':wall_count,'wall_slices':wall_sliced,'excluded_other_elevation_walls':excluded_wall_elevations,
            'wall_opening_cuts_applied':opening_cuts,'opening_issues':opening_issues[:40],
            'pedestrian_slice_elevation_m':pedestrian_z,'issues':issues},blockers
