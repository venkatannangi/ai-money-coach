"""The web API. Start it from the backend folder with:

../.venv/bin/python -m uvicorn app.api:app --port 8000 --timeout-graceful-shutdown 2

The last option matters: without it, an open browser tab keeps a stopped server working in the background.

It is for one person on their own computer: there is no login, so never expose it to a network.
"""

import asyncio
import json
import logging
import os
import sqlite3
from collections import defaultdict
from collections.abc import Callable
from contextlib import asynccontextmanager, closing
from datetime import date
from pathlib import Path
from typing import Annotated, Literal

from app import db, replay
from app.analysis import analyse
from app.events import describe
from app.brand import APP_NAME, COACH_NAME
from app.helper import HelperUnavailable, ask_helper
from app.importer import MAX_BYTES, ImportProblem, import_csv
from app.money import PlanProblem, first_saving_month, forecast
from app.review import NotAllowed, NotFound, review_action, run_view
from app.settings import PROJECT_ROOT
from app.tools import RunTools

from fastapi import FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from starlette.middleware.trustedhost import TrustedHostMiddleware

SAMPLE = PROJECT_ROOT / "sample-data" / "statement.csv"
LOCAL_SITES = {f"http://{host}:{port}" for host in ("localhost", "127.0.0.1") for port in (5173, 8000)}
log = logging.getLogger(__name__)


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _text(longest: int):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=longest)]


class Goal(_Body):
    name: _text(60)
    pence: int = Field(ge=100, le=100_000_000)
    date: date


class ActionChange(_Body):
    status: Literal["proposed", "approved", "rejected"] | None = None
    new_pence: int | None = Field(default=None, ge=0)
    percent: int | None = None


class Question(_Body):
    text: _text(500)
    screen: Literal["Start", "Dashboard", "Findings", "Plan"] = "Dashboard"
    input_type: Literal["typed", "voice"] = "typed"


