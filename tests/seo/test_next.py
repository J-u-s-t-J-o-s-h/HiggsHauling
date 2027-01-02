"""Test a freshly built Next app on a loopback-only ephemeral port."""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

repo = Path(sys.argv[1]).resolve()
if not (repo / '.next/BUILD_ID').is_file():
    raise SystemExit('Run npm run build in the Next tree first.')
with socket.socket() as sock:
    sock.bind(('127.0.0.1', 0))
    port = str(sock.getsockname()[1])
server = subprocess.Popen(['node', 'node_modules/next/dist/bin/next', 'start',
                           '--hostname', '127.0.0.1', '--port', port],
                          cwd=repo, env=dict(os.environ, NEXT_TELEMETRY_DISABLED='1'))
try:
    for i in range(100):
        if server.poll() is not None:
            raise SystemExit("Next failed to start")
        try:
            with socket.create_connection(('127.0.0.1', int(port)), timeout=0.3):
                break
        except OSError:
            time.sleep(0.1)
    else:
        raise SystemExit('Next did not respond')
    sys.exit(subprocess.call([sys.executable, str(Path(__file__).with_name('check_seo.py')), '--port', port]))
finally:
    server.terminate()
    try:
        server.wait(5)
    except subprocess.TimeoutExpired:
        server.kill()
        server.wait()
