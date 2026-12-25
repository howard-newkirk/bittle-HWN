import sys, time
sys.path.insert(0, ".")
from bittle import Bittle

CANDIDATES = ["kvtL", "kbkL", "kcrL", "kwkL", "ktrL"]
with Bittle() as dog:
    print("Connected on", dog.port)
    for tok in CANDIDATES:
        input(f"Enter to try {tok} ...")
        dog._send("kbalance"); time.sleep(1.5)
        dog._send(tok); time.sleep(2.5)
        dog._send("kbalance"); time.sleep(1.5)
print("Done.")
