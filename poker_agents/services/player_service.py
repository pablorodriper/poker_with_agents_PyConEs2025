"""
Player service for managing player-related operations.
"""

from typing import Dict, List, Optional, Tuple
import time
import random
from uuid import uuid4
from fastapi import HTTPException, status

from ..models.game_models import Player
from ..config import INITIAL_CHIPS, RECONNECT_TIMEOUT


class PlayerService:
    """Service for managing player operations"""
    
    def __init__(self):
        """Initialize the player service"""
        self.player_sessions: Dict[str, str] = {}  # Map player_id to session_id
    
    def create_player(self, player_name: str, session_id: Optional[str] = None) -> Tuple[str, str, Player]:
        """
        Create a new player.
        
        Args:
            player_name: The name of the player
            session_id: Optional existing session ID
            
        Returns:
            Tuple of (player_id, session_id, Player object)
        """
        # Generate player ID and session if needed
        player_id = str(uuid4())
        if not session_id:
            session_id = f"session_{random.randint(1000, 9999)}_{int(time.time())}"
        
        # Create new player
        player = Player(
            id=player_id,
            name=player_name,
            session_id=session_id,
            last_active=time.time(),
            is_playing=True  # New players start as playing
        )
        
        # Store session
        self.player_sessions[player_id] = session_id
        
        return player_id, session_id, player
    
    def validate_session(self, player_id: str, session_id: str, players: Dict[str, Player]) -> Player:
        """
        Validate a player's session.
        
        Args:
            player_id: The player's ID
            session_id: The session ID to validate
            players: Dictionary of all players
            
        Returns:
            The player object if valid
            
        Raises:
            HTTPException if player not found or session invalid
        """
        if player_id not in players:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Player not found"
            )
        
        player = players[player_id]
        
        if player.session_id != session_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid session ID"
            )
        
        return player
    
    def update_player_activity(self, player: Player):
        """
        Update a player's activity timestamp.
        
        Args:
            player: The player to update
        """
        player.last_active = time.time()
        player.connected = True
        if player.disconnect_time is not None:
            player.disconnect_time = None
    
    def handle_player_disconnection(self, player: Player):
        """
        Handle a player disconnection.
        
        Args:
            player: The player who disconnected
        """
        player.connected = False
        player.disconnect_time = time.time()
    
    def is_player_active(self, player: Player, current_time: float, timeout: float) -> bool:
        """
        Check if a player is active.
        
        Args:
            player: The player to check
            current_time: Current timestamp
            timeout: Timeout duration in seconds
            
        Returns:
            True if the player is active, False otherwise
        """
        return player.connected and (current_time - player.last_active <= timeout)
    
    def can_reconnect(self, player: Player, current_time: float) -> bool:
        """
        Check if a disconnected player can reconnect.
        
        Args:
            player: The player to check
            current_time: Current timestamp
            
        Returns:
            True if the player can reconnect, False otherwise
        """
        return not player.connected and player.disconnect_time and (current_time - player.disconnect_time <= RECONNECT_TIMEOUT)
    
    def reset_player_for_new_hand(self, player: Player):
        """
        Reset a player's state for a new hand.
        
        Args:
            player: The player to reset
        """
        player.cards = []
        player.bet = 0
        player.folded = False
        player.all_in = False
        player.last_action = None