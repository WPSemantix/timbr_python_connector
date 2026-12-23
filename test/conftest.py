import os
import pytest
from dotenv import load_dotenv

# Load .env file if it exists
load_dotenv(override=True)

LIVE_TEST_SETTINGS = ("HOSTNAME", "PORT", "ONTOLOGY", "USERNAME", "PASSWORD", "ENABLED_SSL", "HTTP_PATH")

def require_live_settings():
  """Skip the test when live server settings are missing, or fail it if REQUIRE_LIVE_TESTS is true."""
  missing = [name for name in LIVE_TEST_SETTINGS if not os.getenv(name)]
  if not missing:
    return
  message = f"Live test settings are missing: {', '.join(missing)}"
  if os.getenv("REQUIRE_LIVE_TESTS", "").lower() == "true":
    pytest.fail(message, pytrace=False)
  pytest.skip(message)

# Global fixture to load config values
@pytest.fixture(scope="session")
def test_config():
  require_live_settings()
  return {name.lower(): os.getenv(name) for name in LIVE_TEST_SETTINGS}
