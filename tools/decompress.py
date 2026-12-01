"""Port of rumble-racing-re core/chunk/shoc/decompress.go (EA SHOC LZ)."""

def decompress(src, out_size):
    i = 0
    dst = bytearray()
    n = len(src)
    while True:
        if out_size > 0 and len(dst) >= out_size:
            return bytes(dst[:out_size])
        if i >= n:
            return bytes(dst)
        if i + 1 >= n:
            dst += src[i:]
            return bytes(dst)

        b0 = src[i]; b1 = src[i+1]
        control = (b0 << 8) | b1
        i += 2

        if (control & 0x8800) == 0x8800:
            mode = (b0 >> 4) & 7
            if mode == 0:
                count = (control & 0x07FF) | b1
                if i + count > n:
                    count = max(0, n - i)
                if count > 0:
                    dst += src[i:i+count]
                    i += count
            else:
                full = (b0 << 8) | b1
                in_t0 = mode | ((full >> 5) & 0x38)
                val = dst[len(dst) - in_t0] if 0 < in_t0 <= len(dst) else 0
                dst += bytes([val]) * (b1 + 3)
            continue

        length_nib = (b0 >> 4) & 7
        length = length_nib
        if length == 7:
            if i >= n:
                return None, 'unexpected end at extended length'
            length = src[i] + 7
            i += 1
        copy_len = length + 3

        full = (b0 << 8) | b1
        off = (full & 0x0FFF) | b1
        src_start = len(dst) - off
        if src_start < 0:
            return None, f'invalid LZ offset {off} dstlen={len(dst)}'

        reverse = (full & 0x8000) != 0

        if not reverse:
            control_cnt = copy_len
            if (len(dst) & src_start & 1) != 0:
                dst.append(dst[src_start]); src_start += 1
                control_cnt = length + 2
            dst_start = len(dst)
            src_end = src_start + control_cnt
            overlap = src_start < dst_start < src_end
            if ((dst_start | src_start) & 1) == 0:
                if overlap:
                    words = control_cnt // 2
                    rem = control_cnt % 2
                    write_idx = dst_start + control_cnt
                    read_idx = src_start + control_cnt
                    if rem != 0:
                        write_idx -= 1; read_idx -= 1
                        dst.append(dst[read_idx])
                    for _ in range(words):
                        read_idx -= 2
                        dst.append(dst[read_idx]); dst.append(dst[read_idx+1])
                else:
                    words = control_cnt // 2
                    rem = control_cnt % 2
                    for w in range(words):
                        dst.append(dst[src_start + w*2])
                        dst.append(dst[src_start + w*2 + 1])
                    if rem != 0:
                        dst.append(dst[src_start + words*2])
            else:
                if overlap:
                    for k in range(control_cnt - 1, -1, -1):
                        dst.append(dst[src_start + k])
                else:
                    for k in range(control_cnt):
                        dst.append(dst[src_start + k])
        else:
            p = src_start + 2
            remain = copy_len
            while remain >= 8:
                if p < 0 or p >= len(dst):
                    return None, f'reverse read OOB p={p} dstlen={len(dst)}'
                seq = [dst[p]]
                for neg in range(1, 8):
                    idx = p - neg
                    if idx < 0 or idx >= len(dst):
                        return None, f'reverse read OOB idx={idx}'
                    seq.append(dst[idx])
                dst += bytes(seq)
                p -= 8; remain -= 8
            while remain > 0:
                if p < 0 or p >= len(dst):
                    return None, f'reverse remainder OOB p={p}'
                dst.append(dst[p]); p -= 1; remain -= 1
