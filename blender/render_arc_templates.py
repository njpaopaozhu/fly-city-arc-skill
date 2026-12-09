"""Render reusable CityArc physical-material plates in Blender 5.x."""
import argparse
import json
import math
import os
import sys

import bpy
from mathutils import Vector

PRESETS = ('brass_rim','jade_bi','bronze_ding','tech_rail','twilight_bridge')

def material(name, color, metallic=0.7, roughness=0.25):
    m=bpy.data.materials.new(name); m.diffuse_color=(*color,1); m.use_nodes=True
    bs=m.node_tree.nodes.get('Principled BSDF'); bs.inputs['Base Color'].default_value=(*color,1); bs.inputs['Metallic'].default_value=metallic; bs.inputs['Roughness'].default_value=roughness
    return m

def add_arch(name, mat, radius=0.085, span=3.3, rise=1.8):
    curve=bpy.data.curves.new(name,'CURVE'); curve.dimensions='3D'; curve.resolution_u=32; curve.bevel_depth=radius; curve.bevel_resolution=5
    spline=curve.splines.new('BEZIER'); spline.bezier_points.add(12)
    for i,p in enumerate(spline.bezier_points):
        x=-span+2*span*i/12; z=rise*(1-(x/span)**2)
        p.co=(x,0,z); p.handle_left_type='AUTO'; p.handle_right_type='AUTO'
    obj=bpy.data.objects.new(name,curve); bpy.context.collection.objects.link(obj); obj.data.materials.append(mat); return obj

def run():
    argv=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('--preset',choices=PRESETS,required=True); ap.add_argument('--frames',type=int,default=1); ap.add_argument('--output-dir',required=True); ap.add_argument('--transparent',action='store_true'); ap.add_argument('--smoke-test',action='store_true'); a=ap.parse_args(argv)
    bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
    scene=bpy.context.scene; scene.render.engine='CYCLES'; scene.cycles.samples=32 if a.smoke_test else 96
    scene.render.resolution_x=1920; scene.render.resolution_y=1080; scene.render.resolution_percentage=100; scene.render.fps=24
    scene.render.image_settings.file_format='PNG'; scene.render.image_settings.color_mode='RGBA' if a.transparent else 'RGB'; scene.render.film_transparent=a.transparent
    scene.view_settings.view_transform='AgX'
    world=bpy.data.worlds.new('CityArc World') if not scene.world else scene.world; scene.world=world; world.use_nodes=True
    bg=world.node_tree.nodes.get('Background'); bg.inputs['Color'].default_value=(0,0,0,1); bg.inputs['Strength'].default_value=0.0
    palette={'brass_rim':((0.62,.29,.07),.92,.22),'jade_bi':((.12,.39,.29),.72,.2),'bronze_ding':((.35,.16,.055),.9,.28),'tech_rail':((.12,.34,.62),.8,.18),'twilight_bridge':((.13,.2,.34),.35,.32)}
    color,metal,rough=palette[a.preset]; mat=material(a.preset,color,metal,rough)
    add_arch('Arc crown',mat,0.065 if a.preset=='tech_rail' else .12,3.35,1.8)
    if a.preset in ('brass_rim','jade_bi','bronze_ding'):
        bpy.ops.mesh.primitive_torus_add(major_radius=1.15,minor_radius=.035,major_segments=96,minor_segments=12,location=(0,-.05,-.75),rotation=(math.pi/2,0,0)); bpy.context.object.name='Hero ring'; bpy.context.object.data.materials.append(mat)
    elif a.preset=='tech_rail':
        for x in (-2.8,-1.8,-.8,.8,1.8,2.8):
            bpy.ops.mesh.primitive_cube_add(size=1,location=(x,.08,-1.4)); o=bpy.context.object; o.name='Rail support'; o.dimensions=(.035,.08,2.8); o.data.materials.append(mat); bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
    else:
        ground=material('Twilight ground',(.018,.035,.08),.25,.35); bpy.ops.mesh.primitive_plane_add(size=200,location=(0,0,-1.92)); bpy.context.object.data.materials.append(ground)
    # Camera points along +Y with Z up. Shift is tuned from projected apex, then verified numerically.
    bpy.ops.object.camera_add(location=(0,-14,1.82835)); cam=bpy.context.object; cam.rotation_euler=(math.pi/2,0,0); cam.data.lens=50; cam.data.sensor_fit='HORIZONTAL'; scene.camera=cam
    # The 2.835 cm offset places the crown at y=.505 from top for a 50 mm, 16:9 frame.
    apex=Vector((0,0,1.8))
    # Softbox key, rim and fill.
    for name,loc,power,size,colorlight in [('Key',(-4,-5,5),1500,5,(1,.78,.55)),('Rim',(4,1,4),1900,3,(.42,.68,1)),('Fill',(0,-3,-1),450,4,(.55,.72,1))]:
        bpy.ops.object.light_add(type='AREA',location=loc); lamp=bpy.context.object; lamp.name=name; lamp.data.energy=power; lamp.data.shape='DISK'; lamp.data.size=size; lamp.data.color=colorlight; lamp.rotation_euler=(Vector((0,0,0))-lamp.location).to_track_quat('-Z','Y').to_euler()
    from bpy_extras.object_utils import world_to_camera_view
    projected=world_to_camera_view(scene,cam,apex); top_y=1.0-projected.y
    report={'preset':a.preset,'target':{'x':.5,'y_from_top':.505},'projected':{'x':projected.x,'y_from_top':top_y},'error':{'x':projected.x-.5,'y_from_top':top_y-.505}}
    print('APEX_PROJECTION_JSON='+json.dumps(report))
    if abs(report['error']['x'])>.001 or abs(report['error']['y_from_top'])>.001: raise RuntimeError('Projected arc apex outside 0.001 normalized tolerance')
    out=os.path.abspath(a.output_dir); os.makedirs(out,exist_ok=True)
    count=1 if a.smoke_test else max(1,a.frames)
    for i in range(count):
        scene.frame_set(1+i); scene.render.filepath=os.path.join(out,f'{a.preset}_{i+1:04d}.png'); bpy.ops.render.render(write_still=True)

if __name__=='__main__': run()
