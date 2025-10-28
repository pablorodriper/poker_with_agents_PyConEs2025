"""
Data models for the poker game.
"""

from typing import List, Dict, Optional, Any
from pydantic import BaseModel
import time

from ..config import INITIAL_CHIPS, SMALL_BLIND, BIG_BLIND
from .enums import Action, GameStage


class Player(BaseModel):
    """Player model representing a poker player"""
    id: str
    name: str
    chips: int = INITIAL_CHIPS
    cards: List[str] = []
    bet: int = 0
    folded: bool = False
    all_in: bool = False
    last_action: Optional[Action] = None
    connected: bool = True
    disconnect_time: Optional[float] = None  # Time when player disconnected
    session_id: Optional[str] = None  # Track session for reconnection
    last_active: float = 0  # Timestamp of last activity
    is_playing: bool = True  # Whether the player still has chips and can play


class GameState(BaseModel):
    """Game state model representing the current state of the poker game"""
    players: Dict[str, Player] = {}
    stage: GameStage = GameStage.WAITING
    deck: List[str] = []
    community_cards: List[str] = []
    pot: int = 0
    current_bet: int = 0
    dealer_position: int = 0
    current_player_index: int = 0
    active_players: List[str] = []
    last_raise: int = 0
    small_blind: int = SMALL_BLIND
    big_blind: int = BIG_BLIND
    winners: List[Dict[str, Any]] = []
    hand_number: int = 0  # Track hand number for statistics
    last_update: float = 0  # Timestamp of last state update


class ActionRequest(BaseModel):
    """Player action request model"""
    action: Action
    amount: int = 0


class JoinRequest(BaseModel):
    """Player join request model"""
    player_name: str
    session_id: Optional[str] = None


class JoinResponse(BaseModel):
    """Join response model"""
    player_id: str
    session_id: str
    message: str


class GameMessage(BaseModel):
    """Message model for client-side events"""
    type: str
    message: str
    timestamp: float = time.time()


class GameStateResponse(BaseModel):
    """Game state response with messages"""
    state: Dict[str, Any]
    messages: List[GameMessage] = []
    your_turn: bool = False
    valid_actions: Optional[Dict[str, Any]] = None
