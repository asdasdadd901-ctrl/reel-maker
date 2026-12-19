#!/usr/bin/env python3
"""reel-maker — one photo + an idea -> a vertical 9:16 video.

    python reel.py check
    python reel.py demo
    python reel.py new --photo photo.jpg --idea "فكرة الفيديو"
    python reel.py build projects/reel
"""
import sys

from reelkit.cli import main
from reelkit.render import BuildError

if __name__ == "__main__":
    try:
        sys.exit(main())
    except BuildError as e:
        print(f"\n{e}")
        sys.exit(1)
    except KeyboardInterrupt:
        print("\nاتلغى.")
        sys.exit(130)
