#!/usr/bin/env python
import subprocess

# Set up git config for safe.directory (already done, but make sure)
subprocess.run(['git', 'config', '--global', '--add', 'safe.directory', 'C:/Users/ADMIN/Documents/deepcare_offline'])

# Try to get current branch
result = subprocess.run(['git', 'rev-parse', '--abbrev-ref', 'HEAD'], capture_output=True, text=True, cwd='C:/Users/ADMIN/Documents/deepcare_offline')
branch = result.stdout.strip()

print(f"Current branch: {branch}")

# Try to push
result = subprocess.run(['git', 'push', 'origin', branch], capture_output=True, text=True, cwd='C:/Users/ADMIN/Documents/deepcare_offline')

with open('push_log.txt', 'w') as f:
    f.write("=== GIT PUSH OUTPUT ===\n")
    f.write(result.stdout)
    f.write("\n=== GIT PUSH STDERR ===\n")
    f.write(result.stderr)
    f.write(f"\n=== RETURN CODE: {result.returncode} ===\n")

print("Push output written to push_log.txt")
