"""Read the real program headers so file<->vaddr mapping is not guessed.

Everything so far has assumed `file_offset = vaddr - 0x00100000`. That is only
true if the single loadable segment has p_vaddr == 0x00100000 and p_offset == 0.
If it does not, every "vaddr" quoted from a hex dump is wrong by a constant, and
disassembly at a "file offset" lands in the middle of another instruction --
which shows up as runs of implausible opcodes (`0xc4400000`, `0x70002628`).

This prints the headers and then *validates* the mapping by disassembling a
handful of instructions at the ELF entry point, which for PS2-ELF is always a
real `lui/addiu/jal` prologue rather than noise.

Usage:
    python tools/elf_map.py
"""
import os
import struct
import sys

sys.path.insert(0, 'tools')
import inspect_da4 as m

PT_LOAD = 1
ET_EXEC = 2
EM_MIPS = 8

MN = {0x00: 'SPECIAL', 0x01: 'REGIMM', 0x02: 'j', 0x03: 'jal', 0x04: 'beq',
      0x05: 'bne', 0x06: 'blez', 0x07: 'bgtz', 0x08: 'addi', 0x09: 'addiu',
      0x0A: 'slti', 0x0B: 'sltiu', 0x0C: 'andi', 0x0D: 'ori', 0x0E: 'xori',
      0x0F: 'lui', 0x10: 'cop0', 0x11: 'cop1', 0x12: 'cop2', 0x13: 'cop3',
      0x14: 'beql', 0x15: 'bnel', 0x18: 'daddi', 0x19: 'daddiu',
      0x20: 'lb', 0x21: 'lh', 0x22: 'lwl', 0x23: 'lw', 0x24: 'lbu',
      0x25: 'lhu', 0x26: 'lwr', 0x27: 'lwu', 0x28: 'sb', 0x29: 'sh',
      0x2A: 'swl', 0x2B: 'sw', 0x2C: 'sdl', 0x2D: 'sdr', 0x2E: 'swr',
      0x2F: 'cache', 0x30: 'll', 0x31: 'lwc1', 0x32: 'lwc2', 0x33: 'pref',
      0x35: 'ldc1', 0x36: 'ldc2', 0x37: 'ld', 0x38: 'sc', 0x39: 'swc1',
      0x3A: 'swc2', 0x3D: 'sdc1', 0x3E: 'sdc2', 0x3F: 'sd'}

SPECIAL = {0x00: 'sll', 0x02: 'srl', 0x03: 'sra', 0x04: 'sllv', 0x06: 'srlv',
           0x08: 'jr', 0x09: 'jalr', 0x0C: 'syscall', 0x0D: 'break',
           0x10: 'mfhi', 0x11: 'mthi', 0x12: 'mflo', 0x13: 'mtlo',
           0x18: 'mult', 0x19: 'multu', 0x1A: 'div', 0x1B: 'divu',
           0x20: 'add', 0x21: 'addu', 0x22: 'sub', 0x23: 'subu',
           0x24: 'and', 0x25: 'or', 0x26: 'xor', 0x27: 'nor',
           0x2A: 'slt', 0x2B: 'sltu'}


def insn(w):
    op = w >> 26
    rs, rt = (w >> 21) & 31, (w >> 16) & 31
    imm = w & 0xFFFF
    simm = imm - 0x10000 if imm & 0x8000 else imm
    rd, sa = (w >> 11) & 31, (w >> 6) & 31
    name = MN.get(op, '??')
    if op == 0:
        f = w & 0x3F
        nm = SPECIAL.get(f, '??')
        if f in (0x00, 0x02, 0x03):
            return '%s $%d, $%d, %d' % (nm, rd, rt, sa)
        if f in (0x21, 0x23, 0x2A, 0x2B, 0x24, 0x25, 0x26):
            return '%s $%d, $%d, $%d' % (nm, rd, rs, rt)
        return '%s $%d' % (nm, rs)
    if op == 0x0F:
        return 'lui $%d, 0x%04x' % (rt, imm)
    if op in (0x02, 0x03):
        tgt = (w & 0x03FFFFFF) << 2
        return '%s 0x%08x' % (name, tgt)
    if name in ('addiu', 'addi', 'slti', 'sltiu', 'andi', 'ori', 'xori',
                'lb', 'lh', 'lbu', 'lhu', 'lw', 'lwl', 'lwr', 'sb', 'sh',
                'sw', 'swl', 'swr', 'lwc1', 'swc1', 'ldc1', 'sdc1', 'pref'):
        return '%-6s $%d, %d($%d)' % (name, rt, simm, rs)
    return '%s 0x%08x' % (name, w)


