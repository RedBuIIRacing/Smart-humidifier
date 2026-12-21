"""All v2 renders, with labels. Run from this folder after cad/make_v2.py."""
import os, sys, json, subprocess, math
import numpy as np
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cad"))
import make_v2 as M
import trimesh

HERE = os.path.dirname(os.path.abspath(__file__))
ASM = os.path.join(HERE, "..", "cad", "stl", "assembly")
PRN = os.path.join(HERE, "..", "cad", "stl", "print")
OUT = os.path.join(HERE, "out"); os.makedirs(OUT, exist_ok=True)
TMP = os.path.join(HERE, "tmp"); os.makedirs(TMP, exist_ok=True)
ZR = os.path.join(HERE, "zr2")
META = json.load(open(os.path.join(HERE, "..", "cad", "parts.json")))
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONTB = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
def font(sz, bold=False): return ImageFont.truetype(FONTB if bold else FONT, sz)

HYG = ["hyg_front", "hyg_back", "hyg_door", "hyg_clips", "h_epd", "h_xiao", "h_tps", "h_cap", "h_holder", "h_cells", "h_sht40"]
HUM = [k for k in META if k not in HYG]
INK = (40, 44, 52)

def zr(out, items, elev, azim, size=(1600, 1150), ss=2, persp=1, fov=26, clips=(), fit=None, margin=0.06, bg=(255, 255, 255)):
    """items: list of (stl_path, rgb, offset)"""
    L = [f"size {size[0]} {size[1]} {ss}", f"cam {elev} {azim} {persp} {fov}", f"bg {bg[0]} {bg[1]} {bg[2]}"]
    if fit: L.append("fit " + " ".join(f"{v:.3f}" for v in fit) + f" {margin}")
    for c in clips: L.append("clip " + " ".join(f"{v:.3f}" for v in c))
    for path, col, off in items:
        L.append(f"mesh {path} {col[0]} {col[1]} {col[2]} {off[0]:.3f} {off[1]:.3f} {off[2]:.3f}")
    sc = os.path.join(TMP, "s.txt"); open(sc, "w").write("\n".join(L) + "\n")
    ppm = os.path.join(TMP, "o.ppm"); prj = os.path.join(TMP, "p.txt")
    subprocess.run([ZR, sc, ppm, prj], check=True)
    img = Image.open(ppm).convert("RGB")
    v = [list(map(float, l.split())) for l in open(prj)]
    P = dict(ctr=np.array(v[0]), rt=np.array(v[1]), up=np.array(v[2]), fw=np.array(v[3]), camd=v[4][0], sc=v[4][1], ox=v[4][2], oy=v[4][3],
             persp=int(v[4][4]), W=int(v[4][5]), H=int(v[4][6]), SS=int(v[4][7]))
    return img, P

def proj(P, p):
    d = np.asarray(p, float) - P["ctr"]
    x, y, z = d @ P["rt"], d @ P["up"], d @ P["fw"]
    if P["persp"]:
        k = P["camd"] / (P["camd"] - z); x *= k; y *= k
    w, h = P["W"] * P["SS"], P["H"] * P["SS"]
    return ((x - P["ox"]) * P["sc"] + w / 2) / P["SS"], (h / 2 - (y - P["oy"]) * P["sc"]) / P["SS"]

def items(names, offsets=None, colors=None):
    offsets = offsets or {}; colors = colors or {}
    return [(os.path.join(ASM, n + ".stl"), colors.get(n, META[n]["color"]), offsets.get(n, (0, 0, 0))) for n in names]

def label(img, P, pairs, fs=22, side_pad=18):
    """pairs: list of (text, 3D point, (dx, dy) text offset in px)"""
    d = ImageDraw.Draw(img); f = font(fs)
    for text, p, (dx, dy) in pairs:
        x, y = proj(P, p)
        tx, ty = x + dx, y + dy
        d.line([(x, y), (tx, ty)], fill=(255, 255, 255), width=6)
        d.line([(x, y), (tx, ty)], fill=INK, width=2)
        d.ellipse([x - 6, y - 6, x + 6, y + 6], fill=(255, 255, 255))
        d.ellipse([x - 4, y - 4, x + 4, y + 4], fill=(220, 70, 40))
        bb = d.textbbox((0, 0), text, font=f)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        ax = tx - tw - 8 if dx < 0 else tx + 8
        d.rectangle([ax - 5, ty - th / 2 - 6, ax + tw + 5, ty + th / 2 + 6], fill=(255, 255, 255))
        d.text((ax, ty - th / 2 - 3), text, fill=INK, font=f)
    return img

