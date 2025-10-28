"""
Message service for handling player notifications.
"""

from typing import Dict, List, Optional
import time

from ..models.game_models import GameMessage

class MessageService:
    """Service for managing player messages and notifications"""
    
    def __init__(self):
        """Initialize the message service"""
        self.messages: Dict[str, List[GameMessage]] = {}  # Player ID -> list of messages
    
    def add_message(self, player_id: str, msg_type: str, content: str):
        """Add a message to a player's message queue"""
        if player_id in self.messages:
            self.messages[player_id].append(
                GameMessage(type=msg_type, message=content)
            )
    
    def add_broadcast_message(self, player_ids: List[str], msg_type: str, content: str):
        """Add the same message to multiple players' queues"""
        for player_id in player_ids:
            self.add_message(player_id, msg_type, content)
    
    def get_messages(self, player_id: str) -> List[GameMessage]:
        """Get all pending messages for a player without clearing them"""
        if player_id not in self.messages:
            return []
        return self.messages[player_id].copy()
    
    def get_and_clear_messages(self, player_id: str) -> List[GameMessage]:
        """Get and clear all pending messages for a player"""
        if player_id not in self.messages:
            return []
        
        messages = self.messages[player_id].copy()
        self.messages[player_id] = []
        return messages
    
    def clear_messages(self, player_id: str):
        """Clear all messages for a player"""
        if player_id in self.messages:
            self.messages[player_id] = []
    
    def initialize_player(self, player_id: str):
        """Initialize message queue for a new player"""
        if player_id not in self.messages:
            self.messages[player_id] = []
    
    def remove_player(self, player_id: str):
        """Remove a player's message queue"""
        if player_id in self.messages:
            del self.messages[player_id]