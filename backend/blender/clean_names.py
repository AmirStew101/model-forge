"""Run inside Blender: take out every stored folder that lies in a user's profile. ARGS: names, a list of texts."""
import bpy

NAMES = [name.lower() for name in ARGS["names"]]  # noqa: F821  ARGS is given by the engine.
FOLDER_LENGTH = 1000


def is_private(text: object) -> bool:
    """Tell whether a text holds one of the names."""
    return isinstance(text, str) and any(name in text.lower() for name in NAMES)


def clean_paths(item: bpy.types.bpy_struct) -> int:
    """Shorten every private path on one thing to its file name and return how many there were."""
    found = 0
    for prop in item.bl_rna.properties:
        if prop.type != "STRING" or prop.is_readonly or prop.subtype not in ("FILE_PATH", "DIR_PATH", "FILE_NAME"):
            continue
        value = getattr(item, prop.identifier)
        if is_private(value):
            setattr(item, prop.identifier, value.replace("\\", "/").rsplit("/", 1)[-1])
            found += 1
    return found


def clean_file() -> int:
    """Clean the datablocks, the render settings and the file browsers."""
    found = 0
    for kind in ("images", "sounds", "fonts", "movieclips", "cache_files", "volumes", "libraries"):
        for item in getattr(bpy.data, kind):
            found += clean_paths(item)
    for scene in bpy.data.scenes:
        found += clean_paths(scene.render)
    for text in list(bpy.data.texts):
        if is_private(text.filepath) or is_private(text.as_string()):
            bpy.data.texts.remove(text)
            found += 1
    return found


def clean_file_browsers() -> int:
    """Point file browsers, which remember the folder they last showed, at the top of the drive."""
    found = 0
    for screen in bpy.data.screens:
        for space in [space for area in screen.areas for space in area.spaces if space.type == "FILE_BROWSER"]:
            if space.params is not None:
                # A shorter text leaves the end of the old one in the file, so a long one goes over it first.
                space.params.directory = b"C:/" + b"x" * FOLDER_LENGTH
                space.params.directory = b"C:/"
                found += 1
    return found


RESULT = {"paths": clean_file(), "file_browsers": clean_file_browsers()}
