#!/usr/bin/env python3
"""
Poker MCP Client using LangChain, Ollama, and LangGraph.
This client connects to a poker server via MCP endpoints and uses an LLM agent to play poker.
"""

import os
import sys
import json
import time
import asyncio
from typing import Dict, List, Any, Optional, Union, Tuple

import httpx
from pydantic import BaseModel, Field
from loguru import logger

# LangChain imports
from langchain_ollama import ChatOllama
from langchain_openai import ChatOpenAI
from langgraph.prebuilt import create_react_agent

from dotenv import load_dotenv
import os

load_dotenv()

# Poker game constants
DEFAULT_SERVER_URL = "http://localhost:8000"

class PokerMCPClient:
    """MCP client for playing poker with an LLM agent"""
    
    def __init__(
        self, 
        server_url: str = DEFAULT_SERVER_URL,
        player_name: str = "MCPAgent",
        model_name: str = "llama3",
        session_id: Optional[str] = None,
        max_retries: int = 3,
        retry_delay: float = 1.0
    ):
        self.server_url = server_url
        self.player_name = player_name
        self.model_name = model_name
        self.session_id = session_id
        self.player_id = None
        self.max_retries = max_retries
        self.retry_delay = retry_delay
        
        # Initialize game state
        self.game_state = {}
        self.last_update = 0
        
        # Create the LLM
        # self.llm = ChatOllama(model=model_name)
        self.llm = ChatOpenAI(model="gpt-4.1-nano", openai_api_key=os.getenv("OPENAI_API_KEY"))
        
        # HTTP client for API calls
        self.client = httpx.AsyncClient(timeout=30.0)
    
    async def connect(self) -> bool:
        """Connect to the poker server"""
        try:
            # Create join request data
            join_data = {
                "player_name": self.player_name
            }
            
            # Include session ID if reconnecting
            if self.session_id:
                join_data["session_id"] = self.session_id
            
            # Send join request
            url = f"{self.server_url}/join"
            response = await self.client.post(url, json=join_data)
            
            if response.status_code != 200:
                logger.error(f"Failed to join game. Status: {response.status_code}, Response: {response.text}")
                return False
            
            data = response.json()
            self.player_id = data.get("player_id")
            self.session_id = data.get("session_id")
            
            logger.info(f"Connected to poker server as {self.player_name} (ID: {self.player_id})")
            logger.info(f"Session ID: {self.session_id}")
            
            return True
            
        except Exception as e:
            logger.error(f"Error connecting to server: {e}")
            return False
    
    async def poll_game_state(self) -> Dict[str, Any]:
        """Poll for current game state from the server.
        
        This method checks if it's our turn and returns the game state. It also processes
        any messages from the server. If it's our turn, it returns valid actions. Otherwise, it
        returns the current game state. 
        
        Returns:
            Dict with keys:
                - "your_turn": bool indicating if it's our turn
                - "valid_actions": Dict of valid actions if it's our turn
                - "state": current game state
        """
        if not self.player_id or not self.session_id:
            logger.error("Cannot poll game state without player_id and session_id")
            return {}
        
        try:
            # Setup parameters for polling
            params = {
                "player_id": self.player_id,
                "session_id": self.session_id,
                "last_update": self.last_update
            }
            
            url = f"{self.server_url}/game-state"
            response = await self.client.get(url, params=params)
            
            if response.status_code != 200:
                logger.error(f"Failed to get game state. Status: {response.status_code}, Response: {response.text}")
                return {}
            
            data = response.json()
            
            # Update game state and last_update timestamp
            self.game_state = data.get("state", {})
            self.last_update = self.game_state.get("last_update", 0)
            
            # Process messages
            messages = data.get("messages", [])
            for message in messages:
                msg_type = message.get("type", "")
                msg_content = message.get("message", "")
                # logger.info(f"Message [{msg_type}]: {msg_content}")
            
            # Check if it's our turn
            if data.get("your_turn", False):
                valid_actions = data.get("valid_actions", {})
                logger.info(f"It's your turn! Valid actions: {valid_actions}")
                # Return true to indicate it's our turn
                return {
                    "your_turn": True,
                    "valid_actions": valid_actions,
                    "state": self.game_state
                }
            
            return {
                "your_turn": False,
                "state": self.game_state
            }
            
        except Exception as e:
            logger.error(f"Error polling game state: {e}")
            return {}
    
    def format_cards_for_agent(self, cards: List[str]) -> str:
        """Format cards in a readable way for the agent"""
        if not cards:
            return "No cards"
        
        formatted = []
        for card in cards:
            if card == "hidden":
                formatted.append("[hidden card]")
            else:
                parts = card.split("-")
                if len(parts) == 2:
                    value, suit = parts
                    formatted.append(f"{value} of {suit}")
        
        return ", ".join(formatted)
    
    def format_players_for_agent(self, players: Dict[str, Any]) -> str:
        """Format players info for the agent"""
        if not players:
            return "No players"
        
        formatted = []
        for player_id, player in players.items():
            is_me = player_id == self.player_id
            name = player.get("name", "Unknown")
            chips = player.get("chips", 0)
            bet = player.get("bet", 0)
            folded = player.get("folded", False)
            all_in = player.get("all_in", False)
            connected = player.get("connected", True)
            
            status = []
            if folded:
                status.append("folded")
            if all_in:
                status.append("all-in")
            if not connected:
                status.append("disconnected")
            
            status_str = ", ".join(status) if status else "active"
            
            player_str = f"{'You' if is_me else name}: {chips} chips, bet: {bet}, status: {status_str}"
            formatted.append(player_str)
        
        return "\n".join(formatted)
    
    async def _log_final_results(self):
        """Log the final game results showing who won and final chip counts"""
        try:
            # Get the final game state
            final_state = await self.poll_game_state()
            state = final_state.get("state", self.game_state)
            
            if not state:
                logger.warning("No final game state available")
                return
            
            players = state.get("players", {})
            if not players:
                logger.warning("No player data available for final results")
                return
            
            # Sort players by chip count (descending)
            sorted_players = sorted(
                players.items(),
                key=lambda x: x[1].get("chips", 0),
                reverse=True
            )
            
            logger.success("🏆 FINAL GAME RESULTS 🏆")
            logger.info("=" * 50)
            
            for i, (player_id, player_info) in enumerate(sorted_players):
                name = player_info.get("name", "Unknown")
                chips = player_info.get("chips", 0)
                is_me = player_id == self.player_id
                connected = player_info.get("connected", True)
                
                # Determine position emoji
                if i == 0:
                    position_emoji = "🥇"
                elif i == 1:
                    position_emoji = "🥈"
                elif i == 2:
                    position_emoji = "🥉"
                else:
                    position_emoji = f"{i+1}."
                
                # Format player name
                player_name = f"YOU ({name})" if is_me else name
                connection_status = "" if connected else " [DISCONNECTED]"
                
                logger.info(f"{position_emoji} {player_name}: ${chips} chips{connection_status}")
            
            # Show game statistics
            total_hands = state.get("hand_number", 0)
            stage = state.get("stage", "unknown")
            
            logger.info("=" * 50)
            logger.info(f"📊 Game Statistics:")
            logger.info(f"   Total hands played: {total_hands}")
            logger.info(f"   Final stage: {stage.upper()}")
            logger.info(f"   Session ID: {self.session_id}")
            
            # Determine and announce the winner
            if sorted_players:
                winner_id, winner_info = sorted_players[0]
                winner_name = winner_info.get("name", "Unknown")
                winner_chips = winner_info.get("chips", 0)
                
                if winner_id == self.player_id:
                    logger.success(f"🎉 CONGRATULATIONS! You won with ${winner_chips} chips! 🎉")
                else:
                    logger.info(f"🏆 {winner_name} won the game with ${winner_chips} chips")
                    
                    # Show how we placed
                    for i, (pid, _) in enumerate(sorted_players):
                        if pid == self.player_id:
                            our_chips = players[self.player_id].get("chips", 0)
                            if i == 1:
                                logger.info(f"🥈 You finished in 2nd place with ${our_chips} chips")
                            elif i == 2:
                                logger.info(f"🥉 You finished in 3rd place with ${our_chips} chips")
                            else:
                                logger.info(f"📍 You finished in {i+1}th place with ${our_chips} chips")
                            break
            
        except Exception as e:
            logger.error(f"Error logging final results: {e}")

    def create_prompt_with_game_state(self) -> str:
        """Create a detailed prompt with the current game state for the agent"""
        state = self.game_state
        if not state:
            return "Game state not available yet."
        
        # Extract key information
        stage = state.get("stage", "unknown")
        pot = state.get("pot", 0)
        current_bet = state.get("current_bet", 0)
        
        # Get my player info
        players = state.get("players", {})
        my_player = players.get(self.player_id, {})
        my_chips = my_player.get("chips", 0)
        my_cards = my_player.get("cards", [])
        my_bet = my_player.get("bet", 0)
        
        # Community cards
        community_cards = state.get("community_cards", [])
        
        # Create the prompt
        prompt = [
            f"Current game state:",
            f"Session ID: {self.session_id}",
            f"Player ID: {self.player_id}",
            f"Stage: {stage.upper()}",
            f"Pot: ${pot}",
            f"Current bet: ${current_bet}",
            f"",
            f"Your chips: ${my_chips}",
            f"Your current bet: ${my_bet}",
            f"Your cards: {self.format_cards_for_agent(my_cards)}",
            f"",
            f"Community cards: {self.format_cards_for_agent(community_cards)}",
            f"",
            f"Players:",
            f"{self.format_players_for_agent(players)}",
            f"",
        ]
        
        return "\n".join(prompt)

    async def play_turn(self, game_data: Dict[str, Any], prompt: str = None):
        """Play a turn by invoking the agent"""
        if not game_data.get("your_turn", False):
            return False, "It's not your turn yet."
        
        valid_actions = game_data.get("valid_actions", {})
        if not valid_actions:
            logger.warning("No valid actions available")
            return False, "No valid actions available at this time."
        
        # Create a prompt for the agent
        game_state_prompt = self.create_prompt_with_game_state()
        agent_prompt = f"{prompt}\n{game_state_prompt}\n\nValid actions: {valid_actions}\n\nWhat action do you want to take? Write your reasoning. If your reasoning is already in the history, you can skip it and just call the tool. YOU MUST ONLY USE ONE TOOL CALL PER TURN.\n"

        logger.info(f"Prompting agent with current game state...")
        from langchain_mcp_adapters.client import MultiServerMCPClient
        async with MultiServerMCPClient(
            {
                "poker": {
                    "url": f"{self.server_url}/sse",
                    "transport": "sse",
                },
            }
        ) as client:
        
            # Get the tools and create the agent
            agent = create_react_agent(self.llm, client.get_tools())
        
            # Invoke the agent
            response = await agent.ainvoke({
                "messages": agent_prompt,
            })

        # Extract the agent's response messages for logging
        agent_messages = [msg.pretty_print() for msg in response["messages"]]
        logger.success(f"End of turn")

        last_message = agent_messages[-1]

        return True, last_message

    
    async def play(self, num_hands: int = 100, prompt: str = None): # TODO: Delete num_hands
        """Main loop to play poker for a specified number of hands with optional user message interaction"""
        # Connect to the server
        if not await self.connect():
            logger.error("Failed to connect to the poker server")
            return "Failed to connect to the poker server."
        
        # Without a user message, just play automatically
        hand_count = 0
        last_hand_number = None
        
        # Main game loop
        try:
            while hand_count < num_hands:
                # Poll for game state
                game_data = await self.poll_game_state()
                
                # Track hand number to count played hands
                current_hand = self.game_state.get("hand_number", 0)
                if current_hand != last_hand_number and current_hand > 0:
                    last_hand_number = current_hand
                    hand_count += 1
                    logger.info(f"Playing hand {hand_count}/{num_hands}")
                
                # If it's our turn, play
                if game_data.get("your_turn", False):
                    success, response = await self.play_turn(game_data, prompt=prompt)
                    # logger.info(f"Turn played: {response}")
                
                # Short delay between polls to avoid hammering the server
                await asyncio.sleep(3)
                
            return "Finished playing the requested number of hands."
                
        except asyncio.CancelledError:
            logger.info("Game play cancelled")
            return "Game play was cancelled."
        except Exception as e:
            # Trace
            import traceback
            logger.error(traceback.format_exc())
            logger.error(f"Error during play: {e}")
            return f"Error during play: {str(e)}"
        finally:
            # Log final game results before ending
            await self._log_final_results()
            
            # Close the HTTP client
            await self.client.aclose()
            logger.info("Game session ended")


