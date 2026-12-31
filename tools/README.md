# Bundled tools

Two tools the app runs, kept here so that it works by itself.

- `checker/`: measures the animations of a character. `checker/README.md` says how, and holds the whole config format.
- `modeling/`: measures meshes inside Blender. The app's audit runs `audit_mesh.py` and, when a model has test poses, `deform.py`; `layers.py` measures a layer worn on another mesh.

Another copy of either can be used instead: choose its folder in the app's settings.
