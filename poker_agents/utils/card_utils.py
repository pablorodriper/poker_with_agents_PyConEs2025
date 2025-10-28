"""
Card utilities for working with playing cards.
"""

from typing import List, Tuple

def parse_card(card_str: str) -> Tuple[str, str]:
    """
    Parse a card string into value and suit components.
    
    Args:
        card_str: Card string in format "value-suit" (e.g., "10-Hearts")
        
    Returns:
        Tuple of (value, suit)
    """
    parts = card_str.split("-")
    if len(parts) != 2:
        raise ValueError(f"Invalid card format: {card_str}")
    return parts[0], parts[1]

def format_card(value: str, suit: str) -> str:
    """
    Format a card from value and suit.
    
    Args:
        value: Card value (e.g., "10", "J", "Q", "K", "A")
        suit: Card suit (e.g., "Hearts", "Diamonds", "Clubs", "Spades")
        
    Returns:
        Formatted card string
    """
    return f"{value}-{suit}"

def get_card_rank(value: str) -> int:
    """
    Get the numeric rank of a card value.
    
    Args:
        value: Card value (e.g., "2", "10", "J", "Q", "K", "A")
        
    Returns:
        Numeric rank (2-14)
    """
    rank_map = {
        "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7, "8": 8, 
        "9": 9, "10": 10, "J": 11, "Q": 12, "K": 13, "A": 14
    }
    return rank_map.get(value, 0)

def get_card_name(value: str) -> str:
    """
    Get the full name of a card value.
    
    Args:
        value: Card value (e.g., "2", "10", "J", "Q", "K", "A")
        
    Returns:
        Full name (e.g., "Two", "Ten", "Jack", "Queen", "King", "Ace")
    """
    name_map = {
        "2": "Two", "3": "Three", "4": "Four", "5": "Five", 
        "6": "Six", "7": "Seven", "8": "Eight", "9": "Nine", 
        "10": "Ten", "J": "Jack", "Q": "Queen", "K": "King", "A": "Ace"
    }
    return name_map.get(value, value)

def format_hand(cards: List[str]) -> str:
    """
    Format a list of cards into a readable string.
    
    Args:
        cards: List of card strings
        
    Returns:
        Formatted hand string
    """
    return ", ".join(cards)