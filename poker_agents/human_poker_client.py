import sys
import asyncio
import json
import random
import string
import argparse
import logging
import time
from typing import Dict, Any, Optional, List
import aiohttp
from pydantic import BaseModel
import inquirer
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich.layout import Layout
from rich import box

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Rich console for pretty output
console = Console()

# Actions that a player can take
class Action:
    FOLD = "fold"
    CHECK = "check"
    CALL = "call"
    BET = "bet"
    RAISE = "raise"
    ALL_IN = "all_in"

RANKS = ['2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K', 'A']
# Map suits to symbols and colors
SUITS = {
    'S': '♠',
    'H': '♥',
    'D': '♦',
    'C': '♣',
}

CARD_WIDTH = 7
CARD_HEIGHT = 5

def make_card(rank: str, suit_key: str) -> Panel:
    """
    Returns a list of strings representing an ASCII art card.
    rank: string, e.g. 'A', '10', 'Q'
    suit: one of 'S', 'H', 'D', 'C'
    """
    # Top border
    lines = ['+' + '-'*(CARD_WIDTH-2) + '+']
    # Rank in top-left, padded
    tr = rank.ljust(CARD_WIDTH-3)
    lines.append(f"|{tr} |")
    # Suit in middle
    suit_char = SUITS.get(suit_key, '?')
    padding = (CARD_WIDTH - 2 - 1) // 2
    lines.append('|' + ' '*padding + suit_char + ' '*padding + '|')
    # Rank in bottom-right
    br = rank.rjust(CARD_WIDTH-3)
    lines.append(f"| {br}|")
    # Bottom border
    lines.append('+' + '-'*(CARD_WIDTH-2) + '+')
    return lines

def draw_hand(cards):
    """
    cards: list of (rank, suit) tuples, e.g. [('A','S'), ('10','H'), ...]
    Prints the cards side by side.
    """
    card_lines = [make_card(rank, suit) for rank, suit in cards]
    # zip the rows together and join
    for row in zip(*card_lines):
        print('  '.join(row))

