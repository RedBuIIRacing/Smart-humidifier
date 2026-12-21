"""
Smart Humidifier v2 - parametric CAD. All sizes in millimetres.

    pip install manifold3d trimesh numpy
    python3 make_v2.py

Writes
    stl/print/*.stl      every printed part, already turned to its print orientation
    stl/assembly/*.stl   every part (printed AND bought) in its place, for renders and fit checks
    parts.json           list of parts with colours, used by check_fit.py and the renderer

Coordinates (humidifier): x = left -> right as seen from the front, y = front -> back,
z = up from the table. Origin = front-left-bottom corner of the box.

LAYOUT (from the design notes and a hand sketch)
  Left column  (x 0..142):  top = 120 mm fan behind the front grille ("air exit top-left")
                            bottom = 2.42" OLED + knob + light sensor, electronics, UV-C module
  Right column (x 142..341): bottom = 2 qt Cambro tank behind a lift-off door ("tank hidden on the right")
                            middle = drip tray (an upside-down Cambro lid) + Honeywell HAC-504 wick
                            top    = deck plate + lid; the moist air crosses to the fan through a plenum
Water loop: pump in the tank -> UV-C module -> drip ring on top of the wick -> wick -> tray ->
            drain tube back into the tank (its end stays under water, so there is no dripping sound).

Numbers marked ASSUMED or MEASURE are not verified; change them when the parts arrive.
"""
import os, json, math
import numpy as np
import trimesh
from manifold3d import Manifold, CrossSection, OpType, JoinType

Q = 48
HERE = os.path.dirname(os.path.abspath(__file__))

# =============================== helpers ===============================
def box(x0, x1, y0, y1, z0, z1):
    return Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])

def cyl_z(x, y, z0, z1, r, r2=None, q=Q):
    return Manifold.cylinder(z1 - z0, r, r if r2 is None else r2, q).translate([x, y, z0])

def cyl_x(x0, x1, y, z, r, q=Q):
    return Manifold.cylinder(x1 - x0, r, r, q).rotate([0, 90, 0]).translate([x0, y, z])

def cyl_y(x, y0, y1, z, r, q=Q):
    return Manifold.cylinder(y1 - y0, r, r, q).rotate([-90, 0, 0]).translate([x, y0, z])

