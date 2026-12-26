import json
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

from app.core.config import settings
from app.dependencies import bearer_scheme, get_current_user
from app.genie.workflow import GenieAgent
from app.models import User

router = APIRouter(prefix="/api/chat", tags=["genie"])


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: UUID
    turn_id: UUID
    evaluation: bool = False


def get_agent(request: Request) -> GenieAgent:
    if not hasattr(request.app.state, "genie_agent"):
        request.app.state.genie_agent = GenieAgent(
            settings.mcp_server_url,
            settings.gemini_model,
            settings.google_api_key.get_secret_value() if settings.google_api_key else None,
        )
    return request.app.state.genie_agent


@router.post("")
async def chat(
    payload: ChatRequest,
    user: User = Depends(get_current_user),
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    agent: GenieAgent = Depends(get_agent),
) -> StreamingResponse:
    if credentials is None:
        raise HTTPException(status_code=401, detail="Invalid or missing bearer token")
    conversation_id = str(payload.conversation_id)
    user_id = user.id
    token = credentials.credentials

    async def events():
        yield "event: conversation\ndata: " + json.dumps({"conversation_id": conversation_id}) + "\n\n"
        stream = (agent.stream_turn(user_id, conversation_id, token, payload.message, str(payload.turn_id), evaluation=True)
              if payload.evaluation else agent.stream_turn(user_id, conversation_id, token, payload.message, str(payload.turn_id)))
        async for event in stream:
            yield "event: " + event["type"] + "\ndata: " + json.dumps(event) + "\n\n"
        yield "event: done\ndata: {}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})