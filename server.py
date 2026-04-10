import hashlib
import json
import os
from io import BytesIO

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from PIL import Image

from Scripts.auth import verify_passkey
from Scripts.HeadlessUI import HeadlessUI

app = FastAPI(title="RainClassroom Headless Assistant")

# Initialize Headless UI state
headless_ui = HeadlessUI()

# Ensure directories exist before mounting to avoid FastAPI startup crash
os.makedirs("static", exist_ok=True)
os.makedirs("downloads", exist_ok=True)
os.makedirs("templates", exist_ok=True)

# Static files and templates
app.mount("/static", StaticFiles(directory="static"), name="static")
# Allow serving downloaded content. Use cache headers.
app.mount(
    "/downloads", StaticFiles(directory="downloads", html=False), name="downloads"
)

templates = Jinja2Templates(directory="templates")


@app.on_event("startup")
async def startup_event():
    # Attempt to login and start monitor automatically on boot
    status, user_info = headless_ui.check_login()
    if status:
        headless_ui.add_message(f"Auto-login successful: {user_info.get('name')}", 0)
        headless_ui.active()
    else:
        headless_ui.add_message("Auto-login failed. Please check config/sessionid.", 0)


@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    return templates.TemplateResponse(
        "index.html",
        {
            "request": request,
            "courses": headless_ui.courses,
            "is_active": headless_ui.is_active,
        },
    )


@app.post("/api/login")
def login(req: Request, response: Response, passkey: str = ""):
    expected_passkey = os.environ.get("WEBUI_PASSKEY", "").strip()
    if not expected_passkey:
        return {"status": "success", "message": "Authentication disabled"}

    # Get from JSON body if not in query params
    if not passkey:
        import asyncio

        body = asyncio.run(req.json())
        passkey = body.get("passkey", "")

    if passkey == expected_passkey:
        token = hashlib.sha256(passkey.encode()).hexdigest()
        response.set_cookie(
            key="auth_token", value=token, httponly=True, max_age=86400 * 30
        )
        return {"status": "success"}

    response.status_code = 401
    return {"status": "failed", "message": "Invalid passkey"}


@app.post("/api/logout")
def logout(response: Response):
    response.delete_cookie("auth_token")
    return {"status": "success"}


@app.get("/api/config", dependencies=[Depends(verify_passkey)])
async def get_config():
    import dotenv

    # Read variables from .env to populate the UI form
    env_vals = dotenv.dotenv_values(".env")
    return {
        "json": headless_ui.config,
        "env": {
            "LLM_API_KEY": env_vals.get("LLM_API_KEY", ""),
            "LLM_API_BASE": env_vals.get("LLM_API_BASE", "https://api.openai.com/v1"),
            "LLM_MODEL_NAME": env_vals.get("LLM_MODEL_NAME", "gpt-3.5-turbo"),
            "LLM_PROMPT": env_vals.get(
                "LLM_PROMPT",
                'Extract the question and choices from the text. Return only the correct answer(s) as a JSON list. Example: ["A", "C"] or [1]. Context: {text}',
            ),
        },
    }


from pydantic import BaseModel


class ConfigUpdateRequest(BaseModel):
    sessionid: str
    region: str
    llm_api_key: str
    llm_api_base: str
    llm_model_name: str
    llm_prompt: str


@app.post("/api/config", dependencies=[Depends(verify_passkey)])
def update_config(req: ConfigUpdateRequest):
    import dotenv

    # Update JSON Config
    headless_ui.config["sessionid"] = req.sessionid
    # Coerce region back to an int to prevent type regression
    try:
        headless_ui.config["region"] = int(req.region)
    except ValueError:
        headless_ui.config["region"] = 1

    from Scripts.Utils import get_config_path

    with open(get_config_path(), "w") as f:
        json.dump(headless_ui.config, f, indent=4)

    # Update .env Config
    if not os.path.exists(".env"):
        open(".env", "w").close()
    dotenv.set_key(".env", "LLM_API_KEY", req.llm_api_key)
    dotenv.set_key(".env", "LLM_API_BASE", req.llm_api_base)
    dotenv.set_key(".env", "LLM_MODEL_NAME", req.llm_model_name)
    dotenv.set_key(".env", "LLM_PROMPT", req.llm_prompt)

    # Reload env vars in memory so AISolver picks them up
    os.environ["LLM_API_KEY"] = req.llm_api_key
    os.environ["LLM_API_BASE"] = req.llm_api_base
    os.environ["LLM_MODEL_NAME"] = req.llm_model_name
    os.environ["LLM_PROMPT"] = req.llm_prompt

    return {"status": "success"}


@app.get("/api/logs", dependencies=[Depends(verify_passkey)])
async def get_logs():
    return list(headless_ui.logs)


@app.get("/api/status")
async def get_status():
    status, user_info = headless_ui.check_login()
    return {
        "logged_in": status,
        "user_info": user_info,
        "is_active": headless_ui.is_active,
        "auto_solve": headless_ui.config.get("auto_solve_enabled", False),
    }


from pydantic import BaseModel


class SolveRequest(BaseModel):
    image_path: str


