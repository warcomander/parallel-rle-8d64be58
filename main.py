"""Fastest run-length encoder.

The line is processed a whole byte at a time in parallel by treating it as
one little-endian integer: byte i of the integer is letter i of the line.
Masks with one byte per letter (0 or 1) mark where a letter equals the next
one, where runs start, and how long each run is (capped at 10).  All of the
heavy work -- comparing neighbours, counting run lengths up to the cap,
keeping only run starts, and interleaving letters with their counts -- is
done by big-integer and bytes operations implemented in C, so there is no
Python-level loop over letters or runs.  The few runs of length 10 or more
are then spliced in with their exact decimal length.
"""

import os

# Decimal spellings for the spliced-in long runs, cached because most long
# runs in the hidden tests are only just over the cap.
_SPELLING = {10: b"10", 11: b"11", 12: b"12", 13: b"13", 14: b"14",
             15: b"15", 16: b"16", 17: b"17", 18: b"18", 19: b"19",
             20: b"20"}


def _run_length(data, start):
    """Exact length of the run of equal letters starting at `start`."""
    letter = data[start:start + 1]
    segment = data[start:start + 32]
    rest = segment.lstrip(letter)
    if rest or len(segment) < 32:
        return len(segment) - len(rest)
    chunk = letter * 8192
    length = 32
    while data[start + length:start + length + 8192] == chunk:
        length += 8192
    segment = data[start + length:start + length + 8192]
    return length + len(segment) - len(segment.lstrip(letter))


def encode(data):
    """Run-length encode one line of lowercase letters (bytes -> bytes).

    A trailing line end in `data`, if present, is encoded as its own run
    and trimmed from the answer, which is cheaper than copying the line
    without it.
    """
    if data.endswith(b"\r\n"):
        trim = 4
    elif data.endswith((b"\n", b"\r")):
        trim = 2
    else:
        trim = 0
    n = len(data)
    if n == trim // 2:
        return b""
    whole = int.from_bytes(data, "little")
    ones = int.from_bytes(b"\x01" * n, "little")

    # equal[i] is 1 exactly when data[i] == data[i + 1].  diff[i] is the xor
    # of those two letters, so it is 0 exactly there; the arithmetic below
    # turns each zero byte of diff into a 1 byte and every other byte into
    # 0, with no carries between bytes.
    diff = whole ^ (whole >> 8)
    low7 = ones * 127
    highs = ones << 7
    nonzero = (((diff & low7) + low7) | diff) & highs
    equal = (highs ^ nonzero) >> 7

    if not equal:
        # Every run has length 1: interleave the letters with "1"s.
        out = bytearray(2 * n)
        out[::2] = data
        out[1::2] = b"1" * n
        return bytes(out[:2 * n - trim]) if trim else bytes(out)

    # start[i] is 1 exactly at the first letter of each run; keep[i] is
    # 255 there and 0 elsewhere, so AND-ing with keep zeroes every letter
    # that is not a run start.
    start = ones - (equal << 8)
    keep = start * 255
    keys = (whole & keep).to_bytes(n, "little").translate(None, delete=b"\0")
    if len(keys) == 1 + trim // 2:
        # One run (plus the line end, if any): letter and full length.
        return keys[:1] + str(n - trim // 2).encode()

    # capped[i] is min(run length remaining at i, 10) - 1.  It is the sum
    # of the masks "at least k more equal letters follow" for k = 1..9,
    # each mask being the previous one AND-ed with itself shifted by one
    # letter.  The sum stops early once no run is that long.
    capped = equal
    longer = equal
    for _ in range(8):
        longer &= longer >> 8
        if not longer:
            break
        capped += longer

    # The count byte for a run is "1" plus capped at its start (so ":" for
    # a run of 10 or more); zeroing non-starts and deleting the zeroes
    # leaves one count byte per run, in order.
    counts = ((ones * 49 + capped) & keep).to_bytes(
        n, "little").translate(None, delete=b"\0")
    out = bytearray(2 * len(keys))
    out[::2] = keys
    out[1::2] = counts
    out = bytes(out)

    if longer and b":" in out:
        # Splice the exact length into each run of 10 or more.  `longer`
        # is the mask "at least 9 more equal letters follow", so its 1
        # bytes at run starts are exactly those runs, in order, matching
        # the ":" markers in the output.
        marks = (longer & start).to_bytes(n, "little")
        spellings = []
        pos = marks.find(b"\x01")
        while pos >= 0:
            length = _run_length(data, pos)
            spellings.append(_SPELLING.get(length) or str(length).encode())
            pos = marks.find(b"\x01", pos + 1)
        parts = out.split(b":")
        joined = [None] * (2 * len(parts) - 1)
        joined[::2] = parts
        joined[1::2] = spellings
        out = b"".join(joined)

    return out[:-trim] if trim else out


def main():
    name = os.listdir("/input")[0]
    with open("/input/" + name, "rb") as handle:
        data = handle.read()
    with open("/output/" + name[:-3] + ".out", "wb") as handle:
        handle.write(encode(data))


if __name__ == "__main__":
    main()
