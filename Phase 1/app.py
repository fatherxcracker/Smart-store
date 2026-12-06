"""Start Phase 1 (registration, LEDs and buzzer).

The application code lives in src/; this launcher keeps `python app.py` working
from the phase folder, so run commands, the Raspberry Pi service and the README
stay the same after the move.
"""

import os
import runpy
import sys

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src")
sys.path.insert(0, SRC)
runpy.run_path(os.path.join(SRC, "app.py"), run_name="__main__")
