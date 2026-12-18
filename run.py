# Run iso2txt straight from the source, without building it:  python3 run.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))
from iso2txt.__main__ import main  # noqa: E402

main()
