"""FastAPI routes for building and browsing code knowledge graphs."""

from pathlib import Path
import os

import uvicorn
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, PlainTextResponse

from code_fabric.app.schemas import BuildRequest, BAChatRequest, BAChatResponse

from code_fabric.code_knowledge_agent import RepoBAChatbot
# from code_fabric.react_agent import RepoBAChatbot
from code_fabric.utils.browser_views import VIEW_QUERIES, browser_view_url
from code_fabric.utils.graph_pipeline import build_repository_graph
from code_fabric.utils.logging import get_logger, log_call
from code_fabric.utils.redis import RedisMemory

import warnings

# Ignore all warnings
warnings.filterwarnings("ignore")

STATIC_DIR = Path(__file__).resolve().parents[1] / "static"
app = FastAPI(title="Code Knowledge Graph", docs_url="/api/docs", redoc_url=None)
logger = get_logger(__name__)


@app.get("/", include_in_schema=False)
@log_call(logger)
def home() -> FileResponse:
	return FileResponse(STATIC_DIR / "index.html")


@app.get("/ba-chat", include_in_schema=False)
@log_call(logger)
def ba_chat_page() -> FileResponse:
	return FileResponse(STATIC_DIR / "ba_chat.html")


# Live Coding Assistant — temporarily disabled
# @app.get("/live-coding", include_in_schema=False)
# @log_call(logger)
# def live_coding_page() -> FileResponse:
# 	return FileResponse(STATIC_DIR / "live_coding.html")


@app.post("/api/build")
@log_call(logger)
def build_graph(request: BuildRequest) -> dict[str, object]:
	try:
		logger.info("Starting repository graph build request")
		result = build_repository_graph(
			request.repository,
			request.neo4j_uri,
			request.neo4j_username,
			request.neo4j_password.get_secret_value(),
			request.neo4j_database,
			request.branch,
			git_token=request.git_token.get_secret_value() if request.git_token else None,
		)
		return {
			**result,
			"browser_urls": {
				view: browser_view_url(request.neo4j_browser_url, result["repository"], view, request.neo4j_database)
				for view in VIEW_QUERIES
			},
		}
	except Exception as error:
		logger.error("Graph build request failed exception_type=%s", type(error).__name__)
		raise HTTPException(status_code=400, detail=str(error)) from error


@app.post("/api/ba-chat", response_model=BAChatResponse)
@log_call(logger)
def ba_chat(request: BAChatRequest) -> BAChatResponse:
	try:
		logger.info("Code Knowledge Agent request received session_id=%s", request.session_id)
		password = request.neo4j_password.get_secret_value() if request.neo4j_password else None

		chatbot = RepoBAChatbot(
			uri=request.neo4j_uri,
			username=request.neo4j_username,
			password=password or None,
			database=request.neo4j_database,
		)

		try:
			response = chatbot.ask(request.question, session_id=request.session_id)

			return BAChatResponse(
				session_id=request.session_id,
				question=response["question"],
				answer=response["answer"],
				evidence=response.get("evidence", []),
				usage=response.get("usage", {}),
				steps=response.get("steps", []),
				documents=response.get("documents", []),
			)
		finally:
			chatbot.close()

	except Exception as error:
		logger.error(
			"Code Knowledge Agent request failed exception_type=%s",
			type(error).__name__,
		)
		raise HTTPException(
			status_code=400,
			detail=f"Unable to process the Code Knowledge Agent request: {str(error)}",
		) from error


@app.get("/api/ba-chat/sessions/{session_id}")
@log_call(logger)
def get_ba_chat_session(session_id: str) -> dict[str, object]:
	memory = RedisMemory()
	return {"session_id": session_id, "history": memory.get_history(session_id, limit=50)}


@app.delete("/api/ba-chat/sessions/{session_id}")
@log_call(logger)
def delete_ba_chat_session(session_id: str) -> dict[str, str]:
	memory = RedisMemory()
	memory.clear_history(session_id)
	return {"status": "cleared", "session_id": session_id}


@app.get("/api/documents/{filename}")
@log_call(logger)
def download_document(filename: str):
	"""Download a generated archetype document by filename."""
	# Prevent path traversal — only allow filenames, not paths
	if "/" in filename or "\\" in filename or ".." in filename:
		raise HTTPException(status_code=400, detail="Invalid filename")
	doc_dir = Path("generated_documents").resolve()
	# Search all archetype subdirectories for the file
	for child in doc_dir.iterdir():
		if child.is_dir():
			candidate = child / filename
			if candidate.exists():
				return FileResponse(
					path=str(candidate),
					media_type="text/markdown",
					filename=filename,
					headers={"Content-Disposition": f"attachment; filename={filename}"},
				)
	raise HTTPException(status_code=404, detail=f"Document '{filename}' not found")


# ── WebSocket: streaming chat with live step/usage/document events ──────────

import asyncio
import json


@app.websocket("/ws/chat")
async def ws_chat(websocket: WebSocket):
	"""Stream chat responses with real-time step, token usage, and document events."""
	await websocket.accept()
	logger.info("WebSocket chat connection accepted")

	try:
		while True:
			raw = await websocket.receive_text()
			data = json.loads(raw)
			question = data.get("question", "").strip()
			session_id = data.get("session_id", "default")

			if not question:
				await websocket.send_json({"type": "error", "message": "Empty question"})
				continue

			# Build connection config from the incoming message
			password = data.get("neo4j_password") or None

			chatbot = RepoBAChatbot(
				uri=data.get("neo4j_uri", "bolt://localhost:7687"),
				username=data.get("neo4j_username", "neo4j"),
				password=password,
				database=data.get("neo4j_database"),
			)

			# WebSocket-safe event emitter using asyncio
			loop = asyncio.get_event_loop()

			def on_event(event: dict) -> None:
				"""Send a streaming event to the WebSocket client."""
				try:
					# Use run_coroutine_threadsafe since ask() is sync but runs
					# in a thread pool via run_in_executor below.
					fut = asyncio.run_coroutine_threadsafe(
						websocket.send_json(event), loop
					)
					fut.result(timeout=5)
				except Exception as exc:
					logger.debug("WebSocket event send failed: %s", exc)

			try:
				# Run the blocking ask() in a thread so the event loop stays free
				result = await asyncio.to_thread(
					chatbot.ask, question, session_id, on_event
				)
			except Exception as exc:
				logger.error("WebSocket ask() failed: %s", exc)
				await websocket.send_json({"type": "error", "message": str(exc)})
			finally:
				chatbot.close()

	except WebSocketDisconnect:
		logger.info("WebSocket chat connection closed by client")
	except Exception as exc:
		logger.error("WebSocket chat error: %s", exc)
	finally:
		try:
			await websocket.close()
		except Exception:
			pass




def main() -> None:
	uvicorn.run(
		"code_fabric.app.main:app",
		host=os.getenv("CODEFABRIC_HOST", "127.0.0.1"),
		port=int(os.getenv("CODEFABRIC_PORT", "8000")),
		reload=False,
	)


if __name__ == "__main__":
	main()