from contextlib import ExitStack
from socket import AF_INET, SOCK_STREAM, socket
from sys import argv

import uvicorn


def serve(address: str) -> None:
    hosts = [address] if address == "0.0.0.0" else ["127.0.0.1", address]
    with ExitStack() as stack:
        sockets = []
        for host in hosts:
            listener = stack.enter_context(socket(AF_INET, SOCK_STREAM))
            listener.bind((host, 8080))
            sockets.append(listener)
        config = uvicorn.Config("app.local_demo:web", factory=True, proxy_headers=False, access_log=False)
        uvicorn.Server(config).run(sockets=sockets)


if __name__ == "__main__":
    serve(argv[1])