def title(img, text, sub=None):
    d = ImageDraw.Draw(img)
    d.text((40, 28), text, fill=INK, font=font(34, True))
    if sub: d.text((40, 74), sub, fill=(90, 96, 106), font=font(22))
    return img

def save(img, name):
    p = os.path.join(OUT, name); img.save(p); print("wrote", p); return p

TC = np.array([M.TCX, M.TCY])

# ------------------------------------------------------------------ 1. hero, front-left
hyg_off = {n: (0, 0, 0) for n in HYG}
img, P = zr(None, items(HUM + HYG), 16, -128)
title(img, "Smart Humidifier v2", f"{M.W:.0f} x {M.D:.0f} x {M.H:.0f} mm, with one of the three hygrostats ({M.HW:.0f} x {M.HH:.0f} x {M.HD:.0f} mm)")
label(img, P, [("Air exit (120 mm fan behind)", (M.FAN_CX - 40, -1, M.FAN_CZ + 30), (-120, -60)),
               ('2.42" OLED', (M.OLED_CX - 20, -1, M.OLED_CZ), (-120, 40)),
               ("Humidity knob", (M.KNOB_CX, -15, M.KNOB_CZ - 8), (-60, 110)),
               ("Light sensor", (M.LUX_CX, -1, M.LUX_CZ), (-150, -40)),
               ("Tank door (lifts off)", (250, -1, 80), (140, 120)),
               ("Lid lifts off for the wick", (260, 60, M.H), (150, -50)),
               ("Hygrostat: 1.54\" e-paper, 2 x AA", (M.HYG_PLACE[0] + 20, M.HYG_PLACE[1] - 1, 50), (-60, 140))])
save(img, "01_front_left.png")

# ------------------------------------------------------------------ 2. front-right
img, P = zr(None, items(HUM), 18, -48)
title(img, "Front right", "Tank hidden behind the door; intake slots on the right side and the back")
label(img, P, [("Intake slots", (M.W + 1, 110, 230), (110, -40)),
               ("Deck band (seals the moist air in)", (M.W - 30, 2, M.Z_DECK + 1), (120, -90)),
               ("Door: 2 pegs + 2 magnets", (300, -1, 100), (120, 90)),
               ("Finger notch", ((M.DOOR_X0 + M.W) / 2, -1, M.DOOR_Z1 - 4), (-90, -110))])
save(img, "02_front_right.png")

# ------------------------------------------------------------------ 3. back
img, P = zr(None, items(HUM), 20, 52)
title(img, "Back", "Power, USB and the humidifier's own sensor (low, on the intake side)")
label(img, P, [("12 V DC jack (12.7 mm hole)", (M.JACK_X, M.D + 1, M.JACK_Z), (120, 60)),
               ("ESP32 USB (for flashing)", (M.ESP_X0 + 14, M.D + 1, 16), (120, 120)),
               ("Sensor vent cover (SHT40)", (M.SHT_X, M.D + 2, M.SHT_Z), (-120, 80)),
               ("Intake slots", (250, M.D + 1, 240), (-130, -60))])
save(img, "03_back.png")

