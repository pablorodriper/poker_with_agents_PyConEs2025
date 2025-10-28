"""
Hand evaluation service for poker hand analysis.
"""

from typing import Dict, List, Any


def _create_hand_result(rank: int, description: str, kickers: List[int]) -> Dict[str, Any]:
    """Helper function to create standardized hand evaluation result"""
    return {
        "rank": rank,
        "description": description,
        "kickers": kickers
    }


def evaluate_hand(cards: List[str]) -> Dict[str, Any]:
    """
    Evaluate a poker hand.
    Returns a dictionary with the hand rank and description.
    
    Args:
        cards: List of card strings in format "value-suit" (e.g., "10-Hearts")
    
    Returns:
        Dict with rank, description, and kickers
    """
    # Card values mapping for evaluation
    card_values = {
        "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7, "8": 8, 
        "9": 9, "10": 10, "J": 11, "Q": 12, "K": 13, "A": 14
    }
    
    # Parse cards like "10-Hearts" into (value, suit)
    parsed_cards = []
    for card in cards:
        parts = card.split("-")
        value = parts[0]
        suit = parts[1]
        card_value = card_values.get(value, 0)
        parsed_cards.append((card_value, suit))
    
    # Sort by value (highest first)
    parsed_cards.sort(key=lambda x: x[0], reverse=True)
    
    # Extract values and suits
    values = [card[0] for card in parsed_cards]
    suits = [card[1] for card in parsed_cards]
    
    # Value counts for pairs, three of a kind, etc.
    value_counts = {}
    for value in values:
        value_counts[value] = value_counts.get(value, 0) + 1
    
    # Sort the counts for easier hand evaluation
    sorted_values = sorted(value_counts.items(), key=lambda x: (x[1], x[0]), reverse=True)

    # Check for flush (all same suit)
    suit_counts = {}
    for suit in suits:
        suit_counts[suit] = suit_counts.get(suit, 0) + 1
    
    flush_suit = None
    for suit, count in suit_counts.items():
        if count >= 5:
            flush_suit = suit
            break
    
    flush = flush_suit is not None
    
    # If flush exists, get the 5 highest cards of the flush suit
    flush_cards = []
    if flush:
        flush_cards = [card[0] for card in parsed_cards if card[1] == flush_suit]
        flush_cards = sorted(flush_cards, reverse=True)[:5]
    
    # Check for straight (5 consecutive values)
    # Handle special case A-5 straight
    unique_values = sorted(set(values), reverse=True)
    
    # Check for A-5 straight (Ace low)
    if 14 in unique_values and {2, 3, 4, 5}.issubset(set(unique_values)):
        straight_high = 5
        straight = True
    else:
        straight = False
        straight_high = 0
        
        # Check normal straights
        for i in range(len(unique_values) - 4):
            if unique_values[i] - unique_values[i+4] == 4:
                straight = True
                straight_high = unique_values[i]
                break
    
    # Find the best 5-card hand - return with proper HandRank values from the enum
    
        # Royal Flush
    if flush and straight and straight_high == 14:
        return _create_hand_result(
            10,  # HandRank.ROYAL_FLUSH.value
            f"Royal Flush of {flush_suit}",
            []
        )
    
    # Straight Flush
    if flush and straight:
        if straight_high == 5 and 14 in flush_cards:  # A-5 straight flush
            return {
                "rank": 9,  # HandRank.STRAIGHT_FLUSH.value
                "description": f"5-high Straight Flush of {flush_suit}",
                "kickers": [5, 4, 3, 2, 1]  # Ace counts as 1 in A-5 straight
            }
        else:
            return {
                "rank": 9,  # HandRank.STRAIGHT_FLUSH.value
                "description": f"{straight_high}-high Straight Flush of {flush_suit}",
                "kickers": list(range(straight_high, straight_high-5, -1))
            }
    
    # Four of a Kind
    four_of_a_kind = [value for value, count in value_counts.items() if count == 4]
    if four_of_a_kind:
        four = four_of_a_kind[0]
        # Find highest kicker
        kicker = max([v for v in values if v != four])
        card_name = get_card_name(four)
        return _create_hand_result(
            8,  # HandRank.FOUR_OF_A_KIND.value
            f"Four of a Kind, {card_name}s",
            [four, four, four, four, kicker]
        )
    
    # Full House
    three_of_a_kind = [value for value, count in value_counts.items() if count == 3]
    pairs = [value for value, count in value_counts.items() if count == 2]
    
    if three_of_a_kind and pairs:
        # Full house with highest three of a kind and highest pair
        three = max(three_of_a_kind)
        pair = max(pairs)
        three_name = get_card_name(three)
        pair_name = get_card_name(pair)
        return {
            "rank": 7,  # HandRank.FULL_HOUSE.value
            "description": f"Full House, {three_name}s over {pair_name}s",
            "kickers": [three, three, three, pair, pair]
        }
    
    # Can also have full house with two three of a kinds
    if len(three_of_a_kind) >= 2:
        three_of_a_kind.sort(reverse=True)
        primary = three_of_a_kind[0]
        secondary = three_of_a_kind[1]
        primary_name = get_card_name(primary)
        secondary_name = get_card_name(secondary)
        return {
            "rank": 7,  # HandRank.FULL_HOUSE.value
            "description": f"Full House, {primary_name}s over {secondary_name}s",
            "kickers": [primary, primary, primary, secondary, secondary]
        }
    
    # Flush
    if flush:
        high_card_name = get_card_name(flush_cards[0])
        return {
            "rank": 6,  # HandRank.FLUSH.value
            "description": f"{high_card_name}-high Flush of {flush_suit}",
            "kickers": flush_cards[:5]
        }
    
    # Straight
    if straight:
        if straight_high == 5 and 14 in unique_values:  # A-5 straight
            straight_name = "Five"
            kickers = [5, 4, 3, 2, 1]  # Ace counts as 1 in A-5 straight
        else:
            straight_name = get_card_name(straight_high)
            kickers = list(range(straight_high, straight_high-5, -1))
            
        return {
            "rank": 5,  # HandRank.STRAIGHT.value
            "description": f"{straight_name}-high Straight",
            "kickers": kickers
        }
    
    # Three of a Kind
    if three_of_a_kind:
        three = max(three_of_a_kind)
        # Find top two kickers
        kickers = [v for v in values if v != three][:2]
        card_name = get_card_name(three)
        return {
            "rank": 4,  # HandRank.THREE_OF_A_KIND.value
            "description": f"Three of a Kind, {card_name}s",
            "kickers": [three, three, three] + kickers
        }
    
    # Two Pair
    if len(pairs) >= 2:
        # Get the two highest pairs
        pairs.sort(reverse=True)
        high_pair, second_pair = pairs[0], pairs[1]
        # Find highest kicker
        kicker = max([v for v in values if v != high_pair and v != second_pair])
        high_name = get_card_name(high_pair)
        second_name = get_card_name(second_pair)
        return {
            "rank": 3,  # HandRank.TWO_PAIR.value
            "description": f"Two Pair, {high_name}s and {second_name}s",
            "kickers": [high_pair, high_pair, second_pair, second_pair, kicker]
        }
    
    # One Pair
    if pairs:
        pair = pairs[0]
        # Find top three kickers
        kickers = [v for v in values if v != pair][:3]
        card_name = get_card_name(pair)
        return {
            "rank": 2,  # HandRank.PAIR.value
            "description": f"Pair of {card_name}s",
            "kickers": [pair, pair] + kickers
        }
    
    # High Card
    high_card = values[0]
    card_name = get_card_name(high_card)
    return _create_hand_result(
        1,  # HandRank.HIGH_CARD.value
        f"{card_name}-high",
        values[:5]
    )


