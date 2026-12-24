# Build log

## Stage 0: 25 Dec 2026

**Built:** repo setup, `/health`, Render config, dataset check.

**What broke**
- The first `/health` test failed because the app did not exist yet. That was expected: test first, code second.

**Where AI helped**
- Claude Code set up the repo, wrote `/health` and its test, and checked the dataset for gaps.

**Decided**
- `/health` returns a fixed answer and never touches the database.
- Python 3.12, with library versions pinned.
