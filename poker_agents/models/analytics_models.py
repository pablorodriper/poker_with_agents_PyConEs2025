"""
Analytics data models for tracking poker game events and player statistics.
"""

from typing import List, Dict, Optional, Any, Union
from pydantic import BaseModel, Field
from datetime import datetime
from enum import Enum

from .enums import Action, GameStage


class ActionType(str, Enum):
    """Extended action types for analytics"""
    FOLD = "fold"
    CHECK = "check"
    CALL = "call"
    BET = "bet"
    RAISE = "raise"
    ALL_IN = "all_in"
    
    # Special events
    POST_SMALL_BLIND = "post_small_blind"
    POST_BIG_BLIND = "post_big_blind"
    WIN_HAND = "win_hand"
    GAME_START = "game_start"
    GAME_END = "game_end"
    HAND_START = "hand_start"
    HAND_END = "hand_end"
    STAGE_CHANGE = "stage_change"


class PlayerActionLog(BaseModel):
    """Log entry for a single player action"""
    timestamp: datetime = Field(default_factory=datetime.now)
    hand_number: int
    game_stage: GameStage
    player_id: str
    player_name: str
    action_type: ActionType
    amount: int = 0  # Amount bet/raised/called
    chips_before: int  # Chips before the action
    chips_after: int   # Chips after the action
    pot_before: int    # Pot size before action
    pot_after: int     # Pot size after action
    position: int      # Player's position in the hand (0 = dealer)
    is_all_in: bool = False
    additional_data: Dict[str, Any] = Field(default_factory=dict)


class HandSummary(BaseModel):
    """Summary of a complete hand"""
    hand_number: int
    start_time: datetime
    end_time: Optional[datetime] = None
    players_at_start: List[str]  # Player IDs
    dealer_position: int
    small_blind_amount: int
    big_blind_amount: int
    community_cards: List[str] = Field(default_factory=list)
    final_pot: int = 0
    winners: List[Dict[str, Any]] = Field(default_factory=list)  # {player_id, name, amount_won, hand_rank}
    total_actions: int = 0
    stages_reached: List[GameStage] = Field(default_factory=list)
    duration_seconds: Optional[float] = None


class PlayerGameStats(BaseModel):
    """Statistics for a player across the entire game"""
    player_id: str
    player_name: str
    hands_played: int = 0
    hands_won: int = 0
    total_winnings: int = 0  # Net winnings/losses
    total_wagered: int = 0   # Total amount put into pots
    starting_chips: int = 1000  # Default starting chips
    ending_chips: int = 1000    # Default ending chips
    
    # Action counts
    folds: int = 0
    checks: int = 0
    calls: int = 0
    bets: int = 0
    raises: int = 0
    all_ins: int = 0
    
    # Advanced stats
    vpip: float = 0.0  # Voluntarily put money in pot %
    pfr: float = 0.0   # Pre-flop raise %
    aggression_factor: float = 0.0  # (bets + raises) / calls
    showdown_win_rate: float = 0.0
    
    first_place_finishes: int = 0
    final_position: Optional[int] = None


class GameSession(BaseModel):
    """Complete game session analytics"""
    session_id: str
    start_time: datetime
    end_time: Optional[datetime] = None
    total_hands: int = 0
    total_players: int = 0
    initial_chip_stack: int = 1000  # Default starting chips
    blind_structure: Dict[str, int] = Field(default_factory=dict)  # {"small": 5, "big": 10}
    
    # All logged actions
    action_log: List[PlayerActionLog] = Field(default_factory=list)
    
    # Hand summaries
    hand_summaries: List[HandSummary] = Field(default_factory=list)
    
    # Player statistics
    player_stats: Dict[str, PlayerGameStats] = Field(default_factory=dict)
    
    # Game events
    events: List["GameEvent"] = Field(default_factory=list)
    
    # Game outcome
    final_rankings: List[Dict[str, Any]] = Field(default_factory=list)  # Final chip rankings
    winner_id: Optional[str] = None
    duration_minutes: Optional[float] = None


class ChipMovement(BaseModel):
    """Track chip movements for graphing"""
    timestamp: datetime
    hand_number: int
    player_id: str
    player_name: str
    chips: int
    pot_size: int
    action_context: str  # Brief description of what caused this chip change


class GameEvent(BaseModel):
    """Generic game event for logging"""
    timestamp: datetime = Field(default_factory=datetime.now)
    event_type: str
    hand_number: int
    description: str
    data: Dict[str, Any] = Field(default_factory=dict)