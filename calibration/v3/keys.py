"""V3 wire mapping, with a 16-component live encoding and a discrete GPU index."""

GROUPS = (0, 1, 2, 4, 8, 16, *(i for i in range(32) if i.bit_count() > 1))


def wire(a):
    if not 0 <= a < 96:
        raise ValueError(a)
    return a % 3 | (GROUPS[a // 3] << 4)


def buttons(a):
    m = wire(a)
    return [m & 3, 0] + [(m >> k) & 1 for k in range(4, 18)]


def combine(*actions):
    horizontal = 0
    bits = 0
    for a in actions:
        m = wire(a)
        if horizontal and m & 3 and horizontal != m & 3:
            raise ValueError("opposed")
        horizontal = horizontal or m & 3
        bits |= m >> 4
    return GROUPS.index(bits) * 3 + horizontal