class PokerClient:
    def __init__(self, server_url: str, player_name: str, session_id: Optional[str] = None):
        self.server_url = server_url
        self.player_name = player_name
        self.session_id = session_id
        self.player_id = None
        self.game_state = {}
        self.running = False
        self.last_update = 0  # Timestamp of last state update
        
    async def connect(self):
        """Connect to the poker server via API call."""
        try:
            # Create session data for join request
            join_data = {
                "player_name": self.player_name
            }
            
            # Include session ID if reconnecting
            if self.session_id:
                join_data["session_id"] = self.session_id
            
            # Send join request to server
            async with aiohttp.ClientSession() as session:
                async with session.post(f"{self.server_url}/join", json=join_data) as response:
                    if response.status != 200:
                        error_msg = await response.text()
                        console.print(f"[red]Failed to join game: {error_msg}[/red]")
                        return False
                    
                    data = await response.json()
                    self.player_id = data.get("player_id")
                    self.session_id = data.get("session_id")
                    
                    console.print(f"[green]{data.get('message')}[/green]")
                    console.print(f"[green]Connected to poker server as {self.player_name} (ID: {self.player_id})[/green]")
                    console.print(f"[dim]Session ID: {self.session_id} (keep this to reconnect if disconnected)[/dim]")
                    
                    self.running = True
                    return True
                    
        except Exception as e:
            console.print(f"[red]Failed to connect to server: {e}[/red]")
            return False
    
    async def receive_updates(self):
        """Continuously poll for game updates from the server."""
        try:
            while self.running:
                await self.poll_game_state()
                await asyncio.sleep(1)  # Poll interval
                
        except asyncio.CancelledError:
            console.print("[yellow]Update task cancelled.[/yellow]")
            self.running = False
        except Exception as e:
            console.print(f"[red]Error in receive_updates: {e}[/red]")
            self.running = False
    
    async def poll_game_state(self):
        """Poll for current game state from the server."""
        if not self.player_id or not self.session_id:
            return
            
        try:
            async with aiohttp.ClientSession() as session:
                params = {
                    "player_id": self.player_id,
                    "session_id": self.session_id,
                    "last_update": self.last_update
                }
                
                async with session.get(f"{self.server_url}/game-state", params=params) as response:
                    if response.status != 200:
                        error_msg = await response.text()
                        logger.error(f"Failed to get game state: {error_msg}")
                        return
                        
                    data = await response.json()
                    from pprint import pprint
                    pprint(data)
                    
                    # Update the game state
                    self.game_state = data.get("state", {})
                    self.last_update = self.game_state.get("last_update", 0)
                    
                    # Process any messages
                    messages = data.get("messages", [])
                    for message in messages:
                        msg_type = message.get("type", "")
                        msg_content = message.get("message", "")
                        
                        # Display certain types of messages to the player
                        # if msg_type in ["welcome", "reconnect", "cards_dealt", 
                        #                "blind", "player_action", "community_cards", 
                        #                "showdown", "hand_complete", "game_reset"]:
                        console.print(f"[cyan]{msg_content}[/cyan]")
                    
                    # Display game state
                    self.display_game_state()
                    
                    # Handle turn if it's our turn
                    your_turn = data.get("your_turn", False)
                    valid_actions = data.get("valid_actions", {})
                    
                    if your_turn and valid_actions:
                        await self.handle_turn(valid_actions)
                        
        except aiohttp.ClientConnectorError:
            console.print("[red]Cannot connect to server. Retrying...[/red]")
        except Exception as e:
            console.print(f"[red]Error polling game state: {e}[/red]")
    
    def parse_card_for_display(self, card_str):
        """
        Parses a card string like "10-Hearts" into a tuple like ("10", "H") for display.
        Returns None if the card is "hidden" or invalid.
        """
        if card_str == "hidden":
            return None
            
        parts = card_str.split("-")
        if len(parts) != 2:
            return None
            
        rank, suit_name = parts
        
        # Map suit name to suit symbol code
        suit_map = {
            "Hearts": "H",
            "Diamonds": "D",
            "Clubs": "C", 
            "Spades": "S"
        }
        
        suit = suit_map.get(suit_name)
        if not suit:
            return None
            
        return (rank, suit)

    def display_game_state(self):
        """Display the current game state in a user-friendly format."""
        # console.clear()
        
        if not self.game_state:
            console.print("[yellow]Waiting for game state...[/yellow]")
            return
        
        # Header
        title = Text(f"Texas Hold'em Poker - {self.player_name}", style="bold white on blue")
        console.print(Panel(title, box=box.ROUNDED))
        
        # Game stage info
        stage = self.game_state.get("stage", "waiting")
        pot = self.game_state.get("pot", 0)
        current_bet = self.game_state.get("current_bet", 0)
        
        stage_info = Text()
        stage_info.append(f"Stage: ", style="bright_white")
        stage_info.append(f"{stage.upper()}", style="green bold")
        stage_info.append(" | Pot: ", style="bright_white")
        stage_info.append(f"${pot}", style="yellow bold")
        stage_info.append(" | Current bet: ", style="bright_white") 
        stage_info.append(f"${current_bet}", style="cyan bold")
        
        console.print(Panel(stage_info, box=box.SIMPLE))
        
        # Player's cards (visual representation)
        player = self.game_state.get("players", {}).get(self.player_id, {})
        player_cards = player.get("cards", [])
        
        if player_cards:
            console.print("\n[bold]Your Hand:[/]")
            # Convert cards to format needed for drawing
            draw_cards = []
            for card in player_cards:
                if card and card != "hidden":
                    card_tuple = self.parse_card_for_display(card)
                    if card_tuple:
                        draw_cards.append(card_tuple)
            
            # Draw the cards
            if draw_cards:
                draw_hand(draw_cards)
        
        # Community cards (visual representation)
        community_cards = self.game_state.get("community_cards", [])
        if community_cards:
            console.print("\n[bold]Community Cards:[/]")
            # Convert cards to format needed for drawing
            draw_cards = []
            for card in community_cards:
                card_tuple = self.parse_card_for_display(card)
                if card_tuple:
                    draw_cards.append(card_tuple)
            
            # Draw the cards
            if draw_cards:
                draw_hand(draw_cards)
            
            # Also show text representation for accessibility
            cards_text = Text("Community cards: ", style="bright_white")
            for card in community_cards:
                # Add colorful card display
                suit = card.split("-")[1]
                color = "red" if suit in ["Hearts", "Diamonds"] else "white"
                cards_text.append(f"[{card}] ", style=f"{color} bold")
            
            console.print(Panel(cards_text, box=box.SIMPLE))
        
        # Players info
        players = self.game_state.get("players", {})
        
        if players:
            # Sort players with current player first
            player_ids = list(players.keys())
            try:
                player_ids.remove(self.player_id)
                player_ids.insert(0, self.player_id)
            except ValueError:
                pass
            
            players_table = Table(show_header=True, header_style="bold blue", box=box.SIMPLE)
            players_table.add_column("Player")
            players_table.add_column("Chips")
            players_table.add_column("Bet")
            players_table.add_column("Cards")
            players_table.add_column("Status")
            
            for p_id in player_ids:
                player = players[p_id]
                
                # Highlight current player's turn
                active_players = self.game_state.get("active_players", [])
                current_idx = self.game_state.get("current_player_index", 0)
                
                is_current_turn = (
                    stage not in ["waiting", "showdown"] and 
                    active_players and 
                    active_players[current_idx % len(active_players)] == p_id
                )
                
                name_style = "green bold" if p_id == self.player_id else "white"
                if is_current_turn:
                    name_style = f"{name_style} on blue"
                
                # Format player's cards
                cards = player.get("cards", [])
                cards_str = ""
                
                if cards:
                    if p_id == self.player_id or self.game_state.get("stage") == "showdown":
                        # Show actual cards for current player or at showdown
                        for card in cards:
                            if card != "hidden":
                                suit = card.split("-")[1]
                                color = "red" if suit in ["Hearts", "Diamonds"] else "white"
                                cards_str += f"[{color}][{card}][/] "
                            else:
                                cards_str += "[grey][ ? ][/] "
                    else:
                        # Show hidden cards for other players
                        cards_str = "[grey][ ? ][ ? ][/]"
                
                # Determine player status
                status = []
                if player.get("folded"):
                    status.append("[red]Folded[/]")
                elif player.get("all_in"):
                    status.append("[yellow]All-in[/]")
                else:
                    last_action = player.get("last_action")
                    if last_action:
                        status.append(f"[cyan]{last_action.capitalize()}[/]")
                
                if not player.get("connected", True):
                    status.append("[grey]Disconnected[/]")
                
                status_str = " ".join(status)
                
                # Add the row
                players_table.add_row(
                    f"[{name_style}]{player.get('name')}[/]",
                    f"${player.get('chips', 0)}",
                    f"${player.get('bet', 0)}",
                    cards_str,
                    status_str
                )
            
            console.print(players_table)
        
        # Show winners if at showdown
        winners = self.game_state.get("winners", [])
        if winners and stage == "showdown":
            winners_panel = Text("WINNERS:\n", style="green bold")
            for winner in winners:
                p_id = winner.get("player_id")
                if p_id in players:
                    winners_panel.append(f"\n{players[p_id].get('name')}: ", style="yellow bold")
                    winners_panel.append(winner.get("description", ""), style="white")
            
            console.print(Panel(winners_panel, box=box.DOUBLE, title="Showdown", title_align="center"))
        
        # Your turn indicator
        if self.game_state.get("your_turn", False):
            console.print("\n[bold white on green]It's your turn to act![/]\n")
    
    async def handle_turn(self, valid_actions: Dict[str, Any]):
        """Handle player's turn by prompting for action."""
        if not valid_actions:
            logger.error("No valid actions provided")
            return
        
        # Display valid actions to the player
        console.print("\n[bold]Available actions:[/]")
        
        action_choices = []
        for action, limits in valid_actions.items():
            if action == Action.FOLD:
                action_choices.append(Action.FOLD)
                console.print(f"[red]FOLD[/] - Discard your hand and forfeit the pot")
            
            elif action == Action.CHECK:
                action_choices.append(Action.CHECK)
                console.print(f"[green]CHECK[/] - Pass the action without betting")
            
            elif action == Action.CALL:
                amount = limits.get("min", 0)
                action_choices.append(Action.CALL)
                console.print(f"[yellow]CALL ${amount}[/] - Match the current bet")
            
            elif action == Action.BET:
                min_bet = limits.get("min", 0)
                max_bet = limits.get("max", 0)
                action_choices.append(Action.BET)
                console.print(f"[cyan]BET[/] - Bet between ${min_bet} and ${max_bet}")
            
            elif action == Action.RAISE:
                min_raise = limits.get("min", 0)
                max_raise = limits.get("max", 0)
                action_choices.append(Action.RAISE)
                console.print(f"[magenta]RAISE[/] - Raise bet between ${min_raise} and ${max_raise}")
            
            elif action == Action.ALL_IN:
                amount = limits.get("min", 0)
                action_choices.append(Action.ALL_IN)
                console.print(f"[red]ALL IN ${amount}[/] - Bet all your remaining chips")
        
        # Get player's choice
        questions = [
            inquirer.List('action',
                          message="Choose your action",
                          choices=action_choices,
                         )
        ]
        
        action = inquirer.prompt(questions)['action']
        amount = 0
        
        # If bet or raise, ask for amount
        if action in [Action.BET, Action.RAISE]:
            limits = valid_actions[action]
            min_amount = limits.get("min", 0)
            max_amount = limits.get("max", 0)
            
            # Ask for amount
            amount_question = [
                inquirer.Text('amount',
                             message=f"Enter amount (${min_amount}-${max_amount})",
                             validate=lambda _, x: min_amount <= int(x) <= max_amount if x.isdigit() else False)
            ]
            
            amount = int(inquirer.prompt(amount_question)['amount'])
        
        # Send action to server
        await self.send_action(action, amount)
    
    async def send_action(self, action: str, amount: int = 0):
        """Send player action to the server."""
        if not self.player_id or not self.session_id:
            console.print("[red]Not connected to server.[/red]")
            return
            
        try:
            async with aiohttp.ClientSession() as session:
                action_data = {
                    "action": action,
                    "amount": amount
                }
                
                params = {
                    "player_id": self.player_id,
                    "session_id": self.session_id
                }
                
                console.print(f"[bold]Sending action: {action} with amount: {amount}[/]")
                async with session.post(f"{self.server_url}/action/", 
                                        params=params, 
                                        json=action_data) as response:
                    console.print(f"[bold]Response status: {response.status}[/]")
                    if response.status != 200:
                        error_msg = await response.text()
                        console.print(f"[red]Error sending action: {error_msg}[/red]")
                        return
                    
                    logger.info(f"Sent action: {action} with amount: {amount}")
                    
                    # Process response after action
                    response_data = await response.json()
                    
                    # Update local game state to reflect it's no longer our turn
                    if response_data.get("status") == "success":
                        # Clear the your_turn flag
                        if "your_turn" in self.game_state:
                            self.game_state["your_turn"] = False

                        # Update player's last action in local state
                        if self.player_id in self.game_state.get("players", {}):
                            self.game_state["players"][self.player_id]["last_action"] = action
                            
                            # Update bet amount for actions that involve betting
                            if action in [Action.BET, Action.RAISE, Action.CALL, Action.ALL_IN]:
                                current_bet = self.game_state["players"][self.player_id].get("bet", 0)
                                self.game_state["players"][self.player_id]["bet"] = current_bet + amount
                                self.game_state["players"][self.player_id]["chips"] -= amount
                                
                                # Check for all-in
                                if self.game_state["players"][self.player_id]["chips"] <= 0:
                                    self.game_state["players"][self.player_id]["all_in"] = True
                            
                            # Update folded status
                            if action == Action.FOLD:
                                self.game_state["players"][self.player_id]["folded"] = True
                        
                        # Force an immediate poll to get the latest state
                        await self.poll_game_state()
                        
        except aiohttp.ClientError as e:
            console.print(f"[red]Error connecting to server: {e}[/red]")
        except Exception as e:
            console.print(f"[red]Error sending action: {e}[/red]")
    
    async def close(self):
        """Close the client connection."""
        self.running = False
        console.print("[yellow]Disconnected from server[/yellow]")

