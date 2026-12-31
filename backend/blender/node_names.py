"""Run inside Blender: the names of everything a clip can move, the objects and the bones."""
import bpy

RESULT = [item.name for item in bpy.data.objects]
RESULT += [bone.name for item in bpy.data.objects if item.type == "ARMATURE" for bone in item.data.bones]
