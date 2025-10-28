from random import shuffle


class Deck:
    def __init__(self):
        self.deck = self.shuffle_deck(self.initiate_deck())

    def initiate_deck(self):
        return [
            "1-Hearts", "2-Hearts", "3-Hearts", "4-Hearts", "5-Hearts", "6-Hearts", "7-Hearts", "8-Hearts", "9-Hearts", "10-Hearts", "J-Hearts", "Q-Hearts", "K-Hearts",
            "1-Diamonds", "2-Diamonds", "3-Diamonds", "4-Diamonds", "5-Diamonds", "6-Diamonds", "7-Diamonds", "8-Diamonds", "9-Diamonds", "10-Diamonds", "J-Diamonds", "Q-Diamonds", "K-Diamonds",
            "1-Clubs", "2-Clubs", "3-Clubs", "4-Clubs", "5-Clubs", "6-Clubs", "7-Clubs", "8-Clubs", "9-Clubs", "10-Clubs", "J-Clubs", "Q-Clubs", "K-Clubs",
            "1-Spades", "2-Spades", "3-Spades", "4-Spades", "5-Spades", "6-Spades", "7-Spades", "8-Spades", "9-Spades", "10-Spades", "J-Spades", "Q-Spades", "K-Spades"
        ]

    def shuffle_deck(self, deck):
        shuffle(deck)
        return deck

    def draw_a_card(self) -> str:
        """
        Draw a card from the deck.

        Returns:
            str: The card drawn from the deck in the format 'Rank-Suit'.
        """
        return self.deck.pop()
