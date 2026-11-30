"""PyInstaller entry point (a plain script; the package itself is imported normally)."""
import sys

from immersionvault.main import main

if __name__ == "__main__":
    sys.exit(main())
