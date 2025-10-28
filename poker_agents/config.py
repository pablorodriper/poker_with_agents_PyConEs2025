"""
Poker game configuration constants and settings.
"""

# Poker game constants
INITIAL_CHIPS = 1000
SMALL_BLIND = 5
BIG_BLIND = 10
MIN_PLAYERS = 2
MAX_PLAYERS = 8
PLAYER_TIMEOUT = 3000           # Time a player has to make a decision
RECONNECT_TIMEOUT = 180         # Time a player's slot is reserved after disconnect (3 minutes)
PLAYER_ACTIVITY_TIMEOUT = 6000  # Time since last poll to consider player disconnected
POLLING_DELAY = 1               # Delay between polls in seconds

# Server settings
SERVER_VERSION = "1.0.0"
SERVER_HOST = "0.0.0.0"
SERVER_PORT = 8000
MCP_SERVER_VERSION = "1.0.0"