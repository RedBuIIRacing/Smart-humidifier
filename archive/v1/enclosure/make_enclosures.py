"""
Parametric enclosures for the humidifier + 3 hygrostats (same rounded design language).

    pip install manifold3d trimesh
    python make_enclosures.py          -> writes STL files into ./stl/

Change the numbers in PARAMETERS to fit the parts you actually bought
(measure your wick and tank first!). All sizes are millimetres.

Parts:
  node_front.stl  x3   hygrostat front shell (print face-down)
  node_back.stl   x3   hygrostat back plate with keyhole for a wall screw
  hub_body.stl         humidifier body: holds the tank + wick, intake slots on sides/back
  hub_cap.stl          humidifier lid: fan grille, big OLED window, sealed electronics bay,
                       UV-C mount, reed-switch pockets, touch pads, hinge
"""
import os
import numpy as np
import trimesh
from manifold3d import Manifold, CrossSection, OpType

Q = 64   # segments per circle (raise for smoother prints, lower for speed)

# ============================ PARAMETERS ============================
# --- humidifier ---
TANK_W, TANK_D, TANK_H = 200, 160, 100   # food-safe container that sits inside the body
WICK_D, WICK_H = 130, 200                # round evaporative wick (measure yours!)
FAN = 120                                # 120 mm fan
FAN_HOLE_SPACING = 105                   # 105 mm for 120 mm fans
WALL = 2.6
CLEAR = 5                                # gap tank <-> body wall each side
R_CORNER = 22                            # big soft vertical corners
R_EDGE = 8                               # top/bottom edge rounding
W = TANK_W + 2 * (CLEAR + WALL)          # body outer width
D = TANK_D + 2 * (CLEAR + WALL) + 20     # extra depth at the front for the electronics bay above
BODY_H = WICK_H + 8                      # wick top ends ~8 mm up inside the cap collar
CAP_H = 52
FAN_Y = 10                               # fan / wick centre, + = toward the back
OLED_WIN = (57, 30)                      # 2.42" SSD1309 active area is ~55 x 27.5
# --- hygrostat ---
NW, NH, ND = 62, 58, 22                  # width, height, depth
N_R, N_E = 10, 4
N_WALL = 2.0
N_OLED_WIN = (31, 16.5)                  # 1.3" SH1106 active area is ~29.4 x 14.7
# ====================================================================


def torus(major, minor):
    return Manifold.revolve(CrossSection.circle(minor, Q).translate([major, 0]), Q)


def rbox(w, d, h, r, e_top, e_bot=None):
    """Rounded box: vertical corner radius r, top/bottom edge radius e. Bottom at z=0."""
    e_bot = e_top if e_bot is None else e_bot
    parts = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = sx * (w / 2 - r), sy * (d / 2 - r)
            parts.append(torus(r - e_bot, e_bot).translate([x, y, e_bot]) if e_bot > 0
                         else Manifold.cylinder(0.01, r, -1, Q).translate([x, y, 0]))
            parts.append(torus(r - e_top, e_top).translate([x, y, h - e_top]) if e_top > 0
                         else Manifold.cylinder(0.01, r, -1, Q).translate([x, y, h - 0.01]))
    return Manifold.batch_hull(parts)


def box(x0, x1, y0, y1, z0, z1):
    return Manifold.cube([x1 - x0, y1 - y0, z1 - z0]).translate([x0, y0, z0])


def cyl_z(x, y, z0, z1, r):
    return Manifold.cylinder(z1 - z0, r, -1, Q).translate([x, y, z0])


def cyl_x(x0, x1, y, z, r):
    return Manifold.cylinder(x1 - x0, r, -1, Q).rotate([0, 90, 0]).translate([x0, y, z])


def cyl_y(x, y0, y1, z, r):
    return Manifold.cylinder(y1 - y0, r, -1, Q).rotate([-90, 0, 0]).translate([x, y0, z])


