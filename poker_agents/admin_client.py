import sys
import argparse
import requests
import json
from typing import Dict, Any, List, Optional
import time

def start_game(server_url: str):
    """Send a request to start the game"""
    url = f"{server_url}/start-game"
    try:
        response = requests.post(url)
        response.raise_for_status()
        result = response.json()
        
        if "error" in result:
            print(f"Error starting game: {result['error']}")
        else:
            print(f"Game started successfully! Hand #{result.get('hand_number', 0)}")
            
    except requests.exceptions.RequestException as e:
        print(f"Failed to start game: {e}")

def get_players(server_url: str):
    """Get the list of connected players"""
    url = f"{server_url}/players"
    try:
        response = requests.get(url)
        response.raise_for_status()
        result = response.json()
        
        players = result.get("connected_players", [])
        count = result.get("count", 0)
        
        print(f"\nConnected Players: {count}")
        
        for player in players:
            print(f"  - {player.get('name')}: ${player.get('chips')} chips (ID: {player.get('id')})")
            
    except requests.exceptions.RequestException as e:
        print(f"Failed to get players: {e}")

def get_server_info(server_url: str):
    """Get basic server information"""
    url = f"{server_url}/"
    try:
        response = requests.get(url)
        response.raise_for_status()
        info = response.json()
        
        print(f"\nServer Information:")
        print(f"  - {info.get('message', 'No message')}")
        print(f"  - Version: {info.get('version', 'Unknown')}")
        print(f"  - Connected Players: {info.get('connected_players', 0)}")
            
    except requests.exceptions.RequestException as e:
        print(f"Failed to get server info: {e}")

def get_game_state(server_url: str, admin_key: Optional[str] = None):
    """Get the current game state"""
    # Note: In the real implementation, you should add proper admin authentication
    # For now, we'll use a simple fake view since we removed the public game state endpoint
    
    # Try to get server info first
    get_server_info(server_url)
    
    # Then get player info
    get_players(server_url)
    
    print("\nNote: For detailed game state, you need to connect as a player.")
    print("Use the poker_client.py script to join the game and view detailed state.")

def main():
    parser = argparse.ArgumentParser(description='Poker Game Admin Client')
    
    parser.add_argument('--server', type=str, default='http://localhost:8000',
                       help='URL of the poker server (default: http://localhost:8000)')
    
    parser.add_argument('--action', type=str, choices=['start', 'status', 'players', 'info'],
                       required=True, help='Action to perform')
    
    parser.add_argument('--admin-key', type=str, help='Admin key for privileged operations')
    
    args = parser.parse_args()
    
    if args.action == 'start':
        start_game(args.server)
    elif args.action == 'status':
        get_game_state(args.server, args.admin_key)
    elif args.action == 'players':
        get_players(args.server)
    elif args.action == 'info':
        get_server_info(args.server)

if __name__ == "__main__":
    main()