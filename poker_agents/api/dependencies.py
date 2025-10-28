"""
API dependencies for the poker game.
"""

from fastapi import HTTPException, Depends, status
from ..services.poker_game_service import poker_game

async def verify_session(player_id: str, session_id: str):
    """Verify the player's session"""
    if player_id not in poker_game.state.players:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Player not found"
        )

    player = poker_game.state.players[player_id]
    if player.session_id != session_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid session ID"
        )

    return player_id, session_id