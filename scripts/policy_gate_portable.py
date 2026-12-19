#!/usr/bin/env python3
import sys

allowed = len(sys.argv) > 1 and sys.argv[1] == "1"
print("allow" if allowed else "deny")
sys.exit(0 if allowed else 1)
