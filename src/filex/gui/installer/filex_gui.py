"""Entry script PyInstaller freezes into FileX.exe (see FileX.spec)."""

import sys

from filex.gui.app import main

if __name__ == "__main__":
    sys.exit(main())