def stadium(len_, wid, depth):
    """Rounded slot along z (length len_), width wid, cut depth along y. Centered at origin."""
    c1 = CrossSection.circle(wid / 2, 24).translate([0, -len_ / 2 + wid / 2])
    c2 = CrossSection.circle(wid / 2, 24).translate([0, len_ / 2 - wid / 2])
    prof = CrossSection.batch_hull([c1, c2])
    # profile in XY -> extrude along Z -> rotate so slot length is vertical, depth along Y
    return Manifold.extrude(prof, depth).translate([0, 0, -depth / 2]).rotate([90, 0, 0])


def union(parts):
    return Manifold.batch_boolean(parts, OpType.Add)


# ---------------------------------------------------------------- hub body
def hub_body():
    outer = rbox(W, D, BODY_H + 40, R_CORNER, R_EDGE, R_EDGE).trim_by_plane([0, 0, -1], -BODY_H)
    inner = rbox(W - 2 * WALL, D - 2 * WALL, BODY_H + 40, R_CORNER - WALL,
                 max(R_EDGE - WALL, 1), max(R_EDGE - WALL, 1)).translate([0, 0, WALL])
    body = outer - inner

    # intake slots: band above the tank, on the sides and back (front stays clean)
    cuts = []
    z_mid = TANK_H + WALL + (BODY_H - TANK_H - WALL) / 2
    slot_len = min(70, BODY_H - TANK_H - 30)
    for x in np.arange(-W / 2 + R_CORNER + 8, W / 2 - R_CORNER - 4, 9):      # back
        cuts.append(stadium(slot_len, 4, 10).translate([x, D / 2 - WALL / 2, z_mid]))
    for y in np.arange(-D / 2 + R_CORNER + 40, D / 2 - R_CORNER - 4, 9):     # sides
        for sx in (-1, 1):
            cuts.append(stadium(slot_len, 4, 10).rotate([0, 0, 90]).translate([sx * (W / 2 - WALL / 2), y, z_mid]))
    body = body - union(cuts)

    # water-level sensor window (back wall, low): XKC-Y25 touches the tank through here
    z_s = WALL + 28
    body = body - box(60 - 14, 60 + 14, D / 2 - WALL - 1, D / 2 + 1, z_s - 14, z_s + 14)
    for dx in (-19, 19):
        body = body - cyl_y(60 + dx, D / 2 - WALL - 1, D / 2 + 1, z_s, 1.6)

    # magnet pockets in the front rim for the 2 reed switches (6 x 3 mm disc magnets)
    for x in (-30, 30):
        rim = cyl_z(x, -D / 2 + WALL + 4, BODY_H - 8, BODY_H, 6)
        body = body + (rim ^ outer)
        body = body - cyl_z(x, -D / 2 + WALL + 4, BODY_H - 3.2, BODY_H + 1, 3.15)

    # hinge knuckles (M3 x 40 bolt as the pin)
    hy, hz = D / 2 + 5, BODY_H
    for sx in (-1, 1):
        x0, x1 = sorted((sx * 66, sx * 84))
        k = cyl_x(x0, x1, hy, hz, 6)
        web = box(x0, x1, D / 2 - 6, hy, hz - 16, hz)
        knuckle = Manifold.batch_hull([k, web]) - cyl_x(x0 - 1, x1 + 1, hy, hz, 1.7)
        body = body + knuckle

    # rubber-foot recesses
    for sx in (-1, 1):
        for sy in (-1, 1):
            body = body - cyl_z(sx * (W / 2 - 25), sy * (D / 2 - 25), -1, 1.2, 6.5)
    return body