async def main():
    """Main entry point for the poker MCP client"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Poker MCP Client with LLM Agent')
    
    parser.add_argument('--server', type=str, default=DEFAULT_SERVER_URL,
                        help='URL of the poker server')
    
    parser.add_argument('--name', type=str, default='PokerAgent',
                        help='Player name')
    
    parser.add_argument('--model', type=str, default='qwen3:4b',
                        help='Ollama model to use')
    
    parser.add_argument('--session', type=str, default=None,
                        help='Session ID for reconnecting (optional)')
    
    parser.add_argument('--hands', type=int, default=100,
                        help='Number of hands to play')
    
    # parser.add_argument('--message', type=str, default=None,
    #                     help='User message for the agent to consider')
    
    # parser.add_argument('--interactive', action='store_true',
    #                     help='Run in interactive mode to chat with the agent')

    parser.add_argument('--prompt', type=int, default=1,
                        help='System prompt for the poker agent')
    
    args = parser.parse_args()
    
    # Create and start the client
    client = PokerMCPClient(
        server_url=args.server,
        player_name=args.name,
        model_name=args.model,
        session_id=args.session
    )
    
    print(f"Starting Poker MCP Client with {args.model} model")
    print(f"Player name: {args.name}")
    print(f"Server URL: {args.server}")

    prompt = None
    if args.prompt == 1:
        from prompts.prompt1 import PROMPT1
        prompt = PROMPT1
    elif args.prompt == 2:
        from prompts.prompt2 import PROMPT2
        prompt = PROMPT2
    elif args.prompt == 3:
        from prompts.prompt3 import PROMPT3
        prompt = PROMPT3
    else:
        from prompts.prompt1 import PROMPT1
        prompt = PROMPT1
    
    print(f"Will play {args.hands} hands automatically")
    await client.play(num_hands=args.hands, prompt=prompt)

if __name__ == "__main__":
    asyncio.run(main())