def parse(elf):
    if elf[:4] != b'\x7fELF':
        raise SystemExit('not an ELF')
    e_type = struct.unpack_from('<H', elf, 16)[0]
    e_machine = struct.unpack_from('<H', elf, 18)[0]
    e_entry = struct.unpack_from('<I', elf, 24)[0]
    e_phoff = struct.unpack_from('<I', elf, 28)[0]
    e_shoff = struct.unpack_from('<I', elf, 32)[0]
    e_phentsize = struct.unpack_from('<H', elf, 42)[0]
    e_phnum = struct.unpack_from('<H', elf, 44)[0]
    e_shentsize = struct.unpack_from('<H', elf, 46)[0]
    e_shnum = struct.unpack_from('<H', elf, 48)[0]

    print('ELF: type %d (2=EXEC)  machine %d (8=MIPS)  entry 0x%08x'
          % (e_type, e_machine, e_entry))
    print('     phoff 0x%06x  phnum %d  phentsize %d'
          % (e_phoff, e_phnum, e_phentsize))
    print('     shoff 0x%06x  shnum %d  shentsize %d'
          % (e_shoff, e_shnum, e_shentsize))

    print('\n== program headers ==')
    loads = []
    for i in range(e_phnum):
        o = e_phoff + i * e_phentsize
        p_type, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_flags, p_align = \
            struct.unpack_from('<8I', elf, o)
        print('  [%d] type %-2d off 0x%06x vaddr 0x%08x filesz 0x%06x '
              'memsz 0x%06x flags %d' % (i, p_type, p_offset, p_vaddr,
                                         p_filesz, p_memsz, p_flags))
        if p_type == PT_LOAD:
            loads.append((p_offset, p_vaddr, p_filesz, p_memsz))
    return e_entry, loads


def f2v(loads, foff):
    for p_offset, p_vaddr, p_filesz, _ in loads:
        if p_offset <= foff < p_offset + p_filesz:
            return p_vaddr + (foff - p_offset)
    return None


def v2f(loads, vaddr):
    for p_offset, p_vaddr, p_filesz, _ in loads:
        if p_vaddr <= vaddr < p_vaddr + p_filesz:
            return p_offset + (vaddr - p_vaddr)
    return None


def main():
    elf = m.elf_from(m.MASTER)
    entry, loads = parse(elf)

    print('\n== mapping check at entry 0x%08x ==' % entry)
    f = v2f(loads, entry)
    print('  entry -> file offset 0x%06x' % (f if f is not None else -1))
    if f is not None:
        for k in range(10):
            o = f + k * 4
            w = struct.unpack_from('<I', elf, o)[0]
            print('    0x%06x  0x%08x  %s' % (o, w, insn(w)))

    print('\n== the two regions that matter ==')
    for label, v in (('track-name blob', 0x001EC64C),
                     ('6-pointer table', 0x001F10A0),
                     ('0x0f0600 "table"', 0x001F0600 + 0),
                     ('ELF vaddr of file 0x0f0600', None)):
        if v is None:
            v = f2v(loads, 0x0f0600)
            label += ' -> vaddr 0x%08x' % v if v else ' unmapped'
        foff = v2f(loads, v)
        print('  %-28s vaddr 0x%08x  file 0x%06x  %s'
              % (label, v, foff if foff is not None else -1,
                 repr(elf[foff:foff + 24]) if foff is not None else ''))


if __name__ == '__main__':
    main()
