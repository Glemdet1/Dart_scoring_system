"""Start file of the Windows app (build_app.bat turns this into Dartcounter.exe)."""
import os
import sys

if not getattr(sys, "frozen", False):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dartcounter.desktop import main

if __name__ == "__main__":
    sys.exit(main())
