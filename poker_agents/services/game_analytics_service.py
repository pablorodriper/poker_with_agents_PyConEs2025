"""
Game Analytics Service for tracking poker game events and generating statistics.
"""

import json
import csv
from datetime import datetime
from typing import Dict, List, Optional, Any
from pathlib import Path
from uuid import uuid4

from loguru import logger

from ..models.analytics_models import (
    PlayerActionLog, HandSummary, PlayerGameStats, GameSession,
    ChipMovement, GameEvent, ActionType
)
from ..models.enums import Action, GameStage
from ..models.game_models import Player, GameState


class GameAnalyticsService:
    """Service for capturing and analyzing poker game events"""
    
    def __init__(self, session_id: Optional[str] = None):
        self.session_id = session_id or str(uuid4())
        self.session = GameSession(
            session_id=self.session_id,
            start_time=datetime.now()
        )
        self.current_hand_summary: Optional[HandSummary] = None
        self.chip_history: List[ChipMovement] = []
        
        logger.info(f"Initialized analytics service for session: {self.session_id}")
    
    def start_game(self, initial_chips: int, small_blind: int, big_blind: int, players: Dict[str, Player]):
        """Initialize game session analytics"""
        self.session.initial_chip_stack = initial_chips
        self.session.blind_structure = {"small": small_blind, "big": big_blind}
        self.session.total_players = len(players)
        
        # Initialize player stats
        for player_id, player in players.items():
            self.session.player_stats[player_id] = PlayerGameStats(
                player_id=player_id,
                player_name=player.name,
                starting_chips=player.chips,
                ending_chips=player.chips
            )
        
        # Log initial chip positions
        for player_id, player in players.items():
            self.add_chip_movement(
                player_id=player_id,
                player_name=player.name,
                chips=player.chips,
                pot_size=0,
                action_context="Game start",
                hand_number=0
            )
        
        # Log game start event
        self.log_game_event(
            event_type="game_start",
            description=f"Game started with {len(players)} players",
            data={"players": [p.name for p in players.values()]}
        )
    
    def start_hand(self, hand_number: int, players: List[str], dealer_position: int, small_blind: int, big_blind: int):
        """Start tracking a new hand"""
        self.current_hand_summary = HandSummary(
            hand_number=hand_number,
            start_time=datetime.now(),
            players_at_start=players.copy(),
            dealer_position=dealer_position,
            small_blind_amount=small_blind,
            big_blind_amount=big_blind
        )
        
        self.session.total_hands = hand_number
        
        # Update player stats
        for player_id in players:
            if player_id in self.session.player_stats:
                self.session.player_stats[player_id].hands_played += 1
        
        self.log_game_event(
            event_type="hand_start",
            description=f"Hand #{hand_number} started",
            data={
                "players": players,
                "dealer_position": dealer_position
            },
            hand_number=hand_number
        )
    
    def log_player_action(self, player_id: str, player_name: str, action: Action, 
                         amount: int, chips_before: int, chips_after: int,
                         pot_before: int, pot_after: int, position: int,
                         hand_number: int, game_stage: GameStage, is_all_in: bool = False,
                         additional_data: Optional[Dict[str, Any]] = None):
        """Log a player action"""
        
        # Convert Action enum to ActionType
        action_type_map = {
            Action.FOLD: ActionType.FOLD,
            Action.CHECK: ActionType.CHECK,
            Action.CALL: ActionType.CALL,
            Action.BET: ActionType.BET,
            Action.RAISE: ActionType.RAISE,
            Action.ALL_IN: ActionType.ALL_IN
        }
        
        action_type = action_type_map.get(action, ActionType.FOLD)
        
        action_log = PlayerActionLog(
            hand_number=hand_number,
            game_stage=game_stage,
            player_id=player_id,
            player_name=player_name,
            action_type=action_type,
            amount=amount,
            chips_before=chips_before,
            chips_after=chips_after,
            pot_before=pot_before,
            pot_after=pot_after,
            position=position,
            is_all_in=is_all_in,
            additional_data=additional_data or {}
        )
        
        self.session.action_log.append(action_log)
        
        # Debug logging
        logger.debug(f"Action appended to log. Total actions now: {len(self.session.action_log)}")
        
        # Update hand summary
        if self.current_hand_summary:
            self.current_hand_summary.total_actions += 1
            if game_stage not in self.current_hand_summary.stages_reached:
                self.current_hand_summary.stages_reached.append(game_stage)
        
        # Update player stats
        if player_id in self.session.player_stats:
            stats = self.session.player_stats[player_id]
            stats.ending_chips = chips_after
            
            # Count actions
            if action == Action.FOLD:
                stats.folds += 1
            elif action == Action.CHECK:
                stats.checks += 1
            elif action == Action.CALL:
                stats.calls += 1
                stats.total_wagered += amount
            elif action == Action.BET:
                stats.bets += 1
                stats.total_wagered += amount
            elif action == Action.RAISE:
                stats.raises += 1
                stats.total_wagered += amount
            elif action == Action.ALL_IN:
                stats.all_ins += 1
                stats.total_wagered += amount
        
        # Log chip movement if chips changed
        if chips_before != chips_after:
            self.add_chip_movement(
                player_id=player_id,
                player_name=player_name,
                chips=chips_after,
                pot_size=pot_after,
                action_context=f"{action.value.capitalize()}" + (f" ${amount}" if amount > 0 else ""),
                hand_number=hand_number
            )
        
        logger.debug(f"Logged action: {player_name} {action.value} ${amount} (chips: {chips_before}->{chips_after})")
    
    def log_blind(self, player_id: str, player_name: str, blind_type: str, amount: int,
                  chips_before: int, chips_after: int, pot_after: int, hand_number: int):
        """Log blind posting"""
        action_type = ActionType.POST_SMALL_BLIND if blind_type == "small" else ActionType.POST_BIG_BLIND
        
        action_log = PlayerActionLog(
            hand_number=hand_number,
            game_stage=GameStage.PREFLOP,
            player_id=player_id,
            player_name=player_name,
            action_type=action_type,
            amount=amount,
            chips_before=chips_before,
            chips_after=chips_after,
            pot_before=pot_after - amount,
            pot_after=pot_after,
            position=0,  # Will be updated if needed
            additional_data={"blind_type": blind_type}
        )
        
        self.session.action_log.append(action_log)
        
        # Update player stats
        if player_id in self.session.player_stats:
            self.session.player_stats[player_id].total_wagered += amount
            self.session.player_stats[player_id].ending_chips = chips_after
        
        # Log chip movement
        self.add_chip_movement(
            player_id=player_id,
            player_name=player_name,
            chips=chips_after,
            pot_size=pot_after,
            action_context=f"Post {blind_type} blind ${amount}",
            hand_number=hand_number
        )
    
    def log_stage_change(self, new_stage: GameStage, community_cards: List[str], hand_number: int):
        """Log game stage change"""
        if self.current_hand_summary:
            self.current_hand_summary.community_cards = community_cards.copy()
            if new_stage not in self.current_hand_summary.stages_reached:
                self.current_hand_summary.stages_reached.append(new_stage)
        
        self.log_game_event(
            event_type="stage_change",
            description=f"Stage changed to {new_stage.value}",
            data={
                "stage": new_stage.value,
                "community_cards": community_cards
            },
            hand_number=hand_number
        )
    
    def end_hand(self, winners: List[Dict[str, Any]], final_pot: int, hand_number: int):
        """End the current hand and record results"""
        if self.current_hand_summary:
            self.current_hand_summary.end_time = datetime.now()
            self.current_hand_summary.winners = winners.copy()
            self.current_hand_summary.final_pot = final_pot
            
            # Calculate duration
            if self.current_hand_summary.start_time:
                duration = (self.current_hand_summary.end_time - self.current_hand_summary.start_time).total_seconds()
                self.current_hand_summary.duration_seconds = duration
            
            self.session.hand_summaries.append(self.current_hand_summary)
        
        # Update winner stats
        for winner_info in winners:
            player_id = winner_info.get("player_id")
            amount_won = winner_info.get("amount", 0)
            
            if player_id and player_id in self.session.player_stats:
                stats = self.session.player_stats[player_id]
                stats.hands_won += 1
                stats.total_winnings += amount_won
        
        # Log winners
        winner_names = [w.get("name", "Unknown") for w in winners]
        self.log_game_event(
            event_type="hand_end",
            description=f"Hand #{hand_number} completed. Winners: {', '.join(winner_names)}",
            data={
                "winners": winners,
                "final_pot": final_pot
            },
            hand_number=hand_number
        )
        
        self.current_hand_summary = None
    
    def end_game(self, final_rankings: List[Dict[str, Any]]):
        """End the game and finalize statistics"""
        self.session.end_time = datetime.now()
        self.session.final_rankings = final_rankings.copy()
        
        if final_rankings:
            self.session.winner_id = final_rankings[0].get("player_id")
        
        # Calculate game duration
        if self.session.start_time and self.session.end_time:
            duration = (self.session.end_time - self.session.start_time).total_seconds() / 60
            self.session.duration_minutes = duration
        
        # Update final player stats
        for i, ranking in enumerate(final_rankings):
            player_id = ranking.get("player_id")
            if player_id and player_id in self.session.player_stats:
                stats = self.session.player_stats[player_id]
                stats.final_position = i + 1
                stats.ending_chips = ranking.get("chips", 0)
                if i == 0:
                    stats.first_place_finishes = 1
                
                # Calculate advanced stats
                self._calculate_advanced_stats(player_id)
        
        # Log final chip positions
        for ranking in final_rankings:
            player_id = ranking.get("player_id", "")
            player_name = ranking.get("name", "Unknown")
            chips = ranking.get("chips", 0)
            
            self.add_chip_movement(
                player_id=player_id,
                player_name=player_name,
                chips=chips,
                pot_size=0,
                action_context="Game end",
                hand_number=self.session.total_hands + 1
            )
        
        self.log_game_event(
            event_type="game_end",
            description=f"Game completed. Winner: {final_rankings[0].get('name', 'Unknown') if final_rankings else 'Unknown'}",
            data={"final_rankings": final_rankings}
        )
        
        logger.info(f"Game analytics completed for session: {self.session_id}")
    
    def add_chip_movement(self, player_id: str, player_name: str, chips: int, 
                         pot_size: int, action_context: str, hand_number: int):
        """Add a chip movement record"""
        movement = ChipMovement(
            timestamp=datetime.now(),
            hand_number=hand_number,
            player_id=player_id,
            player_name=player_name,
            chips=chips,
            pot_size=pot_size,
            action_context=action_context
        )
        self.chip_history.append(movement)
    
    def log_game_event(self, event_type: str, description: str, 
                      data: Optional[Dict[str, Any]] = None, hand_number: int = 0):
        """Log a general game event"""
        event = GameEvent(
            event_type=event_type,
            hand_number=hand_number,
            description=description,
            data=data or {}
        )
        # Store events in session
        self.session.events.append(event)
        
        logger.info(f"Game event: {description}")
    
    def _calculate_advanced_stats(self, player_id: str):
        """Calculate advanced statistics for a player"""
        if player_id not in self.session.player_stats:
            return
        
        stats = self.session.player_stats[player_id]
        player_actions = [log for log in self.session.action_log if log.player_id == player_id]
        
        if not player_actions:
            return
        
        # VPIP (Voluntarily Put money In Pot) - excluding blinds
        voluntary_actions = [
            action for action in player_actions 
            if action.action_type in [ActionType.CALL, ActionType.BET, ActionType.RAISE, ActionType.ALL_IN]
            and action.action_type not in [ActionType.POST_SMALL_BLIND, ActionType.POST_BIG_BLIND]
        ]
        stats.vpip = (len(voluntary_actions) / stats.hands_played * 100) if stats.hands_played > 0 else 0
        
        # PFR (Pre-Flop Raise)
        preflop_raises = [
            action for action in player_actions
            if action.game_stage == GameStage.PREFLOP 
            and action.action_type in [ActionType.BET, ActionType.RAISE]
        ]
        stats.pfr = (len(preflop_raises) / stats.hands_played * 100) if stats.hands_played > 0 else 0
        
        # Aggression Factor
        aggressive_actions = stats.bets + stats.raises
        passive_actions = stats.calls
        stats.aggression_factor = (aggressive_actions / passive_actions) if passive_actions > 0 else float('inf')
        
        # Showdown win rate (hands won / hands played)
        stats.showdown_win_rate = (stats.hands_won / stats.hands_played * 100) if stats.hands_played > 0 else 0
    
    def get_session_data(self) -> GameSession:
        """Get the complete session data"""
        return self.session
    
    def get_chip_history(self) -> List[ChipMovement]:
        """Get chip movement history"""
        return self.chip_history
    
    def debug_action_log_status(self):
        """Debug method to check action log status"""
        logger.info(f"Analytics Debug - Session ID: {self.session_id}")
        logger.info(f"Analytics Debug - Action log length: {len(self.session.action_log)}")
        logger.info(f"Analytics Debug - Chip history length: {len(self.chip_history)}")
        logger.info(f"Analytics Debug - Session player stats: {list(self.session.player_stats.keys())}")
        if self.session.action_log:
            logger.info(f"Analytics Debug - Sample action: {self.session.action_log[0]}")
        return {
            "session_id": self.session_id,
            "action_log_count": len(self.session.action_log),
            "chip_history_count": len(self.chip_history),
            "player_stats_count": len(self.session.player_stats)
        }
    
    def export_to_json(self, filepath: str = None):
        """Export session data to JSON file"""
        try:
            if not filepath:
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                filepath = f"poker_game_{timestamp}.json"
            
            with open(filepath, 'w') as f:
                json.dump(self.session.model_dump(), f, indent=2, default=str)
            logger.info(f"Analytics data exported to {filepath}")
        except Exception as e:
            logger.error(f"Failed to export analytics to JSON: {e}")
    
    def export_actions_to_csv(self, filepath: str = None):
        """Export action log to CSV file"""
        try:
            if not filepath:
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                filepath = f"poker_actions_{timestamp}.csv"
            
            with open(filepath, 'w', newline='') as f:
                writer = csv.writer(f)
                
                # Write header
                writer.writerow([
                    'timestamp', 'hand_number', 'game_stage', 'player_name',
                    'action_type', 'amount', 'chips_before', 'chips_after',
                    'pot_before', 'pot_after', 'position', 'is_all_in'
                ])
                
                # Write data
                for action in self.session.action_log:
                    writer.writerow([
                        action.timestamp,
                        action.hand_number,
                        action.game_stage.value,
                        action.player_name,
                        action.action_type.value,
                        action.amount,
                        action.chips_before,
                        action.chips_after,
                        action.pot_before,
                        action.pot_after,
                        action.position,
                        action.is_all_in
                    ])
            
            logger.info(f"Action log exported to {filepath}")
        except Exception as e:
            logger.error(f"Failed to export actions to CSV: {e}")
    
    def export_chip_history_to_csv(self, filepath: str = None):
        """Export chip movement history to CSV file"""
        try:
            if not filepath:
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                filepath = f"poker_chip_history_{timestamp}.csv"
            
            with open(filepath, 'w', newline='') as f:
                writer = csv.writer(f)
                
                # Write header
                writer.writerow([
                    'timestamp', 'hand_number', 'player_name', 'chips',
                    'pot_size', 'action_context'
                ])
                
                # Write data
                for movement in self.chip_history:
                    writer.writerow([
                        movement.timestamp,
                        movement.hand_number,
                        movement.player_name,
                        movement.chips,
                        movement.pot_size,
                        movement.action_context
                    ])
            
            logger.info(f"Chip history exported to {filepath}")
        except Exception as e:
            logger.error(f"Failed to export chip history to CSV: {e}")