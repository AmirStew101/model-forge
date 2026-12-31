"""Measure a model's mesh, textures and skin in Blender, and say what is wrong in findings."""
import math
import tempfile
from pathlib import Path
from typing import Any

from backend.common import ForgeError, named, now, read_json, write_json
from backend.glb_model import behind_the_glb, describe_nodes
from backend.jobs import JobRunner
from backend.library import Library, blend_stamp
from backend.scope_lock import SCRIPTS, import_glb, job_engine
from backend.settings import Settings

SHOWN = ("name", "triangles", "islands", "ngons", "loose_vertices", "non_manifold_edges", "flipped_faces", "has_uv")


class Audits:
    """Queues audits and reads their results."""

    def __init__(self, library: Library, settings: Settings, jobs: JobRunner) -> None:
        """Keep the parts an audit needs."""
        self._library = library
        self._settings = settings
        self._jobs = jobs

    def result(self, model_id: str, number: int) -> dict[str, Any]:
        """The last audit of a version."""
        found = read_json(self._library.version_folder(model_id, number) / "audit.json", {"ran": False})
        return {key: value for key, value in found.items() if key != "blend_stamp"}

    def start(self, model_id: str, number: int) -> str:
        """Queue an audit of a version and return the id of the job."""
        folder = self._library.version_folder(model_id, number)
        self._settings.blender()
        scripts = Path(self._settings.all()["modeling_scripts_dir"])
        if not (scripts / "audit_mesh.py").is_file():
            raise ForgeError(f"The modeling scripts are not in {scripts}. Change their folder in the settings.")
        record = self._library.record(model_id)

        def work(jobs: JobRunner, _job_id: str) -> dict[str, Any]:
            """Measure the version when the job's turn comes."""
            jobs.step("Measuring")
            blend = self._library.blend_for(model_id, number)
            poses = record.get("test_poses")
            stamp = blend_stamp(blend)
            fps = self._library.info(model_id, number)["fps"]
            measured, behind = self._measure(blend, folder / "model.glb", fps, scripts, poses)
            delivered = {name: node["triangles"] for name, node in describe_nodes(folder / "model.glb").items() if node["is_mesh"]}
            found = {"ran": True, "checked": now(), **shape_result(measured, delivered, record.get("budgets", {}))}
            found["measured_on"] = "blend" if blend else "glb"
            found["blend_behind"], found["blend_stamp"] = behind, stamp
            write_json(folder / "audit.json", found)
            fails = sum(finding["level"] == "fail" for finding in found["findings"])
            return {"version": number, "fail": fails, "warn": len(found["findings"]) - fails}

        title = f"Audit {record['name']}, version {number}"
        return self._jobs.add("audit", model_id, title, work, step=None)

    def _measure(self, blend: Path | None, glb: Path, fps: float, scripts: Path, poses: Any) -> tuple[dict[str, Any], list[str]]:
        """Open the version in Blender, compare what it would export with the GLB, and measure it. Nothing is saved."""
        with job_engine(self._jobs, self._settings.blender(), blend) as engine:
            if blend is None:
                import_glb(engine, glb, fps)
            with tempfile.TemporaryDirectory(prefix="model_forge_") as made:
                exported = Path(made) / "model.glb"
                wanted = {"path": str(exported), "clips": False}
                engine.call("run_script", path=str(SCRIPTS / "export_model.py"), args=wanted, changes=False)
                behind = behind_the_glb(glb, exported)
            args = {"scripts": str(scripts), "weld": blend is None, "poses": poses}
            return engine.call("run_script", path=str(SCRIPTS / "audit_model.py"), args=args), behind


def shape_result(measured: dict[str, Any], delivered: dict[str, int], budgets: dict[str, int]) -> dict[str, Any]:
    """Put the raw numbers in the shape the page reads, with the findings. `delivered` is the GLB's triangles by mesh."""
    meshes = [{**row, "islands": row["mesh_islands"], "has_uv": row["has_uv_map"]} for row in measured["meshes"]]
    corners = [mesh["bounds"] for mesh in meshes if mesh["bounds"]]
    size = [max(high[axis] for _low, high in corners) - min(low[axis] for low, _high in corners) for axis in range(3)]
    return {
        "meshes": [{**{key: mesh[key] for key in SHOWN}, "materials": mesh["materials"], "bounds": mesh["bounds"]} for mesh in meshes],
        "textures": measured["textures"],
        "skeleton": measured["skeleton"],
        "skin": measured["skin"],
        "shape_keys": measured["shape_keys"],
        "size": [round(value, 4) for value in size],
        "left_out": measured["left_out"],
        "findings": sorted(
            [*mesh_findings(meshes, measured["skin"] is not None), *model_findings(measured, meshes, delivered, budgets)],
            key=lambda finding: finding["level"] != "fail",
        ),
    }