# ------------------------------------------------------------------ 4. side cutaway through the wick and tank centre
cut = [(1, 0, 0, M.TCX)]
img, P = zr(None, items(HUM), 6, -3, persp=0, clips=cut, size=(2000, 1400))
title(img, "Cutaway through the tank and wick (seen from the right)", "Water: pump -> UV-C -> drip ring -> wick -> tray -> drain tube back under the water line")
zw = M.WICK_Z0 + 60
label(img, P, [("Lid", (M.TCX, 100, M.H - 1), (170, -30)),
               ("Plenum to the fan", (M.TCX, 150, 315), (170, 10)),
               ("Deck plate + collar", (M.TCX, 14, M.Z_DECK + 1), (-200, -40)),
               ("Drip ring", (M.TCX, M.TCY - 71.5, M.WICK_Z1 + 3), (-170, 10)),
               ("Wick (HAC-504)", (M.TCX, M.TCY - 75, zw), (-170, 0)),
               ("Drip tray (Cambro lid, upside down)", (M.TCX, 30, M.LEDGE_Z + 1), (-170, 30)),
               ("Drain tube, end under water", (M.TCX - 50, M.PUMP_Y0 + 62, 60), (230, 20)),
               ("Tank: Cambro 2 qt", (M.TCX, 170, 70), (170, -20)),
               ("Pump (lifts out)", (M.TCX - 60, M.PUMP_Y0 + 10, 25), (-190, 30)),
               ("Water sensor (spring cup)", (M.TCX, M.XKC_FACE_Y + 10, M.XKC_Z), (170, 40)),
               ("Feed riser + push-fit joint", (M.RISER_X, M.RISER_Y, 220), (170, -40)),
               ("Door", (M.TCX, 1, 125), (-170, -40))], fs=21)
save(img, "04_cutaway_side.png")

# ------------------------------------------------------------------ 5. front cutaway (y = tank centre), 3/4 from above
cut = [(0, -1, 0, -M.TCY)]
img, P = zr(None, items(HUM), 24, -112, clips=cut, size=(1600, 1250), fov=24)
title(img, "Cutaway, front half removed", "Left: electronics + UV-C module below, fan chamber above.  Right: tank, tray, wick, plenum")
label(img, P, [("UV-C module (flow-through)", (M.UV_CX, M.TCY + 5, M.UV_CZ), (-170, 70)),
               ("Fan chamber", (60, 150, 240), (-170, -40)),
               ("Plenum opening", (M.X_J, 150, 315), (-260, -20)),
               ("ESP32 + MOSFET boards", (40, 160, 20), (-180, 30)),
               ("Wick", (M.TCX + 60, M.TCY + 5, 220), (170, -30)),
               ("Tray", (M.TCX + 90, M.TCY + 5, M.LEDGE_Z + 6), (160, -40)),
               ("Tank", (M.TCX + 80, M.TCY + 5, 60), (160, 40)),
               ("Pump space: 48 mm to lift it out", (M.TCX - 40, M.TCY + 5, 125), (230, 40))], fs=21)
save(img, "05_cutaway_front.png")

# ------------------------------------------------------------------ 6. left column cutaway through the fan
cut = [(0, -1, 0, -18.0), (1, 0, 0, M.X_J)]
img, P = zr(None, items([n for n in HUM]), 12, -100, clips=cut, size=(1300, 1300), fov=22)
title(img, "Left column, cut through the fan", "Fan screws through the front wall on rubber spacers; OLED, knob and light sensor below")
label(img, P, [("Noctua NF-P12 (120 mm)", (M.FAN_CX + 30, 20, M.FAN_CZ + 30), (170, -40)),
               ("L shelf (seals the electronics)", (70, 60, M.Z_SPLIT - 1), (170, -10)),
               ("Pump hose to the UV-C module", (M.UV_CX, 22, 60), (170, 40))], fs=21)
save(img, "06_cutaway_left.png")

# ------------------------------------------------------------------ 7. tank service
off = {"door": (215, -60, 0), "tank": (0, -150, 0), "pump": (0, -95, 97), "xkc_cup": (0, -7, 0), "xkc": (0, -7, 0)}
names = [n for n in HUM if n not in ("pump_bundle", "drain_tube")]
img, P = zr(None, items(names, off), 20, -60, size=(1600, 1200))
title(img, "Daily water change", "1 lift the door off   2 lift the pump out (48 mm of room)   3 slide the tank out   4 refill and reverse")
label(img, P, [("1 door", (470, -60, 140), (110, -80)),
               ("2 pump", (M.PUMP_X0 + 18, M.PUMP_Y0 - 95, 120), (-170, -60)),
               ("3 tank slides out", (M.TCX + 40, -60, 98), (150, 80)),
 ], fs=22)
save(img, "07_tank_service.png")

