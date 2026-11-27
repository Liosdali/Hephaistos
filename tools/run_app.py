"""PyInstaller giriş noktası (paket içinde göreli içe aktarma sorunu olmaması için mutlak)."""
import sys

from hephaistos.app.__main__ import main

if __name__ == "__main__":
    sys.exit(main())
