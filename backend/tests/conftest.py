import os
import tempfile

# Keep tests out of the developer's real task store and job queue. This runs
# before any test module imports app.config, so the setting takes effect.
_TEST_STATE_DIR = tempfile.mkdtemp(prefix="crewline-test-store-")
os.environ["STATE_DB_PATH"] = os.path.join(_TEST_STATE_DIR, "crewline.db")
