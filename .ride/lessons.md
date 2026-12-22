# The project's lessons

### 2026-12-21: Run Python tests with python3 -B so no bytecode is committed
Source: ride's log, cards 1.1 to 1.5 (scope findings on committed __pycache__ files, every card)
Describes: moneypage/**, tests/**
The repo has no .gitignore, so every test run leaves __pycache__/*.pyc that the engine commits, and the reviewer raises a scope finding.
Run tests as `python3 -B -m unittest ...` (`python` is not on PATH), and delete any __pycache__ left in the worktree before you finish.
A .gitignore for __pycache__/ needs its own card, since it is outside every card's Scope.
