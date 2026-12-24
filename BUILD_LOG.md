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

## Stage 1: 25 Dec 2026

**Built:** tables, seed script, sign up, log in, profile, eval token, search with ETA, menus, carts.

**What broke**
- Nothing failed after the code was written, so I broke three rules on purpose in a copy (allergen check, cart safety check, cart lock). The tests caught all three.
- The `/health` test had become too weak: once a test database was connected, it would not have noticed a database call. It now fails if `/health` touches the database.

**Where AI helped**
- Claude Code wrote the tests first, then the code, and ran the checks above.

**Decided**
- No invented fees: delivery and tax show as 0, because the dataset has none.
- ETA = prep time + straight-line distance at 25 km/h. An order uses its slowest dish.
- With no exact location, the delivery point is the average position of the city's restaurants.
- Restaurant descriptions are stored but never returned, so injected text cannot reach a model.
- An allergen we do not recognise blocks the dish. We do not guess.
- There are only 8 tools and none removes a dish, so `add_to_cart` has a "set" mode. Setting 0 removes it.
- One restaurant per cart, and only restaurants in the user's city.
