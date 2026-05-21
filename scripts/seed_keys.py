#!/usr/bin/env python3
import hashlib
import subprocess
import sys

def main():
    num_keys = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    host = sys.argv[2] if len(sys.argv) > 2 else "10.10.0.11"
    port = sys.argv[3] if len(sys.argv) > 3 else "6379"

    inserted = 0
    failed = 0

    for i in range(1, num_keys + 1):
        key = f"key:{i:04d}"
        value = hashlib.sha256(key.encode()).hexdigest()
        cmd = ["redis-cli", "-c", "-h", host, "-p", port, "SET", key, value]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0 and result.stdout.strip() in ("OK", "") :
            inserted += 1
        else:
            failed += 1
            print(f"FAILED: {key} — {result.stderr.strip()}", file=sys.stderr)

    print(f"inserted={inserted} failed={failed} total={num_keys}")

    if failed > 0:
        sys.exit(1)

if __name__ == "__main__":
    main()
