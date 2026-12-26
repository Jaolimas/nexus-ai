"""Emulador de Redis em memória. Perde tudo ao parar: nunca use em produção."""

import contextlib
import sys

from fakeredis import TcpFakeServer

if __name__ == "__main__":
    server = TcpFakeServer(("127.0.0.1", int(sys.argv[1])), server_type="redis")
    server.daemon_threads = True
    server.block_on_close = False
    with contextlib.suppress(KeyboardInterrupt):
        server.serve_forever()
