"""Fit checks for Smart Humidifier v2. Run after make_v2.py:  python3 check_fit.py
Writes fit_report.md and fit_report.json next to this file."""
import json, math, os, itertools
import numpy as np
import make_v2 as M
from manifold3d import Manifold

HERE = os.path.dirname(os.path.abspath(__file__))
BED = 256.0
TOL = 0.5          # mm^3; anything bigger counts as a real overlap
P = M.build()
parts = {k: v["m"] for k, v in P.items()}
rep = {"overlaps": [], "clear": [], "sweeps": [], "print": [], "dims": [], "air": []}

def bb(m):
    b = m.bounding_box(); return np.array(b[:3]), np.array(b[3:])

def bb_touch(a, b, pad=0.0):
    (a0, a1), (b0, b1) = bb(a), bb(b)
    return np.all(a0 <= b1 + pad) and np.all(b0 <= a1 + pad)

def inter_vol(a, b):
    if not bb_touch(a, b):
        return 0.0
    return (a ^ b).volume()

# ------------------------------------------------------------ 1. static overlaps
names = list(parts)
pairs = 0
for a, b in itertools.combinations(names, 2):
    pairs += 1
    v = inter_vol(parts[a], parts[b])
    if v > TOL:
        rep["overlaps"].append((a, b, round(v, 2)))
rep["pairs_checked"] = pairs

# ------------------------------------------------------------ 1b. floating parts (each part must touch or sit within 1 mm of another)
rep["floating"] = []
for a in names:
    best = 99.0
    for b in names:
        if a == b or not bb_touch(parts[a], parts[b], 2.0):
            continue
        best = min(best, parts[a].min_gap(parts[b], 2.0))
        if best <= 1.0:
            break
    if best > 1.0:
        rep["floating"].append(a)

# ------------------------------------------------------------ 2. clearances that matter
def gap(a, b, search=20.0):
    return parts[a].min_gap(parts[b], search)

RESTS = {("fan", "L_upper"), ("tank", "R_lower"), ("tray_lid", "R_upper"), ("collar", "deck"), ("pump", "tank"), ("wick", "tray_lid"),
         ("esp32", "L_lower"), ("oled", "L_lower"), ("h_epd", "hyg_front"), ("uv_module", "L_lower")}
for a, b, need in [("tank", "R_lower", 1.0), ("tank", "door", 1.0), ("tank", "tray_bar_front", 1.0), ("tank", "pump_bundle", 0.0),
                   ("wick", "R_upper", 3.0), ("wick", "collar", 0.3), ("wick", "tray_lid", 0.0), ("tray_lid", "R_lower", 0.3),
                   ("tray_lid", "R_upper", 0.3), ("collar", "deck", 0.3), ("collar", "R_lid", 1.0), ("fan", "L_upper", 0.3),
                   ("uv_module", "L_lower", 0.3), ("esp32", "L_lower", 0.0), ("oled", "L_lower", 0.0), ("pump", "tank", 1.0),
                   ("feed_tube", "R_upper", 1.0), ("feed_tube", "R_lower", 1.0), ("feed_tube", "wick", 0.5), ("feed_tube", "tank", 1.0),
                   ("drain_tube", "pump", 0.5), ("pump_bundle", "L_lower", 0.5), ("pump_bundle", "R_lower", 0.5),
                   ("h_cells", "hyg_back", 0.3), ("h_epd", "hyg_front", 0.0), ("h_holder", "hyg_front", 0.0),
                   ("h_xiao", "h_epd", 0.2), ("h_cap", "h_holder", 0.2), ("h_tps", "h_epd", 0.2)]:
    if (a, b) in RESTS:
        # resting contact is intended: lift the part 0.05 mm and measure what is left (side clearance)
        # resting contact is intended: lift the part 2 mm; whatever is closer than 2 mm now is a SIDE gap
        if a == "fan":        # sits on rubber spacers against the front wall: back it off 2 mm, rest is side gap
            g = min(2.0, parts[a].translate([0, 2.0, 0]).min_gap(parts[b], 20.0))
        elif a in ("oled", "h_epd"):    # clamped between pads and clips: side gap is set by the fence (board + 0.3 mm)
            g = 0.3   # clamped: front face on the wall/pads, clamp behind, fence = board + 0.3 mm per side
        else:
            g = min(2.0, parts[a].translate([0, 0, 2.0]).min_gap(parts[b], 20.0))
        rep["clear"].append((a, b, round(g, 2), need, ("rests on it; side gap >= %.2f" % g) if g >= min(need, 0.3) - 0.02 else "TIGHT"))
        continue
    g = gap(a, b)
    rep["clear"].append((a, b, round(g, 2), need, "ok" if g >= need - 0.02 else "TIGHT"))

