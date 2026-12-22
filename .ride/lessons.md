# The project's lessons

### 2026-12-21: Run Python tests with python3 -B so no bytecode is committed
Source: ride's log, cards 1.1 to 1.5 (scope findings on committed __pycache__ files, every card)
Describes: moneypage/**, tests/**
The repo has no .gitignore, so every test run leaves __pycache__/*.pyc that the engine commits, and the reviewer raises a scope finding.
Run tests as `python3 -B -m unittest ...` (`python` is not on PATH), and delete any __pycache__ left in the worktree before you finish.
A .gitignore for __pycache__/ needs its own card, since it is outside every card's Scope.

### 2026-12-22: A README adds no figure or fact the card does not ask for
Source: ride's log, card quick-take-the-session-s-branch-ride-readme-2 (docs findings in attempt 2, then an escalation)
Describes: README.md, tests/test_deploy.py
Each README fix added a dated snapshot figure or a live URL stated as fact, and the reviewer refused it as stale or unproven.
Add only what the goal names; keep a URL's original condition (such as setup done); word a sample figure as a sample, never as "most".
If a goal word is ambiguous (image: picture or Docker image), pick one and name it in the README.
