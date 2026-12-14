"""Caché breve de lecturas REST, privada para cada cliente autenticado."""
from collections import OrderedDict
from threading import RLock
from time import monotonic

import httpx


class SessionReadTransport(httpx.BaseTransport):
    def __init__(self, transport=None, ttl=20, max_entries=128, clock=monotonic):
        self.transport = transport if transport is not None else httpx.HTTPTransport()
        self.ttl = ttl
        self.max_entries = max_entries
        self.clock = clock
        self.entries = OrderedDict()
        self.lock = RLock()
        self.generation = 0

    def handle_request(self, request):
        # RPCs y Auth siempre llegan al servidor. La clave incluye token, rango y esquema.
        cacheable = request.method == "GET" and "/rest/v1/" in request.url.path and "/rpc/" not in request.url.path
        key = (str(request.url), tuple(sorted(request.headers.multi_items())))
        with self.lock:
            if not cacheable:
                self.entries.clear()
                self.generation += 1
            generation = self.generation
            cached = self.entries.get(key) if cacheable else None
            if cached and self.clock() - cached[0] < self.ttl:
                self.entries.move_to_end(key)
                return httpx.Response(cached[1], headers=cached[2], content=cached[3], request=request)
        response = self.transport.handle_request(request)
        if cacheable and response.status_code == 200:
            body = response.read()
            with self.lock:
                # Una escritura concurrente invalida también las lecturas en vuelo.
                if generation == self.generation:
                    # read() entrega bytes descomprimidos: no reenviar su codificación original.
                    headers = [(k, v) for k, v in response.headers.raw
                               if k.lower() not in (b"content-encoding", b"content-length")]
                    self.entries[key] = (self.clock(), response.status_code, headers, body)
                    self.entries.move_to_end(key)
                    while len(self.entries) > self.max_entries:
                        self.entries.popitem(last=False)
        return response

    def close(self):
        self.entries.clear()
        self.transport.close()