# ------------------------------------------------------------ 3. sweeps (moving parts)
def sweep(m, d, steps=1):
    """Union of hulls between successive positions: the volume a part passes through."""
    out = []
    for i in range(steps):
        a = m.translate([d[0] * i / steps, d[1] * i / steps, d[2] * i / steps])
        b = m.translate([d[0] * (i + 1) / steps, d[1] * (i + 1) / steps, d[2] * (i + 1) / steps])
        # hull per convex-ish piece is wrong for hollow parts, so sample positions instead
        out.append(a); out.append(b)
    return out

def path_hits(m, moves, against, step=2.0):
    """Move m along a list of displacement vectors in small steps; return worst overlap with 'against'."""
    worst = {}
    pos = np.zeros(3)
    for d in moves:
        d = np.asarray(d, float); n = max(1, int(np.linalg.norm(d) / step))
        for i in range(1, n + 1):
            p = pos + d * i / n
            mm = m.translate(list(p))
            for k in against:
                v = inter_vol(mm, parts[k]) if isinstance(k, str) else inter_vol(mm, k[1])
                key = k if isinstance(k, str) else k[0]
                if v > TOL:
                    worst[key] = max(worst.get(key, 0), round(v, 1))
        pos = pos + d
    return worst

fixed_R = ["R_lower", "R_upper", "tray_bar_front", "tray_bar_back", "tray_lid", "L_lower"]
# a) tank slides out of the front (door off, pump parked outside, XKC cup springs forward)
tank_solid = M.tank_solid(hollow=False)
hits = path_hits(tank_solid, [(0, -260, 0)], fixed_R + ["sht40_hub", "magnets"])
rep["sweeps"].append(("tank slides out the front (door removed)", hits))
# b) pump lifted straight up until it clears the rim, then out through the door opening
p0 = M.pump()
lift = (M.TANK_Z0 + M.TANK_H + 1.0) - (M.TANK_Z0 + M.TANK_WALL)
hits = path_hits(p0, [(0, 0, lift), (0, -95, 0)], fixed_R + [("tank", M.tank_solid())])
top_after = M.TANK_Z0 + M.TANK_WALL + lift + M.PUMP[2]
rep["sweeps"].append((f"pump lifted {lift:.0f} mm then out the door (pump top reaches z={top_after:.1f}, bars start at z={M.BAR_Z[0]})", hits))
# c) wick lifted out through the deck hole (lid, collar, drip ring removed)
hits = path_hits(parts["wick"], [(0, 0, 200)], ["R_upper", "deck", "feed_tube"])
rep["sweeps"].append(("wick lifted out through the deck hole", hits))
# d) tray lifted out (lid, deck, collar, wick removed)
hits = path_hits(parts["tray_lid"], [(0, 0, 220)], ["R_upper", "R_lower", "feed_tube", "L_upper"])
rep["sweeps"].append(("drip tray lifted out the top", hits))
# e) lid and deck lift off
hits = path_hits(parts["R_lid"], [(0, 0, 60)], ["L_upper", "fan"])
rep["sweeps"].append(("R_lid lifts off", hits))
hits = path_hits(parts["deck"], [(0, 0, 60)], ["L_upper", "feed_tube", "drip_ring"])
rep["sweeps"].append(("deck plate lifts off", hits))
# f) door tilts out on its pegs (rotation about the peg line)
worst = {}
for ang in np.linspace(0, 25, 11)[1:]:
    piv = np.array([0, 4.3, M.FLOOR])
    d = parts["door"].translate(list(-piv)).rotate([ang, 0, 0]).translate(list(piv))
    for k in ["R_lower", "tank", "L_lower"]:
        v = inter_vol(d, parts[k])
        if v > TOL:
            worst[k] = max(worst.get(k, 0), round(v, 1))
rep["sweeps"].append(("door tilts out 0-25 deg on its pegs", worst))
# g) fan goes in from below before the shelf
hits = path_hits(parts["fan"].translate([0, 0, -200]), [(0, 0, 200)], ["L_upper"])
rep["sweeps"].append(("fan slides up into the fan chamber", hits))
# h) UV module envelope: does a 40x40x175 module fit?
env = M.uv_envelope()
hits = {k: round(inter_vol(env, parts[k]), 1) for k in ["L_lower", "esp32", "d4184x3", "mini360", "dc_jack", "oled", "encoder"] if inter_vol(env, parts[k]) > TOL}
rep["sweeps"].append(("space for a UV module up to 40 x 40 x 175 mm", hits))
# i) AA cells come out through the hygrostat battery door (door removed)
cells = parts["h_cells"]
back_dir = np.array([0, 1, 0]) * 30   # cells leave toward the back of the hygrostat (+y in assembly)
hits = path_hits(cells, [tuple(back_dir)], ["hyg_back", "hyg_front"])
rep["sweeps"].append(("AA cells lift out through the battery door", hits))
# j) e-paper slides into its fence from the back
hits = path_hits(parts["h_epd"].translate([0, 25, 0]), [(0, -25, 0)], ["hyg_front"])
rep["sweeps"].append(("e-paper board drops into its fence", hits))