async def main():
    """Main entry point for the poker client."""
    parser = argparse.ArgumentParser(description='Texas Hold\'em Poker Client')
    
    parser.add_argument('--server', type=str, default='http://localhost:8000',
                        help='URL of the poker server (default: http://localhost:8000)')
    
    parser.add_argument('--name', type=str, default=None,
                        help='Player name (default: randomly generated)')
    
    parser.add_argument('--session', type=str, default=None,
                        help='Session ID for reconnecting (optional)')
    
    # parser.add_argument('--start', action='store_true',
    #                     help='Start the game after connecting')
    
    args = parser.parse_args()
    
    # Generate random name if not provided
    player_name = args.name if args.name else f"Player_{random.randint(1000, 9999)}"
    
    client = PokerClient(args.server, player_name, args.session)
    
    console.print(f"[bold]Texas Hold'em Poker Client[/]")
    console.print(f"Connecting to server: {args.server}")
    
    connected = await client.connect()
    
    console.print(f"[green]Connected to server as {player_name}[/green]")
    if connected:
        try:
            # Start receiving updates
            await client.receive_updates()
        except KeyboardInterrupt:
            console.print("\n[yellow]Disconnecting...[/yellow]")
        finally:
            await client.close()
    else:
        console.print("[red]Failed to connect to server. Exiting.[/red]")
    console.print("[yellow]Client closed.[/yellow]")

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        console.print("\n[yellow]Poker client stopped by user[/yellow]")