# ------------------------------------------------------------------ 8. exploded
ex = {"R_lid": (0, 0, 470), "collar": (0, 0, 420), "deck": (0, 0, 395), "drip_ring": (0, 0, 345), "wick": (0, 0, 300),
      "tray_lid": (0, 0, 215), "tray_bar_front": (0, 0, 195), "tray_bar_back": (0, 0, 195), "R_upper": (0, 0, 25),
      "door": (0, -170, 0), "tank": (0, -100, 0), "pump": (0, -100, 0),
      "L_upper": (-60, 0, 120), "fan": (-60, -90, 120), "L_shelf": (-60, 0, 60), "knob": (-60, -60, 0)}
for n in ("L_lower", "oled", "encoder", "veml7700", "esp32", "d4184x3", "mini360", "dc_jack", "uv_module", "uv_saddle_a", "uv_saddle_b", "oled_clamp", "feet"):
    ex.setdefault(n, (-60, 0, 0))
names = [n for n in HUM if n not in ("pump_bundle", "drain_tube", "feed_tube")]
img, P = zr(None, items(names, ex), 16, -125, size=(1700, 2000), fov=26)
title(img, "Exploded view", "Every printed part fits the A1's 256 mm cube; the box is split at the door top and above the wick")
label(img, P, [("R_lid", (290, 150, M.H + 470), (160, -10)), ("collar (fits the measured wick)", (M.TCX + 80, M.TCY, M.Z_DECK + 422), (190, 0)),
               ("deck plate", (330, 120, M.Z_DECK + 396), (160, 20)), ("drip ring + push-fit stub", (M.TCX + 70, M.TCY, M.WICK_Z1 + 348), (170, -10)),
               ("wick", (M.TCX + 80, M.TCY, M.WICK_Z0 + 360), (190, 0)),
               ("drip tray (Cambro lid) + 2 bars", (330, 120, M.LEDGE_Z + 222), (160, 0)), ("R_upper", (M.W, 110, 250), (140, 30)),
               ("R_lower", (M.W - 1, 200, 120), (140, 0)), ("door", (300, -170, 100), (130, 40)),
               ("tank", (M.TCX - 60, -100 + 9, 50), (-150, 120)),
               ("L_upper", (-60, 110, 300 + 120), (-150, -20)), ("fan", (-60 + M.FAN_CX - 50, -90, M.FAN_CZ + 120), (-170, -10)),
               ("L_shelf", (-60, 100, M.Z_SPLIT + 60), (-160, 0)), ("L_lower", (-60, 100, 80), (-160, 30))], fs=22)
save(img, "08_exploded.png")

# ------------------------------------------------------------------ 9. hygrostat: front, back, exploded
hx, hy = M.HYG_PLACE[0], M.HYG_PLACE[1]
front_i, P1 = zr(None, items(["hyg_front", "hyg_back", "hyg_door", "h_epd"]), 14, -125, size=(800, 800), fov=22)
back_i, P2 = zr(None, items(["hyg_front", "hyg_back", "hyg_door"]), 14, 52, size=(800, 800), fov=22)
exo = {"hyg_front": (0, -95, 0), "h_sht40": (0, -95, 0), "h_epd": (0, -55, 0), "hyg_clips": (0, -38, 0), "h_xiao": (0, -18, 0), "h_tps": (0, -18, 0),
       "h_cap": (0, -18, 0), "h_holder": (0, 15, 0), "h_cells": (0, 15, 0), "hyg_back": (0, 50, 0), "hyg_door": (0, 75, 0)}
exp_i, P3 = zr(None, items(HYG, exo), 22, -28, size=(1000, 800), fov=24)
canvas = Image.new("RGB", (2600, 980), (255, 255, 255))
canvas.paste(front_i, (0, 150)); canvas.paste(back_i, (800, 150)); canvas.paste(exp_i, (1600, 150))
title(canvas, "Hygrostat x 3", f"{M.HW:.0f} x {M.HH:.0f} x {M.HD:.0f} mm. 1.54\" e-paper, XIAO ESP32C3, SHT40, 2 x AA through a TPS63900, M2-screwed battery door")
d = ImageDraw.Draw(canvas); f = font(24, True)
for x, t in ((40, "Front"), (840, "Back: battery door + keyhole"), (1640, "Exploded")):
    d.text((x, 130), t, fill=INK, font=f)
