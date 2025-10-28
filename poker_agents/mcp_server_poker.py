"""
Main FastAPI application for the poker server.
"""

import sys
import os
from contextlib import asynccontextmanager
import asyncio

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi_mcp import FastApiMCP
from loguru import logger
from mcp.server.sse import SseServerTransport
from starlette.routing import Mount

# Add parent directory to path to import the Deck class
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Configure logging using our utility
from poker_agents.api.routes import mcp
from poker_agents.utils.logging_utils import get_logger
get_logger()

# Import app configuration
from poker_agents.config import SERVER_HOST, SERVER_PORT, SERVER_VERSION
# from poker_agents.api.routes import router
from poker_agents.services.poker_game_service import periodic_cleanup

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Setup and teardown for the FastAPI application"""
    # Startup: Schedule periodic cleanup
    logger.info("Starting Poker Server...")
    cleanup_task = asyncio.create_task(periodic_cleanup())
    yield
    # Shutdown: Cancel the cleanup task
    logger.info("Shutting down Poker Server...")
    cleanup_task.cancel()
    try:
        await cleanup_task
    except asyncio.CancelledError:
        pass

# Create FastAPI application
app = FastAPI(
    title="Poker Server", 
    description="Poker game server API",
    version=SERVER_VERSION,
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Create SSE transport instance for handling server-sent events
sse = SseServerTransport("/messages/")

# Mount the /messages path to handle SSE message posting
app.router.routes.append(Mount("/messages", app=sse.handle_post_message))

# Add documentation for the /messages endpoint
@app.get("/messages", tags=["MCP"], include_in_schema=True)
def messages_docs():
    """
    Messages endpoint for SSE communication

    This endpoint is used for posting messages to SSE clients.
    Note: This route is for documentation purposes only.
    The actual implementation is handled by the SSE transport.
    """
    pass  # This is just for documentation, the actual handler is mounted above

@app.get("/sse", tags=["MCP"])
async def handle_sse(request: Request):
    """
    SSE endpoint that connects to the MCP server

    This endpoint establishes a Server-Sent Events connection with the client
    and forwards communication to the Model Context Protocol server.
    """
    # Use sse.connect_sse to establish an SSE connection with the MCP server
    async with sse.connect_sse(request.scope, request.receive, request._send) as (
        read_stream,
        write_stream,
    ):
        # Run the MCP server with the established streams
        await mcp._mcp_server.run(
            read_stream,
            write_stream,
            mcp._mcp_server.create_initialization_options(),
        )

import poker_agents.api.routes


# Run the server
if __name__ == "__main__":
    logger.info(f"Starting server on {SERVER_HOST}:{SERVER_PORT}")
    uvicorn.run("mcp_server_poker:app", host=SERVER_HOST, port=SERVER_PORT, reload=False)