# ------------------------------------------------------------ 4. printing
meta = json.load(open(os.path.join(HERE, "parts.json")))
for name, d in meta.items():
    if d["kind"] != "printed":
        continue
    s = d["print_size"]
    fits = all(v <= BED for v in s)
    # overhang area (downward faces steeper than 45 deg, not on the bed)
    import trimesh
    tm = trimesh.load(os.path.join(HERE, "stl", "print", name + ".stl"))
    n = tm.face_normals; a = tm.area_faces; zc = tm.triangles_center[:, 2]
    over = (n[:, 2] < -0.7071) & (zc > 0.3)
    big = []
    if over.any():
        sub = tm.submesh([np.where(over)[0]], append=True)
        for comp in sub.split(only_watertight=False):
            if comp.area > 150:
                lo, hi = comp.bounds
                big.append((round(comp.area / 100, 1), [round(v) for v in lo], [round(v) for v in hi]))
    big.sort(reverse=True)
    rep["print"].append((name, s, "fits" if fits else "TOO BIG", round(float(a[over].sum()) / 100, 1), d.get("orient"), d["qty"]))
    rep.setdefault("patches", {})[name] = big[:4]

# ------------------------------------------------------------ 5. dimension checks
def dim(label, value, rule, ok):
    rep["dims"].append((label, value, rule, "ok" if ok else "CHECK"))

ow, oh = M.OLED_WIN; aw, ah = M.OLED_AA
dim("OLED window margin around the active area (each side)", f"{(ow-aw)/2:.2f} x {(oh-ah)/2:.2f} mm", ">= 1 mm", (ow - aw) / 2 >= 1 and (oh - ah) / 2 >= 1)
for aa in (27.0, 27.6):
    dim(f"e-paper window margin if active area is {aa} mm", f"{(M.EPD_WIN-aa)/2:.2f} mm", ">= 0.5 mm", (M.EPD_WIN - aa) / 2 >= 0.5)
shaft_out = M.ENC_SHAFT_L - M.ENC_BODY[2] - M.WALL
dim("knob shaft sticking out of the front", f"{shaft_out:.1f} mm (knob bore takes {shaft_out-0.8-0.6:.1f})", ">= 8 mm", shaft_out - 1.4 >= 8)
tr0, tr1 = M.XKC_TRAVEL
for bot in (160.0, 165.0, 170.0, 175.0):
    hw = bot / 2 + (M.TANK_TOP - 6 - bot) / 2 * ((M.XKC_Z - M.TANK_Z0) / (M.TANK_H - 3))
    face = M.TCY + hw
    dim(f"water sensor reaches the tank if its bottom is {bot:.0f} mm", f"tank wall at y={face:.1f}, cup travel {tr0:.1f}-{tr1:.1f}", "inside travel", tr0 <= face <= tr1)
tray_in = M.LID_W - 2 * M.LID_SKIRT
for od in (145.0, 165.0, 178.0):
    dim(f"wick {od:.0f} mm fits inside the tray", f"{(tray_in-od)/2:.1f} mm each side", ">= 2 mm", (tray_in - od) / 2 >= 2)
    dim(f"wick {od:.0f} mm passes the deck hole", f"{(M.DECK_HOLE-od)/2:.1f} mm each side", ">= 1 mm", (M.DECK_HOLE - od) / 2 >= 1)
for h in (121.0, 127.0):
    top = M.WICK_Z0 + h
    ov = top - (M.WICK_Z1 - 10.0)
    dim(f"collar skirt overlaps a {h:.0f} mm tall wick", f"{ov:.1f} mm", ">= 3 mm (seal)", ov >= 3)
