"""First real mod: MOVE A POWERUP on So Refined (BL1).

Reads the actor list, finds every actor, picks one near the race path,
and produces a byte patch that changes only its X/Y/Z floats.
"""
import sys, json, struct, math
sys.path.insert(0, 'tools')
from cnet import parse

def plan(trk_dir, locate_json, net):
    idx = json.load(open(f'{trk_dir}/_index.json'))
    loc = {r['index']: r for r in json.load(open(locate_json)) if r['asset'] == 'Cact'}
    nets = parse(net)
    nodes = nets['nodes']
    rows = []
    for r in idx:
        if r['asset'] != 'Cact': continue
        l = loc.get(r['index'])
        if not l or not l['raw'] or len(l['parts']) != 1: continue
        buf = open(f"{trk_dir}/{r['name']}.bin", 'rb').read()
        x, y, z = struct.unpack_from('<fff', buf, 0x10)
        typ = struct.unpack_from('<I', buf, 0x0c)[0]
        dmin = min(math.dist((x, z), (n['x'], n['z'])) for n in nodes)
        rows.append(dict(name=r['name'], index=r['index'], x=x, y=y, z=z,
                         type=typ, dist_to_path=dmin, fileOff=l['parts'][0][0]))
    rows.sort(key=lambda r: r['dist_to_path'])
    return rows

if __name__ == '__main__':
    rows = plan('02_derived/BL1', '02_derived/BL1_locate.json', '02_derived/BL1/Cnet_1.bin')
    print(f'{len(rows)} patchable actors, sorted by distance to race path:')
    for r in rows[:15]:
        print(f"  {r['name']:<12} type={r['type']:<4} "
              f"({r['x']:7.2f},{r['y']:5.2f},{r['z']:7.2f})  "
              f"path-dist={r['dist_to_path']:6.2f}  fileOff=0x{r['fileOff']:x}")
    json.dump(rows, open('02_derived/BL1_actors.json', 'w'), indent=1)
