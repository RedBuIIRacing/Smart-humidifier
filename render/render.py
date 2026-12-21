"""Render helper: builds zr2 scene files from parts.json and the assembly STLs."""
import json, os, subprocess, sys
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
CAD = os.path.join(HERE, "..", "cad")
ASM = os.path.join(CAD, "stl", "assembly")
ZR = os.path.join(HERE, "zr2")
META = json.load(open(os.path.join(CAD, "parts.json")))

HYG = {"hyg_front", "hyg_back", "hyg_door", "hyg_clips", "h_epd", "h_xiao", "h_tps", "h_cap", "h_holder", "h_cells", "h_sht40"}
HUM = [k for k in META if k not in HYG]

def render(out, parts, elev=22, azim=-62, size=(1400, 1000), ss=2, persp=1, fov=28, clips=(), offsets=None,
           colors=None, fit=None, margin=0.05, bg=(255, 255, 255)):
    offsets = offsets or {}
    colors = colors or {}
    lines = [f"size {size[0]} {size[1]} {ss}", f"cam {elev} {azim} {persp} {fov}", f"bg {bg[0]} {bg[1]} {bg[2]}"]
    if fit:
        lines.append("fit " + " ".join(str(v) for v in fit) + f" {margin}")
    for c in clips:
        lines.append("clip " + " ".join(str(v) for v in c))
    for p in parts:
        col = colors.get(p, META[p]["color"])
        dx, dy, dz = offsets.get(p, (0, 0, 0))
        lines.append(f"mesh {os.path.join(ASM, p + '.stl')} {col[0]} {col[1]} {col[2]} {dx} {dy} {dz}")
    sc = out + ".scene"
    open(sc, "w").write("\n".join(lines) + "\n")
    ppm = out + ".ppm"
    subprocess.run([ZR, sc, ppm], check=True)
    Image.open(ppm).save(out)
    os.remove(ppm); os.remove(sc)
    return out

if __name__ == "__main__":
    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    render(os.path.join(HERE, "out", "quick_front.png"), HUM + list(HYG))
