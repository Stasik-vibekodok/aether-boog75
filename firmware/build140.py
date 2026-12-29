"""Offline R140 builder. Python 3.9+. No USB or network access."""
from pathlib import Path
import hashlib
import re
import sys

SOURCE = "608035a72d096a8d2b9d2695280ad1aa81b37748427fa3952571772b510c8c18"
TARGET = "a04883e3c2c4bf8a7ce3dfd9d2b81f65e7a5ab109892efbfad893a39a267e463"


def build(raw, new):
    out, base = [], 0
    for line in raw.decode('ascii').splitlines(keepends=True):
        m = re.match(r':([0-9A-Fa-f]+)', line)
        rec = bytearray.fromhex(m[1])
        at = rec[1] << 8 | rec[2]
        if rec[3] == 4: base = int.from_bytes(rec[4:6], 'big') << 16
        if rec[3] == 0:
            for i in range(rec[0]): rec[4 + i] = new.get(base + at + i, rec[4 + i])
            rec[-1] = -sum(rec[:-1]) & 255
        out.append(':' + rec.hex().upper() + line[m.end():])
    return ''.join(out).encode('ascii')


def main(source):
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE:
        raise ValueError("Wrong file. Choose the original MCU1 V30 HEX from the manufacturer.")
    patch = {}
    for line in Path(__file__).with_name("changes140.txt").read_text("ascii").splitlines():
        address, data = line.split()
        for offset, value in enumerate(bytes.fromhex(data)):
            at = int(address, 16) + offset
            if not 0x4000 <= at < 0xe800 or at in patch:
                raise ValueError("Overlapping or out-of-range R140 patch.")
            patch[at] = value
    result = build(raw, patch)
    if len(patch) != 6447 or hashlib.sha256(result).hexdigest() != TARGET:
        raise ValueError("R140 verification failed. Check changes140.txt and the builder version.")
    target = source.with_name("BOOG75-MCU1-R140.hex")
    with target.open("xb") as stream:
        stream.write(result)
    print("Verified", TARGET, target.resolve(), sep="\n")
    print("Read Firmware risk in README before proceeding. Nothing has been flashed.")


if __name__ == "__main__":
    try:
        filename = sys.argv[1] if len(sys.argv) == 2 else input("Path to original MCU1 V30 HEX: ").strip().strip('"')
        main(Path(filename))
    except FileExistsError:
        sys.exit("Output file already exists. Use a separate folder.")
    except (OSError, ValueError, EOFError) as error:
        sys.exit(str(error))
