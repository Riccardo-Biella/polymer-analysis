"""Run the command line interface: ``python -m poly_package <command>``."""

import sys

from .cli import main

sys.exit(main())