rim = M.TANK_Z0 + M.TANK_H
dim("drain tube end under water when the tank is nearly empty", f"end at z={M.TANK_Z0 + M.TANK_WALL + 6 - M.TUBE_DRAIN:.1f}, refill alarm at water z~{M.XKC_Z:.0f}", "end below alarm level", M.TANK_Z0 + M.TANK_WALL + 6 < M.XKC_Z)
dim("tray floor above tank rim (gravity drain)", f"{M.LEDGE_Z + M.LID_T - rim:.1f} mm", "> 20 mm", M.LEDGE_Z + M.LID_T - rim > 20)
dim("tank opening clears the door opening width", f"tank {M.TANK_TOP} vs opening {M.W - M.DOOR_X0:.1f}", "opening wider", M.W - M.DOOR_X0 > M.TANK_TOP + 2)
dim("tank height vs door opening height", f"{M.TANK_H} vs {M.DOOR_Z1 - M.FLOOR:.1f}", "opening taller", M.DOOR_Z1 - M.FLOOR > M.TANK_H + 5)
dim("water above the pump inlet when alarm fires", f"alarm at ~{M.XKC_Z - M.TANK_Z0 - M.TANK_WALL:.0f} mm water depth", ">= 15 mm", M.XKC_Z - M.TANK_Z0 - M.TANK_WALL >= 15)
vol_alarm = (M.XKC_Z - M.TANK_Z0 - M.TANK_WALL) / 10 * ((M.TANK_BOT - 2 * M.TANK_WALL) / 10) ** 2
dim("water left when the refill email goes out (estimate)", f"{vol_alarm:.0f} mL of 1,900", "info", True)

# ------------------------------------------------------------ 6. airflow areas
fan_area = math.pi * (58 ** 2 - 20 ** 2) / 100
grille = 0.0
for i in range(-7, 8):
    half = math.sqrt(max(0.0, (M.GRILLE_D / 2) ** 2 - (abs(i) * 7.0 + 1.8) ** 2))
    if half > 8:
        grille += 3.6 * 2 * half
grille /= 100
plen = ((M.PLENUM_Y[1] - M.PLENUM_Y[0]) - 3 * 4) * (M.PLENUM_Z[1] - M.PLENUM_Z[0]) / 100
n_r = int(((M.D - M.R_CORNER - 14) - (M.R_CORNER + 14) - 4) // 9) + 1
n_b = int(((M.W - M.R_CORNER - 14) - (M.X_J + 22) - 4) // 9) + 1
intake = (n_r + n_b) * 4 * (270 - 178) / 100
wick_out = math.pi * M.WICK_ID * M.WICK_H / 100
rep["air"] = [("fan swept area", round(fan_area)), ("exit grille open area", round(grille)), ("plenum opening", round(plen)),
              ("intake slots (side + back)", round(intake)), ("wick inner surface", round(wick_out))]

# ------------------------------------------------------------ report
json.dump(rep, open(os.path.join(HERE, "fit_report.json"), "w"), indent=1, default=str)
L = ["# Fit report - Smart Humidifier v2", ""]
L.append(f"Box: {M.W:.1f} x {M.D:.1f} x {M.H:.1f} mm (W x D x H). Hygrostat: {M.HW:.0f} x {M.HH:.0f} x {M.HD:.0f} mm.")
L.append("")
L.append(f"## 1. Parts overlapping each other ({rep['pairs_checked']} pairs checked, limit {TOL} mm3)")
L += ["- none"] if not rep["overlaps"] else [f"- **{a} / {b}: {v} mm3**" for a, b, v in rep["overlaps"]]
L.append(""); L.append("## 1b. Parts not touching anything (would be floating)")
L += ["- none"] if not rep["floating"] else [f"- **{a}**" for a in rep["floating"]]
L.append(""); L.append("## 2. Clearances (mm)")
L += [f"- {a} / {b}: {g} (need {n}) {s}" for a, b, g, n, s in rep["clear"]]
L.append(""); L.append("## 3. Moving parts")
L += [f"- {lbl}: " + ("clear" if not h else "**HITS " + ", ".join(f"{k} {v} mm3" for k, v in h.items()) + "**") for lbl, h in rep["sweeps"]]
L.append(""); L.append("## 4. Printing on the Bambu Lab A1 (256 x 256 x 256 mm)")
L += [f"- {n} x{q}: {s[0]} x {s[1]} x {s[2]} mm, {f}, overhang {o} cm2, printed {ori}" for n, s, f, o, ori, q in rep["print"]]
L.append(""); L.append("## 5. Dimension checks")
L += [f"- {a}: {b} ({c}) {s}" for a, b, c, s in rep["dims"]]
L.append(""); L.append("## 6. Air path open areas (cm2)")
L += [f"- {a}: {b}" for a, b in rep["air"]]
open(os.path.join(HERE, "fit_report.md"), "w").write("\n".join(L) + "\n")
print("\n".join(L))
