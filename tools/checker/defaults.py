"""What a config leaves out: every section with general values, so that a config holds only what is the character's own."""

# Degrees unless the name says otherwise. The limits are those of a human arm, leg and hand.
DEFAULTS = {
    "fps": 24,
    "sample_hz": 192,
    "mesh_hz": 48,
    "floor_y": 0.0,
    "forward": [0, 0, 1],
    "face_prefix": "face_",
    "tolerance": {"angle_deg": 0.25, "zero_deg": 1.0, "ratio": 0.005, "ellipse": 0.003, "mm": 0.5},
    "arms": [],
    "arm_limits": {
        "elbow_bend": [-5, 145],
        "elbow_sideways": [0, 0],
        "elbow_own_side_mm": None,
        "forearm_roll": [-85, 85],
        "wrist_nod": [-70, 80],
        "wrist_tilt": [-35, 20],
        "wrist_ellipse": [0, 1],
        "wrist_twist": [0, 0],
        "curl": {"_01": [-30, 90], "_02": [-10, 100], "_03": [-5, 80]},
        "spread": {"_01": [-15, 15], "default": [0, 0]},
        "twist": {"default": [0, 0]},
        "thumb_curl": {"_01": [-25, 60], "_02": [-10, 75], "_03": [-5, 80]},
        "thumb_spread": {"_01": [-35, 45], "default": [0, 0]},
        "thumb_twist": {"_01": [-15, 15], "default": [0, 0]},
        "spread_of_allowed": [0, 1],
        "tip_over_middle": None,
        "neighbour_index": [0, 60],
        "neighbour_other": [0, 30],
    },
    "legs": [],
    "knee": {"bend": [-5, 150], "min_bend_deg": 10, "min_foot_projection": 0.25, "off_foot_max_deg": 60},
    "joint_limits": [],
    "jaw": {
        "bone": None, "shut": [0, 0, 0, 1], "open_sign": 1, "max_deg": 30, "shut_tolerance_deg": 1.0,
        "face_bones": [], "bite_clips": [],
    },
    "feet": {
        "contact_m": 0.01, "settled_m": 0.004, "still_speed_mps": 0.3, "creep_max_m": 0.02, "drag_max_m": 0.1,
        "below_floor_max_m": 0.01, "float_max_m": 0.03, "float_min_s": 0.05,
        "ignore_bones": ["root"], "travel_mps": {}, "sliding_clips": [], "airborne": {},
    },
    "pops": {
        "rotation_deg_per_frame": 75, "position_m_per_frame": 1.0, "spike_deg": 30, "spike_ratio": 4,
        "helper_bones": ["twist", "Twist"],
    },
    "joins": {"max_deg": 1.0, "max_m": 0.01, "stances": {}, "loops": []},
    "weapons": {
        "guns": {}, "mounts": {}, "target": {"x": 0.0, "distance": 3.0, "height": [1.2, 1.65]},
        "aim_max_deg": 8, "roll_max_deg": 10, "aim": {},
    },
    "tell": {
        "moved_deg": 5, "moved_m": 0.05, "min_tell_s": {"unnamed": 0.5}, "min_windup_s": 0.35,
        "hits": {"hit_window_start": {}, "gun_fire": {"kind": "gun"}, "stream_start": {"kind": "stream"}},
        "clip_parts": {}, "limbs": {}, "attack_chains": {}, "body_advance_m": 0.2,
    },
    "kinds": {
        "face": {"sets": ["face"]},
        "legs": {"sets": ["legs"]},
        "upper_body": {"sets": ["upper_body"]},
        "full_body": {"sets": ["legs", "upper_body"], "optional": []},
    },
    "windows": [["hit_window_start", "hit_window_end"], ["stream_start", "stream_end"]],
    "may_continue": ["stream_end"],
    "collision": {
        "body_meshes": [], "mesh_cell_m": 0.028, "point_spacing_m": 0.025, "sample_hz": 48, "same_pose_m": 0.003,
        "tolerance_m": {"limb": 0.01, "soft": 0.03}, "soft_parts": [], "parts": {}, "movers": [], "ignore": [], "guns": {},
    },
    "allow": [],
    "not_covered": ["clothes against the body", "cross-fades and layer blends", "how a move looks"],
}


def with_defaults(given):
    """A whole config: each section's own entries over the general ones. A name nothing reads is refused."""
    unknown = sorted(name for name in given if name not in DEFAULTS and not name.startswith("_"))
    if unknown:
        raise ValueError("the config has a section nothing reads: %s" % ", ".join(unknown))
    config = {}
    for name, general in DEFAULTS.items():
        own = given.get(name, general)
        config[name] = {**general, **own} if isinstance(general, dict) else own
    return config
