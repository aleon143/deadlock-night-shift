"""``python -m dlns.discover``: run the discovery adapters against the registry."""

import sys

from dlns.discover.runner import main

if __name__ == "__main__":
    sys.exit(main())
