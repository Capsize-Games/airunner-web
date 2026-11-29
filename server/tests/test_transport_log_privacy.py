"""Transport handlers must not retain query credentials."""

import subprocess
import sys

import pytest

SCRIPT = """
import logging
import logging.config
from airunner_engine.api.log_config import private_log_config
logging.config.dictConfig(private_log_config())
log = logging.getLogger({logger})
if {logger} == 'uvicorn.access':
    log.info('%s - "%s %s HTTP/%s" %d', '127.0.0.1', 'GET',
             '/api/v1/events?token=private-test-credential', '1.1', 200)
else:
    log.info('WebSocket %s accepted',
             '/api/v1/events?token=private-test-credential')
"""


@pytest.mark.parametrize("logger", ["uvicorn.error", "uvicorn.access"])
def test_websocket_query_token_is_redacted(logger: str) -> None:
    script = SCRIPT.format(logger=repr(logger))
    result = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
    output = result.stdout + result.stderr
    assert "private-test-credential" not in output
    assert "path_hash=" in output
