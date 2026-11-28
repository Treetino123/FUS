"""FastAPI + WebSocket Hub for Heads-Up CEO (Even Realities G2 + Telegram + Web HQ)."""
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from swarm.models import CommandRequest, DelegateDecisionRequest, ResolveDecisionRequest
from swarm.router import transcribe_audio_bytes
from swarm.runtime import SwarmRuntime
from swarm.store import SwarmStore

BASE_DIR = Path(__file__).resolve().parent.parent
WEB_HQ_PATH = BASE_DIR / "web-hq" / "index.html"


def create_app(store: Optional[SwarmStore] = None, start_loops: bool = True) -> FastAPI:
    runtime = SwarmRuntime(store=store)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if start_loops:
            await runtime.start_background_loops()
        try:
            yield
        finally:
            if start_loops:
                await runtime.stop_background_loops()

    app = FastAPI(
        title="Heads-Up CEO — Even Realities G2 Multi-Agent Swarm OS",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.state.runtime = runtime

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/", response_class=HTMLResponse)
    @app.get("/hq", response_class=HTMLResponse)
    async def serve_web_hq():
        if WEB_HQ_PATH.exists():
            return HTMLResponse(WEB_HQ_PATH.read_text(encoding="utf-8"))
        return HTMLResponse("<h1>Heads-Up CEO Swarm Hub</h1><p>API running at /api/v2/hud/state</p>")

    @app.get("/api/v2/health")
    async def health():
        snap = runtime.get_hud_snapshot()
        return {
            "status": "ACTIVE",
            "service": "Heads-Up CEO Swarm OS",
            "telegram_live": snap["telegram_live"],
            "agents_count": len(snap["agents"]),
            "pending_decisions": len(snap["pending_decisions"]),
        }

    @app.get("/api/v2/hud/state")
    async def hud_state():
        return runtime.get_hud_snapshot()

    @app.get("/api/v2/agents")
    async def list_agents():
        return {"agents": runtime.store.list_agents()}

    @app.post("/api/v2/agents/{codename}/toggle")
    async def toggle_agent(codename: str, status: Optional[str] = None):
        updated = await runtime.toggle_agent(codename, status)
        if not updated:
            raise HTTPException(status_code=404, detail=f"Agent '{codename}' not found")
        return {"ok": True, "agent": updated}

    @app.post("/api/v2/agents/{codename}/heartbeat")
    async def trigger_heartbeat(codename: str):
        res = await runtime.trigger_heartbeat(codename)
        if not res.get("ok"):
            raise HTTPException(status_code=400, detail=res.get("error", "Heartbeat failed"))
        return res

    @app.get("/api/v2/decisions")
    async def list_decisions(status: Optional[str] = None, limit: int = 30):
        return {"decisions": runtime.store.list_decisions(status=status, limit=limit)}

    @app.post("/api/v2/decisions/{decision_id}/resolve")
    async def resolve_decision(decision_id: int, req: ResolveDecisionRequest):
        res = await runtime.resolve_decision(decision_id, req.action, via=req.via, note=req.note)
        if not res:
            raise HTTPException(status_code=404, detail="Decision not found or invalid action")
        return {"ok": True, "decision": res}

    @app.post("/api/v2/decisions/{decision_id}/delegate")
    async def delegate_decision(decision_id: int, req: DelegateDecisionRequest):
        res = await runtime.delegate_decision(
            decision_id, req.target_agent, via=req.via, instruction=req.instruction
        )
        if not res:
            raise HTTPException(status_code=404, detail="Decision or target agent not found")
        return {"ok": True, **res}

    @app.post("/api/v2/command")
    async def ceo_command(req: CommandRequest):
        return await runtime.handle_ceo_command(req.text, via=req.via, decision_id=req.decision_id)

    @app.post("/api/v2/voice")
    async def ceo_voice(
        audio: UploadFile = File(...),
        via: str = Form("G2_GLASSES"),
        decision_id: Optional[int] = Form(None),
    ):
        raw = await audio.read()
        if not raw:
            raise HTTPException(status_code=422, detail="Empty audio payload.")
        try:
            transcript = transcribe_audio_bytes(raw)
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))
        result = await runtime.handle_ceo_command(transcript, via=via, decision_id=decision_id)
        return {"ok": True, "bytes_received": len(raw), **result}

    @app.post("/api/v2/sync")
    async def sync_active_agents():
        """Runs real heartbeats for every currently ACTIVE employee (no mock data)."""
        results = {}
        for ag in runtime.store.list_agents():
            if ag["status"] in ("ACTIVE", "NEEDS_APPROVAL"):
                results[ag["codename"]] = await runtime.trigger_heartbeat(ag["codename"])
        return {"ok": True, "results": results, "hud": runtime.get_hud_snapshot()}

    @app.websocket("/ws/hud")
    async def ws_hud(ws: WebSocket):
        await runtime.bus.connect(ws)
        try:
            await ws.send_json({"type": "hud_update", "payload": runtime.get_hud_snapshot()})
            while True:
                data = await ws.receive_text()
                if data == "ping":
                    await ws.send_text("pong")
        except WebSocketDisconnect:
            runtime.bus.disconnect(ws)
        except Exception:
            runtime.bus.disconnect(ws)

    return app


def datetime_now_id() -> int:
    import time
    return int(time.time() * 1000) % 1_000_000_000


app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("swarm.server:app", host="0.0.0.0", port=8090, reload=False)