def create_app(
    db_path: Path = db.DB_PATH, today: Callable[[], date] = date.today, replay_speed: float = 1.0
) -> FastAPI:
    running: dict[str, asyncio.Task] = {}
    playing: set[str] = set()  # the running ones that are only a saved run
    chat_locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        with closing(db.connect(db_path)) as conn:
            db.fail_interrupted_runs(conn)
        yield
        for task in list(running.values()):
            task.cancel()
        await asyncio.gather(*running.values(), return_exceptions=True)

    app = FastAPI(title=APP_NAME, lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.middleware("http")
    async def only_our_own_page(request: Request, call_next):
        """Stop other websites open in the browser from using this API."""
        origin = request.headers.get("origin")
        if origin and origin not in LOCAL_SITES:
            return JSONResponse({"detail": "This site can't use the API."}, status_code=403)
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def bad_request(request: Request, error: RequestValidationError):
        first = error.errors()[0]  # name the field, but never repeat what was sent
        return JSONResponse({"detail": f"Check {first['loc'][-1]}: {first['msg']}"}, status_code=422)

    for problem, code in {
        ImportProblem: 422, PlanProblem: 422, NotFound: 404, NotAllowed: 409, HelperUnavailable: 503,
    }.items():
        app.add_exception_handler(problem, lambda request, error, code=code: JSONResponse({"detail": str(error)}, code))

    def tools_for(run_id: str) -> RunTools:
        with closing(db.connect(db_path)) as conn:
            if not conn.execute("SELECT 1 FROM runs WHERE id = ?", (run_id,)).fetchone():
                raise NotFound("This run doesn't exist. It may have been deleted.")
        return RunTools(run_id, db_path, today)

    async def stop(run_ids: list[str]) -> None:
        tasks = [running[i] for i in run_ids if i in running]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for i in run_ids:  # a task stopped before its first step can't tidy up after itself
            running.pop(i, None)
            playing.discard(i)

    def play_saved_run() -> str:
        recording = replay.load()
        with closing(db.connect(db_path)) as conn:
            run_id = db.create_run(conn, import_csv(SAMPLE.read_bytes()), is_sample=True)
            replay.begin(conn, run_id, recording)

        async def work() -> None:
            try:
                with closing(db.connect(db_path)) as conn:
                    await replay.play(conn, run_id, recording, replay_speed)
            except Exception:
                log.exception("The saved run stopped unexpectedly")
            finally:
                playing.discard(run_id)
                running.pop(run_id, None)

        playing.add(run_id)
        running[run_id] = asyncio.create_task(work())
        return run_id

    @app.post("/api/runs", status_code=201)
    async def create_run(request: Request, sample: bool = False, saved: bool = False) -> dict:
        """Send the CSV file as the request body, or use ?sample=true. ?saved=true plays the saved run."""
        if saved:
            return {"id": play_saved_run()}
        data = SAMPLE.read_bytes() if sample else b""
        if not sample:
            async for chunk in request.stream():
                data += chunk
                if len(data) > MAX_BYTES:
                    break  # import_csv explains the limit
        with closing(db.connect(db_path)) as conn:
            return {"id": db.create_run(conn, import_csv(data), is_sample=sample)}

    @app.get("/api/runs/{run_id}")
    async def get_run(run_id: str) -> dict:
        return run_view(tools_for(run_id))

    @app.delete("/api/runs/{run_id}", status_code=204)
    async def delete_run(run_id: str) -> Response:
        tools_for(run_id)
        await stop([run_id])
        with closing(db.connect(db_path)) as conn:
            db.delete_run(conn, run_id)
        chat_locks.pop(run_id, None)
        return Response(status_code=204)

    @app.delete("/api/runs", status_code=204)
    async def delete_everything() -> Response:
        await stop(list(running))
        with closing(db.connect(db_path)) as conn:
            db.delete_everything(conn)
        chat_locks.clear()
        return Response(status_code=204)

    @app.post("/api/runs/{run_id}/analyse", status_code=202)
    async def start_analysis(run_id: str, goal: Goal) -> dict:
        tools = tools_for(run_id)
        with tools._reading() as s:
            if run_id in running or s.run["status"] not in ("imported", "failed"):
                raise NotAllowed("This run has already been analysed.")
            forecast(goal.pence, goal.date, 0, first_saving_month(s.entries, today()))  # rejects a date that's too soon
        if running.keys() - playing:
            raise NotAllowed("Another analysis is running. Wait for it to finish.")

        async def work() -> None:
            with closing(db.connect(db_path)) as conn:
                def note(activity) -> None:
                    if message := describe(activity):
                        db.save_event(conn, run_id, activity.agent, activity.kind, message)

                try:
                    outcome = await analyse(run_id, goal.name, goal.pence, goal.date, db_path, note, tools)
                    for line in outcome.notes:
                        log.warning("Run note: %s", line)
                except Exception:
                    log.exception("The analysis stopped unexpectedly")
                finally:
                    running.pop(run_id, None)

        running[run_id] = asyncio.create_task(work())
        return {"status": "analysing"}

    @app.get("/api/runs/{run_id}/events")
    async def follow(run_id: str, last_event_id: Annotated[int, Header(ge=0)] = 0) -> StreamingResponse:
        """Live messages. After a dropped connection, browsers send Last-Event-ID and miss nothing."""
        tools_for(run_id)

        async def stream():
            last, quiet = last_event_id, 0.0
            yield "retry: 1000\n\n"
            with closing(db.connect(db_path)) as conn:
                while True:
                    # Check this first: anything saved before the run ended is then sent below.
                    active = run_id in running
                    for event in db.events_after(conn, run_id, last):
                        last, quiet = event["sequence"], 0.0
                        data = {k: event[k] for k in ("agent", "kind", "message", "created_at")}
                        yield f"id: {last}\ndata: {json.dumps(data)}\n\n"
                    if not active:
                        run = conn.execute("SELECT status, problem FROM runs WHERE id = ?", (run_id,)).fetchone()
                        yield f"event: end\ndata: {json.dumps(dict(run) if run else {'status': 'deleted'})}\n\n"
                        return
                    await asyncio.sleep(0.25)
                    quiet += 0.25
                    if quiet >= 15:
                        quiet = 0.0
                        yield ": still here\n\n"  # keeps the connection open

        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})

    @app.patch("/api/runs/{run_id}/actions/{action_id}")
    async def change_action(run_id: str, action_id: int, change: ActionChange) -> dict:
        tools = tools_for(run_id)
        review_action(tools, action_id, change.status, change.new_pence, change.percent)
        return run_view(tools)["plan"]

    @app.post("/api/runs/{run_id}/messages")
    async def ask(run_id: str, question: Question) -> dict:
        tools = tools_for(run_id)
        if chat_locks[run_id].locked():
            raise NotAllowed(f"{COACH_NAME} is still answering your last question.")
        async with chat_locks[run_id]:
            try:
                return await ask_helper(tools, question.text, question.screen, question.input_type)
            except sqlite3.IntegrityError:  # deleted while the helper was answering, so nothing was saved
                raise NotFound("This run doesn't exist. It may have been deleted.") from None

    return app


app = create_app(Path(os.environ.get("COACH_DB", db.DB_PATH)))
