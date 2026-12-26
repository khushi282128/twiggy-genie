from contextlib import asynccontextmanager

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.routing import Route

from app.routers import auth, catalog, chat, commerce, eval, profile
from app.mcp_server import MCPGateway, create_mcp_server


@asynccontextmanager
async def lifespan(app: FastAPI):
	server = create_mcp_server()
	app.state.mcp_http = server.streamable_http_app()
	async with server.session_manager.run():
		yield

app = FastAPI(title="Twiggy Genie API", version="0.1.0", lifespan=lifespan)
app.router.routes.append(Route("/mcp", endpoint=MCPGateway(app)))
app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(eval.router)
app.include_router(catalog.router)
app.include_router(commerce.router)
app.include_router(chat.router)

@app.api_route("/api", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"], include_in_schema=False)
async def unknown_api_root():
	raise HTTPException(status_code=404, detail="API route not found")


@app.api_route("/api/{full_path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"], include_in_schema=False)
async def unknown_api_path(full_path: str):
	raise HTTPException(status_code=404, detail="API route not found")


@app.api_route("/mcp", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"], include_in_schema=False)
async def invalid_exact_mcp_method():
	raise HTTPException(status_code=404, detail="MCP route not found")


@app.api_route("/mcp/{full_path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"], include_in_schema=False)
async def unknown_mcp_path(full_path: str):
	raise HTTPException(status_code=404, detail="MCP route not found")


frontend_dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"


def resolve_frontend_file(full_path: str, dist: Path) -> Path | None:
	if dist.is_symlink():
		raise HTTPException(status_code=404, detail="Invalid frontend build")
	try:
		dist_resolved = dist.resolve(strict=True)
	except (FileNotFoundError, RuntimeError, OSError):
		raise HTTPException(status_code=404, detail="Frontend build not found")

	if full_path:
		candidate_path = Path(full_path)
		if candidate_path.is_absolute() or ".." in candidate_path.parts or "\\" in full_path:
			raise HTTPException(status_code=404, detail="Invalid frontend path")
		candidate = (dist_resolved / candidate_path).resolve(strict=False)
		try:
			candidate.relative_to(dist_resolved)
		except ValueError:
			raise HTTPException(status_code=404, detail="Invalid frontend path")
		if candidate.is_file():
			return candidate
		return None

	index = (dist_resolved / "index.html").resolve(strict=False)
	try:
		index.relative_to(dist_resolved)
	except ValueError:
		raise HTTPException(status_code=404, detail="Invalid frontend path")
	return index if index.is_file() else None


if frontend_dist.is_dir():
	assets_dir = frontend_dist / "assets"
	if assets_dir.is_dir():
		app.mount("/assets", StaticFiles(directory=assets_dir, follow_symlink=False), name="frontend-assets")

	@app.get("/{full_path:path}", include_in_schema=False)
	async def frontend(full_path: str):
		candidate = resolve_frontend_file(full_path, frontend_dist)
		if candidate is not None:
			return FileResponse(candidate)
		index = resolve_frontend_file("", frontend_dist)
		if index is not None:
			return FileResponse(index)
		raise HTTPException(status_code=404, detail="Frontend build not found")