def finding(level: str, where: str, text: str) -> dict[str, str]:
    """One finding."""
    return {"level": level, "where": where, "text": text}


def counted(number: int, one: str, many: str) -> str:
    """A number of things in words."""
    return f"{number} {one if number == 1 else many}"


def mesh_findings(meshes: list[dict[str, Any]], is_skinned: bool) -> list[dict[str, str]]:
    """What is wrong with each mesh by itself."""
    found = []
    all_bones = {bone for mesh in meshes for bone in mesh["bones"]}
    for mesh in meshes:
        name = mesh["name"]
        if mesh["loose_vertices"]:
            found.append(finding("fail", name, f"{counted(mesh['loose_vertices'], 'loose vertex', 'loose vertices')} that draw nothing."))
        if mesh["loose_edges"]:
            found.append(finding("fail", name, f"{counted(mesh['loose_edges'], 'loose edge', 'loose edges')} that draw nothing."))
        if mesh["flipped_faces"] and mesh["open_boundary_edges"]:
            text = f"{counted(mesh['flipped_faces'], 'face', 'faces')} may point the wrong way. The mesh is open, so look at it: such faces vanish in the game."
            found.append(finding("warn", name, text))
        elif mesh["flipped_faces"]:
            found.append(finding("fail", name, f"{counted(mesh['flipped_faces'], 'face points', 'faces point')} the wrong way and would vanish in the game."))
        if mesh["negative_scale"]:
            found.append(finding("fail", name, "Its scale is negative, which turns it inside out in the game."))
        elif not mesh["scale_applied"]:
            found.append(finding("warn", name, f"Its scale is {named([f'{value:g}' for value in mesh['scale']])} and has not been applied."))
        if mesh["non_manifold_edges"]:
            found.append(finding("warn", name, f"{counted(mesh['non_manifold_edges'], 'edge is', 'edges are')} shared by three or more faces."))
        if mesh["ngons"]:
            found.append(finding("warn", name, f"{counted(mesh['ngons'], 'face has', 'faces have')} more than four corners."))
        if not mesh["has_uv"]:
            found.append(finding("warn", name, "It has no UV map, so it cannot carry a texture."))
        elif not mesh["has_texture"]:
            found.append(finding("warn", name, "It has no texture."))
        if is_skinned and mesh["islands"] == 1 and len(all_bones) > 1 and set(mesh["bones"]) == all_bones:
            found.append(finding("warn", name, "The whole skeleton moves this one skin. A character should be made of separate parts."))
    return found


def model_findings(
    measured: dict[str, Any],
    meshes: list[dict[str, Any]],
    delivered: dict[str, int],
    budgets: dict[str, int],
) -> list[dict[str, str]]:
    """What is wrong with the model as a whole, its skin, its poses and its budgets."""
    found = []
    skin = measured["skin"]
    if skin and skin["unweighted_vertices"]:
        text = f"{counted(skin['unweighted_vertices'], 'vertex follows', 'vertices follow')} no bone and would stay behind."
        found.append(finding("fail", "Skin", text))
    if skin and skin["bones_with_no_weight"]:
        found.append(finding("warn", "Skin", f"These bones move nothing: {named(skin['bones_with_no_weight'])}."))
    for pose, report in ((measured["deform"] or {}).get("poses", {})).items():
        found += [finding("warn", f"Pose {pose}", f"{problem[0].upper()}{problem[1:]}.") for problem in report["problems"]]
    for mesh in meshes:
        if delivered.get(mesh["name"], mesh["triangles"]) != mesh["triangles"]:
            text = f"The GLB has {delivered[mesh['name']]} triangles and the Blender file {mesh['triangles']}: they are not the same mesh."
            found.append(finding("warn", mesh["name"], text))
    triangles = sum(delivered.values())
    if triangles > budgets.get("triangles", math.inf):
        found.append(finding("fail", "Budget", f"{triangles} triangles, over the budget of {budgets['triangles']}."))
    for texture in measured["textures"]:
        largest = max(texture["width"], texture["height"])
        if largest > budgets.get("texture", math.inf):
            text = f"{texture['name']} is {texture['width']} by {texture['height']}, over the budget of {budgets['texture']}."
            found.append(finding("fail", "Budget", text))
        if largest == 0:
            found.append(finding("fail", texture["name"], "This texture's file is missing."))
    if skin and skin["max_influences"] > budgets.get("influences", math.inf):
        text = f"A vertex follows {skin['max_influences']} bones, over the budget of {budgets['influences']}."
        found.append(finding("fail", "Budget", text))
    return found
