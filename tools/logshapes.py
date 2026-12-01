"""Dump the raw CDVD-related lines from the last PCSX2 run.

PCSX2's verbose CDVD logging has several shapes; this prints them verbatim so
the reader in reads.py can be matched to reality instead of guessed.
"""
import re
import sys

LOG = r'C:\Users\renoa\OneDrive\Dokumen\PCSX2\logs\emulog.txt'

text = open(LOG, 'r', errors='replace').read()
lines = text.splitlines()
print('total lines %d' % len(lines))

pats = ['cdvd', 'iso', 'read', 'sector', 'lba', 'seek']
hits = [l for l in lines if any(p in l.lower() for p in pats)]
print('candidate lines %d' % len(hits))

# Show the distinct shapes: replace all digits with N so identical formats collapse.
shape = {}
for l in hits:
    s = re.sub(r'\d+', 'N', l)
    s = re.sub(r'0x[0-9a-fA-F]+', 'X', s)
    shape.setdefault(s, []).append(l)
for s, group in sorted(shape.items(), key=lambda kv: -len(kv[1]))[:25]:
    print('%5d  %s' % (len(group), s[:150]))
    print('       e.g. %s' % group[0][:150])
