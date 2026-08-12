#!/usr/bin/env python
import subprocess
import sys

print("Checking git status...")
r = subprocess.run(['git', 'status', '--short'], capture_output=True, text=True)
print("SHORT STATUS:")
print(r.stdout)
if r.returncode != 0:
    print("ERROR:", r.stderr)
    sys.exit(1)

print("\nChecking git log...")
r = subprocess.run(['git', 'log', '--oneline', '-3'], capture_output=True, text=True)
print("LOG:")
print(r.stdout)

print("\nAttempting push...")
r = subprocess.run(['git', 'push', 'origin', 'main', '-v'], capture_output=True, text=True)
print("PUSH STDOUT:")
print(r.stdout)
print("PUSH STDERR:")
print(r.stderr)
print("PUSH RETURN CODE:", r.returncode)
