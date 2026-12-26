from contextlib import asynccontextmanager
from datetime import timedelta
from ipaddress import ip_address
from typing import Any, AsyncIterator
from urllib.parse import urlsplit

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


class MCPToolError(Exception):
    pass


def public_tool_error(error: MCPToolError) -> str:
    message = str(error)
    allowed = {
        "The dish conflicts with your diet or allergens.",
        "The cart exceeds your active budget.",
        "The confirmation is expired or no longer valid. Preview the cart again.",
        "The restaurant is currently unavailable.",
        "The requested item or order was not found.",
        "The requested action could not be completed. Check your cart before retrying.",
        "The tool returned an unexpected response.",
    }
    if message not in allowed:
        return "The requested action could not be completed. Check your cart before retrying."
    if message == "The cart exceeds your active budget.":
        return "The cart exceeds your active budget. Your cart was not changed."
    return message


def _validate_mcp_url(url: str) -> None:
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Invalid MCP server URL")
    if parsed.scheme == "http":
        try:
            is_local = ip_address(parsed.hostname).is_loopback
        except ValueError:
            is_local = parsed.hostname.lower() == "localhost"
        if not is_local:
            raise ValueError("Remote MCP connections require HTTPS")


def _safe_tool_error(result: Any) -> str:
    text = " ".join(getattr(item, "text", "") for item in result.content).casefold()
    if "allergen" in text or "diet" in text:
        return "The dish conflicts with your diet or allergens."
    if "budget" in text:
        return "The cart exceeds your active budget."
    if "expired" in text or "stale" in text or "already used" in text:
        return "The confirmation is expired or no longer valid. Preview the cart again."
    if "closed" in text or "unavailable" in text:
        return "The restaurant is currently unavailable."
    if "not found" in text:
        return "The requested item or order was not found."
    return "The requested action could not be completed. Check your cart before retrying."


class GenieMCPClient:
    def __init__(self, session: ClientSession):
        self._session = session

    async def list_tools(self) -> list:
        result = await self._session.list_tools()
        return result.tools

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        result = await self._session.call_tool(
            name, arguments, read_timeout_seconds=timedelta(seconds=20)
        )
        if result.isError:
            raise MCPToolError(_safe_tool_error(result))
        if result.structuredContent is None:
            raise MCPToolError("The tool returned an unexpected response.")
        return result.structuredContent


@asynccontextmanager
async def connect_mcp(url: str, token: str) -> AsyncIterator[GenieMCPClient]:
    _validate_mcp_url(url)
    async with httpx.AsyncClient(
        headers={"Authorization": f"Bearer {token}"},
        timeout=httpx.Timeout(20.0),
    ) as client:
        async with streamable_http_client(
            url, http_client=client, terminate_on_close=False
        ) as (read_stream, write_stream, _):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                yield GenieMCPClient(session)