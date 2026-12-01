import sys
import os

# Add tco_app/ to the path so engine/ and data/ imports resolve without
# needing a proper package install. This mirrors the Docker WORKDIR setup.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tco_app"))
