"""Run a bounded loopback exercise against a disposable offline workspace."""

import asyncio
import json
import re
import socket
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

import httpx
import uvicorn

from flowpilot.web import create_app


async def exercise(url):
    async with httpx.AsyncClient(base_url=url, trust_env=False, timeout=30) as client:
        home = (await client.get("/")).raise_for_status()
        token = re.search('name="csrf" content="([^"]+)"', home.text)[1]
        client.headers.update(
            {"origin": url, "x-csrf-token": token, "Prefer": "respond-async"}
        )

        async def enqueue():
            t = (
                (await client.post("/api/tickets", json={"body": "invoice"}))
                .raise_for_status()
                .json()
            )
            job = await client.post(f"/api/tickets/{t['id']}/run", json={})
            if job.status_code != 202:
                raise RuntimeError("Queue rejected job")
            return job.json()["id"]

        begin = perf_counter()
        jobs = await asyncio.gather(*(enqueue() for _ in range(32)))

        async def read():
            start = perf_counter()
            (await client.get("/api/tickets/1")).raise_for_status()
            return perf_counter() - start

        samples = []
        start = perf_counter()
        for _ in range(10):
            samples.extend(await asyncio.gather(*(read() for _ in range(64))))
        elapsed = perf_counter() - start
        while perf_counter() - begin < 90:
            tickets = (await client.get("/api/tickets")).raise_for_status().json()
            if {t["run_id"] for t in tickets if t["status"] == "pending"} == set(jobs):
                return {
                    "scope": "single process, local demo, offline invoice, no TLS",
                    "concurrent_reads": 64,
                    "reads": len(samples),
                    "read_p95_ms": round(sorted(samples)[607] * 1000, 2),
                    "reads_per_second": round(len(samples) / elapsed, 2),
                    "completed_jobs": len(jobs),
                    "wall_seconds": round(perf_counter() - begin, 2),
                }
            await asyncio.sleep(0.25)
        raise TimeoutError("Incomplete jobs")


async def main():
    with TemporaryDirectory() as root, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(
            uvicorn.Config(create_app(Path(root)), log_level="error")
        )
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            while not server.started:
                if task.done():
                    raise RuntimeError("Startup failed")
                await asyncio.sleep(0.05)
            print(
                json.dumps(
                    await exercise(f"http://127.0.0.1:{sock.getsockname()[1]}"),
                    indent=2,
                )
            )
        finally:
            server.should_exit = True
            await task


if __name__ == "__main__":
    asyncio.run(main())
