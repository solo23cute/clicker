"""Make simple 3D models as OBJ + MTL files, with a browser preview page."""

import json
import math
import os


def _hex_to_rgb(color):
    value = str(color or "#3b82f6").strip().lstrip("#")
    if len(value) == 3:
        value = "".join(ch * 2 for ch in value)
    try:
        return tuple(int(value[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
    except (ValueError, IndexError):
        return (0.23, 0.51, 0.96)


# Each builder returns (verts, faces). Vertices are (x, y, z); faces are 0-based index tuples.

def _box(sx, sy, sz, center=(0.0, 0.0, 0.0)):
    cx, cy, cz = center
    hx, hy, hz = sx / 2.0, sy / 2.0, sz / 2.0
    verts = [
        (cx - hx, cy - hy, cz - hz), (cx + hx, cy - hy, cz - hz),
        (cx + hx, cy + hy, cz - hz), (cx - hx, cy + hy, cz - hz),
        (cx - hx, cy - hy, cz + hz), (cx + hx, cy - hy, cz + hz),
        (cx + hx, cy + hy, cz + hz), (cx - hx, cy + hy, cz + hz),
    ]
    faces = [
        (0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4),
        (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
    ]
    return verts, faces


def _cylinder(radius, height, segs=20, center=(0.0, 0.0, 0.0)):
    cx, cy, cz = center
    half = height / 2.0
    verts = []
    for ring_y in (cy - half, cy + half):
        for i in range(segs):
            angle = 2.0 * math.pi * i / segs
            verts.append((cx + math.cos(angle) * radius, ring_y, cz + math.sin(angle) * radius))
    faces = []
    for i in range(segs):
        j = (i + 1) % segs
        faces.append((i, j, segs + j, segs + i))
    faces.append(tuple(range(segs - 1, -1, -1)))
    faces.append(tuple(range(segs, segs * 2)))
    return verts, faces


def _cone(radius, height, segs=20, center=(0.0, 0.0, 0.0)):
    cx, cy, cz = center
    verts = [(cx, cy + height, cz)]
    for i in range(segs):
        angle = 2.0 * math.pi * i / segs
        verts.append((cx + math.cos(angle) * radius, cy, cz + math.sin(angle) * radius))
    faces = []
    for i in range(segs):
        j = (i + 1) % segs
        faces.append((0, 1 + i, 1 + j))
    faces.append(tuple(range(segs, 0, -1)))
    return verts, faces


def _sphere(radius, segs=18, rings=10, center=(0.0, 0.0, 0.0)):
    cx, cy, cz = center
    verts = [(cx, cy + radius, cz)]
    for r in range(1, rings):
        phi = math.pi * r / rings
        y = math.cos(phi) * radius
        rr = math.sin(phi) * radius
        for s in range(segs):
            theta = 2.0 * math.pi * s / segs
            verts.append((cx + math.cos(theta) * rr, cy + y, cz + math.sin(theta) * rr))
    verts.append((cx, cy - radius, cz))
    bottom = len(verts) - 1
    faces = []
    for s in range(segs):
        faces.append((0, 1 + s, 1 + (s + 1) % segs))
    for r in range(rings - 2):
        start = 1 + r * segs
        nxt = start + segs
        for s in range(segs):
            s2 = (s + 1) % segs
            faces.append((start + s, nxt + s, nxt + s2, start + s2))
    last = 1 + (rings - 2) * segs
    for s in range(segs):
        faces.append((last + s, bottom, last + (s + 1) % segs))
    return verts, faces


def _torus(big_r, small_r, segs=24, rings=12, center=(0.0, 0.0, 0.0)):
    cx, cy, cz = center
    verts = []
    for i in range(segs):
        u = 2.0 * math.pi * i / segs
        for j in range(rings):
            v = 2.0 * math.pi * j / rings
            r = big_r + small_r * math.cos(v)
            verts.append((cx + math.cos(u) * r, cy + small_r * math.sin(v), cz + math.sin(u) * r))
    faces = []
    for i in range(segs):
        for j in range(rings):
            a = i * rings + j
            b = ((i + 1) % segs) * rings + j
            c = ((i + 1) % segs) * rings + (j + 1) % rings
            d = i * rings + (j + 1) % rings
            faces.append((a, b, c, d))
    return verts, faces


def _pyramid(base, height, center=(0.0, 0.0, 0.0)):
    cx, cy, cz = center
    half = base / 2.0
    verts = [
        (cx - half, cy, cz - half), (cx + half, cy, cz - half),
        (cx + half, cy, cz + half), (cx - half, cy, cz + half),
        (cx, cy + height, cz),
    ]
    faces = [
        (0, 1, 4), (1, 2, 4), (2, 3, 4), (3, 0, 4), (3, 2, 1, 0),
    ]
    return verts, faces


def _roof(width, height, depth, center=(0.0, 0.0, 0.0)):
    """A triangular prism along Z, like a house roof."""
    cx, cy, cz = center
    hw, hd = width / 2.0, depth / 2.0
    verts = [
        (cx - hw, cy, cz - hd), (cx + hw, cy, cz - hd), (cx, cy + height, cz - hd),
        (cx - hw, cy, cz + hd), (cx + hw, cy, cz + hd), (cx, cy + height, cz + hd),
    ]
    faces = [
        (0, 1, 2), (3, 4, 5),
        (0, 3, 5, 2), (1, 4, 5, 2), (0, 1, 4, 3),
    ]
    return verts, faces


def _rotate_x(mesh, degrees, center=(0.0, 0.0, 0.0)):
    verts, faces = mesh
    angle = math.radians(degrees)
    ca, sa = math.cos(angle), math.sin(angle)
    cx, cy, cz = center
    out = []
    for x, y, z in verts:
        y2, z2 = y - cy, z - cz
        out.append((x, cy + y2 * ca - z2 * sa, cz + y2 * sa + z2 * ca))
    return out, faces


SHAPES = ("cube", "sphere", "cylinder", "cone", "pyramid", "torus", "capsule", "coin", "house", "tree", "robot", "sword")


def build_model(shape, size=1.0, color="#3b82f6", height=None):
    """Return a list of parts: {"color": hex, "verts": [...], "faces": [...]}."""
    s = float(size)
    h = float(height) if height else s
    parts = []

    def add(mesh, part_color):
        parts.append({"color": part_color, "verts": mesh[0], "faces": mesh[1]})

    if shape == "cube":
        add(_box(s, s, s), color)
    elif shape == "sphere":
        add(_sphere(s / 2.0), color)
    elif shape == "cylinder":
        add(_cylinder(s * 0.4, h, center=(0, h / 2.0, 0)), color)
    elif shape == "cone":
        add(_cone(s * 0.5, h), color)
    elif shape == "pyramid":
        add(_pyramid(s, h), color)
    elif shape == "torus":
        add(_torus(s * 0.38, s * 0.14), color)
    elif shape == "capsule":
        add(_cylinder(s * 0.28, h, center=(0, h / 2.0, 0)), color)
        add(_sphere(s * 0.28, center=(0, h, 0)), color)
        add(_sphere(s * 0.28, center=(0, 0, 0)), color)
    elif shape == "coin":
        add(_rotate_x(_cylinder(s * 0.5, s * 0.1, segs=28, center=(0, s * 0.5, 0)), 90, center=(0, s * 0.5, 0)), "#fbbf24")
    elif shape == "house":
        add(_box(s, s * 0.7, s, center=(0, s * 0.35, 0)), "#e2e8f0")
        add(_roof(s * 1.08, s * 0.5, s * 1.04, center=(0, s * 0.7, 0)), "#b91c1c")
        add(_box(s * 0.22, s * 0.4, s * 0.05, center=(0, s * 0.2, s * 0.51)), "#7c2d12")
        add(_box(s * 0.18, s * 0.18, s * 0.05, center=(-s * 0.28, s * 0.48, s * 0.51)), "#38bdf8")
        add(_box(s * 0.18, s * 0.18, s * 0.05, center=(s * 0.28, s * 0.48, s * 0.51)), "#38bdf8")
        add(_box(s * 0.12, s * 0.4, s * 0.12, center=(s * 0.3, s * 1.0, 0)), "#7f1d1d")
    elif shape == "tree":
        add(_cylinder(s * 0.09, s * 0.6, segs=12, center=(0, s * 0.3, 0)), "#78350f")
        add(_cone(s * 0.42, s * 0.7, center=(0, s * 0.5, 0)), "#16a34a")
        add(_cone(s * 0.33, s * 0.6, center=(0, s * 0.85, 0)), "#22c55e")
    elif shape == "robot":
        add(_box(s * 0.7, s * 0.8, s * 0.45, center=(0, s * 0.9, 0)), color)
        add(_box(s * 0.52, s * 0.4, s * 0.4, center=(0, s * 1.55, 0)), color)
        add(_box(s * 0.12, s * 0.1, s * 0.04, center=(-s * 0.12, s * 1.6, s * 0.21)), "#22d3ee")
        add(_box(s * 0.12, s * 0.1, s * 0.04, center=(s * 0.12, s * 1.6, s * 0.21)), "#22d3ee")
        add(_box(s * 0.4, s * 0.06, s * 0.04, center=(0, s * 1.43, s * 0.21)), "#0f172a")
        add(_box(s * 0.16, s * 0.6, s * 0.16, center=(-s * 0.5, s * 0.95, 0)), "#334155")
        add(_box(s * 0.16, s * 0.6, s * 0.16, center=(s * 0.5, s * 0.95, 0)), "#334155")
        add(_box(s * 0.22, s * 0.5, s * 0.22, center=(-s * 0.2, s * 0.25, 0)), "#1e293b")
        add(_box(s * 0.22, s * 0.5, s * 0.22, center=(s * 0.2, s * 0.25, 0)), "#1e293b")
        add(_cylinder(s * 0.03, s * 0.2, segs=8, center=(0, s * 1.85, 0)), "#94a3b8")
        add(_sphere(s * 0.06, segs=8, rings=6, center=(0, s * 1.98, 0)), "#f87171")
    elif shape == "sword":
        add(_box(s * 0.13, s * 1.25, s * 0.035, center=(0, s * 1.12, 0)), "#cbd5e1")
        add(_pyramid(s * 0.13, s * 0.18, center=(0, s * 1.745, 0)), "#e2e8f0")
        add(_box(s * 0.52, s * 0.1, s * 0.14, center=(0, s * 0.46, 0)), "#f59e0b")
        add(_cylinder(s * 0.06, s * 0.4, segs=10, center=(0, s * 0.22, 0)), "#7c2d12")
        add(_sphere(s * 0.09, segs=10, rings=6, center=(0, s * 0.02, 0)), "#f59e0b")
    else:
        raise ValueError("I do not know the shape '%s'. Use one of: %s." % (shape, ", ".join(SHAPES)))
    return parts


def write_obj(shape, path, size=1.0, color="#3b82f6", height=None, title=None):
    """Write OBJ + MTL + preview HTML. Return (obj_path, vert_count, face_count, preview_path)."""
    parts = build_model(shape, size, color, height)
    return write_parts(parts, path, title=title)


def write_parts(parts, path, title=None):
    """Write OBJ + MTL + preview HTML for a list of colored parts."""
    path = str(path)
    if not path.lower().endswith(".obj"):
        path += ".obj"
    folder = os.path.dirname(os.path.abspath(path))
    if folder:
        os.makedirs(folder, exist_ok=True)
    base = os.path.splitext(os.path.basename(path))[0]
    mtl_path = os.path.join(folder, base + ".mtl")

    material_names = {}
    for part in parts:
        hex_color = str(part["color"]).lower()
        if hex_color not in material_names:
            material_names[hex_color] = "mat_%d" % (len(material_names) + 1)

    obj_lines = ["# Made by Clicker", "o %s" % (title or base), "mtllib %s.mtl" % base]
    mtl_lines = ["# Made by Clicker"]
    for hex_color, mat_name in material_names.items():
        r, g, b = _hex_to_rgb(hex_color)
        mtl_lines.extend(["newmtl %s" % mat_name, "Kd %.4f %.4f %.4f" % (r, g, b),
                          "Ka 0.15 0.15 0.15", "Ks 0.08 0.08 0.08", "d 1.0", "illum 2", ""])
    all_colors = {mat_name: hex_color for hex_color, mat_name in material_names.items()}

    index_base = 1
    vert_count = 0
    face_count = 0
    for part in parts:
        mat = material_names[str(part["color"]).lower()]
        for x, y, z in part["verts"]:
            obj_lines.append("v %.5f %.5f %.5f" % (x, y, z))
        obj_lines.append("usemtl %s" % mat)
        for face in part["faces"]:
            indices = " ".join(str(index_base + i) for i in face)
            obj_lines.append("f " + indices)
            face_count += 1
        index_base += len(part["verts"])
        vert_count += len(part["verts"])
    obj_text = "\n".join(obj_lines) + "\n"
    with open(path, "w", encoding="utf-8") as f:
        f.write(obj_text)
    with open(mtl_path, "w", encoding="utf-8") as f:
        f.write("\n".join(mtl_lines))

    preview_path = os.path.join(folder, base + "_preview.html")
    preview = PREVIEW_HTML.replace("__TITLE__", title or base)
    preview = preview.replace("__OBJ__", json.dumps(obj_text))
    preview = preview.replace("__MATS__", json.dumps(all_colors))
    with open(preview_path, "w", encoding="utf-8") as f:
        f.write(preview)
    return path, vert_count, face_count, preview_path


PREVIEW_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__ - 3D preview</title>
<style>
html,body{margin:0;height:100%;overflow:hidden;background:#0b1020;font-family:Segoe UI,Arial,sans-serif;color:#e2e8f0;touch-action:none}
#info{position:fixed;top:10px;left:0;right:0;text-align:center;font-size:14px;opacity:.85;pointer-events:none}
</style>
</head>
<body>
<div id="info">__TITLE__ - drag to turn, scroll to zoom</div>
<script src="https://cdn.jsdelivr.net/npm/three@0.149.0/build/three.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/three@0.149.0/examples/js/loaders/OBJLoader.js"></script>
<script>
(function(){
const OBJ_TEXT = __OBJ__;
const MATS = __MATS__;
const scene=new THREE.Scene(); scene.background=new THREE.Color(0x0b1020);
const camera=new THREE.PerspectiveCamera(45, innerWidth/innerHeight, 0.01, 500);
const renderer=new THREE.WebGLRenderer({antialias:true}); renderer.setSize(innerWidth, innerHeight); renderer.setPixelRatio(Math.min(devicePixelRatio,2)); document.body.appendChild(renderer.domElement);
scene.add(new THREE.HemisphereLight(0xffffff, 0x334155, 1.0));
const sun=new THREE.DirectionalLight(0xffffff, 0.8); sun.position.set(4,8,6); scene.add(sun);
const object=new THREE.OBJLoader().parse(OBJ_TEXT);
object.traverse(function(child){ if(child.isMesh){ const name=child.material && child.material.name; child.material=new THREE.MeshStandardMaterial({color:(MATS[name]||'#3b82f6'), roughness:0.55, metalness:0.1, side:THREE.DoubleSide}); } });
const box=new THREE.Box3().setFromObject(object); const center=box.getCenter(new THREE.Vector3()); const span=box.getSize(new THREE.Vector3()).length()||1;
object.position.sub(center); scene.add(object);
const pivot=new THREE.Group(); scene.add(pivot);
camera.position.set(0, span*0.25, span*1.35); camera.lookAt(0,0,0);
let drag=false, px=0, py=0, rotY=0.6, rotX=0.12;
function apply(){ object.rotation.y=rotY; object.rotation.x=rotX; }
apply();
renderer.domElement.addEventListener('pointerdown', function(e){ drag=true; px=e.clientX; py=e.clientY; });
addEventListener('pointerup', function(){ drag=false; });
addEventListener('pointermove', function(e){ if(!drag) return; rotY+=(e.clientX-px)*0.01; rotX=Math.max(-1.2, Math.min(1.2, rotX+(e.clientY-py)*0.01)); px=e.clientX; py=e.clientY; apply(); });
addEventListener('wheel', function(e){ camera.position.z=Math.max(span*0.6, Math.min(span*4, camera.position.z+e.deltaY*0.002*span)); }, {passive:true});
addEventListener('resize', function(){ camera.aspect=innerWidth/innerHeight; camera.updateProjectionMatrix(); renderer.setSize(innerWidth, innerHeight); });
(function loop(){ requestAnimationFrame(loop); if(!drag) rotY+=0.004; apply(); camera.lookAt(0,0,0); renderer.render(scene, camera); })();
})();
</script>
</body>
</html>
"""


def create_3d_model(shape, path=None, size=1.0, color="#3b82f6", height=None, cfg=None, open_after=True):
    """Make a 3D model file and a browser preview. Return a message."""
    shape = str(shape or "").strip().lower()
    if shape not in SHAPES:
        raise ValueError("I do not know the shape '%s'. Use one of: %s." % (shape, ", ".join(SHAPES)))
    try:
        size = max(0.05, min(50.0, float(size)))
    except (TypeError, ValueError):
        size = 1.0
    if path:
        target = str(path)
        if not os.path.isabs(target):
            base = os.environ.get("USERPROFILE") or os.path.expanduser("~")
            target = os.path.join(base, target)
    else:
        base = os.environ.get("USERPROFILE") or os.path.expanduser("~")
        folder = os.path.join(base, "Documents", "ClickerModels")
        target = os.path.join(folder, "%s_%s.obj" % (shape, _timestamp()))
    obj_path, verts, faces, preview = write_obj(shape, target, size, color, height)
    opened = False
    if open_after:
        try:
            os.startfile(preview)
            opened = True
        except Exception:
            opened = False
    note = " I opened the preview in the browser." if opened else " Call open_file on the preview to see it."
    return (
        "Saved the 3D model (%s) to %s (%d vertices, %d faces) with material file %s and preview %s.%s"
        % (shape, obj_path, verts, faces, obj_path[:-4] + ".mtl", preview, note)
    )


def image_to_3d(image, path=None, width=1.0, height=0.25, grid=40, color=None, open_after=True):
    """Turn a picture into a colored 3D relief model (OBJ + MTL + preview). Return a message."""
    raw = str(image or "").strip().strip('"')
    if not raw:
        raise ValueError("Give the path of an image file.")
    base_dir = os.environ.get("USERPROFILE") or os.path.expanduser("~")
    src = raw if os.path.isabs(raw) else os.path.join(base_dir, raw)
    if not os.path.isfile(src):
        raise ValueError("I could not find the image %s." % raw)
    try:
        from PIL import Image
    except Exception as exc:
        raise ValueError("Pillow is needed to read images (%s)." % exc)
    try:
        img = Image.open(src).convert("RGB")
    except Exception as exc:
        raise ValueError("I could not open the image %s (%s)." % (raw, exc))
    try:
        grid = max(8, min(96, int(grid)))
    except (TypeError, ValueError):
        grid = 40
    w0, h0 = img.size
    if w0 <= 0 or h0 <= 0:
        raise ValueError("The image is empty.")
    if w0 >= h0:
        gw = grid
        gh = max(4, int(round(grid * h0 / float(w0))))
    else:
        gh = grid
        gw = max(4, int(round(grid * w0 / float(h0))))
    small = img.resize((gw, gh), Image.LANCZOS)
    lum = small.convert("L")
    palette = max(2, min(6, grid // 6))
    quant = small.quantize(colors=palette).convert("RGB")
    try:
        width = max(0.05, min(20.0, float(width)))
    except (TypeError, ValueError):
        width = 1.0
    try:
        height = max(0.0, min(5.0, float(height)))
    except (TypeError, ValueError):
        height = 0.25
    depth = width * gh / float(gw)
    dx = width / float(gw - 1)
    dz = depth / float(gh - 1) if gh > 1 else 0.0
    bright = [[lum.getpixel((x, y)) / 255.0 for x in range(gw)] for y in range(gh)]
    groups = {}
    for j in range(gh - 1):
        for i in range(gw - 1):
            r, g, b = quant.getpixel((i, j))
            hex_color = "#%02x%02x%02x" % ((r // 16) * 16, (g // 16) * 16, (b // 16) * 16)
            group = groups.setdefault(hex_color, {"color": hex_color, "verts": [], "faces": []})
            idx = []
            for ci, cj in ((i, j), (i, j + 1), (i + 1, j + 1), (i + 1, j)):
                x = -width / 2.0 + ci * dx
                z = -depth / 2.0 + cj * dz
                y = bright[cj][ci] * height
                group["verts"].append((x, y, z))
                idx.append(len(group["verts"]) - 1)
            group["faces"].append(tuple(idx))
    side_color = str(color or "").strip().lower()
    if not (side_color.startswith("#") and len(side_color) in (4, 7)):
        side_color = "#334155"
    side = {"color": side_color, "verts": [], "faces": []}
    edges = []
    for i in range(gw - 1):
        edges.append(((i, 0), (i + 1, 0)))
        edges.append(((i, gh - 1), (i + 1, gh - 1)))
    for j in range(gh - 1):
        edges.append(((0, j), (0, j + 1)))
        edges.append(((gw - 1, j), (gw - 1, j + 1)))
    for (i1, j1), (i2, j2) in edges:
        p1 = (-width / 2.0 + i1 * dx, bright[j1][i1] * height, -depth / 2.0 + j1 * dz)
        p2 = (-width / 2.0 + i2 * dx, bright[j2][i2] * height, -depth / 2.0 + j2 * dz)
        q1 = (p1[0], 0.0, p1[2])
        q2 = (p2[0], 0.0, p2[2])
        base = len(side["verts"])
        side["verts"].extend([p1, p2, q2, q1])
        side["faces"].append((base, base + 1, base + 2, base + 3))
    parts = list(groups.values())
    if side["faces"]:
        parts.append(side)
    if path:
        target = str(path)
        if not os.path.isabs(target):
            target = os.path.join(base_dir, target)
    else:
        folder = os.path.join(base_dir, "Documents", "ClickerModels")
        stem = os.path.splitext(os.path.basename(src))[0] or "image"
        target = os.path.join(folder, "%s_relief_%s.obj" % (stem, _timestamp()))
    title = (os.path.splitext(os.path.basename(src))[0] or "Image") + " relief"
    obj_path, verts, faces, preview = write_parts(parts, target, title=title)
    opened = False
    if open_after:
        try:
            os.startfile(preview)
            opened = True
        except Exception:
            opened = False
    note = " I opened the preview in the browser." if opened else " Call open_file on the preview to see it."
    return (
        "Saved the 3D model from image %s to %s (%d vertices, %d faces) with material file %s and preview %s.%s"
        % (raw, obj_path, verts, faces, obj_path[:-4] + ".mtl", preview, note)
    )


def _timestamp():
    import time
    return time.strftime("%Y%m%d_%H%M%S")