def torus(R, r, q=Q):
    return Manifold.revolve(CrossSection.circle(r, max(12, q // 2)).translate([R, 0]), q)

def union(parts):
    parts = [p for p in parts if p is not None and not p.is_empty()]
    return Manifold.batch_boolean(parts, OpType.Add) if parts else Manifold()

def rrect(x0, x1, y0, y1, z0, z1, r):
    """Prism with rounded vertical corners."""
    w, d = x1 - x0, y1 - y0
    r = max(0.01, min(r, w / 2 - 0.01, d / 2 - 0.01))
    cs = CrossSection.square([w - 2 * r, d - 2 * r], center=True).offset(r, JoinType.Round, 2.0, Q)
    return Manifold.extrude(cs, z1 - z0).translate([(x0 + x1) / 2, (y0 + y1) / 2, z0])

def rbox(x0, x1, y0, y1, z0, z1, r, et, eb=None):
    """Rounded box: vertical corner radius r, top edge radius et, bottom edge radius eb."""
    eb = et if eb is None else eb
    pts = []
    for x in (x0 + r, x1 - r):
        for y in (y0 + r, y1 - r):
            pts.append(torus(r - eb, eb).translate([x, y, z0 + eb]) if eb > 0.25 else cyl_z(x, y, z0, z0 + 0.01, r))
            pts.append(torus(r - et, et).translate([x, y, z1 - et]) if et > 0.25 else cyl_z(x, y, z1 - 0.01, z1, r))
    return Manifold.batch_hull(pts)

def _rot_to(v):
    z = np.array([0, 0, 1.0]); vn = v / np.linalg.norm(v)
    ax = np.cross(z, vn); s = np.linalg.norm(ax); c = float(np.dot(z, vn))
    if s < 1e-9:
        return np.eye(3) if c > 0 else np.diag([1.0, -1.0, -1.0])
    ax /= s; a = math.atan2(s, c)
    K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
    return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K

def seg(p, q, r, qq=20):
    p = np.asarray(p, float); q = np.asarray(q, float); v = q - p
    R = _rot_to(v)
    M = np.hstack([R, p.reshape(3, 1)])
    return Manifold.cylinder(float(np.linalg.norm(v)), r, r, qq).transform(M.tolist())

def tube(pts, r):
    parts = [seg(pts[i], pts[i + 1], r) for i in range(len(pts) - 1)]
    parts += [Manifold.sphere(r, 20).translate(list(p)) for p in pts[1:-1]]
    return union(parts)

def slots_y(x0, x1, z0, z1, y0, y1, w, pitch):
    """Vertical slots through a wall that runs along x (cuts in y from y0 to y1)."""
    out = []; n = int((x1 - x0 - w) // pitch) + 1
    s = x0 + ((x1 - x0) - ((n - 1) * pitch + w)) / 2
    for i in range(n):
        xa = s + i * pitch
        out.append(_slot_y(xa, xa + w, z0, z1, y0, y1))
    return union(out)

def _slot_y(xa, xb, z0, z1, y0, y1):
    r = (xb - xa) / 2
    return union([box(xa, xb, y0, y1, z0 + r, z1 - r), cyl_y((xa + xb) / 2, y0, y1, z0 + r, r, 16), cyl_y((xa + xb) / 2, y0, y1, z1 - r, r, 16)])

def _slot_x(ya, yb, z0, z1, x0, x1):
    r = (yb - ya) / 2
    return union([box(x0, x1, ya, yb, z0 + r, z1 - r), cyl_x(x0, x1, (ya + yb) / 2, z0 + r, r, 16), cyl_x(x0, x1, (ya + yb) / 2, z1 - r, r, 16)])

def slots_x(y0, y1, z0, z1, x0, x1, w, pitch):
    """Vertical slots through a wall that runs along y (cuts in x)."""
    out = []; n = int((y1 - y0 - w) // pitch) + 1
    s = y0 + ((y1 - y0) - ((n - 1) * pitch + w)) / 2
    for i in range(n):
        ya = s + i * pitch
        out.append(_slot_x(ya, ya + w, z0, z1, x0, x1))
    return union(out)

def tri_ledge_x(x0, x1, y_wall, depth, z_top, h):
    """Triangular ledge on a wall that runs along x. Top face flat at z_top, 45 deg underside.
    depth > 0 sticks out toward +y, depth < 0 toward -y."""
    d = abs(depth)
    cs = CrossSection([[(0, 0), (d, 0), (0, -h)]])
    m = Manifold.extrude(cs, x1 - x0)          # profile in (u=out, v=z), extruded along +z
    m = m.rotate([90, 0, 90])                    # extrusion axis z->x, u->y, v->z
    if depth < 0:
        m = m.mirror([0, 1, 0])
    return m.translate([x0, y_wall, z_top])

def tri_ledge_y(y0, y1, x_wall, depth, z_top, h):
    d = abs(depth)
    cs = CrossSection([[(0, 0), (d, 0), (0, -h)]])
    m = Manifold.extrude(cs, y1 - y0)
    m = m.rotate([90, 0, 0])                     # u->x, v->z, extrusion -> -y
    m = m.translate([0, y1 - y0, 0])
    if depth < 0:
        m = m.mirror([1, 0, 0])
    return m.translate([x_wall, y0, z_top])

# =============================== PARAMETERS ===============================
# ---------- style (same look on humidifier and hygrostats) ----------
WALL = 2.6           # outer wall thickness
FLOOR = 2.4
ROOF = 2.6
R_CORNER = 16        # vertical corner radius of the humidifier box
R_EDGE = 6           # top / bottom edge radius
GAP = 0.4            # clearance between printed parts that slide together

# ---------- bought parts: verified sizes ----------
TANK_TOP = 184.15    # Cambro 2SFSPP190: 7-1/4 in square at the top (outside)
TANK_H = 98.4        # 3-7/8 in tall, no lid
TANK_BOT = 165.0     # ASSUMED bottom size (CamSquares taper so they stack) - MEASURE
TANK_WALL = 2.0      # ASSUMED
TANK_R = 12.0        # ASSUMED corner radius
LID_W = 190.5        # Cambro SFC2 lid: 7-1/2 in square, used upside-down as the drip tray
LID_H = 12.7         # 1/2 in tall
LID_T = 2.0          # ASSUMED panel thickness
LID_SKIRT = 1.5      # ASSUMED skirt thickness
WICK_OD = 178.0      # HAC-504: listings say 145-178 mm across. Design for the WORST case (178)
WICK_ID = 108.0      # 4-1/4 in
WICK_H = 127.0       # 4-3/4 to 5 in. MEASURE and change
FAN = 120.0; FAN_T = 25.0; FAN_HOLE = 105.0        # Noctua NF-P12 redux-1300
PUMP = (37.0, 54.0, 42.0)                          # QR30E 54 x 37 x 42 (single listing), turned 90 deg
UV_BODY = (23.0, 136.0, 23.0)                      # typical flow-through UV-C LED module body
UV_ENV = (40.0, 175.0, 40.0)                       # space reserved: fits modules up to 40 x 40 x 175
OLED_BOARD = (61.5, 39.5); OLED_AA = (55.01, 27.49)  # Waveshare 2.42"
ENC_BODY = (11.7, 12.0, 6.5); ENC_SHAFT_L = 20.0   # Alps EC11E: shaft 20 mm from the mounting face
VEML = (16.6, 16.5, 4.0)                           # Adafruit VEML7700
ESP32 = (28.0, 55.3, 12.9)                         # DevKitC envelope (x, y, z as mounted)
D4184 = (35.0, 16.0, 14.0)
MINI360 = (17.0, 11.0, 3.8)
XKC_D = 28.0; XKC_L = 17.0                         # XKC-Y25 water sensor
SHT40 = (25.5, 17.6, 4.8)
TUBE_PE = 6.35 / 2                                 # 1/4 in PE tube (UV module and drip ring)
TUBE_SIL = 12.0 / 2                                # 8 x 12 mm silicone (pump outlet)
TUBE_DRAIN = 9.0 / 2                               # 6 x 9 mm silicone (tray drain)

# ---------- humidifier box ----------
X_J = 142.0                    # joint plane between left and right columns
R_IN_W = 194.0                 # right column inner width (tray 190.5 + clearance)
W = X_J + 2 * WALL + R_IN_W    # 341.2
D = 215.0
H = 333.0                      # 8 mm taller than first draft: plenum 31 mm instead of 24
Z_SPLIT = 147.4                # lower / upper split = top of the door, so nothing has to bridge over the door
Z_DECK = 294.0                 # top of right-upper walls; deck plate sits here
DECK_T = 2.4

RX0, RX1 = X_J + WALL, W - WALL   # right column inner x
IY0, IY1 = WALL, D - WALL         # inner y
LX0, LX1 = WALL, X_J - WALL       # left column inner x

TANK_FRONT = 8.0                                  # tank front rim y
TCX = (RX0 + RX1) / 2                             # tank / tray / wick centre x
TCY = TANK_FRONT + TANK_TOP / 2                   # centre y
TANK_Z0 = FLOOR
LEDGE_Z = 154.0                                   # tray rests here
BAR_Y = (TCY - 70.0, TCY + 70.0)                  # two drop-in bars under the wick ring
BAR_Z = (149.0, LEDGE_Z)
WICK_Z0 = LEDGE_Z + LID_T
WICK_Z1 = WICK_Z0 + WICK_H
DOOR_X0 = X_J + 5.0
DOOR_Z1 = 147.0                                   # top of door opening
DOOR_PEG_X = (175.0, 310.0)
FAN_CX, FAN_CZ = 71.0, 264.0
FAN_Y0 = WALL + 3.0                               # 3 mm rubber spacers between fan and front wall
GRILLE_D = 108.0
GRILLE_SLOT, GRILLE_PITCH = 4.4, 6.8              # 2.4 mm bars
OLED_CX, OLED_CZ = 48.0, 60.0
OLED_WIN = (58.0, 31.0)
KNOB_CX, KNOB_CZ = 110.0, 60.0
KNOB_D, KNOB_H = 26.0, 14.0
LUX_CX, LUX_CZ = 110.0, 100.0
UV_CX, UV_CZ = 108.0, 24.0
UV_Y0 = 48.0                                      # body front end
ESP_X0, ESP_Y0, ESP_Z0 = 10.0, 150.0, 7.4
JACK_X, JACK_Z = 60.0, 32.0
XKC_X, XKC_Z = TCX, 21.0
SHT_X, SHT_Z = 300.0, 50.0
RISER_X, RISER_Y = 160.0, 204.0
BUNDLE_SLOT = (12.0, 44.0, 120.0, 142.0)          # y0 y1 z0 z1 in the joint walls
PLENUM_Z = (299.0, H - ROOF)
PLENUM_Y = (12.0, 203.0)

# ---------- hygrostat ----------
HW, HH, HD = 72.0, 72.0, 33.0         # width, height, depth
H_R, H_E = 12.0, 4.0                  # corner radius, front edge radius
H_WALL, H_FRONT, H_BACK = 2.0, 2.4, 2.4
EPD_BOARD = (48.0, 33.0, 1.6)         # Waveshare 1.54" module (verified outline)
EPD_GLASS = (37.32, 31.8, 1.0)        # ASSUMED panel glass, centred
EPD_AA = 27.6                         # 27.6 (spec) or 27.0 (guide) - window allows both
EPD_WIN = 29.6
EPD_CY = 46.5                         # board centre height on the front
BATT = (58.0, 33.0, 15.0)             # Keystone 2463 2xAA holder (Farnell 58 x 33 x 15)
BATT_POCKET = (60.5, 34.5, 16.5)      # also fits 59.5 x 32.9 x 16 holders
AA = (14.5, 50.5)
XIAO = (21.0, 17.8, 3.5)
TPS = (20.0, 15.0, 4.0)               # allowance for a TPS63900 breakout (none verified) - MEASURE
CAP = (8.0, 12.0)                     # 470 uF 6.3 V electrolytic (8 x 11.5), laid flat

# =============================== shared shells ===============================
OUTER = rbox(0, W, 0, D, 0, H, R_CORNER, R_EDGE, R_EDGE)
INNER = rbox(WALL, W - WALL, WALL, D - WALL, FLOOR, H - ROOF, R_CORNER - WALL, max(R_EDGE - ROOF, 0.3), max(R_EDGE - FLOOR, 0.3))

INNER_G = rbox(WALL + GAP, W - WALL - GAP, WALL + GAP, D - WALL - GAP, 0, H, R_CORNER - WALL - GAP, 0.3, 0.3)

def outer_slab(x0, x1, z0, z1):
    return OUTER ^ box(x0, x1, -1, D + 1, z0, z1)

def cavity(x0, x1, z0, z1):
    return INNER ^ box(x0, x1, -1, D + 1, z0, z1)

def pin_holes(xs_ys, z, depth):
    return union([cyl_z(x, y, z - depth, z + depth, 1.0, q=12) for x, y in xs_ys])

def joint_bolts(points):
    """M3 bolt holes straight through both joint walls."""
    return union([cyl_x(X_J - WALL - 1, X_J + WALL + 1, y, z, 1.7, 16) for y, z in points])

JOINT_BOLTS_LOW = [(60.0, 132.0), (190.0, 132.0), (30.0, 60.0), (190.0, 60.0)]
JOINT_BOLTS_UP = [(40.0, 190.0), (180.0, 190.0), (110.0, 270.0)]
PINS_L = [(20.0, 1.3), (120.0, 1.3), (20.0, D - 1.3), (120.0, D - 1.3), (1.3, 107.0)]
PINS_R = [(170.0, 1.3), (310.0, 1.3), (170.0, D - 1.3), (310.0, D - 1.3), (W - 1.3, 107.0)]
FEET = [(30.0, 30.0), (30.0, D - 30.0), (W - 30.0, 30.0), (W - 30.0, D - 30.0)]
DECK_PEGS = [(180.0, 205.0), (320.0, 205.0)]
TANK_STOPS_X = (175.0, 280.0)          # 2 pegs on R_upper go through the deck into R_lid
TABS_R = [("y", 200.0), ("y", 285.0), ("x", 120.0), ("x", 190.0), ("j", 100.0), ("j", 180.0)]   # R_upper tabs into R_lower
TABS_L = [("y", 40.0), ("y", 110.0), ("l", 60.0), ("l", 160.0)]                                   # L_upper tabs into L_lower

def tabs(spec, z, up=3.4, down=6.0):
    """Alignment tabs on a LOWER part: glued to its wall below z, sticking up 3.4 mm inside the upper part."""
    out = []
    t = 2.0
    for side, c in spec:
        if side == "y":   # back wall
            out += [box(c - 6, c + 6, IY1 - GAP - t, IY1, z - down, z), box(c - 6, c + 6, IY1 - GAP - t, IY1 - GAP, z, z + up)]
        elif side == "x": # right wall of right column
            out += [box(RX1 - GAP - t, RX1, c - 6, c + 6, z - down, z), box(RX1 - GAP - t, RX1 - GAP, c - 6, c + 6, z, z + up)]
        elif side == "j": # joint wall of right column
            out += [box(RX0, RX0 + GAP + t, c - 6, c + 6, z - down, z), box(RX0 + GAP, RX0 + GAP + t, c - 6, c + 6, z, z + up)]
        elif side == "l": # left wall of left column
            out += [box(LX0, LX0 + GAP + t, c - 6, c + 6, z - down, z), box(LX0 + GAP, LX0 + GAP + t, c - 6, c + 6, z, z + up)]
    return union(out)

# =============================== PRINTED PARTS (assembly coords) ===============================
def part_L_lower():
    m = outer_slab(0, X_J, 0, Z_SPLIT) - cavity(0, LX1, FLOOR, Z_SPLIT + 1)
    # ledge for the L shelf (shelf top = Z_SPLIT)
    led = union([tri_ledge_x(LX0 + 12, LX1, IY0, 2.4, Z_SPLIT - 2.4, 2.9),
                 tri_ledge_x(LX0 + 12, LX1, IY1, -2.4, Z_SPLIT - 2.4, 2.9),
                 tri_ledge_y(IY0 + 12, IY1 - 12, LX0, 2.4, Z_SPLIT - 2.4, 2.9),
                 tri_ledge_y(IY0 + 2, IY1 - 2, LX1, -2.4, Z_SPLIT - 2.4, 2.9)])
    m = m + (led ^ cavity(0, LX1, FLOOR, Z_SPLIT))
    # front: OLED window (45 deg chamfer outward), fence for the board, clamp bosses
    ow, oh = OLED_WIN
    win = rrect(OLED_CX - ow / 2, OLED_CX + ow / 2, OLED_CZ - oh / 2, OLED_CZ + oh / 2, 0, 1, 1.5)
    win = win.rotate([90, 0, 0]).scale([1, WALL + 2, 1]).translate([0, WALL + 1, 0])
    cham = Manifold.batch_hull([rrect(-ow / 2, ow / 2, -oh / 2, oh / 2, 0, 0.01, 1.5),
                                rrect(-ow / 2 - 1.4, ow / 2 + 1.4, -oh / 2 - 1.4, oh / 2 + 1.4, 1.4, 1.41, 2.9)])
    cham = cham.rotate([90, 0, 0]).translate([OLED_CX, 1.4, OLED_CZ])
    m = m - win - cham
    bw, bh = OLED_BOARD
    fence = (box(OLED_CX - bw / 2 - 1.6, OLED_CX + bw / 2 + 1.6, IY0, IY0 + 3.4, OLED_CZ - bh / 2 - 1.6, OLED_CZ + bh / 2 + 1.6)
             - box(OLED_CX - bw / 2 - 0.3, OLED_CX + bw / 2 + 0.3, IY0 - 1, IY0 + 5, OLED_CZ - bh / 2 - 0.3, OLED_CZ + bh / 2 + 0.3))
    clamp_boss = union([box(OLED_CX - 4, OLED_CX + 4, IY0, IY0 + 3.4, OLED_CZ + bh / 2 + 1.6, OLED_CZ + bh / 2 + 7.6),
                        box(OLED_CX - 4, OLED_CX + 4, IY0, IY0 + 3.4, OLED_CZ - bh / 2 - 7.6, OLED_CZ - bh / 2 - 1.6)])
    clamp_holes = union([cyl_y(OLED_CX, IY0 + 0.8, IY0 + 4.0, OLED_CZ + bh / 2 + 4.6, 0.9, 12),
                         cyl_y(OLED_CX, IY0 + 0.8, IY0 + 4.0, OLED_CZ - bh / 2 - 4.6, 0.9, 12)])
    fence = fence - box(OLED_CX - bw / 2 - 0.3, OLED_CX + bw / 2 + 0.3, IY0 - 1, IY0 + 5, OLED_CZ + bh / 2, OLED_CZ + bh / 2 + 2)
    lip = Manifold.extrude(CrossSection([[(0, 0), (1.6, 0), (0, 1.6)]]), bw - 20).rotate([90, 0, 90])
    m = m + fence + lip.translate([OLED_CX - bw / 2 + 10, IY0, OLED_CZ + bh / 2 + 0.3]) + clamp_boss - clamp_holes
    # knob: shaft hole + two posts for the encoder's little board (screwed with M2)
    m = m - cyl_y(KNOB_CX, -1, WALL + 1, KNOB_CZ, 3.75, 32)
    posts = union([box(KNOB_CX - 17, KNOB_CX - 11, IY0, IY0 + ENC_BODY[2], KNOB_CZ - 10, KNOB_CZ + 10),
                   box(KNOB_CX + 11, KNOB_CX + 17, IY0, IY0 + ENC_BODY[2], KNOB_CZ - 10, KNOB_CZ + 10)])
    m = m + posts - union([cyl_y(KNOB_CX - 14, IY0 + 1, IY0 + 7, KNOB_CZ, 0.9, 12),
                           cyl_y(KNOB_CX + 14, IY0 + 1, IY0 + 7, KNOB_CZ, 0.9, 12)])
    # light sensor: 3 mm window + fence
    m = m - cyl_y(LUX_CX, -1, WALL + 1, LUX_CZ, 1.5, 16)
    vf = (box(LUX_CX - VEML[0] / 2 - 1.4, LUX_CX + VEML[0] / 2 + 1.4, IY0, IY0 + 2.5, LUX_CZ - VEML[1] / 2 - 1.4, LUX_CZ + VEML[1] / 2 + 1.4)
          - box(LUX_CX - VEML[0] / 2 - 0.3, LUX_CX + VEML[0] / 2 + 0.3, IY0 - 1, IY0 + 3, LUX_CZ - VEML[1] / 2 - 0.3, LUX_CZ + VEML[1] / 2 + 0.3))
    m = m + vf
    # back: DC jack (1/2 in = 12.7 mm hole), USB slot for the ESP32
    m = m - cyl_y(JACK_X, D - WALL - 1, D + 1, JACK_Z, 6.45, 32)
    usb_x = ESP_X0 + ESP32[0] / 2
    m = m - rrect(usb_x - 6.5, usb_x + 6.5, D - WALL - 1, D + 1, 12.0, 21.0, 2)
    # ESP32 cradle rails
    c = 0.3   # side clearance for the board
    m = m + box(ESP_X0 - 2 - c, ESP_X0 - c, ESP_Y0, ESP_Y0 + ESP32[1], FLOOR, ESP_Z0 + 9.5) \
          + box(ESP_X0 + ESP32[0] + c, ESP_X0 + ESP32[0] + 2 + c, ESP_Y0, ESP_Y0 + ESP32[1], FLOOR, ESP_Z0 + 9.5)
    m = m - box(ESP_X0 - 1 - c, ESP_X0, ESP_Y0 - 1, ESP_Y0 + ESP32[1] + 1, ESP_Z0 + 7.9, ESP_Z0 + 9.6) \
          - box(ESP_X0 + ESP32[0], ESP_X0 + ESP32[0] + 1 + c, ESP_Y0 - 1, ESP_Y0 + ESP32[1] + 1, ESP_Z0 + 7.9, ESP_Z0 + 9.6)
    # wet corner: curb around the UV module and a weep hole to the outside
    cx0, cy0 = UV_CX - UV_ENV[0] / 2 - 4, 24.0
    curb = (box(cx0, LX1, cy0, IY1, FLOOR, FLOOR + 8) - box(cx0 + 1.6, LX1 + 1, cy0 + 1.6, IY1 + 1, FLOOR - 1, FLOOR + 9))
    m = m + (curb ^ cavity(0, LX1, 0, Z_SPLIT)) - cyl_z(LX1 - 6, IY1 - 6, -1, FLOOR + 1, 2.0, q=16)
    # joint wall: pump bundle slot, feed tube hole, sensor-wire hole, bolts
    y0, y1, z0, z1 = BUNDLE_SLOT
    m = m - rrect(X_J - WALL - 1, X_J + 1, y0, y1, z0, z1, 4).rotate([0, 0, 0])
    m = m - cyl_x(X_J - WALL - 1, X_J + 1, RISER_Y, 118.0, TUBE_PE + 1.0, 20)
    m = m - cyl_x(X_J - WALL - 1, X_J + 1, 202.0, 14.0, 5.0, 20)
    m = m - joint_bolts(JOINT_BOLTS_LOW)
    m = m - union([cyl_z(x, y, -1, 1.2, 6.5) for x, y in FEET if x < X_J])
    m = m + (tabs(TABS_L, Z_SPLIT) ^ INNER.translate([0, 0, 0]) ^ box(0, LX1, 0, D, 0, H))
    return m

def part_L_shelf():
    # floor of the fan chamber; drops onto the ledge inside L_lower
    s = box(LX0, LX1 - GAP, IY0, IY1, Z_SPLIT - 2.4, Z_SPLIT) ^ INNER_G
    s = s - union([box(LX0, LX0 + GAP + 2.6, c - 6.5, c + 6.5, 0, H) for side, c in TABS_L if side == "l"]) \
          - union([box(c - 6.5, c + 6.5, IY1 - GAP - 2.6, IY1, 0, H) for side, c in TABS_L if side == "y"])
    s = s - cyl_z(20.0, IY1 - 20.0, Z_SPLIT - 3, Z_SPLIT + 1, 4.0, q=20)   # fan cable
    return s

def part_L_upper():
    m = outer_slab(0, X_J, Z_SPLIT, H) - cavity(0, LX1, Z_SPLIT - 1, H - ROOF)
    # exit grille: vertical slots inside a 108 mm circle
    gr = []
    for i in range(-8, 9):
        x = FAN_CX + i * GRILLE_PITCH
        half = math.sqrt(max(0.0, (GRILLE_D / 2) ** 2 - (abs(i) * GRILLE_PITCH + GRILLE_SLOT / 2) ** 2))
        if half > 8:
            gr.append(_slot_y(x - GRILLE_SLOT / 2, x + GRILLE_SLOT / 2, FAN_CZ - half, FAN_CZ + half, -1, WALL + 1))
    m = m - union(gr)
    # fan screws (through the front wall into the fan frame, with rubber washers)
    for sx in (-1, 1):
        for sz in (-1, 1):
            m = m - cyl_y(FAN_CX + sx * FAN_HOLE / 2, -1, WALL + 1, FAN_CZ + sz * FAN_HOLE / 2, 2.25, 16)
    # plenum opening in the joint wall, with 3 posts so it prints without long bridges
    z0, z1 = PLENUM_Z; y0, y1 = PLENUM_Y
    op = box(X_J - WALL - 1, X_J + 1, y0, y1, z0, z1)
    pitch = (y1 - y0) / 4
    for k in range(1, 4):
        op = op - box(X_J - WALL - 2, X_J + 2, y0 + k * pitch - 2, y0 + k * pitch + 2, z0 - 1, z1 + 1)
    m = m - op
    m = m - joint_bolts(JOINT_BOLTS_UP)
    for y, z in JOINT_BOLTS_UP:   # captive M3 nut bosses: tighten the bolts from inside R_upper only
        boss = cyl_x(LX1 - 4.0, LX1 + 0.1, y, z, 5.0, 24)
        hexn = Manifold.cylinder(2.6, 3.2, 3.2, 6).rotate([0, 90, 0]).translate([LX1 - 4.1, y, z])
        m = m + boss - hexn - cyl_x(LX1 - 5, LX1 + 1, y, z, 1.7, 16)
    return m

def part_R_lower():
    m = outer_slab(X_J, W, 0, Z_SPLIT) - cavity(RX0, W, FLOOR, Z_SPLIT + 1)
    # door opening (door = separate part); the door keeps the box corner
    m = m - box(DOOR_X0 - GAP, W + 1, -1, R_CORNER + GAP, FLOOR, DOOR_Z1 + GAP)
    # door peg holes in the floor (oval so the pegs can tilt)
    for x in DOOR_PEG_X:
        m = m - union([cyl_z(x, 4.0, FLOOR - 2.0, FLOOR + 0.1, 2.8, q=20), cyl_z(x, 5.6, FLOOR - 2.0, FLOOR + 0.1, 2.8, q=20),
                       box(x - 2.8, x + 2.8, 4.0, 5.6, FLOOR - 2.0, FLOOR + 0.1)])
    # tank back stops (full-height ribs, so they print without support)
    for x in TANK_STOPS_X:   # cable notch at the bottom for the sensor wires
        m = m + box(x - 1.5, x + 1.5, TANK_FRONT + TANK_TOP + 0.8, IY1 + 0.1, FLOOR, 98.0) - box(x - 2, x + 2, IY1 - 9, IY1 + 0.2, FLOOR - 0.1, FLOOR + 6)
    # XKC sensor sleeve on the back wall (spring-loaded cup slides in it)
    sl = cyl_y(XKC_X, XKC_SLEEVE_Y, IY1 + 0.1, XKC_Z, 19.0) + box(XKC_X - 19, XKC_X + 19, XKC_SLEEVE_Y, IY1 + 0.1, FLOOR - 0.1, XKC_Z)
    bore = cyl_y(XKC_X, XKC_SLEEVE_Y - 1, IY1 + 1, XKC_Z, 16.5)
    tip = Manifold.extrude(CrossSection([[(-11.67, 11.67), (11.67, 11.67), (0, 23.33)]]), IY1 + 2 - XKC_SLEEVE_Y).rotate([90, 0, 0])
    bore = bore + tip.translate([XKC_X, IY1 + 1, XKC_Z])                             # teardrop top: prints without support
    sl = sl - bore - box(XKC_X + 12, XKC_X + 30, 200.0, IY1 + 1, XKC_Z - 3, XKC_Z + 3)   # cable slot (side)
    sl = sl - cyl_x(XKC_X - 21, XKC_X + 21, XKC_SLEEVE_Y + 2.5, XKC_Z, 0.85, 12)     # 2x M2 stop screws
    m = m + sl
    # SHT40 room-air pocket on the back wall: open to the outside through slots, closed to the tank bay
    px0, px1, pz0, pz1 = SHT_X - 15, SHT_X + 15, SHT_Z - 12, SHT_Z + 12
    pocket = box(px0, px1, IY1 - 8.0, IY1 + 0.1, pz0, pz1) - box(px0 + 1.4, px1 - 1.4, IY1 - 6.6, D + 1, pz0 + 1.4, pz1 - 1.4)
    wedge = Manifold.extrude(CrossSection([[(0, 0), (8.0, 0), (0, -8.0)]]), px1 - px0).rotate([90, 0, 90]).mirror([0, 1, 0])
    pocket = pocket + wedge.translate([px0, IY1, pz0]) - box(SHT_X - 3, SHT_X + 3, IY1 - 9, IY1 - 6.0, pz1 - 2, pz1 + 1)   # chamfer below, cable notch on top
    m = m + pocket - box(px0 + 1.4, px1 - 1.4, IY1 - 6.6, D + 1, pz0 + 1.4, pz1 - 1.4)
    for sx in (-1, 1):   # 2 x M2 for the vent cover
        m = m - cyl_y(SHT_X + sx * 13.0, IY1 - 6, D + 1, SHT_Z, 0.8, 12)
    # joint wall holes (match L_lower)
    y0, y1, z0, z1 = BUNDLE_SLOT
    m = m - rrect(X_J - 1, X_J + WALL + 1, y0, y1, z0, z1, 4)
    m = m - cyl_x(X_J - 1, X_J + WALL + 1, RISER_Y, 118.0, TUBE_PE + 1.0, 20)
    m = m - cyl_x(X_J - 1, X_J + WALL + 1, 202.0, 14.0, 5.0, 20)
    m = m - joint_bolts(JOINT_BOLTS_LOW)
    m = m - union([cyl_z(x, y, -1, 1.2, 6.5) for x, y in FEET if x > X_J])
    m = m + (tabs(TABS_R, Z_SPLIT) ^ INNER ^ box(RX0, W, 0, D, 0, H))
    return m

def part_door():
    reg = box(DOOR_X0, W + 1, -1, R_CORNER, FLOOR, DOOR_Z1)
    shell = OUTER - INNER
    d = shell ^ reg
    # flat inner face where the corner piece meets the side wall
    # magnet bosses at the top (chamfered so the door can tilt in) and pegs at the bottom
    for x in DOOR_PEG_X:
        b = box(x - 5.5, x + 5.5, WALL - 0.2, 9.0, DOOR_Z1 - 10, DOOR_Z1)
        b = b - box(x - 6, x + 6, 6.0, 10, DOOR_Z1 - 3.0, DOOR_Z1 + 1)
        d = d + b - cyl_z(x, 4.8, DOOR_Z1 - 3.2, DOOR_Z1 + 1, 3.1, q=20)
        foot = box(x - 5.5, x + 5.5, WALL - 0.2, 7.5, FLOOR, FLOOR + 8)
        d = d + foot + cyl_z(x, 4.3, FLOOR - 1.8, FLOOR + 0.5, 2.4, q=20)
    bev = Manifold.extrude(CrossSection([[(-1.5, FLOOR - 0.5), (4.3, FLOOR), (4.3, FLOOR - 0.5), (-1.5, FLOOR + 2.4 * 5.8 / 4.3)]]), W - DOOR_X0 + 2)
    bev = Manifold.extrude(CrossSection([[(-1.5, FLOOR - 0.6), (4.3, FLOOR - 0.6), (4.3, FLOOR), (-1.5, FLOOR + 3.2)]]), W - DOOR_X0 + 2)
    d = d - bev.rotate([90, 0, 90]).translate([DOOR_X0 - 1, 0, 0])
    # finger notch at the top edge
    d = d - cyl_y((DOOR_X0 + W) / 2, -2, 1.2, DOOR_Z1 - 1, 9.0, 32)
    return d

def part_uv_saddle(i):
    """Drop-in cradle for a 23 mm UV module (reprint for another size). Cable-tie slot."""
    yy = (UV_Y0 + 20, UV_Y0 + UV_BODY[1] - 20)[i]
    sad = box(UV_CX - 14, UV_CX + 14, yy - 4, yy + 4, FLOOR, UV_CZ - UV_BODY[2] / 2) - cyl_x(UV_CX - 15, UV_CX + 15, yy, UV_CZ, UV_BODY[2] / 2 + 0.3)
    return sad - box(UV_CX - 16, UV_CX + 16, yy - 2, yy + 2, FLOOR + 2, FLOOR + 4)

def part_sht_cover():
    """Vent cover on the back: holds the humidifier's own SHT40 and lets room air reach it."""
    c = rrect(SHT_X - 17, SHT_X + 17, SHT_Z - 14, SHT_Z + 14, 0, 2.0, 3).rotate([90, 0, 0])
    c = c.translate([0, D + 2.0, 0])   # sits on the back face (y = D .. D+2)
    c = c - slots_y(SHT_X - 10, SHT_X + 10, SHT_Z - 9, SHT_Z + 9, D - 1, D + 3, 2.2, 4.4)
    for sx in (-1, 1):
        c = c - cyl_y(SHT_X + sx * 13.0, D - 1, D + 3, SHT_Z, 1.1, 12)
    return c

def part_tray_bar(i):
    by = BAR_Y[i]
    return box(RX0 - 1.3, RX1 + 1.3, by - 2.0, by + 2.0, BAR_Z[0], BAR_Z[1])

def part_R_upper():
    m = outer_slab(X_J, W, Z_SPLIT, Z_DECK) - cavity(RX0, W, Z_SPLIT - 1, Z_DECK + 1)
    # lintel over the door: magnet bosses + reed switch channel next to the left magnet
    for x in DOOR_PEG_X:
        b = box(x - 6, x + 6, 0.5, 9.0, Z_SPLIT, LEDGE_Z - 0.5) ^ OUTER
        m = m + b - cyl_z(x, 4.8, Z_SPLIT - 1, Z_SPLIT + 3.2, 3.1, q=20)
    m = m + (box(DOOR_PEG_X[0] + 6, DOOR_PEG_X[0] + 26, 0.5, 8.0, Z_SPLIT, Z_SPLIT + 6) ^ OUTER)
    m = m - box(DOOR_PEG_X[0] + 8, DOOR_PEG_X[0] + 24, 3.0, 6.2, Z_SPLIT + 1.0, Z_SPLIT + 4.0)
    # tray ledge (triangular, prints without support)
    led = union([tri_ledge_y(IY0, IY1, RX0, 3.0, LEDGE_Z, 3.5), tri_ledge_y(IY0, IY1, RX1, -3.0, LEDGE_Z, 3.5),
                 tri_ledge_x(RX0, RX1, IY1, -3.0, LEDGE_Z, 3.5), tri_ledge_x(RX0, RX1, IY0, 3.0, LEDGE_Z, 3.5)])
    m = m + (led ^ cavity(RX0, W, 0, H))
    for by in BAR_Y:   # notches for the two drop-in tray bars
        m = m - box(RX0 - 1.5, RX1 + 1.5, by - 2.2, by + 2.2, BAR_Z[0], BAR_Z[1] + 0.01)
    for x, y in DECK_PEGS:   # peg blocks at the back (chamfered underneath)
        blk = box(x - 5, x + 5, y - 5, IY1 + 0.1, Z_DECK - 10, Z_DECK) ^ cavity(RX0, W, 0, H)
        ch = Manifold.extrude(CrossSection([[(0, 0), (IY1 - (y - 5), 0), (IY1 - (y - 5), -(IY1 - (y - 5)))]]), 10).rotate([90, 0, 90]).mirror([0, 1, 0])
        m = m + blk + ch.translate([x - 5, IY1, Z_DECK - 10]) + cyl_z(x, y, Z_DECK, Z_DECK + DECK_T + 5.0, 1.5, q=16)
    # intake grilles: right side and back (vertical slots print cleanly)
    m = m - slots_x(R_CORNER + 14, D - R_CORNER - 14, 178.0, 270.0, W - WALL - 1, W + 1, 4.0, 9.0)
    m = m - slots_y(X_J + 22, W - R_CORNER - 14, 178.0, 270.0, D - WALL - 1, D + 1, 4.0, 9.0)
    m = m - joint_bolts(JOINT_BOLTS_UP)
    return m

DECK_HOLE = 186.0
def part_deck():
    m = outer_slab(X_J, W, Z_DECK, Z_DECK + DECK_T)
    m = m - cyl_z(TCX, TCY, Z_DECK - 1, Z_DECK + DECK_T + 1, DECK_HOLE / 2, q=96)
    m = m - union([cyl_z(x, y, Z_DECK - 1, Z_DECK + DECK_T + 1, 1.7, q=16) for x, y in DECK_PEGS])
    return m

def part_collar(wick_od=WICK_OD):
    """Sealing collar. Re-print this part only, once you have measured the wick."""
    sk_id = wick_od + 3.0; sk_od = sk_id + 4.0
    zt = Z_DECK + DECK_T
    flange = cyl_z(TCX, TCY, zt, zt + 2.0, 95.0, q=96) - cyl_z(TCX, TCY, zt - 1, zt + 3, sk_id / 2, q=96)
    skirt = cyl_z(TCX, TCY, WICK_Z1 - 10.0, zt + 2.0, sk_od / 2, q=96) - cyl_z(TCX, TCY, WICK_Z1 - 11, zt + 3, sk_id / 2, q=96)
    c = flange + skirt
    # notch where the feed tube enters (towards the back-left riser)
    ang = math.atan2(RISER_Y - TCY, RISER_X - TCX)
    nx, ny = TCX + math.cos(ang) * (sk_id / 2 + 2), TCY + math.sin(ang) * (sk_id / 2 + 2)
    c = c - cyl_z(nx, ny, WICK_Z1 - 12, WICK_Z1 + 7.0, 5.0, q=20)
    return c

def part_R_lid():
    m = outer_slab(X_J, W, Z_DECK + DECK_T, H) - cavity(RX0, W, Z_DECK - 1, H - ROOF)
    z0, z1 = PLENUM_Z; y0, y1 = PLENUM_Y
    op = box(X_J - 1, X_J + WALL + 1, y0, y1, z0, z1)
    pitch = (y1 - y0) / 4
    for k in range(1, 4):
        op = op - box(X_J - 2, X_J + WALL + 2, y0 + k * pitch - 2, y0 + k * pitch + 2, z0 - 1, z1 + 1)
    m = m - op
    for x, y in DECK_PEGS:   # blocks with holes for the pegs that come up through the deck
        blk = box(x - 5, x + 5, y - 5, IY1 + 0.1, Z_DECK + DECK_T, Z_DECK + DECK_T + 9) ^ cavity(RX0, W, 0, H)
        m = m + blk - cyl_z(x, y, Z_DECK, Z_DECK + DECK_T + 6, 1.7, q=16)
    return m

def part_knob():
    k = cyl_y(KNOB_CX, -0.8 - KNOB_H, -0.8, KNOB_CZ, KNOB_D / 2, 64)
    # grip flutes
    for i in range(24):
        a = 2 * math.pi * i / 24
        k = k - cyl_y(KNOB_CX + math.cos(a) * (KNOB_D / 2 + 0.9), -KNOB_H - 2, 0, KNOB_CZ + math.sin(a) * (KNOB_D / 2 + 0.9), 1.4, 12)
    # D-bore 6 mm, 10 mm deep, flat at 4.5 mm
    tip_y = WALL + ENC_BODY[2] - ENC_SHAFT_L          # shaft tip y
    bore = cyl_y(KNOB_CX, tip_y - 0.6, 0, KNOB_CZ, 3.1, 32) - box(KNOB_CX - 4, KNOB_CX + 4, tip_y - 2, 1, KNOB_CZ + 1.5 + 0.1, KNOB_CZ + 4)
    k = k - bore
    # indicator dot
    k = k - cyl_y(KNOB_CX, -0.8 - KNOB_H - 1, -0.8 - KNOB_H + 0.6, KNOB_CZ + KNOB_D / 2 - 3.5, 1.0, 12)
    return k

def part_xkc_cup(yf=None):
    yf = XKC_FACE_Y if yf is None else yf
    cup = cyl_y(XKC_X, yf, yf + XKC_L + 1.2, XKC_Z, 15.0) - cyl_y(XKC_X, yf + 1.2, yf + XKC_L + 2, XKC_Z, XKC_D / 2 + 0.2)
    fl = cyl_y(XKC_X, yf + XKC_L - 0.8, yf + XKC_L + 1.2, XKC_Z, 16.0) - cyl_y(XKC_X, yf + 1, yf + XKC_L + 2, XKC_Z, XKC_D / 2 + 0.2)
    return cup + fl

def part_oled_clamp():
    """Two small tabs that press the board edges (they miss the header pins)."""
    bw, bh = OLED_BOARD
    y = IY0 + 3.4
    top = box(OLED_CX - 5, OLED_CX + 5, y, y + 2.4, OLED_CZ + bh / 2 - 1.25, OLED_CZ + bh / 2 + 7.6)
    bot = box(OLED_CX - 5, OLED_CX + 5, y, y + 2.4, OLED_CZ - bh / 2 - 7.6, OLED_CZ - bh / 2 + 1.25)
    c = top + bot
    c = c - cyl_y(OLED_CX, y - 1, y + 3.4, OLED_CZ + bh / 2 + 4.6, 1.1, 12) - cyl_y(OLED_CX, y - 1, y + 3.4, OLED_CZ - bh / 2 - 4.6, 1.1, 12)
    return c

# =============================== BOUGHT PARTS (assembly coords) ===============================
def tank_solid(z0=TANK_Z0, dy=0.0, hollow=True):
    """Tapered Cambro container. Top 184.15 square, ASSUMED 165 square bottom."""
    def sq(s, z, r):
        return rrect(TCX - s / 2, TCX + s / 2, TCY - s / 2 + dy, TCY + s / 2 + dy, z, z + 0.01, r)
    outer = Manifold.batch_hull([sq(TANK_BOT, z0, TANK_R * TANK_BOT / TANK_TOP), sq(TANK_TOP - 6, z0 + TANK_H - 3.0, TANK_R)])
    rim = rrect(TCX - TANK_TOP / 2, TCX + TANK_TOP / 2, TCY - TANK_TOP / 2 + dy, TCY + TANK_TOP / 2 + dy, z0 + TANK_H - 3.0, z0 + TANK_H, TANK_R)
    t = outer + rim
    if hollow:
        inner = Manifold.batch_hull([sq(TANK_BOT - 2 * TANK_WALL, z0 + TANK_WALL, TANK_R - 2), sq(TANK_TOP - 6 - 2 * TANK_WALL, z0 + TANK_H + 0.5, TANK_R - 2)])
        t = t - inner
    return t

def tank_half_width(h):
    return TANK_BOT / 2 + (TANK_TOP - 6 - TANK_BOT) / 2 * (h / (TANK_H - 3.0))

XKC_FACE_Y = TCY + tank_half_width(XKC_Z + 15.0 - TANK_Z0)   # cup's top edge touches the (tapered) tank wall
XKC_SLEEVE_Y = 190.0
XKC_TRAVEL = (XKC_SLEEVE_Y + 2.5 + 0.85 - (XKC_L - 0.8),        # front stop: flange hits the screws
              IY1 - 5.0 - (XKC_L + 1.2))                        # back stop: spring (5 mm solid) bottoms out

def lid_tray():
    lid = rrect(TCX - LID_W / 2, TCX + LID_W / 2, TCY - LID_W / 2, TCY + LID_W / 2, LEDGE_Z, LEDGE_Z + LID_H, 10)
    lid = lid - rrect(TCX - LID_W / 2 + LID_SKIRT, TCX + LID_W / 2 - LID_SKIRT, TCY - LID_W / 2 + LID_SKIRT, TCY + LID_W / 2 - LID_SKIRT,
                      LEDGE_Z + LID_T, LEDGE_Z + LID_H + 1, 8.5)
    return lid - cyl_z(TCX, TCY, LEDGE_Z - 1, LEDGE_Z + LID_T + 1, 6.0, q=24)

def wick(od=WICK_OD, h=WICK_H):
    return cyl_z(TCX, TCY, WICK_Z0, WICK_Z0 + h, od / 2, q=96) - cyl_z(TCX, TCY, WICK_Z0 - 1, WICK_Z0 + h + 1, WICK_ID / 2, q=96)

RISER_TOP = 250.0          # push-fit union here: the drip ring and its stub lift off with the wick service
def drip_ring():
    R = (WICK_ID / 2 + WICK_OD / 2) / 2
    ring = torus(R, TUBE_PE, 72).translate([TCX, TCY, WICK_Z1 + TUBE_PE])
    ang = math.atan2(RISER_Y - TCY, RISER_X - TCX)
    sk = WICK_OD / 2 + 3.5
    zc = WICK_Z1 + TUBE_PE + 0.6
    p_notch = (TCX + math.cos(ang) * (sk + 3), TCY + math.sin(ang) * (sk + 3), zc)
    p_ring = (TCX + math.cos(ang) * (R + TUBE_PE), TCY + math.sin(ang) * (R + TUBE_PE), zc)
    stub = tube([(RISER_X, RISER_Y, RISER_TOP + 4.0), p_notch, p_ring], TUBE_PE)
    union_fit = cyl_z(RISER_X, RISER_Y, RISER_TOP, RISER_TOP + 4.0, 4.6, q=20)
    return ring + stub + union_fit

def feed_tube():
    uv_out = UV_Y0 + UV_BODY[1] + 12.0
    pts = [(UV_CX, uv_out, UV_CZ), (UV_CX, RISER_Y, UV_CZ), (UV_CX, RISER_Y, 118.0), (RISER_X, RISER_Y, 118.0), (RISER_X, RISER_Y, RISER_TOP)]
    return tube(pts, TUBE_PE)

PUMP_X0, PUMP_Y0 = TCX - 77.0, TCY - 72.0
def pump(dx=0.0, dy=0.0, dz=0.0):
    x0, y0, z0 = PUMP_X0 + dx, PUMP_Y0 + dy, TANK_Z0 + TANK_WALL + dz
    p = box(x0, x0 + PUMP[0], y0, y0 + PUMP[1], z0, z0 + PUMP[2])
    # outlet barb on the +x side, pointing at the tank centre (QR30E outlet direction varies by listing)
    p = p + cyl_x(x0 + PUMP[0], x0 + PUMP[0] + 12, y0 + PUMP[1] / 2, z0 + 28, 4.0, 20)
    return p

def pump_bundle():
    x0, y0, z0 = PUMP_X0, PUMP_Y0, TANK_Z0 + TANK_WALL
    bx = x0 + PUMP[0] + 12 + 3
    yb = y0 + PUMP[1] / 2
    ys = (BUNDLE_SLOT[0] + BUNDLE_SLOT[1]) / 2
    zs = (BUNDLE_SLOT[2] + BUNDLE_SLOT[3]) / 2
    pts = [(x0 + PUMP[0] + 12, yb, z0 + 28), (x0 + PUMP[0] + 18, yb, z0 + 28), (bx + 6, yb, z0 + 40), (bx + 6, yb, 118.0), (150.0, ys, zs), (X_J - 12, ys, zs),
           (UV_CX + 6, 40.0, 110.0), (UV_CX, 22.0, 60.0), (UV_CX, 22.0, UV_CZ), (UV_CX, UV_Y0 - 12.6, UV_CZ)]
    return tube(pts, TUBE_SIL)

def drain_tube():
    yb = PUMP_Y0 + PUMP[1] + TUBE_DRAIN + 1.5       # runs down behind the pump; its end is clipped to the pump
    pts = [(TCX, TCY, LEDGE_Z), (TCX, TCY, 140.0), (PUMP_X0 + 30, yb + 6, 115.0),
           (PUMP_X0 + 26, yb, 40.0), (PUMP_X0 + 26, yb, TANK_Z0 + TANK_WALL + 6)]
    # barbed bulkhead fitting through the tray floor (flange on top, stem through the 12 mm hole)
    fit = cyl_z(TCX, TCY, LEDGE_Z + LID_T, LEDGE_Z + LID_T + 1.5, 8.0, q=24) + cyl_z(TCX, TCY, LEDGE_Z - 3, LEDGE_Z + LID_T, 5.9, q=24)
    return tube(pts, TUBE_DRAIN) + fit

def uv_module():
    b = box(UV_CX - UV_BODY[0] / 2, UV_CX + UV_BODY[0] / 2, UV_Y0, UV_Y0 + UV_BODY[1], UV_CZ - UV_BODY[2] / 2, UV_CZ + UV_BODY[2] / 2)
    f1 = cyl_y(UV_CX, UV_Y0 - 12, UV_Y0, UV_CZ, 6.5, 24)
    f2 = cyl_y(UV_CX, UV_Y0 + UV_BODY[1], UV_Y0 + UV_BODY[1] + 12, UV_CZ, 6.5, 24)
    return b + f1 + f2

def uv_envelope():
    return box(UV_CX - UV_ENV[0] / 2, UV_CX + UV_ENV[0] / 2, UV_Y0 - 20, UV_Y0 - 20 + UV_ENV[1], UV_CZ - UV_ENV[2] / 2 + 3.6, UV_CZ + UV_ENV[2] / 2 + 3.6)

def fan():
    y0 = FAN_Y0
    f = box(FAN_CX - FAN / 2, FAN_CX + FAN / 2, y0, y0 + FAN_T, FAN_CZ - FAN / 2, FAN_CZ + FAN / 2)
    f = f - cyl_y(FAN_CX, y0 - 1, y0 + FAN_T + 1, FAN_CZ, 58.0, 72)
    f = f + cyl_y(FAN_CX, y0 + 2, y0 + FAN_T - 2, FAN_CZ, 20.0, 48)
    for i in range(7):  # blades as thin plates
        a = 2 * math.pi * i / 7
        f = f + Manifold.cube([2, FAN_T - 6, 37]).translate([-1, 0, 19]).rotate([0, math.degrees(a), 0]).translate([FAN_CX, y0 + 3, FAN_CZ])
    for sx in (-1, 1):
        for sz in (-1, 1):
            f = f - cyl_y(FAN_CX + sx * FAN_HOLE / 2, y0 - 1, y0 + FAN_T + 1, FAN_CZ + sz * FAN_HOLE / 2, 2.2, 12)
            # 3 mm rubber spacer between the fan and the front wall
            f = f + (cyl_y(FAN_CX + sx * FAN_HOLE / 2, WALL, y0, FAN_CZ + sz * FAN_HOLE / 2, 4.0, 16) - cyl_y(FAN_CX + sx * FAN_HOLE / 2, WALL - 1, y0 + 1, FAN_CZ + sz * FAN_HOLE / 2, 2.3, 12))
    return f

def oled():
    bw, bh = OLED_BOARD
    glass = box(OLED_CX - 60.5 / 2, OLED_CX + 60.5 / 2, IY0, IY0 + 1.8, OLED_CZ - 35.5 / 2, OLED_CZ + 35.5 / 2)
    board = box(OLED_CX - bw / 2, OLED_CX + bw / 2, IY0 + 1.8, IY0 + 3.4, OLED_CZ - bh / 2, OLED_CZ + bh / 2)
    pins = box(OLED_CX - 10, OLED_CX + 10, IY0 + 3.4, IY0 + 5.9, OLED_CZ + bh / 2 - 4, OLED_CZ + bh / 2 - 1.5)
    return glass + board + pins

def oled_active():
    aw, ah = OLED_AA
    return box(OLED_CX - aw / 2, OLED_CX + aw / 2, IY0 - 0.01, IY0, OLED_CZ - ah / 2, OLED_CZ + ah / 2)

def encoder():
    bx, by, bz = ENC_BODY[0], ENC_BODY[2], ENC_BODY[1]
    body = box(KNOB_CX - bx / 2, KNOB_CX + bx / 2, IY0, IY0 + by, KNOB_CZ - bz / 2, KNOB_CZ + bz / 2)
    pcb = box(KNOB_CX - 17, KNOB_CX + 17, IY0 + by, IY0 + by + 1.6, KNOB_CZ - 10, KNOB_CZ + 10)
    tip_y = IY0 + by - ENC_SHAFT_L
    shaft = cyl_y(KNOB_CX, tip_y, IY0, KNOB_CZ, 3.0, 24) - box(KNOB_CX - 4, KNOB_CX + 4, tip_y - 1, tip_y + 10, KNOB_CZ + 1.5, KNOB_CZ + 4)
    return body + pcb + shaft

def veml():
    return box(LUX_CX - VEML[0] / 2, LUX_CX + VEML[0] / 2, IY0, IY0 + VEML[2], LUX_CZ - VEML[1] / 2, LUX_CZ + VEML[1] / 2)

def esp32():
    return box(ESP_X0, ESP_X0 + ESP32[0], ESP_Y0, ESP_Y0 + ESP32[1], ESP_Z0, ESP_Z0 + ESP32[2])

def d4184s():
    return union([box(45.0, 45.0 + D4184[0], 92.0 + i * 20, 92.0 + i * 20 + D4184[1], FLOOR, FLOOR + D4184[2]) for i in range(3)])

def mini360():   # on double-sided tape
    return box(48.0, 48.0 + MINI360[0], 160.0, 160.0 + MINI360[1], FLOOR, FLOOR + MINI360[2])

def dc_jack():
    return cyl_y(JACK_X, D - WALL - 16.0, D - WALL, JACK_Z, 5.5, 24) + cyl_y(JACK_X, D - 0.0, D + 2.0, JACK_Z, 7.5, 24)

def xkc():
    yf = XKC_FACE_Y + 1.2 + 0.01
    return cyl_y(XKC_X, yf, yf + XKC_L, XKC_Z, XKC_D / 2, 32)

def sht40_hub():
    return box(SHT_X - SHT40[0] / 2, SHT_X + SHT40[0] / 2, IY1 - 6.4, IY1 - 6.4 + SHT40[2], SHT_Z - SHT40[1] / 2, SHT_Z + SHT40[1] / 2)
    # board sits against the pocket's inner wall, sensor facing the cover

def reed():
    return cyl_x(DOOR_PEG_X[0] + 9, DOOR_PEG_X[0] + 23, 4.6, DOOR_Z1 + GAP + 2.5, 1.14, 12)

def magnets():
    ms = []
    for x in DOOR_PEG_X:
        ms.append(cyl_z(x, 4.8, DOOR_Z1 + GAP + 0.1, DOOR_Z1 + GAP + 3.1, 3.0, q=20))
        ms.append(cyl_z(x, 4.8, DOOR_Z1 - 3.0, DOOR_Z1, 3.0, q=20))
    return union(ms)

def feet():
    return union([cyl_z(x, y, -1.8, 1.2, 6.0, q=24) for x, y in FEET])

# =============================== HYGROSTAT (print frame: face on bed) ===============================
# xP across, yP up the face, zP into the case. Front face at zP = 0.
H_SHELL_D = HD - H_BACK
def hyg_outer(z0, z1, e_front, e_back):
    return rbox(0, HW, 0, HH, z0, z1, H_R, e_back, e_front)

EPD_X0 = HW / 2 - EPD_BOARD[0] / 2
EPD_Y0 = EPD_CY - EPD_BOARD[1] / 2
EPD_Z0 = H_FRONT + 1.1                    # board front face (standoff pads 1.1 keep glass off the wall)
BATT_Z0 = H_SHELL_D - BATT_POCKET[2]
HYG_CLIP_BOSSES = ((EPD_X0 - 4.5, 58.0), (EPD_X0 + EPD_BOARD[0] + 4.5, 33.0))   # top-left and bottom-right corners
BATT_X0 = HW / 2 - BATT_POCKET[0] / 2
BATT_Y0 = 22.0
SHT_HY = 7.0                               # SHT40 board height inside the bottom chamber

def hyg_front_shell():
    o = hyg_outer(0, H_SHELL_D, H_E, 0.0)
    inner = rbox(H_WALL, HW - H_WALL, H_WALL, HH - H_WALL, H_FRONT, H_SHELL_D + 1, H_R - H_WALL, 0.0, max(H_E - H_FRONT, 0.3))
    s = o - inner
    # window with a 45 deg bezel
    cx, cy = HW / 2, EPD_CY
    win = rrect(cx - EPD_WIN / 2, cx + EPD_WIN / 2, cy - EPD_WIN / 2, cy + EPD_WIN / 2, -1, H_FRONT + 1, 1.5)
    bez = Manifold.batch_hull([rrect(cx - EPD_WIN / 2 - 1.6, cx + EPD_WIN / 2 + 1.6, cy - EPD_WIN / 2 - 1.6, cy + EPD_WIN / 2 + 1.6, -0.01, 0.0, 3.0),
                               rrect(cx - EPD_WIN / 2, cx + EPD_WIN / 2, cy - EPD_WIN / 2, cy + EPD_WIN / 2, 1.6, 1.61, 1.5)])
    s = s - win - bez
    # fence + 4 standoff pads for the e-paper board
    bx0, by0 = EPD_X0, EPD_Y0
    bx1, by1 = bx0 + EPD_BOARD[0], by0 + EPD_BOARD[1]
    fence = box(bx0 - 1.4, bx1 + 1.4, by0 - 1.4, by1 + 1.4, H_FRONT, EPD_Z0 + EPD_BOARD[2]) - box(bx0 - 0.3, bx1 + 0.3, by0 - 0.3, by1 + 0.3, 0, 20)
    pads = union([box(x, x + 4, y, y + 4, H_FRONT, EPD_Z0) for x in (bx0, bx1 - 4) for y in (by0, by1 - 4)])
    s = s + fence + pads
    # clip bosses (M2) at two opposite corners of the board (away from its connector)
    for x, y in HYG_CLIP_BOSSES:
        s = s + (cyl_z(x, y, H_FRONT, EPD_Z0 + EPD_BOARD[2] + 2.0, 2.6, q=20) - cyl_z(x, y, H_FRONT + 1, 20, 0.8, q=12))
    # bottom chamber for the SHT40: divider wall + vents in the bottom and the front strip
    div_y = 18.0
    s = s + (box(H_WALL, HW - H_WALL, div_y, div_y + 1.6, H_FRONT, H_SHELL_D) - box(HW / 2 - 4, HW / 2 + 4, div_y - 1, div_y + 3, H_SHELL_D - 6, H_SHELL_D + 1))
    s = s - union([box(x, x + 2.0, -1, H_WALL + 1, 6.0, H_SHELL_D - 6.0) for x in np.arange(12.0, HW - 12.0, 5.0)])
    s = s - union([box(x, x + 2.0, 5.0, 14.0, -1, H_FRONT + 1) for x in np.arange(17.0, HW - 17.0, 5.0)])
    s = s + union([box(HW / 2 - 15, HW / 2 - 12, H_WALL, SHT_HY, 8.0, 24.0), box(HW / 2 + 12, HW / 2 + 15, H_WALL, SHT_HY, 8.0, 24.0)])
    # battery cradle rails (holder slides in from the back)
    for xw, xr, sgn in ((H_WALL, BATT_X0, 1), (HW - H_WALL, BATT_X0 + BATT_POCKET[0], -1)):
        t = abs(xr - xw)
        rail = box(min(xw, xr), max(xw, xr), BATT_Y0, BATT_Y0 + BATT_POCKET[1] - 2.0, BATT_Z0, H_SHELL_D)
        ch = Manifold.extrude(CrossSection([[(0, 0), (t, 0), (0, -t)]]), BATT_POCKET[1] - 2.0).rotate([90, 0, 0]).translate([0, BATT_POCKET[1] - 2.0, 0])
        ch = ch if sgn > 0 else ch.mirror([1, 0, 0])
        s = s + rail + ch.translate([xw, BATT_Y0, BATT_Z0])
    s = s + box(BATT_X0, BATT_X0 + BATT_POCKET[0], 19.6, BATT_Y0, BATT_Z0, H_SHELL_D)
    # corner screw bosses for the back plate
    for x, y in ((7.5, 7.5), (HW - 7.5, 7.5), (7.5, HH - 7.5), (HW - 7.5, HH - 7.5)):
        s = s + (cyl_z(x, y, H_FRONT, H_SHELL_D, 3.0, q=20) - cyl_z(x, y, H_SHELL_D - 8, H_SHELL_D + 1, 0.85, q=12))
    s = s ^ hyg_outer(0, H_SHELL_D, H_E, 0.0)
    return s

HB_OPEN = (10.25, 61.75, 23.5, 55.5)     # battery door opening: cells lift out, holder stays under the frame
def hyg_back_plate():
    p = hyg_outer(H_SHELL_D, HD, 0.0, 1.2)
    x0, x1, y0, y1 = HB_OPEN
    p = p - rrect(x0, x1, y0, y1, H_SHELL_D - 1, HD + 1, 2.0)
    yc = (y0 + y1) / 2
    p = p - box(x0 - 3.0, x0 + 0.1, yc - 6, yc + 6, H_SHELL_D - 0.01, H_SHELL_D + 1.2)    # undercut for the door tab
    p = p - box(x1 - 0.1, x1 + 6.0, yc - 5, yc + 5, H_SHELL_D + 1.2, HD + 1)             # recess for the door ear
    p = p - cyl_z(x1 + 3.0, yc, H_SHELL_D - 1, HD + 1, 0.8, q=12)                        # M2 pilot
    for x, y in ((7.5, 7.5), (HW - 7.5, 7.5), (7.5, HH - 7.5), (HW - 7.5, HH - 7.5)):
        p = p - cyl_z(x, y, H_SHELL_D - 1, HD + 1, 1.1, q=12)
    # keyhole for a wall screw (head 8 mm, slot 4 mm)
    kx, ky = HW / 2, HH - 9.0
    p = p - cyl_z(kx, ky - 3, H_SHELL_D - 1, HD + 1, 4.0, q=24) - box(kx - 2, kx + 2, ky - 3, ky + 4, H_SHELL_D - 1, HD + 1)
    # lips that hold the door: two tabs slots on the left, latch edge on the right
    return p

def hyg_battery_door():
    """Tab on the left slides under the plate, one M2 screw on the right."""
    ox0, ox1, oy0, oy1 = HB_OPEN
    x0, x1, y0, y1 = ox0 + 0.25, ox1 - 0.25, oy0 + 0.25, oy1 - 0.25
    yc = (oy0 + oy1) / 2
    d = rrect(x0, x1, y0, y1, H_SHELL_D, HD, 1.75)
    d = d + box(ox0 - 2.75, x0 + 0.5, yc - 5.75, yc + 5.75, H_SHELL_D, H_SHELL_D + 1.15)
    d = d + box(x1 - 0.5, ox1 + 5.75, yc - 4.75, yc + 4.75, H_SHELL_D + 1.25, HD)
    d = d - cyl_z(ox1 + 3.0, yc, H_SHELL_D, HD + 1, 1.1, q=12)
    return d

def hyg_retainer():
    """Two corner clips. Each sits on a boss and presses one corner of the e-paper board."""
    z = EPD_Z0 + EPD_BOARD[2] + 2.0
    zb = EPD_Z0 + EPD_BOARD[2]
    bx0, by0 = EPD_X0, EPD_Y0; bx1, by1 = bx0 + EPD_BOARD[0], by0 + EPD_BOARD[1]
    (lx, ly), (rx, ry) = HYG_CLIP_BOSSES
    left = box(lx - 3.0, bx0 + 6, ly - 3.0, ly + 3.0, z, z + 2.0) + box(bx0 + 0.5, bx0 + 6, ly - 3.0, ly + 3.0, zb, z)
    right = box(bx1 - 6, rx + 3.0, ry - 3.0, ry + 3.0, z, z + 2.0) + box(bx1 - 6, bx1 - 0.5, ry - 3.0, ry + 3.0, zb, z)
    r = left + right
    return r - cyl_z(lx, ly, z - 1, z + 3, 1.1, q=12) - cyl_z(rx, ry, z - 1, z + 3, 1.1, q=12)

# hygrostat bought parts (print frame)
def h_epd():
    bx0, by0 = EPD_X0, EPD_Y0
    board = box(bx0, bx0 + EPD_BOARD[0], by0, by0 + EPD_BOARD[1], EPD_Z0, EPD_Z0 + EPD_BOARD[2])
    gx, gy = HW / 2 - EPD_GLASS[0] / 2, EPD_CY - EPD_GLASS[1] / 2
    glass = box(gx, gx + EPD_GLASS[0], gy, gy + EPD_GLASS[1], EPD_Z0 - EPD_GLASS[2], EPD_Z0)
    conn = box(bx0 + EPD_BOARD[0] - 9, bx0 + EPD_BOARD[0] - 1, by0 + 6, by0 + 27, EPD_Z0 + EPD_BOARD[2], EPD_Z0 + EPD_BOARD[2] + 6.0)
    return board + glass + conn

def h_epd_active():
    a = EPD_AA
    return box(HW / 2 - a / 2, HW / 2 + a / 2, EPD_CY - a / 2, EPD_CY + a / 2, H_FRONT - 0.01, H_FRONT)

H_LAYER_Z = EPD_Z0 + EPD_BOARD[2] + 0.4      # electronics layer behind the e-paper
def h_xiao():
    return box(20.0, 20.0 + XIAO[0], 40.0, 40.0 + XIAO[1], H_LAYER_Z, H_LAYER_Z + XIAO[2])

def h_tps():
    return box(24.0, 24.0 + TPS[0], 21.0, 21.0 + TPS[1], H_LAYER_Z, H_LAYER_Z + TPS[2])

def h_cap():
    return cyl_x(46.0, 46.0 + CAP[1], 24.5, H_LAYER_Z + CAP[0] / 2, CAP[0] / 2, 20)

def h_batt():
    x0 = HW / 2 - BATT[0] / 2; y0 = BATT_Y0 + (BATT_POCKET[1] - BATT[1]) / 2
    z0 = H_SHELL_D - BATT[2] - 1.5
    holder = box(x0, x0 + BATT[0], y0, y0 + BATT[1], z0, z0 + 1.2) + box(x0, x0 + 1.5, y0, y0 + BATT[1], z0, z0 + BATT[2]) + box(x0 + BATT[0] - 1.5, x0 + BATT[0], y0, y0 + BATT[1], z0, z0 + BATT[2])
    cells = union([cyl_x(HW / 2 - AA[1] / 2, HW / 2 + AA[1] / 2, y0 + BATT[1] / 2 + s * 7.5, z0 + 1.2 + AA[0] / 2, AA[0] / 2, 24) for s in (-1, 1)])
    return holder, cells

def h_sht():
    return box(HW / 2 - SHT40[0] / 2, HW / 2 + SHT40[0] / 2, SHT_HY, SHT_HY + 1.6, 6.0, 6.0 + SHT40[1])

# =============================== BUILD & EXPORT ===============================
def to_trimesh(m):
    mesh = m.to_mesh()
    v = np.asarray(mesh.vert_properties)[:, :3]
    f = np.asarray(mesh.tri_verts)
    return trimesh.Trimesh(vertices=v, faces=f, process=False)

HYG_PLACE = np.array([-110.0, 60.0, 0.0])   # where the demo hygrostat stands in renders (left of humidifier)
def hyg_to_asm(m):
    # face-down print frame -> standing: front faces -y, up is +z
    return m.rotate([90, 0, 0]).rotate([0, 0, 180]).translate([HW, 0, 0]).translate(list(HYG_PLACE))

def orient(m, how):
    if how == "upright":
        r = m
    elif how == "back_down":
        r = m.rotate([-90, 0, 0])
    elif how == "roof_down":
        r = m.rotate([180, 0, 0])
    elif how == "front_down":
        r = m.rotate([90, 0, 0])
    elif how == "as_is":
        r = m
    else:
        raise ValueError(how)
    (x0, y0, z0), (x1, y1, z1) = np.asarray(r.bounding_box()[:3]), np.asarray(r.bounding_box()[3:])
    return r.translate([-(x0 + x1) / 2, -(y0 + y1) / 2, -z0])

def build():
    P = {}   # name -> dict(m, kind, color, orient, qty)
    def add(name, m, kind, color, how=None, qty=1, note=""):
        P[name] = dict(m=m, kind=kind, color=color, orient=how, qty=qty, note=note)
    C_BODY = (232, 230, 224); C_ACC = (120, 150, 140); C_DARK = (60, 62, 66)
    add("L_lower", part_L_lower(), "printed", C_BODY, "upright", note="left column bottom: screen, knob, electronics, UV module")
    add("L_shelf", part_L_shelf(), "printed", C_BODY, "upright", note="floor of the fan chamber")
    add("L_upper", part_L_upper(), "printed", C_BODY, "roof_down", note="fan chamber with the exit grille")
    add("R_lower", part_R_lower(), "printed", C_BODY, "upright", note="tank bay")
    add("door", part_door(), "printed", C_ACC, "front_down", note="lift-off tank door (2 pegs + 2 magnets)")
    add("uv_saddle_a", part_uv_saddle(0), "printed", C_DARK, "upright", note="UV module cradle (for 23 mm modules)")
    add("uv_saddle_b", part_uv_saddle(1), "printed", C_DARK, "upright")
    add("sht_cover", part_sht_cover(), "printed", C_ACC, "back_down", note="vent cover for the humidifier's own sensor")
    add("tray_bar_front", part_tray_bar(0), "printed", C_BODY, "upright")
    add("tray_bar_back", part_tray_bar(1), "printed", C_BODY, "upright")
    add("R_upper", part_R_upper(), "printed", C_BODY, "upright", note="wick bay with intake slots")
    add("deck", part_deck(), "printed", C_ACC, "upright", note="deck plate: seals the plenum from the intake side")
    add("collar", part_collar(), "printed", C_ACC, "roof_down", note="wick collar - reprint after measuring the wick")
    add("R_lid", part_R_lid(), "printed", C_BODY, "roof_down", note="lid over the wick, lifts off")
    add("knob", part_knob(), "printed", C_ACC, "front_down")
    add("xkc_cup", part_xkc_cup(), "printed", C_DARK, "front_down", note="spring cup for the water sensor")
    add("oled_clamp", part_oled_clamp(), "printed", C_DARK, "front_down")
    # bought
    add("tank", tank_solid(), "bought", (200, 222, 235))
    add("tray_lid", lid_tray(), "bought", (110, 160, 120))
    add("wick", wick(), "bought", (245, 240, 215))
    add("drip_ring", drip_ring(), "bought", (90, 140, 200))
    add("feed_tube", feed_tube(), "bought", (90, 140, 200))
    add("pump", pump(), "bought", (40, 40, 44))
    add("pump_bundle", pump_bundle(), "bought", (150, 190, 230))
    add("drain_tube", drain_tube(), "bought", (150, 190, 230))
    add("uv_module", uv_module(), "bought", (190, 190, 200))
    add("fan", fan(), "bought", (110, 80, 60))
    add("oled", oled(), "bought", (25, 25, 30))
    add("encoder", encoder(), "bought", (150, 150, 155))
    add("veml7700", veml(), "bought", (30, 60, 140))
    add("esp32", esp32(), "bought", (30, 30, 35))
    add("d4184x3", d4184s(), "bought", (20, 80, 160))
    add("mini360", mini360(), "bought", (20, 80, 160))
    add("dc_jack", dc_jack(), "bought", (60, 60, 60))
    add("xkc", xkc(), "bought", (40, 40, 40))
    add("sht40_hub", sht40_hub(), "bought", (30, 60, 140))
    add("reed", reed(), "bought", (200, 200, 120))
    add("magnets", magnets(), "bought", (150, 150, 160))
    add("feet", feet(), "bought", (40, 40, 40))
    # hygrostat (print frame -> assembly)
    hs = hyg_front_shell(); hb = hyg_back_plate(); hd = hyg_battery_door(); hr = hyg_retainer()
    add("hyg_front", hyg_to_asm(hs), "printed", C_BODY, "face_frame", qty=3, note="hygrostat shell")
    add("hyg_back", hyg_to_asm(hb), "printed", C_BODY, "face_frame", qty=3)
    add("hyg_door", hyg_to_asm(hd), "printed", C_ACC, "face_frame", qty=3)
    add("hyg_clips", hyg_to_asm(hr), "printed", C_DARK, "face_frame", qty=3, note="2 clips per hygrostat")
    holder, cells = h_batt()
    add("h_epd", hyg_to_asm(h_epd()), "bought", (240, 240, 235))
    add("h_xiao", hyg_to_asm(h_xiao()), "bought", (30, 30, 35))
    add("h_tps", hyg_to_asm(h_tps()), "bought", (20, 80, 160))
    add("h_cap", hyg_to_asm(h_cap()), "bought", (30, 30, 90))
    add("h_holder", hyg_to_asm(holder), "bought", (30, 30, 30))
    add("h_cells", hyg_to_asm(cells), "bought", (200, 90, 40))
    add("h_sht40", hyg_to_asm(h_sht()), "bought", (30, 60, 140))
    # print-frame copies for print STLs
    P["hyg_front"]["print_m"] = hs; P["hyg_back"]["print_m"] = hb.rotate([180, 0, 0]); P["hyg_door"]["print_m"] = hd.rotate([180, 0, 0]); P["hyg_clips"]["print_m"] = hr.rotate([180, 0, 0])
    return P

if __name__ == "__main__":
    os.makedirs(os.path.join(HERE, "stl", "print"), exist_ok=True)
    os.makedirs(os.path.join(HERE, "stl", "assembly"), exist_ok=True)
    P = build()
    meta = {}
    for name, d in P.items():
        m = d["m"]
        if m.is_empty():
            print("EMPTY:", name); continue
        to_trimesh(m).export(os.path.join(HERE, "stl", "assembly", name + ".stl"))
        info = dict(kind=d["kind"], color=d["color"], qty=d["qty"], note=d["note"], volume=m.volume())
        if d["kind"] == "printed":
            pm = d.get("print_m")
            pm = orient(pm, "as_is") if pm is not None else orient(m, d["orient"])
            to_trimesh(pm).export(os.path.join(HERE, "stl", "print", name + ".stl"))
            bb = pm.bounding_box()
            info["print_size"] = [round(bb[3] - bb[0], 1), round(bb[4] - bb[1], 1), round(bb[5] - bb[2], 1)]
            info["orient"] = d["orient"]
        meta[name] = info
        print(f"{name:16s} {d['kind']:8s} vol {m.volume()/1000:8.1f} cm3  {info.get('print_size','')}")
    json.dump(meta, open(os.path.join(HERE, "parts.json"), "w"), indent=1)
    print("box:", W, D, H)