# ---------------------------------------------------------------- hub cap
def hub_cap():
    outer = rbox(W, D, CAP_H + 10, R_CORNER, R_EDGE, R_EDGE).trim_by_plane([0, 0, 1], 10).translate([0, 0, -10])
    inner = rbox(W - 2 * WALL, D - 2 * WALL, CAP_H - WALL + 10, R_CORNER - WALL,
                 max(R_EDGE - WALL, 1), 1).trim_by_plane([0, 0, 1], 10).translate([0, 0, -10])
    cap = outer - inner

    # locating lip that drops into the body (front + sides only so the hinge can swing)
    lo = rbox(W - 2 * WALL - 0.8, D - 2 * WALL - 0.8, 6, R_CORNER - WALL, 0.5, 0.5).translate([0, 0, -6])
    li = rbox(W - 2 * WALL - 4, D - 2 * WALL - 4, 8, R_CORNER - WALL - 2, 0.5, 0.5).translate([0, 0, -7])
    lip = (lo - li) - box(-W, W, D / 2 - 30, D, -10, 1)
    for x in (-30, 30):                                   # notches over the magnet bosses
        lip = lip - box(x - 8, x + 8, -D, -D / 2 + 20, -10, 1)
    cap = cap + lip

    # fan grille: concentric rings + 4 spokes
    g_r = FAN / 2 - 3
    grille = cyl_z(0, FAN_Y, CAP_H - WALL - 1, CAP_H + 1, g_r)
    ribs = []
    for r in np.arange(10, g_r, 7):
        ribs.append(cyl_z(0, FAN_Y, CAP_H - WALL - 2, CAP_H + 2, r + 1.0) - cyl_z(0, FAN_Y, CAP_H - WALL - 3, CAP_H + 3, r - 1.0))
    for a in (0, 90):
        ribs.append(box(-g_r, g_r, -1.0, 1.0, CAP_H - WALL - 2, CAP_H + 2).rotate([0, 0, a + 45]).translate([0, FAN_Y, 0]))
    ribs.append(cyl_z(0, FAN_Y, CAP_H - WALL - 2, CAP_H + 2, 9))      # centre hub
    cap = cap - (grille - union(ribs))
    s = FAN_HOLE_SPACING / 2
    for sx in (-1, 1):
        for sy in (-1, 1):
            cap = cap - cyl_z(sx * s, FAN_Y + sy * s, CAP_H - WALL - 1, CAP_H + 1, 2.2)

    # duct collar: wick top slides into this ring, so all air must go THROUGH the wick
    cr = WICK_D / 2 + 1.0
    collar = cyl_z(0, FAN_Y, -12, CAP_H - WALL, cr + 2.2) - cyl_z(0, FAN_Y, -13, CAP_H, cr)
    collar = collar - box(-W, W, -D, D, CAP_H - WALL - 26, CAP_H)        # leave room for the 25 mm fan
    fan_box = box(-FAN / 2 - 2.2, FAN / 2 + 2.2, FAN_Y - FAN / 2 - 2.2, FAN_Y + FAN / 2 + 2.2, CAP_H - WALL - 26, CAP_H - WALL) \
        - box(-FAN / 2 - 0.4, FAN / 2 + 0.4, FAN_Y - FAN / 2 - 0.4, FAN_Y + FAN / 2 + 0.4, CAP_H - WALL - 27, CAP_H)
    # funnel plate from fan box down to collar
    plate = box(-FAN / 2 - 2.2, FAN / 2 + 2.2, FAN_Y - FAN / 2 - 2.2, FAN_Y + FAN / 2 + 2.2,
                CAP_H - WALL - 28, CAP_H - WALL - 26) - cyl_z(0, FAN_Y, CAP_H - WALL - 30, CAP_H, cr)
    cap = cap + ((collar + fan_box + plate) ^ (inner + Manifold.cylinder(30, W).translate([0, 0, -20])))

    # sealed electronics bay at the front (keeps humid air off the ESP32)
    bay_back = -D / 2 + 34
    cap = cap + (box(-W / 2, W / 2, bay_back - 2, bay_back, 0, CAP_H) ^ inner)     # wall
    floor_ = (box(-W / 2, W / 2, -D / 2, bay_back, 0, 2) ^ inner)
    floor_ = floor_ - cyl_z(70, bay_back - 10, -1, 3, 4)                            # cable grommet
    cap = cap + floor_

    # big OLED window on the front face, with a 1 mm chamfer feel (stepped)
    zc = 26
    ow, oh = OLED_WIN
    cap = cap - box(-ow / 2, ow / 2, -D / 2 - 1, -D / 2 + WALL + 1, zc - oh / 2, zc + oh / 2)
    cap = cap - box(-ow / 2 - 1, ow / 2 + 1, -D / 2 - 1, -D / 2 + 0.6, zc - oh / 2 - 1, zc + oh / 2 + 1)
    # ledge behind the window for the module PCB (glue / foam tape)
    cap = cap - box(-32, 32, -D / 2 + WALL - 0.01, -D / 2 + WALL + 1.6, zc - 19, zc + 19)

    # touch pads "-" and "+" on top, front right: thin the wall from inside to ~1 mm
    for i, x in enumerate((W / 2 - 62, W / 2 - 36)):
        y = -D / 2 + 17
        cap = cap - cyl_z(x, y, CAP_H - WALL - 3, CAP_H - 1.0, 9)                    # inside pocket
        cap = cap - box(x - 4, x + 4, y - 0.6, y + 0.6, CAP_H - 0.5, CAP_H + 1)       # "-" mark
        if i == 1:
            cap = cap - box(x - 0.6, x + 0.6, y - 4, y + 4, CAP_H - 0.5, CAP_H + 1)   # "+" mark

    # UV-C LED mount: boss on the underside, outside the wick, pointing at the water
    ux, uy = -W / 2 + 24, D / 2 - 40              # back-left corner, clear of the collar
    boss = cyl_z(ux, uy, CAP_H - WALL - 8, CAP_H - WALL, 13) - cyl_z(ux, uy, CAP_H - WALL - 9, CAP_H - WALL + 0.01, 10.5)
    for a in (0, 180):
        bx, by = ux + 15 * np.cos(np.radians(a)), uy + 15 * np.sin(np.radians(a))
        boss = boss + cyl_z(bx, by, CAP_H - WALL - 8, CAP_H - WALL, 3.5) - cyl_z(bx, by, CAP_H - WALL - 9, CAP_H - WALL, 1.25)
    cap = cap + (boss ^ inner)

    # reed-switch pockets above the body's magnets (glass reed in a 3 x 3 x 16 mm channel)
    for x in (-30, 30):
        post = box(x - 4, x + 4, -D / 2 + WALL, -D / 2 + WALL + 10, 0, 10) ^ inner
        cap = cap + post - box(x - 1.6, x + 1.6, -D / 2 + WALL + 2.4, -D / 2 + WALL + 5.6, -0.01, 16)

    # hinge knuckles (between the body's knuckles)
    hy = D / 2 + 5
    for sx in (-1, 1):
        x0, x1 = sorted((sx * 47.5, sx * 65.5))
        k = cyl_x(x0, x1, hy, 0, 6)
        web = box(x0, x1, D / 2 - 6, hy, 0, 16)
        cap = cap + (Manifold.batch_hull([k, web]) - cyl_x(x0 - 1, x1 + 1, hy, 0, 1.7))

    # DC jack hole at the back (5.5 x 2.1 panel jack, 8 mm hole) — inside the bay side wall
    cap = cap - cyl_x(-W / 2 - 1, -W / 2 + WALL + 1, -D / 2 + 18, 18, 4)
    return cap


