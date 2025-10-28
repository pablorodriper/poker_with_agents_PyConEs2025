"""
Visualization utilities for poker game analytics.
Generates various graphs and charts to display game progression and player statistics.
"""

import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import seaborn as sns
import pandas as pd
import numpy as np
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple
from pathlib import Path

from ..models.analytics_models import GameSession, ChipMovement, PlayerActionLog
from ..services.game_analytics_service import GameAnalyticsService

# Set style for better looking plots
plt.style.use('default')
sns.set_palette("husl")


class PokerGameVisualizer:
    """Creates visualizations for poker game analytics"""
    
    def __init__(self, analytics_service: GameAnalyticsService):
        self.analytics_service = analytics_service
        self.session = analytics_service.get_session_data()
        self.chip_history = analytics_service.get_chip_history()
        
        # Create output directory if it doesn't exist
        self.output_dir = Path("poker_analytics_graphs")
        self.output_dir.mkdir(exist_ok=True)
    
    def create_chip_progression_chart(self, save_path: Optional[str] = None) -> str:
        """Create a line chart showing chip progression over time for each player"""
        if not self.chip_history:
            print("No chip history data available")
            return ""
        
        # Convert to DataFrame for easier manipulation
        df_data = []
        for movement in self.chip_history:
            df_data.append({
                'timestamp': movement.timestamp,
                'hand_number': movement.hand_number,
                'player_name': movement.player_name,
                'chips': movement.chips,
                'action_context': movement.action_context
            })
        
        df = pd.DataFrame(df_data)
        
        # Create the plot
        plt.figure(figsize=(14, 8))
        
        # Plot each player's chip progression
        for player_name in df['player_name'].unique():
            player_data = df[df['player_name'] == player_name].sort_values('timestamp')
            plt.plot(player_data['hand_number'], player_data['chips'], 
                    marker='o', markersize=4, linewidth=2, label=player_name)
        
        plt.title(f'Chip Progression Throughout Game\nSession: {self.session.session_id[:8]}...', 
                 fontsize=16, fontweight='bold')
        plt.xlabel('Hand Number', fontsize=12)
        plt.ylabel('Chips', fontsize=12)
        plt.legend(bbox_to_anchor=(1.05, 1), loc='upper left')
        plt.grid(True, alpha=0.3)
        plt.tight_layout()
        
        # Add starting chip line for reference
        if self.session.initial_chip_stack:
            plt.axhline(y=self.session.initial_chip_stack, 
                       color='red', linestyle='--', alpha=0.5, 
                       label=f'Starting Chips ({self.session.initial_chip_stack})')
        
        # Save the plot
        if not save_path:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            save_path = self.output_dir / f"chip_progression_{timestamp}.png"
        plt.savefig(save_path, dpi=300, bbox_inches='tight')
        plt.close()
        
        return str(save_path)
    
    def create_action_frequency_chart(self, save_path: Optional[str] = None) -> str:
        """Create a bar chart showing action frequency by player"""
        if not self.session.action_log:
            print("No action log data available")
            return ""
        
        # Prepare data
        action_data = {}
        for action in self.session.action_log:
            player = action.player_name
            action_type = action.action_type.value
            
            if player not in action_data:
                action_data[player] = {}
            if action_type not in action_data[player]:
                action_data[player][action_type] = 0
            action_data[player][action_type] += 1
        
        # Convert to DataFrame
        df = pd.DataFrame(action_data).fillna(0).T
        
        # Create the plot
        fig, ax = plt.subplots(figsize=(12, 8))
        df.plot(kind='bar', ax=ax, width=0.8)
        
        plt.title(f'Action Frequency by Player\nSession: {self.session.session_id[:8]}...', 
                 fontsize=16, fontweight='bold')
        plt.xlabel('Player', fontsize=12)
        plt.ylabel('Number of Actions', fontsize=12)
        plt.legend(title='Action Type', bbox_to_anchor=(1.05, 1), loc='upper left')
        plt.xticks(rotation=45)
        plt.grid(True, alpha=0.3, axis='y')
        plt.tight_layout()
        
        if not save_path:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            save_path = self.output_dir / f"action_frequency_{timestamp}.png"
        plt.savefig(save_path, dpi=300, bbox_inches='tight')
        plt.close()
        
        return str(save_path)
    
    def create_pot_development_chart(self, save_path: Optional[str] = None) -> str:
        """Create a chart showing pot size development per hand"""
        if not self.session.action_log:
            print("No action log data available")
            return ""
        
        # Group by hand and track pot development
        hand_pots = {}
        for action in self.session.action_log:
            hand_num = action.hand_number
            if hand_num not in hand_pots:
                hand_pots[hand_num] = []
            hand_pots[hand_num].append(action.pot_after)
        
        # Get final pot for each hand
        final_pots = {hand: max(pots) for hand, pots in hand_pots.items()}
        
        plt.figure(figsize=(12, 6))
        hands = sorted(final_pots.keys())
        pots = [final_pots[hand] for hand in hands]
        
        plt.bar(hands, pots, alpha=0.7, color='green')
        plt.title(f'Final Pot Size by Hand\nSession: {self.session.session_id[:8]}...', 
                 fontsize=16, fontweight='bold')
        plt.xlabel('Hand Number', fontsize=12)
        plt.ylabel('Final Pot Size', fontsize=12)
        plt.grid(True, alpha=0.3, axis='y')
        plt.tight_layout()
        
        if not save_path:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            save_path = self.output_dir / f"pot_development_{timestamp}.png"
        plt.savefig(save_path, dpi=300, bbox_inches='tight')
        plt.close()
        
        return str(save_path)
    
    def create_player_statistics_dashboard(self, save_path: Optional[str] = None) -> str:
        """Create a comprehensive dashboard of player statistics"""
        if not self.session.player_stats:
            print("No player statistics available")
            return ""
        
        fig, axes = plt.subplots(2, 2, figsize=(16, 12))
        fig.suptitle(f'Player Statistics Dashboard\nSession: {self.session.session_id[:8]}...', 
                    fontsize=18, fontweight='bold')
        
        # Prepare data
        players = list(self.session.player_stats.keys())
        player_names = [self.session.player_stats[p].player_name for p in players]
        
        # 1. Win Rate (top-left)
        win_rates = []
        for player_id in players:
            stats = self.session.player_stats[player_id]
            win_rate = (stats.hands_won / stats.hands_played * 100) if stats.hands_played > 0 else 0
            win_rates.append(win_rate)
        
        axes[0, 0].bar(player_names, win_rates, color='lightblue')
        axes[0, 0].set_title('Win Rate (%)', fontweight='bold')
        axes[0, 0].set_ylabel('Win Rate (%)')
        axes[0, 0].tick_params(axis='x', rotation=45)
        axes[0, 0].grid(True, alpha=0.3, axis='y')
        
        # 2. Net Winnings (top-right)
        net_winnings = [self.session.player_stats[p].total_winnings for p in players]
        colors = ['green' if x >= 0 else 'red' for x in net_winnings]
        axes[0, 1].bar(player_names, net_winnings, color=colors, alpha=0.7)
        axes[0, 1].set_title('Net Winnings', fontweight='bold')
        axes[0, 1].set_ylabel('Net Winnings')
        axes[0, 1].tick_params(axis='x', rotation=45)
        axes[0, 1].grid(True, alpha=0.3, axis='y')
        axes[0, 1].axhline(y=0, color='black', linestyle='-', alpha=0.8)
        
        # 3. VPIP and PFR (bottom-left)
        vpip_values = [self.session.player_stats[p].vpip for p in players]
        pfr_values = [self.session.player_stats[p].pfr for p in players]
        
        x = np.arange(len(player_names))
        width = 0.35
        
        axes[1, 0].bar(x - width/2, vpip_values, width, label='VPIP', alpha=0.8)
        axes[1, 0].bar(x + width/2, pfr_values, width, label='PFR', alpha=0.8)
        axes[1, 0].set_title('VPIP and PFR (%)', fontweight='bold')
        axes[1, 0].set_ylabel('Percentage')
        axes[1, 0].set_xticks(x)
        axes[1, 0].set_xticklabels(player_names, rotation=45)
        axes[1, 0].legend()
        axes[1, 0].grid(True, alpha=0.3, axis='y')
        
        # 4. Final Chip Counts (bottom-right)
        final_chips = [self.session.player_stats[p].ending_chips for p in players]
        axes[1, 1].pie(final_chips, labels=player_names, autopct='%1.1f%%', startangle=90)
        axes[1, 1].set_title('Final Chip Distribution', fontweight='bold')
        
        plt.tight_layout()
        
        if not save_path:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            save_path = self.output_dir / f"player_statistics_dashboard_{timestamp}.png"
        plt.savefig(save_path, dpi=300, bbox_inches='tight')
        plt.close()
        
        return str(save_path)
    
    def create_hand_timeline_chart(self, save_path: Optional[str] = None) -> str:
        """Create a timeline showing hand duration and stages reached"""
        if not self.session.hand_summaries:
            print("No hand summary data available")
            return ""
        
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(14, 10))
        fig.suptitle(f'Hand Timeline Analysis\nSession: {self.session.session_id[:8]}...', 
                    fontsize=16, fontweight='bold')
        
        # Prepare data
        hand_numbers = []
        durations = []
        stages_counts = []
        
        for hand in self.session.hand_summaries:
            hand_numbers.append(hand.hand_number)
            durations.append(hand.duration_seconds or 0)
            stages_counts.append(len(hand.stages_reached))
        
        # 1. Hand Duration
        ax1.bar(hand_numbers, durations, alpha=0.7, color='orange')
        ax1.set_title('Hand Duration (seconds)', fontweight='bold')
        ax1.set_xlabel('Hand Number')
        ax1.set_ylabel('Duration (seconds)')
        ax1.grid(True, alpha=0.3, axis='y')
        
        # 2. Stages Reached
        ax2.bar(hand_numbers, stages_counts, alpha=0.7, color='purple')
        ax2.set_title('Stages Reached per Hand', fontweight='bold')
        ax2.set_xlabel('Hand Number')
        ax2.set_ylabel('Number of Stages')
        ax2.set_yticks(range(1, 5))
        ax2.set_yticklabels(['Pre-flop', 'Flop', 'Turn', 'River'])
        ax2.grid(True, alpha=0.3, axis='y')
        
        plt.tight_layout()
        
        if not save_path:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            save_path = self.output_dir / f"hand_timeline_{timestamp}.png"
        plt.savefig(save_path, dpi=300, bbox_inches='tight')
        plt.close()
        
        return str(save_path)
    
    def create_all_visualizations(self, base_filename: Optional[str] = None) -> Dict[str, str]:
        """Create all visualizations and return their file paths"""
        if not base_filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            base_filename = f"poker_game_{timestamp}"
        
        visualizations = {}
        
        try:
            visualizations['chip_progression'] = self.create_chip_progression_chart(
                self.output_dir / f"{base_filename}_chip_progression.png"
            )
        except Exception as e:
            print(f"Error creating chip progression chart: {e}")
        
        try:
            visualizations['action_frequency'] = self.create_action_frequency_chart(
                self.output_dir / f"{base_filename}_action_frequency.png"
            )
        except Exception as e:
            print(f"Error creating action frequency chart: {e}")
        
        try:
            visualizations['pot_development'] = self.create_pot_development_chart(
                self.output_dir / f"{base_filename}_pot_development.png"
            )
        except Exception as e:
            print(f"Error creating pot development chart: {e}")
        
        try:
            visualizations['player_dashboard'] = self.create_player_statistics_dashboard(
                self.output_dir / f"{base_filename}_player_dashboard.png"
            )
        except Exception as e:
            print(f"Error creating player dashboard: {e}")
        
        try:
            visualizations['hand_timeline'] = self.create_hand_timeline_chart(
                self.output_dir / f"{base_filename}_hand_timeline.png"
            )
        except Exception as e:
            print(f"Error creating hand timeline: {e}")
        
        return visualizations
    
    def create_real_time_chip_chart(self, save_path: Optional[str] = None) -> str:
        """Create a real-time style chip progression chart with current game state"""
        if not self.chip_history:
            print("No chip history data available")
            return ""
        
        plt.figure(figsize=(15, 8))
        
        # Convert to DataFrame
        df_data = []
        for movement in self.chip_history:
            df_data.append({
                'timestamp': movement.timestamp,
                'hand_number': movement.hand_number,
                'player_name': movement.player_name,
                'chips': movement.chips,
                'action_context': movement.action_context
            })
        
        df = pd.DataFrame(df_data)
        
        # Create the plot with enhanced styling
        for player_name in df['player_name'].unique():
            player_data = df[df['player_name'] == player_name].sort_values('timestamp')
            plt.plot(player_data['hand_number'], player_data['chips'], 
                    marker='o', markersize=6, linewidth=3, label=player_name,
                    markeredgewidth=2, markeredgecolor='white')
        
        # Enhanced styling
        plt.title(f'🎲 Live Poker Game Analysis 🎲\nChip Progression - Session: {self.session.session_id[:8]}...', 
                 fontsize=18, fontweight='bold', pad=20)
        plt.xlabel('Hand Number', fontsize=14, fontweight='bold')
        plt.ylabel('Chips', fontsize=14, fontweight='bold')
        plt.legend(bbox_to_anchor=(1.05, 1), loc='upper left', fontsize=12, frameon=True, shadow=True)
        
        # Add grid with custom styling
        plt.grid(True, alpha=0.4, linestyle='--')
        
        # Add starting chip reference line
        if self.session.initial_chip_stack:
            plt.axhline(y=self.session.initial_chip_stack, 
                       color='red', linestyle='--', alpha=0.7, linewidth=2,
                       label=f'Starting Chips ({self.session.initial_chip_stack})')
        
        # Add current game info
        game_info = f"Total Hands: {self.session.total_hands} | Players: {self.session.total_players}"
        if self.session.duration_minutes:
            game_info += f" | Duration: {self.session.duration_minutes:.1f} min"
        
        plt.figtext(0.02, 0.02, game_info, fontsize=10, style='italic')
        
        plt.tight_layout()
        
        if not save_path:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            save_path = self.output_dir / f"live_chip_progression_{timestamp}.png"
        plt.savefig(save_path, dpi=300, bbox_inches='tight', facecolor='white')
        plt.close()
        
        return str(save_path)


def create_quick_visualization(analytics_service: GameAnalyticsService, 
                             chart_type: str = "chip_progression") -> str:
    """Quick function to create a single visualization"""
    visualizer = PokerGameVisualizer(analytics_service)
    
    if chart_type == "chip_progression":
        return visualizer.create_chip_progression_chart()
    elif chart_type == "action_frequency":
        return visualizer.create_action_frequency_chart()
    elif chart_type == "pot_development":
        return visualizer.create_pot_development_chart()
    elif chart_type == "player_dashboard":
        return visualizer.create_player_statistics_dashboard()
    elif chart_type == "hand_timeline":
        return visualizer.create_hand_timeline_chart()
    elif chart_type == "live":
        return visualizer.create_real_time_chip_chart()
    else:
        print(f"Unknown chart type: {chart_type}")
        return ""


def create_all_charts(analytics_service: GameAnalyticsService, 
                     base_filename: Optional[str] = None) -> Dict[str, str]:
    """Create all available charts for a game session"""
    visualizer = PokerGameVisualizer(analytics_service)
    return visualizer.create_all_visualizations(base_filename)