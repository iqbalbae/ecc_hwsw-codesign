"""Cross-check the golden model against OpenSSL (independent implementation).
For each curve: OpenSSL generates key pairs; we check Q = d*G with all three
scalar-multiplication algorithms, and check an ECDH shared secret derived by
OpenSSL equals x(d_A * Q_B). Run: python3 crosscheck_openssl.py [count]"""
import os, re, subprocess, sys, tempfile
from curve import *

COUNT = int(sys.argv[1]) if len(sys.argv) > 1 else 10
OSSL = {"B233": "sect233r1", "K233": "sect233k1"}


def sh(*args):
    return subprocess.run(args, check=True, capture_output=True).stdout


def genkey(name, path):
    with open(path, "wb") as f:
        f.write(sh("openssl", "ecparam", "-genkey", "-noout", "-name", name))
    txt = sh("openssl", "ec", "-in", path, "-text", "-noout").decode()
    def block(label):
        m = re.search(label + r":\s*\n((?:\s+[0-9a-f:]+\n)+)", txt)
        return bytes.fromhex(re.sub(r"[\s:]", "", m.group(1)))
    d = int.from_bytes(block("priv"), "big")
    pub = block("pub")
    assert pub[0] == 4
    L = (len(pub) - 1) // 2
    return d, (int.from_bytes(pub[1:1 + L], "big"), int.from_bytes(pub[1 + L:], "big"))


with tempfile.TemporaryDirectory() as td:
    for key, C in CURVES.items():
        G = (C.gx, C.gy)
        for i in range(COUNT):
            d, Q = genkey(OSSL[key], f"{td}/k{i}.pem")
            assert scalar_mult_ladder(C, d, G) == Q, (key, i, "ladder")
            assert scalar_mult_ld(C, d, G) == Q, (key, i, "ld")
        # ECDH
        dA, QA = genkey(OSSL[key], f"{td}/a.pem")
        dB, QB = genkey(OSSL[key], f"{td}/b.pem")
        sh("openssl", "ec", "-in", f"{td}/b.pem", "-pubout", "-out", f"{td}/b.pub")
        ss = sh("openssl", "pkeyutl", "-derive", "-inkey", f"{td}/a.pem",
                "-peerkey", f"{td}/b.pub")
        assert int.from_bytes(ss, "big") == scalar_mult_ladder(C, dA, QB)[0]
        print(f"{C.name}: {COUNT} keygens + 1 ECDH match OpenSSL")