# ---------------------------------------------------------------- hygrostat
def node_front():
    depth = ND - 3                       # back plate is 3 mm
    outer = rbox(NW, NH, depth + 10, N_R, N_E, N_E).trim_by_plane([0, 0, -1], -depth)
    shell = outer - rbox(NW - 2 * N_WALL, NH - 2 * N_WALL, depth - N_WALL + 1, N_R - N_WALL,
                         max(N_E - N_WALL, 1), 0.5).translate([0, 0, -1])

    # OLED window (upper part of the face)
    ow, oh = N_OLED_WIN
    oy = 7
    shell = shell - box(-ow / 2, ow / 2, oy - oh / 2, oy + oh / 2, depth - N_WALL - 1, depth + 1)
    shell = shell - box(-19, 19, oy - 17.5, oy + 17.5, depth - N_WALL - 0.01, depth - N_WALL + 0.8)  # PCB ledge

    # sensor chamber at the bottom, walled off from the ESP32's heat
    wall_y = -NH / 2 + 15
    shell = shell + (box(-NW / 2, NW / 2, wall_y - 1, wall_y + 0.6, 0, depth) ^ rbox(NW - 2 * N_WALL + 0.2, NH - 2 * N_WALL + 0.2, depth, N_R - N_WALL, 0.5, 0.5))
    shell = shell - box(-6, 6, wall_y - 2, wall_y + 2, 0, 3)                       # wire notch
    for x in (-12, -4, 4, 12):                                                      # face vents
        shell = shell - box(x - 2.5, x + 2.5, -NH / 2 + 6, -NH / 2 + 7.6, depth - 3, depth + 1)
    for x in np.arange(-20, 21, 6):                                                 # bottom-edge vents
        shell = shell - box(x - 1.2, x + 1.2, -NH / 2 - 1, -NH / 2 + N_WALL + 1, 4, depth - 6)

    # USB-C opening on the right side, lined up with the ESP32-C3 SuperMini
    shell = shell - (box(NW / 2 - N_WALL - 1, NW / 2 + 1, 5 - 4.8, 5 + 4.8, 5, 9.5))
    return shell


