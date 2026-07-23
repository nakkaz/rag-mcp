# web-demo/web_demo/app.py
import json
from pathlib import Path

from fastapi import FastAPI, Form, Request
from fastapi.responses import (HTMLResponse, JSONResponse, RedirectResponse,
                               StreamingResponse)
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from web_demo import config
from web_demo.auth import check_credentials
from web_demo.session_state import ConversationStore

_STATIC = Path(__file__).resolve().parent / "static"


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


def create_app(agent, store: ConversationStore | None = None,
               https_only: bool = True) -> FastAPI:
    app = FastAPI()
    # https_only marca la cookie de sesión como Secure (App Service sirve por HTTPS).
    # Los tests la desactivan porque el TestClient va por http://.
    app.add_middleware(SessionMiddleware, secret_key=config.SESSION_SECRET or "dev",
                       https_only=https_only, same_site="lax")
    store = store or ConversationStore()

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request):
        if not request.session.get("user"):
            return RedirectResponse("/login", status_code=303)
        return (_STATIC / "index.html").read_text(encoding="utf-8")

    @app.get("/login", response_class=HTMLResponse)
    async def login_page():
        return (_STATIC / "login.html").read_text(encoding="utf-8")

    @app.post("/login")
    async def login(request: Request, username: str = Form(...), password: str = Form(...)):
        if not check_credentials(username, password):
            return JSONResponse({"error": "usuario o contraseña incorrectos"}, status_code=401)
        request.session["user"] = username
        return RedirectResponse("/", status_code=303)

    @app.post("/logout")
    async def logout(request: Request):
        request.session.clear()
        return RedirectResponse("/login", status_code=303)

    @app.post("/chat")
    async def chat(request: Request):
        user = request.session.get("user")
        if not user:
            return JSONResponse({"error": "unauthorized"}, status_code=401)
        payload = await request.json()
        user_text = (payload or {}).get("message", "")
        sid = user  # un único usuario compartido; una transcripción por sesión de login
        messages = store.get(sid)

        async def event_stream():
            async for ev in agent.run(messages, user_text):
                yield _sse(ev)

        return StreamingResponse(event_stream(), media_type="text/event-stream")

    if _STATIC.exists():
        app.mount("/static", StaticFiles(directory=str(_STATIC)), name="static")

    return app
