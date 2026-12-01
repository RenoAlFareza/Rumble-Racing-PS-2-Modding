"""Can a re-compressed resource fit back in place?

Each resource's data is the run of consecutive SHOC chunks starting at its SHDR.
Overwriting in place is only allowed if the new compressed bytes fit inside the
SAME chunk span (same number of chunks, each with its own 20-byte header).
"""
import sys, struct, json
sys.path.insert(0, 'tools')
from resources import TrackFile
from decompress import decompress
from compress import compress

def resource_spans(tf):
    """[(shdr, [chunk...])] -- the exact chunk run backing each resource.

    FILL chunks sit between stream pieces at 0x6000 block boundaries, so they
    must be skipped without contributing data (and without ending the run).
    """
    chunks = tf.chunks
    out = []
    for shdr in tf.shdrs:
        want = shdr.meta['totalDataSize']
        run = []
        got = 0
        i = shdr.index + 1
        while i < len(chunks) and got < want:
            c = chunks[i]
            if c.tag == 'FILL':
                i += 1
                continue
            if c.sub not in ('SDAT', 'Rdat'):
                break
            run.append(c)
            got += (len(c.payload) - 12 if c.sub == 'SDAT'
                    else c.meta['outBufferSize'])
            i += 1
        out.append((shdr, run, got, want))
    return out

def main(trk):
    tf = TrackFile(trk)
    spans = resource_spans(tf)
    print(f'{len(spans)} resources')
    bad = [s for s in spans if s[2] != s[3]]
    print(f'  size mismatches: {len(bad)}')
    rows = []
    for shdr, run, got, want in spans:
        if not run or all(c.sub == 'SDAT' for c in run):
            continue
        data = b''.join(decompress(c.payload[12:][4:], c.meta['outBufferSize'])
                        if c.sub == 'Rdat' else c.payload[12:] for c in run)
        orig_comp = sum(len(c.payload) - 12 for c in run)
        mine = compress(data, 3)
        # a rewritten resource keeps the same chunk count, so its budget is the
        # original compressed byte count inside those chunks
        mine_total = len(mine) + 4 * len(run)   # 4-byte outBufferSize per chunk
        budget = orig_comp
        rows.append(dict(asset=shdr.meta['asset'], index=shdr.meta['assetIndex'],
                         raw=len(data), nchunks=len(run), budget=budget,
                         mine=mine_total, ratio=mine_total / max(budget, 1)))
    rows.sort(key=lambda r: -r['ratio'])
    fit = sum(1 for r in rows if r['ratio'] <= 1.0)
    print(f'{len(rows)} LZ resources, {fit} fit in place at level 3')
    print(f"{'asset':<6}{'idx':<5}{'raw':>10}{'chunks':>7}{'budget':>10}{'mine':>11}{'ratio':>7}")
    for r in rows[:20]:
        print(f"{r['asset']:<6}{r['index']:<5}{r['raw']:>10,}{r['nchunks']:>7}"
              f"{r['budget']:>10,}{r['mine']:>11,}{r['ratio']:>7.2f}")
    json.dump(rows, open('02_derived/BL1_slack.json', 'w'), indent=1)

if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else '02_derived/raw/DATA/LOCBL/BL1.TRK')