def node_back():
    t = 3
    plate = rbox(NW, NH, t + 6, N_R, 0.1, N_E).trim_by_plane([0, 0, -1], -t)
    lip_o = rbox(NW - 2 * N_WALL - 0.4, NH - 2 * N_WALL - 0.4, 3, N_R - N_WALL, 0.3, 0.3).translate([0, 0, t])
    lip_i = rbox(NW - 2 * N_WALL - 3.6, NH - 2 * N_WALL - 3.6, 5, N_R - N_WALL - 1.6, 0.3, 0.3).translate([0, 0, t - 1])
    plate = plate + (lip_o - lip_i)
    # keyhole for a wall screw
    plate = plate - cyl_z(0, 10, -1, t + 1, 4.5) - box(-1.8, 1.8, 10, 18, -1, t + 1) - cyl_z(0, 18, -1, t + 1, 1.8)
    # vents behind the sensor chamber
    for x in np.arange(-15, 16, 6):
        plate = plate - box(x - 1.2, x + 1.2, -NH / 2 + 5, -NH / 2 + 12, -1, t + 1)
    return plate


# ---------------------------------------------------------------- export
def to_trimesh(m):
    mesh = m.to_mesh()
    return trimesh.Trimesh(vertices=np.asarray(mesh.vert_properties)[:, :3], faces=np.asarray(mesh.tri_verts), process=False)


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    out = os.path.join(here, "stl")
    os.makedirs(out, exist_ok=True)
    parts = {
        "hub_body": hub_body(),
        "hub_cap": hub_cap(),
        "node_front": node_front(),
        "node_back": node_back(),
    }
    for name, m in parts.items():
        tm = to_trimesh(m)
        tm.export(os.path.join(out, f"{name}.stl"))
        bb = tm.bounds
        print(f"{name:11s} {bb[1][0]-bb[0][0]:6.1f} x {bb[1][1]-bb[0][1]:6.1f} x {bb[1][2]-bb[0][2]:6.1f} mm"
              f"  watertight={tm.is_watertight}  genus={m.genus()}")
