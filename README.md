# Poker with Agents

This is a PoC of a poker game where the players are AI agents. The purpose of this project was to learn about MCPs and how to use them with LangChain. 

This code allows experimentation with different prompts and can be adjusted to work with different models (OpenAI, Ollama, etc). It also supports human players competing against AI agents. 

Since it’s built with LangChain, you can add your LangSmith variables to the `.env` file to trace the agents’ execution.

ATTENTION: This is a PoC. The poker engine is very basic and may have bugs.

# Commands

To run the poker game you need one terminal for the poker engine:
```bash
uv run poker_agents/mcp_server_poker.py
```

one terminal for each poker agent:
```bash
uv run poker_agents/mcp_client_poker.py --name "Player1" --hands 30 --prompt 1
```
```bash
uv run poker_agents/mcp_client_poker.py --name "Player2" --hands 30 --prompt 2
```
```bash
uv run poker_agents/mcp_client_poker.py --name "Player3" --hands 30 --prompt 3
```

and finally one terminal for the admin client to start the game:
```bash
uv run poker_agents/admin_client.py --action start
```

You can also add human players using the human client:
```bash
uv run poker_agents/human_poker_client.py --name "HumanPlayer1"
```


# Example LLM conversation
```
Each player can personalize a strategy editing the `{personal_prompt}`, the rest is mandatory. You can check the current prompts in the `poker_agents/prompts` folder.

================================ Human Message =================================
{personal_prompt}

The current game state is as follows:

Current game state:
Session ID: session_7814_1761647440
Player ID: 1ba945f0-749b-4fdf-8177-9d48ce928af0
Stage: PREFLOP
Pot: $50
Current bet: $20

Your chips: $710
Your current bet: $10
Your cards: 10 of Hearts, 6 of Hearts

Community cards: No cards

Players:
You: 710 chips, bet: 10, status: active
Player2: 890 chips, bet: 20, status: active
Player3: 1350 chips, bet: 20, status: active


Valid actions: {'fold': {'min': 0, 'max': 0}, 'call': {'min': 10, 'max': 10}, 'raise': {'min': 30, 'max': 720}, 'all_in': {'min': 710, 'max': 710}}

What action do you want to take? Write your reasoning. If your reasoning is already in the history, you can skip it and just call the tool. YOU MUST ONLY USE ONE TOOL CALL PER TURN.

================================== Ai Message ==================================
Tool Calls:
  mcp_call (call_J7GQmHJAOpszVoLEN4c4Z2hl)
 Call ID: call_J7GQmHJAOpszVoLEN4c4Z2hl
  Args:
    player_id: 1ba945f0-749b-4fdf-8177-9d48ce928af0
    session_id: session_7814_1761647440
================================= Tool Message =================================
Name: mcp_call

{"status": "success", "action": "call", "your_turn": false, "note": "Action processed, wait for next turn. Please, do not take any action until it's your turn again."}
================================== Ai Message ==================================

Given the current game state, my hand (10 of Hearts and 6 of Hearts) is relatively weak, especially in the early preflop stage without community cards. The pot is at $50, and the current bet is $20. Since I have already placed a relatively small bet of $10, calling the current bet of $20 is a cautious yet reasonable move to stay in the game and see how the community cards develop.

By calling, I keep my options open for the upcoming community cards, without risking too many chips on a weak hand early in the game. Folding would be too conservative, and raising or going all-in would be too aggressive given my current hand and position.

I will therefore proceed with the call.
```

