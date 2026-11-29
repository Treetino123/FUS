"""FastAPI + WebSocket Hub for Heads-Up CEO (User Profiles, Even G2 App, Phone/Web HQ & Telegram)."""
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, Optional

from fastapi import FastAPI, File, Form, Header, HTTPException, Query, Request, Response, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from swarm.auth import (
    SESSION_COOKIE_NAME,
    SESSION_TTL_DAYS,
    generate_session_token,
    hash_password,
    hash_session_token,
    verify_password,
)
from swarm.models import (
    ApplyPackRequest,
    CommandRequest,
    CreateAgentRequest,
    CustomTelegramRequest,
    DelegateDecisionRequest,
    DeviceStatusRequest,
    EvenSsoRequest,
    InboundWebhookRequest,
    LoginRequest,
    ProposeAgentsRequest,
    ResolveDecisionRequest,
    SignupRequest,
    UpdateAgentRequest,
    UpdateArtifactRequest,
    UpdateProfileRequest,
    UpdateWorkspaceRequest,
)
from swarm.router import propose_agents_from_goal, transcribe_audio_bytes
from swarm.runtime import SwarmRuntime
from swarm.store import SwarmStore
from swarm.templates import ROLE_TEMPLATES, STARTER_PACKS

BASE_DIR = Path(__file__).resolve().parent.parent
WEB_HQ_PATH = BASE_DIR / "web-hq" / "index.html"
EVEN_DIST_DIR = BASE_DIR / "even-hud" / "dist"
PITCH_PATH = BASE_DIR / "pitch" / "index.html"


