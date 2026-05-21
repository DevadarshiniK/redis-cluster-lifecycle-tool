#!/usr/bin/env python3
import hashlib
import json
import subprocess
import sys

def main():
    num_keys = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    host = sys.argv[2] if len(sys.argv) > 2 else "10.10.0.11"
    port = sys.argv[3] if len(sys.argv) > 3 else "6379"

    missing = 0
    mismatched = 0

    for i in range(1, num_keys + 1):
        key = f"key:{i:04d}"
        expected = hashlib.sha256(key.encode()).hexdigest()
        cmd = ["redis-cli", "-c", "-h", host, "-p", port, "GET", key]
        result = subprocess.run(cmd, capture_output=True, text=True)
        actual = result.stdout.strip()

        if not actual or actual == "" or actual.lower() == "nil":
            missing += 1
        elif actual != expected:
            mismatched += 1

    passed = (missing == 0 and mismatched == 0)
    output = {
        "pass": passed,
        "total": num_keys,
        "missing": missing,
        "mismatched": mismatched
    }
    print(json.dumps(output))
    sys.exit(0 if passed else 1)

if __name__ == "__main__":
    main()
