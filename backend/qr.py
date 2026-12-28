"""Pure-Python QR Code SVG generator (Versions 1-10, Byte mode, Error Correction M).

Generates scannable QR codes entirely on the server with zero external dependencies
so sensitive secrets (such as otpauth:// TOTP URIs) never leave the host.
"""

from __future__ import annotations

# Reed-Solomon GF(256) with primitive polynomial 0x11D
_EXP = [0] * 512
_LOG = [0] * 256
_x = 1
for _i in range(255):
    _EXP[_i] = _x
    _LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _rs_gen_poly(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        nxt = [0] * (len(poly) + 1)
        root = _EXP[i]
        for j, coeff in enumerate(poly):
            nxt[j] ^= coeff
            nxt[j + 1] ^= _gf_mul(coeff, root)
        poly = nxt
    return poly


def _rs_remainder(data: list[int], ec_len: int) -> list[int]:
    gen = _rs_gen_poly(ec_len)
    rem = [0] * ec_len
    for byte in data:
        factor = byte ^ rem[0]
        rem = rem[1:] + [0]
        for j in range(ec_len):
            rem[j] ^= _gf_mul(gen[j + 1], factor)
    return rem


# (data_codewords, ec_per_block, group1_blocks, group1_data, group2_blocks, group2_data, align_centers)
_VERSION_SPECS_M: dict[int, tuple[int, int, int, int, int, int, list[int]]] = {
    1: (16, 10, 1, 16, 0, 0, []),
    2: (28, 16, 1, 28, 0, 0, [6, 18]),
    3: (44, 26, 1, 44, 0, 0, [6, 22]),
    4: (64, 18, 2, 32, 0, 0, [6, 26]),
    5: (86, 24, 2, 43, 0, 0, [6, 30]),
    6: (108, 16, 4, 27, 0, 0, [6, 34]),
    7: (124, 18, 4, 31, 0, 0, [6, 22, 38]),
    8: (154, 22, 2, 38, 2, 39, [6, 24, 42]),
    9: (182, 22, 3, 36, 2, 37, [6, 26, 46]),
    10: (216, 26, 4, 43, 1, 44, [6, 28, 50]),
}

_VERSION_INFO_BITS: dict[int, int] = {
    7: 0x07C94,
    8: 0x085BC,
    9: 0x09A99,
    10: 0x0A4D3,
}


def _select_version(byte_len: int) -> int:
    for ver in range(1, 11):
        cap = _VERSION_SPECS_M[ver][0]
        header_bits = 4 + (8 if ver <= 9 else 16)
        usable_bytes = (cap * 8 - header_bits) // 8
        if byte_len <= usable_bytes:
            return ver
    raise ValueError("QR payload too large (max ~213 bytes)")


def _encode_codewords(payload: bytes, ver: int) -> list[int]:
    total_data, ec_len, g1_cnt, g1_data, g2_cnt, g2_data, _ = _VERSION_SPECS_M[ver]
    bits: list[int] = []

    def push(val: int, nbits: int) -> None:
        for i in range(nbits - 1, -1, -1):
            bits.append((val >> i) & 1)

    push(0b0100, 4)  # Byte mode
    push(len(payload), 8 if ver <= 9 else 16)
    for b in payload:
        push(b, 8)
    # Terminator
    max_bits = total_data * 8
    for _ in range(min(4, max_bits - len(bits))):
        bits.append(0)
    while len(bits) % 8 != 0:
        bits.append(0)

    data = [int("".join(str(x) for x in bits[i : i + 8]), 2) for i in range(0, len(bits), 8)]
    pad = (0xEC, 0x11)
    idx = 0
    while len(data) < total_data:
        data.append(pad[idx % 2])
        idx += 1

    # Split into blocks and compute RS ECC
    blocks: list[list[int]] = []
    ec_blocks: list[list[int]] = []
    pos = 0
    for _ in range(g1_cnt):
        blk = data[pos : pos + g1_data]
        blocks.append(blk)
        ec_blocks.append(_rs_remainder(blk, ec_len))
        pos += g1_data
    for _ in range(g2_cnt):
        blk = data[pos : pos + g2_data]
        blocks.append(blk)
        ec_blocks.append(_rs_remainder(blk, ec_len))
        pos += g2_data

    # Interleave data then EC codewords
    out: list[int] = []
    max_data_len = max(len(b) for b in blocks)
    for i in range(max_data_len):
        for blk in blocks:
            if i < len(blk):
                out.append(blk[i])
    for i in range(ec_len):
        for ecb in ec_blocks:
            out.append(ecb[i])
    return out


def _format_bits_ec_m(mask_id: int) -> int:
    data = (0b00 << 3) | mask_id  # EC level M = 00
    v = data << 10
    gen = 0x537
    for i in range(14, 9, -1):
        if v & (1 << i):
            v ^= gen << (i - 10)
    return ((data << 10) | v) ^ 0x5412


def _build_matrix(payload: bytes, mask_id: int = 0) -> list[list[int]]:
    ver = _select_version(len(payload))
    size = 17 + 4 * ver
    grid: list[list[int | None]] = [[None] * size for _ in range(size)]
    reserved: list[list[bool]] = [[False] * size for _ in range(size)]

    def set_mod(r: int, c: int, val: int, lock: bool = True) -> None:
        if 0 <= r < size and 0 <= c < size:
            grid[r][c] = val
            if lock:
                reserved[r][c] = True

    def draw_finder(r0: int, c0: int) -> None:
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = r0 + dr, c0 + dc
                if not (0 <= r < size and 0 <= c < size):
                    continue
                if 0 <= dr <= 6 and 0 <= dc <= 6:
                    dark = dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4)
                    set_mod(r, c, 1 if dark else 0)
                else:
                    set_mod(r, c, 0)

    def draw_align(cr: int, cc: int) -> None:
        for dr in range(-2, 3):
            for dc in range(-2, 3):
                dark = max(abs(dr), abs(dc)) in (0, 2)
                set_mod(cr + dr, cc + dc, 1 if dark else 0)

    draw_finder(0, 0)
    draw_finder(0, size - 7)
    draw_finder(size - 7, 0)

    centers = _VERSION_SPECS_M[ver][6]
    for cr in centers:
        for cc in centers:
            if (cr == 6 and cc == 6) or (cr == 6 and cc == size - 7) or (cr == size - 7 and cc == 6):
                continue
            draw_align(cr, cc)

    # Timing patterns
    for i in range(8, size - 8):
        val = 1 if i % 2 == 0 else 0
        if not reserved[6][i]:
            set_mod(6, i, val)
        if not reserved[i][6]:
            set_mod(i, 6, val)

    # Dark module
    set_mod(4 * ver + 9, 8, 1)

    # Reserve format info cells
    for i in range(9):
        if i != 6:
            reserved[8][i] = True
            reserved[i][8] = True
    for i in range(8):
        reserved[8][size - 1 - i] = True
    for i in range(7):
        reserved[size - 1 - i][8] = True

    # Version info for V7+
    if ver in _VERSION_INFO_BITS:
        vbits = _VERSION_INFO_BITS[ver]
        for i in range(18):
            bit = (vbits >> i) & 1
            r = i // 3
            c = size - 11 + (i % 3)
            set_mod(r, c, bit)
            set_mod(c, r, bit)

    # Place data bits in zig-zag columns
    codewords = _encode_codewords(payload, ver)
    bit_stream: list[int] = []
    for cw in codewords:
        for i in range(7, -1, -1):
            bit_stream.append((cw >> i) & 1)

    bidx = 0
    upward = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if not reserved[r][c]:
                    raw_bit = bit_stream[bidx] if bidx < len(bit_stream) else 0
                    bidx += 1
                    # Apply selected mask
                    if mask_id == 0:
                        inv = (r + c) % 2 == 0
                    elif mask_id == 1:
                        inv = r % 2 == 0
                    elif mask_id == 2:
                        inv = c % 3 == 0
                    elif mask_id == 3:
                        inv = (r + c) % 3 == 0
                    else:
                        inv = ((r // 2) + (c // 3)) % 2 == 0
                    grid[r][c] = raw_bit ^ (1 if inv else 0)
        upward = not upward
        col -= 2

    # Write format info bits (EC level M)
    fb = _format_bits_ec_m(mask_id)
    for i in range(6):
        grid[8][i] = (fb >> (14 - i)) & 1
    grid[8][7] = (fb >> 8) & 1
    grid[8][8] = (fb >> 7) & 1
    grid[7][8] = (fb >> 6) & 1
    for i in range(6):
        grid[5 - i][8] = (fb >> (5 - i)) & 1

    for i in range(7):
        grid[size - 1 - i][8] = (fb >> (14 - i)) & 1
    for i in range(8):
        grid[8][size - 8 + i] = (fb >> (7 - i)) & 1

    return [[int(cell or 0) for cell in row] for row in grid]


def _penalty(mat: list[list[int]]) -> int:
    n = len(mat)
    score = 0
    for r in range(n):
        run = 1
        for c in range(1, n):
            if mat[r][c] == mat[r][c - 1]:
                run += 1
            else:
                if run >= 5:
                    score += run - 2
                run = 1
        if run >= 5:
            score += run - 2
    for c in range(n):
        run = 1
        for r in range(1, n):
            if mat[r][c] == mat[r - 1][c]:
                run += 1
            else:
                if run >= 5:
                    score += run - 2
                run = 1
        if run >= 5:
            score += run - 2
    for r in range(n - 1):
        for c in range(n - 1):
            s = mat[r][c] + mat[r][c + 1] + mat[r + 1][c] + mat[r + 1][c + 1]
            if s in (0, 4):
                score += 3
    return score


def render_qr_svg(data: str, quiet: int = 3, module_px: int = 4) -> str:
    """Return an inline crisp SVG QR code string for `data`."""
    payload = data.encode("utf-8")
    best_mat = None
    best_score = 10**9
    for mid in range(5):
        cand = _build_matrix(payload, mid)
        sc = _penalty(cand)
        if sc < best_score:
            best_score = sc
            best_mat = cand
    assert best_mat is not None
    n = len(best_mat)
    dim = (n + quiet * 2) * module_px
    paths: list[str] = []
    for r in range(n):
        for c in range(n):
            if best_mat[r][c]:
                x = (c + quiet) * module_px
                y = (r + quiet) * module_px
                paths.append(f"M{x},{y}h{module_px}v{module_px}h-{module_px}z")
    d_attr = "".join(paths)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {dim} {dim}" '
        f'width="184" height="184" role="img" aria-label="QR Code">'
        f'<rect width="{dim}" height="{dim}" fill="#ffffff"/>'
        f'<path d="{d_attr}" fill="#0f172a"/></svg>'
    )
