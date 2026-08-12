import os
import sys
p = os.path.join("your-submission", "model", "deepcare-llm.gguf")
if not os.path.exists(p):
    print("MISSING")
    sys.exit(0)
s = os.path.getsize(p)
print(f"SIZE:{s}")
print(f"SIZE_MB:{round(s/1024/1024,2)}")
with open(p, "rb") as f:
    h = f.read(64)
print("HEAD_HEX:" + " ".join(f"{b:02X}" for b in h))