dd = ImageDraw.Draw(canvas); fs = font(19)
def put(P, ox, oy, text, p, dx, dy):
    x, y = proj(P, p); x += ox; y += oy
    dd.line([(x, y), (x + dx, y + dy)], fill=(255, 255, 255), width=6); dd.line([(x, y), (x + dx, y + dy)], fill=INK, width=2)
    dd.ellipse([x - 5, y - 5, x + 5, y + 5], fill=(255, 255, 255)); dd.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(220, 70, 40))
    bb = dd.textbbox((0, 0), text, font=fs); tw = bb[2] - bb[0]
    ax = x + dx - tw - 6 if dx < 0 else x + dx + 6
    dd.rectangle([ax - 5, y + dy - 15, ax + tw + 5, y + dy + 13], fill=(255, 255, 255))
    dd.text((ax, y + dy - 12), text, fill=INK, font=fs)
put(P1, 0, 150, "Vents for the SHT40", (hx + M.HW / 2 + 10, hy + 5, 1), -40, 90)
put(P2, 800, 150, "Keyhole", (hx + M.HW / 2, hy + M.HD + 0.5, M.HH - 9), 90, -60)
put(P2, 800, 150, "Battery door", (hx + 40, hy + M.HD + 0.5, 40), 110, 60)
hx0, hy0 = M.HYG_PLACE[0], M.HYG_PLACE[1]
put(P3, 1600, 150, "shell", (hx0 + 10, hy0 - 95, 60), -40, -60)
put(P3, 1600, 150, "e-paper", (hx0 + M.HW / 2, hy0 - 55 + 4, 60), 30, -95)
put(P3, 1600, 150, "XIAO + TPS63900 + 470 uF", (hx0 + 30, hy0 - 18 + 8, 40), 40, 150)
put(P3, 1600, 150, "2 x AA holder", (hx0 + M.HW / 2, hy0 + 15 + 20, 38), 60, 120)
put(P3, 1600, 150, "back + door", (hx0 + 40, hy0 + 50 + 31, 45), 60, -110)
save(canvas, "09_hygrostat.png")

# ------------------------------------------------------------------ 10. print beds
bed = trimesh.creation.box(extents=[256, 256, 1.0]); bed.apply_translation([0, 0, -0.5])
bed_path = os.path.join(TMP, "bed.stl"); bed.export(bed_path)
cube = trimesh.creation.box(extents=[256, 256, 256]); cube.apply_translation([0, 0, 128])
tiles = []
order = ["L_lower", "L_upper", "R_lower", "R_upper", "R_lid", "door", "deck", "collar", "L_shelf",
         "hyg_front", "hyg_back", "knob", "tray_bar_front", "sht_cover", "xkc_cup", "uv_saddle_a", "hyg_door", "hyg_clips", "oled_clamp"]
for n in order:
    p = os.path.join(PRN, n + ".stl")
    col = META[n]["color"]
    im, Pp = zr(None, [(bed_path, (215, 220, 228), (0, 0, 0)), (p, col, (0, 0, 0))], 32, -60, size=(520, 470), ss=2, persp=0,
                fit=(-128, -128, 0, 128, 128, 256), margin=0.02)
    dr = ImageDraw.Draw(im)
    s = META[n]["print_size"]
    dr.text((14, 10), n + (f"  x{META[n]['qty']}" if META[n]["qty"] > 1 else ""), fill=INK, font=font(22, True))
    dr.text((14, 40), f"{s[0]:.0f} x {s[1]:.0f} x {s[2]:.0f} mm", fill=(80, 86, 96), font=font(19))
    tiles.append(im)
cols = 5; rows = math.ceil(len(tiles) / cols)
sheet = Image.new("RGB", (cols * 520, rows * 470 + 120), (255, 255, 255))
for i, t in enumerate(tiles):
    sheet.paste(t, ((i % cols) * 520, 120 + (i // cols) * 470))
title(sheet, "Every printed part on the Bambu Lab A1 bed (256 x 256 mm, same scale)", "Shown in print orientation; the grey square is the full bed. Tallest part: L_upper, 186 mm of 256")
save(sheet, "10_print_beds.png")