def create_app(
    store: Optional[SwarmStore] = None, start_loops: bool = True, undo_delay_sec: float = 5.0
) -> FastAPI:
    runtime = SwarmRuntime(store=store, undo_delay_sec=undo_delay_sec)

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
        title="Heads-Up CEO — Multi-User Swarm OS for Even Realities G2",
        version="2.1.0",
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

    if (EVEN_DIST_DIR / "assets").exists():
        app.mount("/assets", StaticFiles(directory=str(EVEN_DIST_DIR / "assets")), name="even_assets")
    if (PITCH_PATH.parent / "assets").exists():
        app.mount("/pitch/assets", StaticFiles(directory=str(PITCH_PATH.parent / "assets")), name="pitch_assets")

    # ---------- Auth & Workspace Helpers ----------

    def _extract_raw_token(request: Request) -> str:
        cookie_tok = request.cookies.get(SESSION_COOKIE_NAME) or ""
        if cookie_tok:
            return cookie_tok.strip()
        auth_hdr = request.headers.get("Authorization") or ""
        if auth_hdr.lower().startswith("bearer "):
            return auth_hdr[7:].strip()
        return ""

    def _current_user(request: Request) -> Optional[Dict[str, Any]]:
        raw = _extract_raw_token(request)
        if not raw:
            return None
        return runtime.store.get_session_user(hash_session_token(raw))

    def _require_user(request: Request) -> Dict[str, Any]:
        u = _current_user(request)
        if not u:
            raise HTTPException(status_code=401, detail="Please sign in to manage your profile.")
        return u

    def _resolve_ws(
        request: Request, x_workspace_id: Optional[str] = None, workspace: Optional[str] = None
    ) -> str:
        # Authenticated users are strictly bound to their own isolated workspace (no cross-tenant spoofing)
        user = _current_user(request)
        if user:
            return user["workspace_id"]
        raw = (x_workspace_id or workspace or "default").strip()
        return raw[:64] if raw else "default"

    def _set_session_cookie(response: Response, raw_token: str):
        response.set_cookie(
            key=SESSION_COOKIE_NAME,
            value=raw_token,
            httponly=True,
            samesite="lax",
            max_age=SESSION_TTL_DAYS * 86400,
            path="/",
        )

    @app.get("/", response_class=HTMLResponse)
    @app.get("/hq", response_class=HTMLResponse)
    async def serve_unified_app():
        dist_index = EVEN_DIST_DIR / "index.html"
        if dist_index.exists():
            return HTMLResponse(dist_index.read_text(encoding="utf-8"))
        if WEB_HQ_PATH.exists():
            return HTMLResponse(WEB_HQ_PATH.read_text(encoding="utf-8"))
        return HTMLResponse("<h1>Heads-Up CEO Swarm Hub</h1><p>API running at /api/v2/hud/state</p>")

    @app.get("/pitch")
    async def redirect_pitch_slash():
        return RedirectResponse(url="/pitch/", status_code=307)

    @app.get("/pitch/", response_class=HTMLResponse)
    async def serve_pitch_deck():
        if PITCH_PATH.exists():
            return HTMLResponse(PITCH_PATH.read_text(encoding="utf-8"))
        raise HTTPException(status_code=404, detail="Pitch deck not found.")

    # ---------- User Accounts, Profiles & Sessions ----------

    @app.post("/api/v2/auth/signup")
    async def auth_signup(req: SignupRequest, response: Response):
        if len((req.password or "").strip()) < 8:
            raise HTTPException(status_code=400, detail="Choose a password of at least 8 characters.")
        try:
            pw_hash = hash_password(req.password)
            user = runtime.store.create_user(
                full_name=req.full_name,
                email=req.email,
                password_hash=pw_hash,
                role_title=req.role_title,
                bio_context=req.bio_context,
            )
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

        raw_tok, tok_hash, expires = generate_session_token()
        runtime.store.create_session(user["user_id"], user["workspace_id"], tok_hash, expires)
        _set_session_cookie(response, raw_tok)
        return {
            "ok": True,
            "user": user,
            "token": raw_tok,
            "hud": runtime.get_hud_snapshot(user["workspace_id"]),
        }

    @app.post("/api/v2/auth/login")
    async def auth_login(req: LoginRequest, response: Response):
        row = runtime.store.get_user_with_hash_by_email(req.email)
        if not row or not verify_password(req.password, row.get("password_hash") or ""):
            raise HTTPException(status_code=401, detail="Incorrect email or password.")
        runtime.store.touch_user_login(row["user_id"])
        user = runtime.store.get_user(row["user_id"])
        raw_tok, tok_hash, expires = generate_session_token()
        runtime.store.create_session(user["user_id"], user["workspace_id"], tok_hash, expires)
        _set_session_cookie(response, raw_tok)
        return {
            "ok": True,
            "user": user,
            "token": raw_tok,
            "hud": runtime.get_hud_snapshot(user["workspace_id"]),
        }

    @app.post("/api/v2/auth/even-sso")
    async def auth_even_sso(req: EvenSsoRequest, response: Response):
        """Zero-password account provisioning for Even Realities G2 WebView users."""
        try:
            user = runtime.store.get_or_create_even_user(req.even_uid, req.full_name)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        raw_tok, tok_hash, expires = generate_session_token()
        runtime.store.create_session(user["user_id"], user["workspace_id"], tok_hash, expires)
        _set_session_cookie(response, raw_tok)
        return {
            "ok": True,
            "user": user,
            "token": raw_tok,
            "hud": runtime.get_hud_snapshot(user["workspace_id"]),
        }

    @app.post("/api/v2/auth/logout")
    async def auth_logout(request: Request, response: Response):
        raw = _extract_raw_token(request)
        if raw:
            runtime.store.revoke_session(hash_session_token(raw))
        response.delete_cookie(SESSION_COOKIE_NAME, path="/")
        return {"ok": True}

    @app.get("/api/v2/auth/me")
    async def auth_me(request: Request):
        user = _current_user(request)
        if not user:
            return {"authenticated": False, "user": None}
        ws = runtime.store.get_workspace(user["workspace_id"])
        return {
            "authenticated": True,
            "user": user,
            "workspace": {k: v for k, v in ws.items() if k != "telegram_bot_token"},
        }

    @app.patch("/api/v2/profile")
    async def update_profile(req: UpdateProfileRequest, request: Request):
        user = _require_user(request)
        new_pw_hash = None
        if req.new_password:
            if len(req.new_password.strip()) < 8:
                raise HTTPException(status_code=400, detail="New password must be at least 8 characters.")
            if user.get("has_password") and user.get("email"):
                full_row = runtime.store.get_user_with_hash_by_email(user["email"])
                if not req.current_password or not verify_password(req.current_password, (full_row or {}).get("password_hash") or ""):
                    raise HTTPException(status_code=400, detail="Current password is incorrect.")
            new_pw_hash = hash_password(req.new_password)
        updated = runtime.store.update_user_profile(
            user["user_id"],
            full_name=req.full_name,
            role_title=req.role_title,
            bio_context=req.bio_context,
            avatar_color=req.avatar_color,
            password_hash=new_pw_hash,
        )
        await runtime.bus.broadcast(
            "hud_update", runtime.get_hud_snapshot(user["workspace_id"]), workspace_id=user["workspace_id"]
        )
        return {"ok": True, "user": updated}

    @app.post("/api/v2/profile/reset")
    async def reset_profile_workspace(request: Request):
        """Resets the signed-in user's workspace back to a clean slate (0 helpers, fresh onboarding)."""
        user = _require_user(request)
        ws = runtime.store.reset_workspace_clean(user["workspace_id"])
        snap = runtime.get_hud_snapshot(user["workspace_id"])
        await runtime.bus.broadcast("hud_update", snap, workspace_id=user["workspace_id"])
        return {"ok": True, "workspace": {k: v for k, v in ws.items() if k != "telegram_bot_token"}, "hud": snap}

    @app.delete("/api/v2/profile")
    async def delete_profile(request: Request, response: Response):
        user = _require_user(request)
        runtime.store.delete_user_account(user["user_id"])
        response.delete_cookie(SESSION_COOKIE_NAME, path="/")
        return {"ok": True}

    # ---------- Health & Snapshot ----------

    @app.get("/api/v2/health")
    async def health(
        request: Request,
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws = _resolve_ws(request, x_workspace_id, workspace)
        snap = runtime.get_hud_snapshot(ws)
        return {
            "status": "ACTIVE",
            "service": "Heads-Up CEO Swarm OS",
            "workspace_id": ws,
            "telegram_live": snap["telegram_live"],
            "agents_count": len(snap["agents"]),
            "pending_decisions": len(snap["pending_decisions"]),
        }

    @app.get("/api/v2/hud/state")
    async def hud_state(
        request: Request,
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        return runtime.get_hud_snapshot(_resolve_ws(request, x_workspace_id, workspace))

    # ---------- Workspace, Onboarding & Focus Mode ----------

    @app.get("/api/v2/workspace")
    async def get_workspace(
        request: Request,
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws_id = _resolve_ws(request, x_workspace_id, workspace)
        ws = runtime.store.get_workspace(ws_id)
        bot_username = await runtime.telegram.get_bot_username()
        pair_url = f"https://t.me/{bot_username}?start=pair_{ws['pairing_code']}" if bot_username else ""
        return {
            "workspace": {k: v for k, v in ws.items() if k != "telegram_bot_token"},
            "telegram_bot_username": bot_username,
            "telegram_pair_url": pair_url,
            "platform_bot_ready": runtime.telegram.has_platform_bot,
        }

    @app.patch("/api/v2/workspace")
    async def update_workspace(
        req: UpdateWorkspaceRequest,
        request: Request,
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws_id = _resolve_ws(request, x_workspace_id, workspace)
        if req.focus_mode is not None:
            await runtime.set_focus_mode(ws_id, req.focus_mode, snooze_minutes=req.snooze_minutes or 0)
        ws = runtime.store.update_workspace(
            ws_id,
            display_name=req.display_name,
            quiet_start=req.quiet_start,
            quiet_end=req.quiet_end,
            onboarded=req.onboarded,
        )
        await runtime.bus.broadcast("hud_update", runtime.get_hud_snapshot(ws_id), workspace_id=ws_id)
        return {"ok": True, "workspace": {k: v for k, v in ws.items() if k != "telegram_bot_token"}}

    @app.post("/api/v2/workspace/device")
    async def update_device_status(
        req: DeviceStatusRequest,
        request: Request,
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws_id = _resolve_ws(request, x_workspace_id, workspace)
        ws = await runtime.update_device_status(
            ws_id,
            is_wearing=req.is_wearing,
            is_in_case=req.is_in_case,
            battery_level=req.battery_level,
        )
        return {"ok": True, "glasses_wearing": ws["glasses_wearing"], "glasses_battery": ws["glasses_battery"]}

    @app.post("/api/v2/workspace/focus")
    async def toggle_focus(
        request: Request,
        enabled: Optional[bool] = Query(None),
        snooze_minutes: int = Query(0),
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws_id = _resolve_ws(request, x_workspace_id, workspace)
        cur = runtime.store.get_workspace(ws_id)
        target = (not cur["focus_mode"]) if enabled is None else enabled
        ws = await runtime.set_focus_mode(ws_id, target, snooze_minutes=snooze_minutes)
        return {"ok": True, "focus_mode": ws["focus_mode"], "snooze_until": ws["snooze_until"]}

    @app.post("/api/v2/telegram/custom-token")
    async def set_custom_telegram(
        req: CustomTelegramRequest,
        request: Request,
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws_id = _resolve_ws(request, x_workspace_id, workspace)
        tok = req.bot_token.strip()
        chat_id = req.chat_id.strip()
        if tok and ":" not in tok:
            raise HTTPException(status_code=400, detail="That doesn't look like a Telegram bot token (it should contain a colon).")
        bot_name = ""
        if tok:
            bot_name = await runtime.telegram.get_bot_username(bot_token=tok)
            if not bot_name:
                raise HTTPException(status_code=400, detail="Telegram rejected that bot token — double-check it and try again.")
        ws = runtime.store.update_workspace(ws_id, telegram_bot_token=tok, telegram_chat_id=chat_id)
        await runtime.bus.broadcast("hud_update", runtime.get_hud_snapshot(ws_id), workspace_id=ws_id)
        return {"ok": True, "bot_username": bot_name, "telegram_connected": runtime._is_telegram_live(ws)}

    # ---------- Templates, Conversational Hiring & Agent CRUD ----------

    @app.get("/api/v2/templates")
    async def list_templates():
        return {"starter_packs": STARTER_PACKS, "role_templates": ROLE_TEMPLATES}

    @app.post("/api/v2/onboarding/apply-pack")
    async def apply_starter_pack(
        req: ApplyPackRequest,
        request: Request,
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws_id = _resolve_ws(request, x_workspace_id, workspace)
        agents = await runtime.apply_starter_pack(
            ws_id,
            req.pack_id,
            topics=req.topics,
            assets=req.assets,
            countries=req.countries,
            reset_existing=req.reset_existing,
        )
        if agents is None:
            raise HTTPException(status_code=404, detail=f"Starter pack '{req.pack_id}' not found.")
        return {"ok": True, "agents": agents, "hud": runtime.get_hud_snapshot(ws_id)}

    @app.post("/api/v2/agents/propose")
    async def propose_agents(req: ProposeAgentsRequest):
        if not (req.goal or "").strip():
            raise HTTPException(status_code=400, detail="Describe in one sentence what you'd like watched.")
        proposals = propose_agents_from_goal(req.goal)
        return {"ok": True, "proposals": proposals}

    @app.get("/api/v2/agents")
    async def list_agents(
        request: Request,
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws_id = _resolve_ws(request, x_workspace_id, workspace)
        return {"agents": runtime.store.list_agents(workspace_id=ws_id)}

    @app.post("/api/v2/agents")
    async def create_agent(
        req: CreateAgentRequest,
        request: Request,
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws_id = _resolve_ws(request, x_workspace_id, workspace)
        if not req.display_name.strip():
            raise HTTPException(status_code=400, detail="Give your helper a short name.")
        ag = runtime.store.create_agent(
            display_name=req.display_name,
            codename=req.codename,
            role=req.role,
            agent_type=req.agent_type,
            instructions=req.instructions,
            action_mode=req.action_mode,
            heartbeat_sec=req.heartbeat_sec,
            daily_action_limit=req.daily_action_limit,
            status=req.status,
            keywords=req.keywords,
            config=req.config,
            workspace_id=ws_id,
        )
        await runtime.bus.broadcast("hud_update", runtime.get_hud_snapshot(ws_id), workspace_id=ws_id)
        return {"ok": True, "agent": ag}

    @app.patch("/api/v2/agents/{codename}")
    async def update_agent(
        codename: str,
        req: UpdateAgentRequest,
        request: Request,
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws_id = _resolve_ws(request, x_workspace_id, workspace)
        updated = runtime.store.update_agent(
            codename,
            workspace_id=ws_id,
            display_name=req.display_name,
            role=req.role,
            instructions=req.instructions,
            action_mode=req.action_mode,
            heartbeat_sec=req.heartbeat_sec,
            daily_action_limit=req.daily_action_limit,
            status=req.status,
            keywords=req.keywords,
            config=req.config,
        )
        if not updated:
            raise HTTPException(status_code=404, detail=f"Helper '{codename}' not found.")
        await runtime.bus.broadcast("hud_update", runtime.get_hud_snapshot(ws_id), workspace_id=ws_id)
        return {"ok": True, "agent": updated}

    @app.delete("/api/v2/agents/{codename}")
    async def delete_agent(
        codename: str,
        request: Request,
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws_id = _resolve_ws(request, x_workspace_id, workspace)
        if not runtime.store.delete_agent(codename, workspace_id=ws_id):
            raise HTTPException(status_code=404, detail=f"Helper '{codename}' not found.")
        await runtime.bus.broadcast("hud_update", runtime.get_hud_snapshot(ws_id), workspace_id=ws_id)
        return {"ok": True}

    @app.post("/api/v2/agents/{codename}/toggle")
    async def toggle_agent(
        codename: str,
        request: Request,
        status: Optional[str] = None,
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws_id = _resolve_ws(request, x_workspace_id, workspace)
        updated = await runtime.toggle_agent(codename, status, workspace_id=ws_id)
        if not updated:
            raise HTTPException(status_code=404, detail=f"Helper '{codename}' not found")
        return {"ok": True, "agent": updated}

    @app.post("/api/v2/agents/{codename}/heartbeat")
    async def trigger_heartbeat(
        codename: str,
        request: Request,
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws_id = _resolve_ws(request, x_workspace_id, workspace)
        res = await runtime.trigger_heartbeat(codename, workspace_id=ws_id, manual=True)
        if not res.get("ok"):
            raise HTTPException(status_code=400, detail=res.get("error", "Check failed"))
        return res

    # ---------- Decisions, Undo & Delegation ----------

    @app.get("/api/v2/decisions")
    async def list_decisions(
        request: Request,
        status: Optional[str] = None,
        limit: int = 30,
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws_id = _resolve_ws(request, x_workspace_id, workspace)
        return {"decisions": runtime.store.list_decisions(status=status, limit=limit, workspace_id=ws_id)}

    @app.post("/api/v2/decisions/{decision_id}/resolve")
    async def resolve_decision(
        decision_id: int,
        req: ResolveDecisionRequest,
        request: Request,
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws_id = _resolve_ws(request, x_workspace_id, workspace)
        res = await runtime.resolve_decision(
            decision_id, req.action, via=req.via, note=req.note, workspace_id=ws_id, immediate=req.immediate
        )
        if not res:
            raise HTTPException(status_code=404, detail="Decision not found or invalid action")
        return {"ok": True, "decision": res}

    @app.post("/api/v2/decisions/{decision_id}/undo")
    async def undo_decision(
        decision_id: int,
        request: Request,
        via: str = Query("G2_GLASSES"),
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws_id = _resolve_ws(request, x_workspace_id, workspace)
        res = await runtime.undo_decision(decision_id, workspace_id=ws_id, via=via)
        if not res:
            raise HTTPException(status_code=404, detail="Nothing to undo for that card.")
        return {"ok": True, "decision": res}

    @app.post("/api/v2/decisions/undo-last")
    async def undo_last_decision(
        request: Request,
        via: str = Query("G2_GLASSES"),
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws_id = _resolve_ws(request, x_workspace_id, workspace)
        res = await runtime.undo_decision(None, workspace_id=ws_id, via=via)
        if not res:
            raise HTTPException(status_code=404, detail="Nothing recent to undo.")
        return {"ok": True, "decision": res}

    @app.post("/api/v2/decisions/{decision_id}/delegate")
    async def delegate_decision(
        decision_id: int,
        req: DelegateDecisionRequest,
        request: Request,
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws_id = _resolve_ws(request, x_workspace_id, workspace)
        res = await runtime.delegate_decision(
            decision_id, req.target_agent, via=req.via, instruction=req.instruction, workspace_id=ws_id
        )
        if not res:
            raise HTTPException(status_code=404, detail="Decision or target helper not found")
        return {"ok": True, **res}

    # ---------- Artifacts (Real Saved Briefs & Drafts) ----------

    @app.get("/api/v2/artifacts")
    async def list_artifacts(
        request: Request,
        kind: Optional[str] = None,
        limit: int = 40,
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws_id = _resolve_ws(request, x_workspace_id, workspace)
        return {"artifacts": runtime.store.list_artifacts(workspace_id=ws_id, kind=kind, limit=limit)}

    @app.patch("/api/v2/artifacts/{artifact_id}")
    async def update_artifact(
        artifact_id: int,
        req: UpdateArtifactRequest,
        request: Request,
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws_id = _resolve_ws(request, x_workspace_id, workspace)
        updated = runtime.store.update_artifact(
            artifact_id, workspace_id=ws_id, status=req.status, content=req.content
        )
        if not updated:
            raise HTTPException(status_code=404, detail="Item not found")
        await runtime.bus.broadcast("hud_update", runtime.get_hud_snapshot(ws_id), workspace_id=ws_id)
        return {"ok": True, "artifact": updated}

    # ---------- Inbound No-Code Webhook ----------

    @app.post("/api/v2/webhooks/in/{webhook_token}")
    async def inbound_webhook(webhook_token: str, req: InboundWebhookRequest):
        ws = runtime.store.get_workspace_by_webhook_token(webhook_token)
        if not ws:
            raise HTTPException(status_code=404, detail="Invalid workspace webhook token.")
        ws_id = ws["workspace_id"]
        hook_agent = next(
            (a for a in runtime.store.list_agents(ws_id) if a.get("agent_type") == "webhook_bridge"),
            None,
        )
        codename = hook_agent["codename"] if hook_agent else "automation"
        mode = hook_agent["action_mode"] if hook_agent else "SAVE"
        dec, created = runtime.store.create_decision(
            agent_codename=codename,
            headline=req.headline[:48],
            hud_lines=[req.context[:52] or req.source[:52], req.detail[:52] or "From your automation"],
            full_detail=req.detail or req.headline,
            priority=req.priority,
            proposed_action_type="INBOUND_WEBHOOK",
            proposed_payload={"source": req.source, "url": req.url, "title": req.headline},
            action_verb=req.action_verb or "Save",
            action_mode=mode,
            workspace_id=ws_id,
        )
        if created:
            await runtime.telegram.send_decision_card(dec, hook_agent, workspace=ws)
            await runtime.bus.broadcast("hud_update", runtime.get_hud_snapshot(ws_id), workspace_id=ws_id)
        return {"ok": True, "decision": dec}

    # ---------- Voice, Commands & Sync ----------

    @app.post("/api/v2/command")
    async def ceo_command(
        req: CommandRequest,
        request: Request,
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws_id = _resolve_ws(request, x_workspace_id, workspace)
        return await runtime.handle_ceo_command(
            req.text, via=req.via, decision_id=req.decision_id, workspace_id=ws_id
        )

    @app.post("/api/v2/voice")
    async def ceo_voice(
        request: Request,
        audio: UploadFile = File(...),
        via: str = Form("G2_GLASSES"),
        decision_id: Optional[int] = Form(None),
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws_id = _resolve_ws(request, x_workspace_id, workspace)
        raw = await audio.read()
        if not raw:
            raise HTTPException(status_code=422, detail="Empty audio payload.")
        try:
            transcript = transcribe_audio_bytes(raw, mime_type=audio.content_type or "audio/wav")
        except ValueError as e:
            raise HTTPException(status_code=422, detail=str(e))
        if len(transcript.strip()) < 2:
            return {"ok": False, "transcript": "", "message": "Didn't catch that — hold temple to try again.", "results": []}
        result = await runtime.handle_ceo_command(
            transcript, via=via, decision_id=decision_id, workspace_id=ws_id
        )
        return {"ok": True, "bytes_received": len(raw), **result}

    @app.post("/api/v2/sync")
    async def sync_active_agents(
        request: Request,
        workspace: Optional[str] = Query(None),
        x_workspace_id: Optional[str] = Header(None),
    ):
        ws_id = _resolve_ws(request, x_workspace_id, workspace)
        results = {}
        for ag in runtime.store.list_agents(workspace_id=ws_id):
            if ag["status"] in ("ACTIVE", "NEEDS_APPROVAL"):
                results[ag["codename"]] = await runtime.trigger_heartbeat(ag["codename"], workspace_id=ws_id, manual=True)
        return {"ok": True, "results": results, "hud": runtime.get_hud_snapshot(ws_id)}

    @app.websocket("/ws/hud")
    async def ws_hud(
        ws: WebSocket,
        workspace: Optional[str] = Query(None),
        token: Optional[str] = Query(None),
    ):
        raw_tok = ws.cookies.get(SESSION_COOKIE_NAME) or (token or "").strip()
        user = runtime.store.get_session_user(hash_session_token(raw_tok)) if raw_tok else None
        ws_id = user["workspace_id"] if user else ((workspace or "default").strip()[:64] or "default")
        await runtime.bus.connect(ws, workspace_id=ws_id)
        try:
            await ws.send_json({"type": "hud_update", "payload": runtime.get_hud_snapshot(ws_id)})
            while True:
                data = await ws.receive_text()
                if data == "ping":
                    await ws.send_text("pong")
        except WebSocketDisconnect:
            runtime.bus.disconnect(ws)
        except Exception:
            runtime.bus.disconnect(ws)

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("swarm.server:app", host="0.0.0.0", port=8090, reload=False)
