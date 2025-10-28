"""
API routes for the poker game.
"""
import os
import sys
import time
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import APIRouter, HTTPException, BackgroundTasks, Depends, status
from ..models.game_models import JoinRequest, JoinResponse, GameStateResponse, ActionRequest
from ..services.poker_game_service import poker_game
from .dependencies import verify_session

router = APIRouter()

@router.post("/join", response_model=JoinResponse)
async def join_game(join_request: JoinRequest):
    """Join the poker game"""
    player_id, session_id = await poker_game.add_player(
        join_request.player_name, 
        join_request.session_id
    )
    
    return JoinResponse(
        player_id=player_id,
        session_id=session_id,
        message=f"Welcome to the poker table, {join_request.player_name}!"
    )

@router.post("/reconnect")
async def reconnect_player(player_id: str, session_id: str):
    """Reconnect to the game with an existing session"""
    success = await poker_game.reconnect_player(player_id, session_id)
    
    if success:
        return {"status": "success", "message": "Successfully reconnected"}
    else:
        return {"status": "error", "message": "Failed to reconnect"}

@router.get("/game-state", response_model=GameStateResponse)
async def get_game_state(player_id: str, session_id: str, last_update: float = 0):
    """Get the current game state - used for polling by clients"""
    return await poker_game.poll_game_state(player_id, session_id, last_update)

@router.get("/game/status")
async def public_game_status():
    """Public game status snapshot for monitoring/analytics tools.

    Does not require player/session context and hides private cards unless showdown.
    """
    return {"state": poker_game.get_public_game_state(), "timestamp": time.time()}

@router.post("/action")
async def submit_action(player_id: str, session_id: str, action_request: ActionRequest):
    """Submit a player action"""
    return await poker_game.submit_action(player_id, session_id, action_request)

@router.post("/start-game")
async def start_game(background_tasks: BackgroundTasks):
    """Start a new poker game"""
    background_tasks.add_task(poker_game.check_inactivity)
    return await poker_game.start_game()

@router.get("/players")
async def get_players():
    """Get list of connected players"""
    connected = [
        {"id": p_id, "name": p.name, "chips": p.chips}
        for p_id, p in poker_game.state.players.items() 
        if p.connected
    ]
    return {"connected_players": connected, "count": len(connected)}

@router.get("/")
async def root():
    """Server information"""
    from ..config import SERVER_VERSION
    return {
        "message": f"Poker Server API {SERVER_VERSION} is running. Use API endpoints to play.",
        "version": SERVER_VERSION,
        "connected_players": len([p for p in poker_game.state.players.values() if p.connected])
    }

@router.get("/analytics/export")
async def export_analytics():
    """Export analytics data from the current game session"""
    analytics_service = poker_game.get_analytics_service()
    
    if not analytics_service:
        raise HTTPException(status_code=404, detail="No analytics service found")
    
    # Get analytics data
    session_data = analytics_service.get_session_data()
    chip_history = analytics_service.get_chip_history()
    
    return {
        "session_data": session_data.model_dump(),
        "chip_history": [movement.model_dump() for movement in chip_history],
        "analytics_summary": {
            "total_actions": len(session_data.action_log),
            "total_hands": session_data.total_hands,
            "players_tracked": list(session_data.player_stats.keys()),
            "session_id": analytics_service.session_id
        }
    }

@router.post("/analytics/export-files")
async def export_analytics_files(base_filename: str = None):
    """Export analytics data to files on the server"""
    analytics_service = poker_game.get_analytics_service()
    
    if not analytics_service:
        raise HTTPException(status_code=404, detail="No analytics service found")
    
    # Export using the poker game's export method
    poker_game.export_analytics(base_filename)
    
    return {
        "status": "success",
        "message": "Analytics files exported successfully",
        "session_id": analytics_service.session_id,
        "total_actions": len(analytics_service.session.action_log)
    }


from mcp.server.fastmcp import FastMCP
mcp = FastMCP("poker")


# MCP specific routes
@mcp.tool()
async def mcp_fold(player_id: str, session_id: str):
    """Submit a fold action. When you want to give up your hand.
    
    Args:
        player_id (str): The ID of the player.
        session_id (str): The session ID.
    """
    action_request = ActionRequest(action="fold")
    return await poker_game.submit_action(player_id, session_id, action_request)

@mcp.tool()
async def mcp_check(player_id: str, session_id: str):
    """Submit a check action. When you want to pass the action to the next player without betting.
    
    Args:
        player_id (str): The ID of the player.
        session_id (str): The session ID.
    """
    action_request = ActionRequest(action="check")
    return await poker_game.submit_action(player_id, session_id, action_request)

@mcp.tool()
async def mcp_call(player_id: str, session_id: str):
    """Submit a call action. When you want to match the current highest bet.
    
    Args:
        player_id (str): The ID of the player.
        session_id (str): The session ID.
    """
    action_request = ActionRequest(action="call")
    return await poker_game.submit_action(player_id, session_id, action_request)

@mcp.tool()
async def mcp_bet(player_id: str, session_id: str, amount: int):
    """Submit a bet action. When you want to place a bet.
    If you want to all in, use the raise action with the maximum amount.
    
    Args:
        player_id (str): The ID of the player.
        session_id (str): The session ID.
        amount (int): The amount to bet. The amount must follow the formula:
            min(current_bet + big_blind, player.chips + player.bet)
    """
    action_request = ActionRequest(action="bet", amount=amount)
    return await poker_game.submit_action(player_id, session_id, action_request)

@mcp.tool()
async def mcp_raise(player_id: str, session_id: str, amount: int):
    """Submit a raise action. When you want to increase the current highest bet.
    If you want to all in, use the raise action with the maximum amount.
    
    Args:
        player_id (str): The ID of the player.
        session_id (str): The session ID.
        amount (int): The amount to raise.
    """
    action_request = ActionRequest(action="raise", amount=amount)
    return await poker_game.submit_action(player_id, session_id, action_request)

# @mcp.tool()
# async def mcp_all_in(player_id: str, session_id: str):
#     """Submit an all-in action
    
#     Args:
#         player_id (str): The ID of the player.
#         session_id (str): The session ID.
#     """
#     action_request = ActionRequest(action="all_in")
#     return await poker_game.submit_action(player_id, session_id, action_request)


# Include the router in the main application
from mcp_server_poker import app
app.include_router(router)

if __name__ == "__main__":
    # Initialize and run the server
    mcp.run(transport="sse")