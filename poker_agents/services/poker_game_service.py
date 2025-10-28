"""
Main poker game service that manages the game state and logic.
"""
import traceback
import random
import asyncio
import time
from uuid import uuid4
from typing import Dict, List, Optional, Tuple, Any
from fastapi import HTTPException, status

from ..models.enums import Action, GameStage, HandRank
from ..models.game_models import Player, GameState, GameMessage, ActionRequest, GameStateResponse
from ..config import (
    INITIAL_CHIPS, SMALL_BLIND, BIG_BLIND, MIN_PLAYERS, MAX_PLAYERS,
    PLAYER_TIMEOUT, RECONNECT_TIMEOUT, PLAYER_ACTIVITY_TIMEOUT, POLLING_DELAY, SERVER_VERSION
)
from .hand_evaluation_service import evaluate_hand, get_card_name
from .message_service import MessageService
from .player_service import PlayerService
from .game_analytics_service import GameAnalyticsService
from ..models.Deck import Deck

from loguru import logger

class PokerGame:
    """Main poker game manager class that handles game state and logic"""
    
    def __init__(self):
        self.state = GameState()
        self.deck = Deck()
        self.game_lock = asyncio.Lock()
        self.waiting_for_action = asyncio.Event()
        self.current_action: Optional[Dict[str, Any]] = None
        
        # Service instances
        self.player_service = PlayerService()
        self.message_service = MessageService()
        self.analytics_service = GameAnalyticsService()
        
        # For action timeouts
        self.action_timeouts: Dict[str, asyncio.Task] = {}
    
    def is_player_turn(self, player_id: str) -> bool:
        """Check if it's a specific player's turn"""
        return self.get_current_player_id() == player_id

    def _validate_player_and_session(self, player_id: str, session_id: str) -> Player:
        """Validate player exists and session is valid"""
        return self.player_service.validate_session(player_id, session_id, self.state.players)
    
    def get_current_player_id(self) -> Optional[str]:
        """Get the ID of the current player whose turn it is"""
        if (self.state.stage != GameStage.WAITING and 
            self.state.stage != GameStage.SHOWDOWN and
            self.state.active_players):
            # Ensure current player index is valid
            if self.state.current_player_index >= len(self.state.active_players):
                self.state.current_player_index = 0
            current_idx = self.state.current_player_index % len(self.state.active_players)
            return self.state.active_players[current_idx]
        return None
    
    @property
    def player_sessions(self):
        """Compatibility property for tests - access player sessions through player_service"""
        return self.player_service.player_sessions
    
    @property
    def messages(self):
        """Compatibility property for tests - access messages through message_service"""
        return self.message_service.messages
    
    def evaluate_hand(self, cards: List[str]) -> Dict[str, Any]:
        """Compatibility method for tests - delegate to hand evaluation service"""
        from .hand_evaluation_service import evaluate_hand
        return evaluate_hand(cards)

    async def add_player(self, player_name: str, session_id: Optional[str] = None) -> Tuple[str, str]:
        """Add a player to the game"""
        async with self.game_lock:
            # Generate player ID and session if needed
            player_id, session_id, player = self.player_service.create_player(player_name, session_id)
            
            # Check if game is already full
            if len(self.state.players) >= MAX_PLAYERS:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Game is full"
                )
            
            # Check if game is in progress
            if self.state.stage != GameStage.WAITING:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST, 
                    detail="Game in progress, cannot join now"
                )
                
            # Add player to game state
            self.state.players[player_id] = player
            
            # Add to active players list since new players have chips
            if player_id not in self.state.active_players:
                self.state.active_players.append(player_id)
            
            # Initialize message queue for this player
            self.message_service.initialize_player(player_id)
            
            # Log join
            logger.info(f"New player joined: {player_name} (ID: {player_id})")
            
            # Add welcome message
            self.message_service.add_message(player_id, "welcome", f"Welcome to the poker table, {player_name}!")
            
            # Update game state timestamp
            self.state.last_update = time.time()
            
            return player_id, session_id

    async def reconnect_player(self, player_id: str, session_id: str) -> bool:
        """Reconnect a disconnected player using their session ID"""
        async with self.game_lock:
            player = self._validate_player_and_session(player_id, session_id)
                
            # Update player connection state
            self.player_service.update_player_activity(player)
            
            # Initialize message queue if needed
            self.message_service.initialize_player(player_id)
                
            # Add reconnect message
            self.message_service.add_message(player_id, "reconnect", f"Welcome back, {player.name}!")
            
            # Update state timestamp
            self.state.last_update = time.time()
            
            logger.info(f"Player reconnected: {player.name} (ID: {player_id})")
            return True
    
    async def poll_game_state(self, player_id: str, session_id: str, last_update: float = 0) -> GameStateResponse:
        """Get the current game state from a player's perspective"""
        # Validate player and session
        player = self._validate_player_and_session(player_id, session_id)
        
        # Update player activity timestamp
        self.player_service.update_player_activity(player)
        
        # If client's state is current, wait briefly for changes
        if last_update >= self.state.last_update and last_update > 0:
            # Poll delay to reduce server load
            await asyncio.sleep(POLLING_DELAY)
            
        # Get player-specific view
        player_view = self.get_player_view(player_id)
        
        # Check if it's this player's turn
        your_turn = self.is_player_turn(player_id)
        
        # Add valid actions if it's player's turn
        valid_actions = None
        if your_turn:
            valid_actions = self.get_valid_actions(player_id)
            
        # Create response with messages
        return GameStateResponse(
            state=player_view,
            messages=self.message_service.get_messages(player_id),
            your_turn=your_turn,
            valid_actions=valid_actions
        )
    
    async def submit_action(self, player_id: str, session_id: str, action_request: ActionRequest) -> Dict[str, Any]:
        """Submit a player action"""
        async with self.game_lock:
            logger.info(f"Received action from player {player_id}: {action_request.action} with amount {action_request.amount}")
            # Validate player and session
            player = self._validate_player_and_session(player_id, session_id)
                
            # Check if player is still playing (has chips)
            if not player.is_playing:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="You cannot perform actions because you have been eliminated from the game"
                )
                
            # Update player activity timestamp
            self.player_service.update_player_activity(player)
            
            # Check if it's the player's turn
            if not self.is_player_turn(player_id):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Not your turn to act"
                )
                
            # Validate action
            valid_actions = self.get_valid_actions(player_id)
            if action_request.action not in valid_actions:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"Invalid action: {action_request.action}"
                )
                
            # Validate amount for bet/raise
            if action_request.action in [Action.BET, Action.RAISE]:
                action_limits = valid_actions[action_request.action]
                if not (action_limits["min"] <= action_request.amount <= action_limits["max"]):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=f"Invalid amount for {action_request.action}: {action_request.amount}. Must be between {action_limits['min']} and {action_limits['max']}"
                    )
            
            # Store action and trigger the game loop
            self.current_action = {"player_id": player_id, "action": action_request.action, "amount": action_request.amount}
            logger.debug(f"Action stored: {self.current_action}")
            
            # Cancel action timeout if it exists
            if player_id in self.action_timeouts and not self.action_timeouts[player_id].done():
                self.action_timeouts[player_id].cancel()
                # Clean up the timeout reference
                self.action_timeouts.pop(player_id, None)
                
            # Process the action right away within the same lock context
            self._handle_player_action_internal(player_id, action_request.action, action_request.amount)
            logger.debug(f"Action processed internally: {self.current_action}")
            
            # Signal the game loop that an action has been taken and it should continue processing
            self.waiting_for_action.set()
            logger.debug(f"Game loop signaled")
            
            # Update state timestamp
            self.state.last_update = time.time()
            
            # Return response that indicates it's no longer their turn and no valid actions
            return {"status": "success", "action": action_request.action, "your_turn": False, "note": "Action processed, wait for next turn. Please, do not take any action until it's your turn again."}
    
    async def check_inactivity(self):
        """Check for inactive players and mark them as disconnected"""
        async with self.game_lock:
            current_time = time.time()
            for player_id, player in list(self.state.players.items()):
                # Check if player is inactive
                if player.connected and current_time - player.last_active > PLAYER_ACTIVITY_TIMEOUT:
                    logger.info(f"Player {player.name} ({player_id}) inactive, marking as disconnected")
                    self.player_service.handle_player_disconnection(player)
                    
                    # Auto-fold if it's their turn
                    if self.is_player_turn(player_id):
                        logger.info(f"Auto-folding for disconnected player: {player.name}")
                        self.current_action = {"player_id": player_id, "action": Action.FOLD, "amount": 0}
                        # Signal the game loop that the timeout has triggered an auto-fold
                        self.waiting_for_action.set()
                        # Process the fold
                        self._handle_player_action_internal(player_id, Action.FOLD, 0)
                
                # Remove disconnected players from messages, but keep them in players list
                elif not player.connected and player.disconnect_time and current_time - player.disconnect_time > RECONNECT_TIMEOUT:
                    logger.info(f"Player {player.name} ({player_id}) long disconnection, removing from active players")
                    # Remove from message system
                    self.message_service.remove_player(player_id)
                    # Remove from active_players if present, but keep in players
                    if player_id in self.state.active_players:
                        self.state.active_players.remove(player_id)
            
            # Check if game should reset due to lack of players
            active_connected_count = len([p_id for p_id in self.state.active_players 
                                         if self.state.players[p_id].connected and self.state.players[p_id].is_playing])
            if active_connected_count < MIN_PLAYERS and self.state.stage != GameStage.WAITING:
                logger.info("Not enough connected active players, resetting game")
                await self.reset_game()
                
            # Update timestamp so state changes are detected by polling clients
            if len(self.state.players) > 0:
                self.state.last_update = time.time()
    
    async def reset_game(self):
        """Reset the game to waiting state"""
        async with self.game_lock:
            # Cancel all pending action timeouts
            for player_id, timeout_task in list(self.action_timeouts.items()):
                if not timeout_task.done():
                    timeout_task.cancel()
            self.action_timeouts.clear()
            # Identify eliminated players first, before sending messages
            eliminated_players = []
            for player_id in list(self.state.players.keys()):
                player = self.state.players[player_id]
                
                # Identify players with zero chips
                if player.chips <= 0 and player.is_playing:
                    eliminated_players.append({"id": player_id, "name": player.name})
                    # Mark player as not playing
                    player.is_playing = False
            
            # Send elimination messages to all players
            for eliminated in eliminated_players:
                elimination_message = f"{eliminated['name']} has been eliminated from the game!"
                for player_id in list(self.state.players.keys()):
                    self.message_service.add_message(player_id, "elimination", elimination_message)
            
            # Reset the active players list - will be repopulated with players who have chips
            self.state.active_players = []
            
            # Reset player state for the next hand and populate active_players
            for player_id in list(self.state.players.keys()):
                player = self.state.players[player_id]
                
                # Reset player state for new hand
                self.player_service.reset_player_for_new_hand(player)
                
                # If player has chips and is still playing, add to active players
                if player.chips > 0 and player.is_playing:
                    # Check if they're connected or within reconnect timeout
                    if player.connected or (player.disconnect_time and time.time() - player.disconnect_time <= RECONNECT_TIMEOUT):
                        self.state.active_players.append(player_id)
                
                # Remove disconnected players that have been gone too long from sessions and messages
                if not player.connected and player.disconnect_time and time.time() - player.disconnect_time > RECONNECT_TIMEOUT:
                    # Remove from message system
                    self.message_service.remove_player(player_id)
            
            # Notify about eliminated players
            if eliminated_players:
                names = [p["name"] for p in eliminated_players]
                names_str = ", ".join(names)
                elimination_message = f"Player{'s' if len(eliminated_players) > 1 else ''} {names_str} {'have' if len(eliminated_players) > 1 else 'has'} been eliminated due to having no chips!"
                for player_id in self.state.players.keys():
                    self.message_service.add_message(player_id, "elimination", elimination_message)
            
            self.state.stage = GameStage.WAITING
            self.state.community_cards = []
            self.state.pot = 0
            self.state.current_bet = 0
            self.state.last_raise = 0
            self.state.winners = []
            
            # Move dealer button (but keep it consistent for the current set of active players)
            if len(self.state.active_players) > 0:
                # Find the previous dealer in the new active players list to maintain consistency
                prev_active_count = len([p_id for p_id, p in self.state.players.items() 
                                       if p.chips > 0 and p.is_playing and 
                                       (p.connected or (p.disconnect_time and time.time() - p.disconnect_time <= RECONNECT_TIMEOUT))])
                if prev_active_count > 0:
                    self.state.dealer_position = (self.state.dealer_position + 1) % len(self.state.active_players)
                else:
                    self.state.dealer_position = 0
            
            # Update state timestamp
            self.state.last_update = time.time()
            
            # Add messages to all players
            for player_id in self.state.players:
                self.message_service.add_message(player_id, "game_reset", "Game has been reset and is waiting for players")
            
    async def start_game(self):
        """Start a new poker game"""
        async with self.game_lock:
            # Get connected players with chips who are still playing
            connected_players = [p_id for p_id, p in self.state.players.items() 
                               if p.connected and p.chips > 0 and p.is_playing]
            
            if len(connected_players) < MIN_PLAYERS:
                return {"error": f"Not enough players to start game. Need at least {MIN_PLAYERS}, have {len(connected_players)}"}
            
            if self.state.stage != GameStage.WAITING:
                return {"error": "Game already in progress"}
            
            # Initialize new deck
            self.deck = Deck()
            
            # Set up active players (only connected ones with chips who are still playing)
            self.state.active_players = connected_players
            
            # Ensure dealer position is valid for current player count
            if self.state.dealer_position >= len(self.state.active_players):
                self.state.dealer_position = 0
            
            # Rotate active players so dealer is at index 0
            if self.state.dealer_position > 0:
                self.state.active_players = self.state.active_players[self.state.dealer_position:] + self.state.active_players[:self.state.dealer_position]
                # Reset dealer position since we rotated the list
                self.state.dealer_position = 0
            
            # Deal cards to players
            for player_id in self.state.active_players:
                self.state.players[player_id].cards = [self.deck.draw_a_card() for _ in range(2)]
                self.state.players[player_id].folded = False
                self.state.players[player_id].all_in = False
                self.state.players[player_id].bet = 0
                self.state.players[player_id].last_action = None
                # Add message about cards
                hand = self.state.players[player_id].cards
                self.message_service.add_message(player_id, "cards_dealt", f"You were dealt: {hand[0]} and {hand[1]}")
            
            # Set blinds
            self.state.pot = 0
            self.state.current_bet = self.state.big_blind
            
            # Handle blind positions correctly for heads-up and multi-player games
            if len(self.state.active_players) == 2:
                # Heads-up: dealer posts small blind, other player posts big blind
                sb_pos = 0  # Dealer position
                bb_pos = 1  # Player after dealer
                first_to_act_pos = 0  # Dealer acts first preflop
            else:
                # Multi-player: first after dealer posts small blind, second posts big blind
                sb_pos = 1 % len(self.state.active_players)
                bb_pos = 2 % len(self.state.active_players)
                first_to_act_pos = 3 % len(self.state.active_players)
            
            # Small blind
            sb_player_id = self.state.active_players[sb_pos]
            sb_amount = min(self.state.small_blind, self.state.players[sb_player_id].chips)
            self.state.players[sb_player_id].chips -= sb_amount
            self.state.players[sb_player_id].bet = sb_amount
            self.state.pot += sb_amount
            
            # Add small blind message
            sb_player_name = self.state.players[sb_player_id].name
            for player_id in self.state.players:
                self.message_service.add_message(player_id, "blind", f"{sb_player_name} posts small blind: ${sb_amount}")
            
            if self.state.players[sb_player_id].chips == 0:
                self.state.players[sb_player_id].all_in = True
            
            # Big blind
            bb_player_id = self.state.active_players[bb_pos]
            bb_amount = min(self.state.big_blind, self.state.players[bb_player_id].chips)
            self.state.players[bb_player_id].chips -= bb_amount
            self.state.players[bb_player_id].bet = bb_amount
            self.state.pot += bb_amount
            
            # Add big blind message
            bb_player_name = self.state.players[bb_player_id].name
            for player_id in self.state.players:
                self.message_service.add_message(player_id, "blind", f"{bb_player_name} posts big blind: ${bb_amount}")
            
            if self.state.players[bb_player_id].chips == 0:
                self.state.players[bb_player_id].all_in = True
            
            # Set first to act position
            self.state.current_player_index = first_to_act_pos
            
            # Set game stage
            self.state.stage = GameStage.PREFLOP
            
            # Increment hand number
            self.state.hand_number += 1
            
            # Initialize analytics if this is the first hand
            if self.state.hand_number == 1:
                self.analytics_service.start_game(
                    initial_chips=INITIAL_CHIPS,
                    small_blind=self.state.small_blind,
                    big_blind=self.state.big_blind,
                    players=self.state.players
                )
            
            # Start hand analytics tracking
            self.analytics_service.start_hand(
                hand_number=self.state.hand_number,
                players=self.state.active_players.copy(),
                dealer_position=self.state.dealer_position,
                small_blind=self.state.small_blind,
                big_blind=self.state.big_blind
            )
            
            # Log blinds to analytics
            self.analytics_service.log_blind(
                player_id=sb_player_id,
                player_name=sb_player_name,
                blind_type="small",
                amount=sb_amount,
                chips_before=self.state.players[sb_player_id].chips + sb_amount,
                chips_after=self.state.players[sb_player_id].chips,
                pot_after=self.state.pot,
                hand_number=self.state.hand_number
            )
            
            self.analytics_service.log_blind(
                player_id=bb_player_id,
                player_name=bb_player_name,
                blind_type="big",
                amount=bb_amount,
                chips_before=self.state.players[bb_player_id].chips + bb_amount,
                chips_after=self.state.players[bb_player_id].chips,
                pot_after=self.state.pot,
                hand_number=self.state.hand_number
            )
            
            logger.info(f"Game started: Hand #{self.state.hand_number}")
            
            # Update timestamp so polling clients detect the change immediately
            self.state.last_update = time.time()
            
            # Notify current player it's their turn
            current_player_id = self.get_current_player_id()
            self.message_service.add_message(current_player_id, "your_turn", "It's your turn to act!")
            
            # Start the game loop in a background task
            asyncio.create_task(self.game_loop())
            
            # Start timeout for current player's action
            self._set_action_timeout(current_player_id)
            
            return {"status": "Game started", "hand_number": self.state.hand_number}

    def _set_action_timeout(self, player_id: str):
        """Set a timeout for player action"""
        # Cancel existing timeout if any
        if player_id in self.action_timeouts and not self.action_timeouts[player_id].done():
            self.action_timeouts[player_id].cancel()
            
        # Create new timeout task
        self.action_timeouts[player_id] = asyncio.create_task(self._handle_action_timeout(player_id))
    
    async def _handle_action_timeout(self, player_id: str):
        """Handle timeout for player action"""
        try:
            await asyncio.sleep(PLAYER_TIMEOUT)
            # Check if still waiting for this player and acquire lock first
            async with self.game_lock:
                if self.is_player_turn(player_id):
                    logger.info(f"Timeout for player {player_id}, auto-folding")
                    self.current_action = {"player_id": player_id, "action": Action.FOLD, "amount": 0}
                    # Process the fold immediately within lock
                    self._handle_player_action_internal(player_id, Action.FOLD, 0)
                    # Signal the game loop that the timeout has triggered an auto-fold
                    self.waiting_for_action.set()
        except asyncio.CancelledError:
            # Task was cancelled, player acted in time
            pass
        except Exception as e:
            logger.error(f"Error in action timeout handler: {e}")
        finally:
            # Clean up timeout task reference
            if player_id in self.action_timeouts:
                self.action_timeouts.pop(player_id, None)

    async def game_loop(self):
        """Main game loop that progresses through stages"""
        while self.state.stage != GameStage.WAITING:
            try:
                # Process betting round
                await self.process_betting_round()
                
                # Check if only one player remains or if hand was ended by fold
                non_folded = [p_id for p_id in self.state.active_players if not self.state.players[p_id].folded]
                if len(non_folded) <= 1 or self.state.stage == GameStage.SHOWDOWN:
                    # End the hand, award pot to last player
                    await self.handle_showdown()
                    await self.end_hand()
                    break
                
                # Move to next stage
                if self.state.stage == GameStage.PREFLOP:
                    # Deal flop (3 community cards)
                    self.state.community_cards = [self.deck.draw_a_card() for _ in range(3)]
                    self.state.stage = GameStage.FLOP
                    logger.info(f"Hand #{self.state.hand_number}: Flop dealt")
                    
                    # Log stage change to analytics
                    self.analytics_service.log_stage_change(
                        new_stage=GameStage.FLOP,
                        community_cards=self.state.community_cards,
                        hand_number=self.state.hand_number
                    )
                    
                    # Message all players about the flop
                    flop_cards = ", ".join(self.state.community_cards)
                    for player_id in self.state.active_players:
                        self.message_service.add_message(player_id, "community_cards", f"Flop: {flop_cards}")
                    
                elif self.state.stage == GameStage.FLOP:
                    # Deal turn (1 more card)
                    turn_card = self.deck.draw_a_card()
                    self.state.community_cards.append(turn_card)
                    self.state.stage = GameStage.TURN
                    logger.info(f"Hand #{self.state.hand_number}: Turn dealt")
                    
                    # Log stage change to analytics
                    self.analytics_service.log_stage_change(
                        new_stage=GameStage.TURN,
                        community_cards=self.state.community_cards,
                        hand_number=self.state.hand_number
                    )
                    
                    # Message all players about the turn
                    for player_id in self.state.active_players:
                        self.message_service.add_message(player_id, "community_cards", f"Turn: {turn_card}")
                    
                elif self.state.stage == GameStage.TURN:
                    # Deal river (final card)
                    river_card = self.deck.draw_a_card()
                    self.state.community_cards.append(river_card)
                    self.state.stage = GameStage.RIVER
                    logger.info(f"Hand #{self.state.hand_number}: River dealt")
                    
                    # Log stage change to analytics
                    self.analytics_service.log_stage_change(
                        new_stage=GameStage.RIVER,
                        community_cards=self.state.community_cards,
                        hand_number=self.state.hand_number
                    )
                    
                    # Message all players about the river
                    for player_id in self.state.active_players:
                        self.message_service.add_message(player_id, "community_cards", f"River: {river_card}")
                    
                elif self.state.stage == GameStage.RIVER:
                    # Go to showdown
                    await self.handle_showdown()
                    await self.end_hand()
                    break
                
                # Reset for new betting round
                self.state.current_bet = 0
                for p_id in self.state.active_players:
                    self.state.players[p_id].bet = 0
                    self.state.players[p_id].last_action = None
                
                # First to act: in heads-up, big blind acts first post-flop; otherwise, first after dealer
                if len(self.state.active_players) == 2:
                    # In heads-up, big blind (position 1) acts first post-flop
                    self.state.current_player_index = 1 % len(self.state.active_players)
                else:
                    # Multi-player: first active player after dealer
                    self.state.current_player_index = 1 % len(self.state.active_players)
                
                # Update timestamp for polling clients
                self.state.last_update = time.time()
                
                # Notify new current player
                current_player_id = self.get_current_player_id()
                self.message_service.add_message(current_player_id, "your_turn", "It's your turn to act!")
                
                # Set timeout for new current player
                self._set_action_timeout(current_player_id)
                
            except Exception as e:
                logger.error(f"Error in game loop: {e}. {traceback.format_exc()}")
                # Reset game on error
                await self.reset_game()
                break
    
    async def process_betting_round(self):
        """Process a single betting round"""
        players_to_act = [p_id for p_id in self.state.active_players 
                        if not self.state.players[p_id].folded and not self.state.players[p_id].all_in]
        
        if not players_to_act:
            return  # No players left to act
        
        betting_completed = False
        max_iterations = len(self.state.active_players) * 10  # Safety limit
        iteration_count = 0
        
        while not betting_completed and iteration_count < max_iterations:
            # Refresh players_to_act list to account for players who may have folded or gone all-in
            players_to_act = [p_id for p_id in self.state.active_players 
                            if not self.state.players[p_id].folded and not self.state.players[p_id].all_in]

            if not players_to_act:
                break
                
            current_player_id = self.get_current_player_id()
            if current_player_id is None:
                break
            # logger.error(f"Current player to act: {current_player_id}")
            # logger.error(f"Players: {self.state.players}")
            player = self.state.players[current_player_id]
            
            
            # Skip players who are folded or all-in
            if player.folded or player.all_in:
                # Move to next player without waiting for action
                self.state.current_player_index = (self.state.current_player_index + 1) % len(self.state.active_players)
                continue
                
            # Set up for player's action - will be submitted via API
            self.waiting_for_action.clear()
            self.current_action = None
            
            # Notify current player via next poll
            self.message_service.add_message(current_player_id, "your_turn", "It's your turn to act!")
            
            # Set timeout for this player's action
            self._set_action_timeout(current_player_id)
            
            # Update timestamp for polling
            self.state.last_update = time.time()
            
            logger.info(f"Waiting for action from player: {player.name}")
            
            # Wait for player action or timeout
            await self.waiting_for_action.wait()
            
            # Action will be processed in the submit_action API endpoint
            
            # Move to next player AFTER processing the action
            self.state.current_player_index = (self.state.current_player_index + 1) % len(self.state.active_players)
            
            # Check if betting round is complete
            betting_completed = self.is_betting_complete()
            iteration_count += 1
            
        # Log warning if we hit the iteration limit
        if iteration_count >= max_iterations:
            logger.warning(f"Betting round reached maximum iterations ({max_iterations}), forcing completion")
    
    def is_betting_complete(self) -> bool:
        """Check if the current betting round is complete"""
        # Get active players who haven't folded or gone all-in
        active_players = [p_id for p_id in self.state.active_players 
                        if not self.state.players[p_id].folded and not self.state.players[p_id].all_in]
        
        # If no active players can act, betting is complete
        if not active_players:
            return True
        
        # If only one active player remains, they can only check/fold, so round is complete
        if len(active_players) == 1:
            player = self.state.players[active_players[0]]
            # If they haven't acted yet and there's no bet to call, they need to act
            if player.last_action is None and self.state.current_bet == 0:
                return False
            # If they need to call a bet, they need to act
            if player.last_action is None and self.state.current_bet > player.bet:
                return False
            return True
        
        # Check if all active players have acted and have equal bets (or called the current bet)
        all_acted = all(self.state.players[p_id].last_action is not None for p_id in active_players)
        
        # For betting completion, all players must either:
        # 1. Have the same bet amount, OR 
        # 2. Have called the current bet (bet >= current_bet)
        if self.state.current_bet == 0:
            # No betting yet, so all bets should be 0
            equal_bets = all(self.state.players[p_id].bet == 0 for p_id in active_players)
        else:
            # There's a current bet, all players should have called it or be all-in
            equal_bets = all(self.state.players[p_id].bet >= self.state.current_bet or 
                           self.state.players[p_id].all_in for p_id in self.state.active_players 
                           if not self.state.players[p_id].folded)
        
        return all_acted and equal_bets

    def get_valid_actions(self, player_id: str) -> Dict[str, Any]:
        """Get valid actions for a player"""
        player = self.state.players[player_id]
        valid_actions = {}
        
        # Always can fold
        valid_actions[Action.FOLD] = {"min": 0, "max": 0}
        
        # Check is valid if no bets or player already matched current bet
        if self.state.current_bet == 0 or player.bet == self.state.current_bet:
            valid_actions[Action.CHECK] = {"min": 0, "max": 0}
        
        # Call is valid if there's a bet to call and player has chips
        if self.state.current_bet > player.bet and player.chips > 0:
            call_amount = min(self.state.current_bet - player.bet, player.chips)
            valid_actions[Action.CALL] = {"min": call_amount, "max": call_amount}
        
        # Bet is valid if no current bet and player has chips
        if self.state.current_bet == 0 and player.chips > 0:
            min_bet = min(self.state.big_blind, player.chips)
            valid_actions[Action.BET] = {"min": min_bet, "max": player.chips}
        
        # Raise is valid if there's a bet and player has enough chips
        if self.state.current_bet > 0 and player.bet < self.state.current_bet:
            # Minimum total bet after a raise must be current_bet + big_blind
            min_total_raise = self.state.current_bet + self.state.big_blind
            max_total = player.bet + player.chips
            if max_total >= min_total_raise:
                valid_actions[Action.RAISE] = {"min": min_total_raise, "max": max_total}
        
        # All-in is always valid if player has chips
        if player.chips > 0:
            valid_actions[Action.ALL_IN] = {"min": player.chips, "max": player.chips}
            
        return valid_actions
    
    def _handle_player_action_internal(self, player_id: str, action: Action, amount: int):
        """Handle a player's action internally (without acquiring the lock)"""
        if player_id not in self.state.players:
            return  # Player no longer in game
                
        player = self.state.players[player_id]
        action_str = action.capitalize()

        logger.debug(f"Handling action: {action_str} from player {player.name} (ID: {player_id})")
        
        # Capture state before action for analytics
        chips_before = player.chips
        pot_before = self.state.pot
        position = self.state.active_players.index(player_id) if player_id in self.state.active_players else 0
        
        if action == Action.FOLD:
            player.folded = True
            player.last_action = Action.FOLD
            logger.info(f"Player {player.name} folds")
            
            # Notify all players about the fold
            for p_id in self.state.active_players:
                self.message_service.add_message(p_id, "player_action", f"{player.name} folds")
            
            # Check if only one player remains after fold
            non_folded = [p_id for p_id in self.state.active_players if not self.state.players[p_id].folded]
            if len(non_folded) == 1:
                # Only one player left, set stage to showdown to signal game loop to end hand
                self.state.stage = GameStage.SHOWDOWN
                
                # Set waiting_for_action to signal the game loop
                self.waiting_for_action.set()
        
        elif action == Action.CHECK:
            player.last_action = Action.CHECK
            logger.info(f"Player {player.name} checks")
            
            # Notify all players about the check
            for p_id in self.state.active_players:
                self.message_service.add_message(p_id, "player_action", f"{player.name} checks")
        
        elif action == Action.CALL:
            call_amount = min(self.state.current_bet - player.bet, player.chips)
            player.chips -= call_amount
            player.bet += call_amount
            self.state.pot += call_amount
            player.last_action = Action.CALL
            logger.info(f"Player {player.name} calls ${call_amount}")
            
            # Notify all players about the call
            for p_id in self.state.active_players:
                self.message_service.add_message(p_id, "player_action", f"{player.name} calls ${call_amount}")
            
            if player.chips == 0:
                player.all_in = True
                logger.info(f"Player {player.name} is all-in")
                
                # Notify all-in
                for p_id in self.state.active_players:
                    self.message_service.add_message(p_id, "player_action", f"{player.name} is all-in")
        
        elif action == Action.BET:
            # Properly clamp bet; allow short-stack all-in below big blind without forcing min
            if player.chips <= 0:
                return
            if player.chips < self.state.big_blind:
                total_bet = player.bet + player.chips  # short-stack all-in treated as bet
                additional_bet = player.chips
            else:
                # Ensure requested total bet is at least big blind and within bounds
                total_bet = max(self.state.big_blind, min(amount, player.chips + player.bet))
                additional_bet = total_bet - player.bet
            
            player.chips -= additional_bet
            player.bet = total_bet
            self.state.pot += additional_bet
            self.state.current_bet = total_bet
            player.last_action = Action.BET
            logger.info(f"Player {player.name} bets ${total_bet} (additional: ${additional_bet})")
            
            # Notify all players about the bet
            for p_id in self.state.active_players:
                self.message_service.add_message(p_id, "player_action", f"{player.name} bets ${total_bet}")
            
            if player.chips == 0:
                player.all_in = True
                logger.info(f"Player {player.name} is all-in")
                
                # Notify all-in
                for p_id in self.state.active_players:
                    self.message_service.add_message(p_id, "player_action", f"{player.name} is all-in")
        
        elif action == Action.RAISE:
            # Amount provided is intended total bet (player.bet + additional). Apply proper rules.
            if player.chips <= 0:
                return
            max_total = player.bet + player.chips
            min_total_raise = self.state.current_bet + self.state.big_blind
            requested_total = min(amount, max_total)
            
            if requested_total < min_total_raise:
                # Cannot make a legal raise -> treat as call / all-in for call
                call_needed = self.state.current_bet - player.bet
                additional_amount = min(call_needed, player.chips)
                player.chips -= additional_amount
                player.bet += additional_amount
                self.state.pot += additional_amount
                if player.bet == self.state.current_bet:
                    player.last_action = Action.CALL
                    logger.info(f"Player {player.name} (short) calls ${additional_amount}")
                    for p_id in self.state.active_players:
                        self.message_service.add_message(p_id, "player_action", f"{player.name} calls ${additional_amount}")
                else:
                    # Partial call all-in (player.bet < current_bet)
                    player.last_action = Action.CALL
                    logger.info(f"Player {player.name} goes all-in for ${additional_amount} (partial call)")
                    for p_id in self.state.active_players:
                        self.message_service.add_message(p_id, "player_action", f"{player.name} goes all-in with ${additional_amount} (partial call)")
                if player.chips == 0:
                    player.all_in = True
                    logger.info(f"Player {player.name} is all-in")
                    for p_id in self.state.active_players:
                        self.message_service.add_message(p_id, "player_action", f"{player.name} is all-in")
            else:
                total_bet = requested_total
                raise_amount = total_bet - player.bet
                player.chips -= raise_amount
                player.bet = total_bet
                self.state.pot += raise_amount
                self.state.current_bet = total_bet
                player.last_action = Action.RAISE
                logger.info(f"Player {player.name} raises to ${total_bet}")
                
                for p_id in self.state.active_players:
                    self.message_service.add_message(p_id, "player_action", f"{player.name} raises to ${total_bet}")
                
                if player.chips == 0:
                    player.all_in = True
                    logger.info(f"Player {player.name} is all-in")
                    for p_id in self.state.active_players:
                        self.message_service.add_message(p_id, "player_action", f"{player.name} is all-in")
        
        elif action == Action.ALL_IN:
            all_in_amount = player.chips
            player.chips = 0
            player.bet += all_in_amount
            self.state.pot += all_in_amount
            player.all_in = True
            
            if player.bet > self.state.current_bet:
                self.state.current_bet = player.bet
                player.last_action = Action.RAISE
                logger.info(f"Player {player.name} goes all-in with ${all_in_amount} (raise)")
                
                # Notify all-in raise
                for p_id in self.state.active_players:
                    self.message_service.add_message(p_id, "player_action", f"{player.name} goes all-in with ${all_in_amount} (raise)")
                    
            elif player.bet == self.state.current_bet:
                player.last_action = Action.CALL
                logger.info(f"Player {player.name} goes all-in with ${all_in_amount} (call)")
                
                # Notify all-in call
                for p_id in self.state.active_players:
                    self.message_service.add_message(p_id, "player_action", f"{player.name} goes all-in with ${all_in_amount} (call)")
                    
            else:
                player.last_action = Action.CALL
                logger.info(f"Player {player.name} goes all-in with ${all_in_amount} (partial call)")
                
                # Notify all-in partial call
                for p_id in self.state.active_players:
                    self.message_service.add_message(p_id, "player_action", f"{player.name} goes all-in with ${all_in_amount} (partial call)")
        
        # Log action to analytics
        chips_after = player.chips
        pot_after = self.state.pot
        is_all_in = player.all_in
        
        self.analytics_service.log_player_action(
            player_id=player_id,
            player_name=player.name,
            action=action,
            amount=amount,
            chips_before=chips_before,
            chips_after=chips_after,
            pot_before=pot_before,
            pot_after=pot_after,
            position=position,
            hand_number=self.state.hand_number,
            game_stage=self.state.stage,
            is_all_in=is_all_in
        )
        
        # Update state timestamp for polling
        self.state.last_update = time.time()
    
    async def handle_showdown(self):
        """Handle the showdown at the end of a hand"""
        # Find remaining players
        remaining_players = [p_id for p_id in self.state.active_players if not self.state.players[p_id].folded]
        
        if len(remaining_players) == 1:
            # Only one player left, they win the pot
            winner_id = remaining_players[0]
            self.state.players[winner_id].chips += self.state.pot
            self.state.winners = [{"player_id": winner_id, "hand": [], "description": "Won by default (all others folded)"}]
            logger.info(f"Player {self.state.players[winner_id].name} wins ${self.state.pot} (all others folded)")
            
            # Notify all players about the winner
            winner_name = self.state.players[winner_id].name
            for p_id in self.state.active_players:
                self.message_service.add_message(p_id, "showdown", f"{winner_name} wins ${self.state.pot} (all others folded)")
                
        else:
            # Multiple players, evaluate hands
            self.state.winners = self.determine_winners(remaining_players)
            
            # Log and notify about winners
            for winner in self.state.winners:
                winner_id = winner["player_id"]
                winner_name = self.state.players[winner_id].name
                winner_desc = winner["description"]
                
                logger.info(f"Player {winner_name} wins with {winner_desc}")
                
                # Show all hands at showdown
                for p_id in self.state.active_players:
                    self.message_service.add_message(p_id, "showdown", f"{winner_name} wins with {winner_desc}")
            
        self.state.stage = GameStage.SHOWDOWN
        
        # Log hand completion to analytics
        self.analytics_service.end_hand(
            winners=self.state.winners,
            final_pot=self.state.pot,
            hand_number=self.state.hand_number
        )
        
        # Update state timestamp for polling
        self.state.last_update = time.time()
    
    def determine_winners(self, player_ids: List[str]) -> List[Dict[str, Any]]:
        """Determine the winner(s) of the hand"""
        winners = []
        best_hand = None
        
        for player_id in player_ids:
            player = self.state.players[player_id]
            cards = player.cards + self.state.community_cards
            
            # Evaluate the hand using the hand evaluation service
            hand_strength = evaluate_hand(cards)
            
            if best_hand is None or hand_strength["rank"] > best_hand["rank"]:
                # This hand is better than all previous hands
                best_hand = hand_strength
                winners = [{
                    "player_id": player_id,
                    "hand": player.cards,
                    "description": hand_strength["description"]
                }]
            elif hand_strength["rank"] == best_hand["rank"]:
                # Same hand rank, need to compare kickers
                kickers_current = hand_strength.get("kickers", [])
                kickers_best = best_hand.get("kickers", [])
                
                # Compare kickers in order (highest first)
                is_better = False
                is_worse = False
                for k_curr, k_best in zip(kickers_current, kickers_best):
                    if k_curr > k_best:
                        is_better = True
                        break
                    elif k_curr < k_best:
                        is_worse = True
                        break
                
                if is_better:
                    # This hand is better due to higher kickers
                    best_hand = hand_strength
                    winners = [{
                        "player_id": player_id,
                        "hand": player.cards,
                        "description": hand_strength["description"]
                    }]
                elif not is_worse:
                    # Exactly equal hand, it's a tie
                    winners.append({
                        "player_id": player_id,
                        "hand": player.cards,
                        "description": hand_strength["description"]
                    })
        
        # Split pot among winners
        pot_share = self.state.pot // len(winners)
        remainder = self.state.pot % len(winners)
        
        logger.info(f"Winners: {winners}, Pot Share: ${pot_share}, Remainder: ${remainder}")
        for winner in winners:
            self.state.players[winner["player_id"]].chips += pot_share
        
        # Give remainder to first winner (in case pot can't be evenly divided)
        if remainder > 0 and winners:
            self.state.players[winners[0]["player_id"]].chips += remainder
            
        return winners
    
    async def end_hand(self):
        """End the current hand and prepare for the next one"""
        # Add end of hand message
        for player_id in self.state.active_players:
            self.message_service.add_message(player_id, "hand_complete", "Hand complete. Next hand will start in 3 seconds.")
            
        # Give players a moment to see the results
        await asyncio.sleep(3)
        
        # Reset the game
        await self.reset_game()
        
        # Check if we can automatically start the next hand
        connected_players = [p_id for p_id, p in self.state.players.items() 
                           if p.connected and p.chips > 0 and p.is_playing]
        
        if len(connected_players) >= MIN_PLAYERS:
            logger.info(f"Automatically starting next hand with {len(connected_players)} players")
            
            # Notify players that the next hand is starting automatically
            for player_id in connected_players:
                self.message_service.add_message(player_id, "auto_start", "Next hand starting automatically...")
            
            # Start the next hand
            result = await self.start_game()
            if "error" in result:
                logger.warning(f"Failed to auto-start next hand: {result['error']}")
                # Notify players about the error
                for player_id in self.state.players:
                    self.message_service.add_message(player_id, "auto_start_failed", f"Could not auto-start next hand: {result['error']}")
            else:
                logger.info(f"Successfully auto-started hand #{result.get('hand_number', 'unknown')}")
        else:
            logger.info(f"Not enough players for auto-start: {len(connected_players)}/{MIN_PLAYERS} required")
            
            # Check if game should end (only one player with chips remaining)
            players_with_chips = [p_id for p_id, p in self.state.players.items() if p.chips > 0 and p.is_playing]
            if len(players_with_chips) <= 1:
                self._end_game_analytics(players_with_chips)
            
            # Notify remaining players that we're waiting for more players
            for player_id in self.state.players:
                if self.state.players[player_id].connected:
                    self.message_service.add_message(player_id, "waiting_for_players", 
                        f"Waiting for more players to join. Need at least {MIN_PLAYERS}, currently have {len(connected_players)}")
    
    def _end_game_analytics(self, remaining_players: List[str]):
        """Handle game completion analytics"""
        # Create final rankings based on chip counts
        all_players = [(p_id, p) for p_id, p in self.state.players.items()]
        final_rankings = sorted(all_players, key=lambda x: x[1].chips, reverse=True)
        
        rankings_data = []
        for i, (player_id, player) in enumerate(final_rankings):
            rankings_data.append({
                "player_id": player_id,
                "name": player.name,
                "chips": player.chips,
                "position": i + 1
            })
        
        # End game analytics
        self.analytics_service.end_game(rankings_data)
        
        logger.info(f"Game completed - Analytics recorded for session: {self.analytics_service.session_id}")
    
    def export_analytics(self, base_filename: str = None):
        """Export game analytics to files"""
        from datetime import datetime
        
        if not base_filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            base_filename = f"poker_game_{timestamp}"
        
        # Export to JSON
        self.analytics_service.export_to_json(f"{base_filename}.json")
        
        # Export actions to CSV
        self.analytics_service.export_actions_to_csv(f"{base_filename}_actions.csv")
        
        # Export chip history to CSV
        self.analytics_service.export_chip_history_to_csv(f"{base_filename}_chips.csv")
        
        logger.info(f"Analytics exported with base filename: {base_filename}")
    
    def get_analytics_service(self) -> GameAnalyticsService:
        """Get the analytics service instance"""
        return self.analytics_service
    
    def get_player_view(self, player_id: str) -> Dict[str, Any]:
        """Get game state from a specific player's perspective"""
        state_copy = self.state.dict()
        
        # Hide other players' cards unless we're at showdown
        if self.state.stage != GameStage.SHOWDOWN:
            for pid, player in state_copy["players"].items():
                if pid != player_id:
                    player["cards"] = ["hidden"] * len(player["cards"])
        
        # Add some additional info for the player
        state_copy["your_turn"] = self.is_player_turn(player_id)
        
        # Add server version info
        state_copy["server_info"] = {
            "version": SERVER_VERSION,
            "hand_number": self.state.hand_number
        }
        
        # Add session info
        if player_id in self.player_service.player_sessions:
            state_copy["session_id"] = self.player_service.player_sessions[player_id]
            
        return state_copy

    def get_public_game_state(self) -> Dict[str, Any]:
        """Return a public snapshot of the current game state without requiring a player context.

        This is used by monitoring/analytics tools (e.g., live demo) that only need
        aggregate information and not hidden private cards. All player hole cards are
        masked unless the game is at showdown.
        """
        state_copy = self.state.dict()

        # Mask all players' private cards unless showdown
        if self.state.stage != GameStage.SHOWDOWN:
            for pid, player in state_copy["players"].items():
                player["cards"] = ["hidden"] * len(player["cards"]) if player.get("cards") else []

        state_copy["server_info"] = {
            "version": SERVER_VERSION,
            "hand_number": self.state.hand_number,
            "stage": self.state.stage.value if hasattr(self.state.stage, 'value') else str(self.state.stage)
        }
        # Provide a lightweight analytics summary if available
        try:
            session = self.analytics_service.session
            state_copy["analytics_summary"] = {
                "total_actions": len(session.action_log),
                "total_hands": session.total_hands,
                "players_tracked": list(session.player_stats.keys()),
            }
        except Exception:  # Defensive: never let analytics break status endpoint
            state_copy["analytics_summary"] = {}

        return state_copy

# Create a singleton game instance
poker_game = PokerGame()

async def periodic_cleanup():
    """Periodically check and clean up inactive players"""
    fail_count = 0
    while True:
        try:
            logger.debug("Running periodic cleanup task")
            await poker_game.check_inactivity()
            fail_count = 0  # Reset counter on successful execution
            await asyncio.sleep(30)  # Check every 30 seconds
        except Exception as e:
            logger.error(f"Error in periodic cleanup: {e}")
            fail_count += 1
            if fail_count >= 3:  # Break loop after 3 consecutive failures
                logger.critical("Periodic cleanup failed 3 times, stopping cleanup task")
                break
            await asyncio.sleep(30)