@app.post("/api/solve", dependencies=[Depends(verify_passkey)])
def solve_manual(req: SolveRequest):
    from Scripts.AI import AISolver

    solver = AISolver()

    full_path = os.path.abspath(os.path.join(os.getcwd(), req.image_path))
    downloads_dir = os.path.abspath(os.path.join(os.getcwd(), "downloads"))

    if os.path.commonpath([downloads_dir, full_path]) != downloads_dir:
        return {"error": "Invalid file path"}

    if not os.path.exists(full_path):
        return {"error": "Image file not found"}

    result = solver.solve(full_path)
    return result


@app.post("/api/toggle-auto-solve", dependencies=[Depends(verify_passkey)])
async def toggle_auto_solve():
    current = headless_ui.config.get("auto_solve_enabled", False)
    headless_ui.config["auto_solve_enabled"] = not current
    # Save back to file
    from Scripts.Utils import get_config_path

    with open(get_config_path(), "w") as f:
        json.dump(headless_ui.config, f, indent=4)
    return {"auto_solve": not current}


@app.post("/api/toggle-monitor", dependencies=[Depends(verify_passkey)])
async def toggle_monitor():
    if headless_ui.is_active:
        headless_ui.deactive()
    else:
        headless_ui.active()
    return {"is_active": headless_ui.is_active}


@app.get("/api/lessons", dependencies=[Depends(verify_passkey)])
async def list_lessons():
    # Lazy load downloaded lessons (Structure: downloads/rainclasscache/LessonName/PresentationName/Timestamp)
    lessons_dir = "downloads/rainclasscache"
    if not os.path.exists(lessons_dir):
        return {"lessons": []}

    lessons = []
    for lesson in os.listdir(lessons_dir):
        lesson_path = os.path.join(lessons_dir, lesson)
        if os.path.isdir(lesson_path):
            # presentations are titles
            presentations = [
                p
                for p in os.listdir(lesson_path)
                if os.path.isdir(os.path.join(lesson_path, p))
            ]
            lessons.append({"name": lesson, "presentations": presentations})
    return {"lessons": lessons}


@app.get(
    "/api/slides/{lesson_name}/{presentation_name}",
    dependencies=[Depends(verify_passkey)],
)
async def list_slides(lesson_name: str, presentation_name: str):
    base_dir = os.path.abspath(os.path.join(os.getcwd(), "downloads/rainclasscache"))
    pres_path = os.path.abspath(os.path.join(base_dir, lesson_name, presentation_name))

    if os.path.commonpath([base_dir, pres_path]) != base_dir:
        raise HTTPException(status_code=403, detail="Invalid path")

    if not os.path.exists(pres_path):
        raise HTTPException(status_code=404, detail="Presentation not found")

    # Find the timestamp dir
    timestamps = [
        t for t in os.listdir(pres_path) if os.path.isdir(os.path.join(pres_path, t))
    ]
    if not timestamps:
        return {"images": []}

    # Usually we use the latest timestamp
    latest_ts = sorted(timestamps)[-1]
    img_dir = os.path.join(pres_path, latest_ts)

    images = []
    for img in os.listdir(img_dir):
        if img.endswith((".jpg", ".jpeg", ".png")):
            images.append(
                {
                    "filename": img,
                    "path": f"downloads/rainclasscache/{lesson_name}/{presentation_name}/{latest_ts}/{img}",
                }
            )

    # Sort images by number (e.g. 1.jpg, 2.jpg)
    images.sort(
        key=lambda x: (
            int(os.path.splitext(x["filename"])[0])
            if os.path.splitext(x["filename"])[0].isdigit()
            else 0
        )
    )
    return {"images": images, "timestamp": latest_ts}


@app.get("/thumbnail/{path:path}", dependencies=[Depends(verify_passkey)])
def get_thumbnail(path: str, response: Response):
    """
    Generate and serve a lightweight WebP thumbnail of the image.
    This saves significant bandwidth on previews.
    """
    base_dir = os.path.abspath(os.path.join(os.getcwd(), "downloads"))
    full_path = os.path.abspath(os.path.join(os.getcwd(), path))

    if os.path.commonpath([base_dir, full_path]) != base_dir:
        raise HTTPException(status_code=403, detail="Invalid path")

    if not os.path.exists(full_path):
        raise HTTPException(status_code=404, detail="File not found")

    try:
        # Load image and resize/compress to WebP
        img = Image.open(full_path)
        img.thumbnail((800, 800))  # Resize for web

        img_io = BytesIO()
        img.save(img_io, format="WEBP", quality=65)
        img_io.seek(0)

        # Add strong cache headers
        response.headers["Cache-Control"] = "public, max-age=86400"
        return StreamingResponse(img_io, media_type="image/webp")
    except Exception as e:
        headless_ui.logger.error(f"Failed to generate thumbnail for {path}: {e}")
        raise HTTPException(status_code=500, detail="Failed to generate thumbnail")


if __name__ == "__main__":
    import uvicorn

    # Enforce 1 worker for memory optimization
    uvicorn.run("server:app", host="0.0.0.0", port=8000, workers=1)
