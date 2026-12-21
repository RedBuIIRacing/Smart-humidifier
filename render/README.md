# Renders

`out/` has the 10 renders. To regenerate after changing the CAD:

```sh
gcc -O2 -o zr2 zr2.c -lm
cd ../cad && python3 make_v2.py && cd ../render
python3 make_renders.py
```

Needs the DejaVu fonts at `/usr/share/fonts/truetype/dejavu/` (Debian/Ubuntu: `fonts-dejavu-core`).

`zr2.c` is a tiny software renderer (z-buffer, clip planes, edge lines). `render.py` is an older helper kept for quick one-off views.