def get_card_name(value: int) -> str:
    """
    Convert numeric card value to name.
    
    Args:
        value: Numeric card value (2-14)
    
    Returns:
        String name of the card (e.g., "Ace", "King", etc.)
    """
    if value == 14:
        return "Ace"
    elif value == 13:
        return "King"
    elif value == 12:
        return "Queen"
    elif value == 11:
        return "Jack"
    elif value == 10:
        return "Ten"
    elif value == 9:
        return "Nine"
    elif value == 8:
        return "Eight"
    elif value == 7:
        return "Seven"
    elif value == 6:
        return "Six"
    elif value == 5:
        return "Five"
    elif value == 4:
        return "Four"
    elif value == 3:
        return "Three"
    elif value == 2:
        return "Two"
    else:
        return str(value)


def compare_hands(hand1: Dict[str, Any], hand2: Dict[str, Any]) -> int:
    """
    Compare two poker hands.
    
    Args:
        hand1: First hand evaluation result
        hand2: Second hand evaluation result
    
    Returns:
        1 if hand1 is better, -1 if hand2 is better, 0 if equal
    """
    # Compare ranks first
    if hand1["rank"] > hand2["rank"]:
        return 1
    elif hand1["rank"] < hand2["rank"]:
        return -1
    
    # Same rank, compare kickers
    kickers1 = hand1.get("kickers", [])
    kickers2 = hand2.get("kickers", [])
    
    # Compare each kicker in order
    for k1, k2 in zip(kickers1, kickers2):
        if k1 > k2:
            return 1
        elif k1 < k2:
            return -1
    
    # Exactly equal hands
    return 0