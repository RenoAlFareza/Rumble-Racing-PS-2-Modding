"""Ground height lookup: ray-cast straight down onto the GrPi collision mesh."""
import struct, sys
sys.path.insert(0, 'tools')
from grpi import load as load_grpi, quads_to_tris

class Ground:
    def __init__(self, gmd_path):
        vs, recs, gp = load_grpi(gmd_path)
        self.vs = vs
        self.tris = quads_to_tris(recs, len(vs))
        # bucket by cell for speed
        self.cell = 8.0
        self.grid = {}
        for t in self.tris:
            pts = [vs[i] for i in t]
            x0 = min(p[0] for p in pts); x1 = max(p[0] for p in pts)
            z0 = min(p[2] for p in pts); z1 = max(p[2] for p in pts)
            for gx in range(int(x0//self.cell), int(x1//self.cell)+1):
                for gz in range(int(z0//self.cell), int(z1//self.cell)+1):
                    self.grid.setdefault((gx, gz), []).append(t)

    def height(self, x, z):
        """Return the highest surface Y at (x,z), or None."""
        best = None
        for t in self.grid.get((int(x//self.cell), int(z//self.cell)), []):
            a, b, c = (self.vs[i] for i in t)
            d = (b[2]-c[2])*(a[0]-c[0]) + (c[0]-b[0])*(a[2]-c[2])
            if abs(d) < 1e-9: continue
            l1 = ((b[2]-c[2])*(x-c[0]) + (c[0]-b[0])*(z-c[2])) / d
            l2 = ((c[2]-a[2])*(x-c[0]) + (a[0]-c[0])*(z-c[2])) / d
            l3 = 1.0 - l1 - l2
            if l1 < -1e-6 or l2 < -1e-6 or l3 < -1e-6: continue
            y = l1*a[1] + l2*b[1] + l3*c[1]
            if best is None or y > best: best = y
        return best

if __name__ == '__main__':
    g = Ground(sys.argv[1])
    import json
    actors = json.load(open(sys.argv[2]))
    print(f'{len(g.tris)} collision triangles indexed into {len(g.grid)} cells')
    ok = miss = 0
    for a in actors[:400]:
        h = g.height(a['x'], a['z'])
        if h is None: miss += 1
        else:
            ok += 1
            if abs(h - a['y']) > 1.5:
                pass
    print(f'actors with ground beneath: {ok}, no ground: {miss}')
    # accuracy: compare actor Y to computed ground Y
    diffs = []
    for a in actors:
        h = g.height(a['x'], a['z'])
        if h is not None: diffs.append(abs(h - a['y']))
    diffs.sort()
    if diffs:
        print(f'|groundY - actorY| median={diffs[len(diffs)//2]:.3f} '
              f'p90={diffs[int(len(diffs)*0.9)]:.3f} max={diffs[-1]:.2f}')
