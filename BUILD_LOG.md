# Build log: CraveGenie, the AI ordering assistant for Twiggy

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

## Stage 2: 25 Dec 2026

**Built:** preview, place, track, cancel, all section 12 safety tests. Also: token expiry, clearer allergen words, and a lock so tests only run on a database whose name ends in `_test`.

**What broke**
- I first picked a test restaurant I thought was in Bengaluru. It was in Pune, so the "too far" rule blocked every order. I switched to one that is really in Bengaluru.
- The full test run on Neon was slow (over 2 minutes), because each query travels to Singapore. Test files now run side by side.

**Where AI helped**
- Claude Code wrote the 42 order tests first (all failed), then the code. In throwaway copies it then removed the expiry, ownership, single-use and lock checks one at a time. The tests caught each one.

**Decided**
- The confirmation id is tied to a fingerprint of dishes, quantities, prices, total and address. Any change needs a new preview.
- Placing an order cancels all other open ids of that user, so an old id cannot order the same cart again later.
- Another user's id gets the same answer as a made-up one, so it reveals nothing.
- Above Rs 2,000 the first id is used up and a second one is issued. Exactly Rs 2,000 is not asked again.
- Status times: ACCEPTED after 1 minute, PREPARING after 3, OUT_FOR_DELIVERY after the prep time, DELIVERED at the ETA. So cancelling is possible for 3 minutes.
- Login tokens last 7 days. Eval tokens last until the end of 5 Feb 2027, India time.

**Open**
- Four dish names do not fit their labels (docs/label_review.csv). Decided in stage 3.

## Stage 3: 25 Dec 2026

**Built:** MCP server at /mcp with the 8 tools, plus two label rules (Bhel Puri counts as gluten, Fish Fry counts as fish).

**What broke**
- The MCP SDK is now version 2 and `FastMCP` is called `MCPServer`, so older examples do not work. I read the current docs first and pinned 2.4.1.
- If a tool returns a plain dict, the SDK copies all of it into the text the model reads, including the injected restaurant descriptions. Every tool now returns a fixed model, and a test checks the whole raw answer.
- The server did not start until `resource_server_url` was set. It is `None`, because we run no OAuth login.

**Where AI helped**
- Claude Code read the SDK docs, wrote the tests first, then the server. It ran a full order with MCP Inspector and removed three protections in throwaway copies to prove the tests notice.

**Decided**
- The MCP tools call the same service functions as the API, so every rule applies to both.
- A refused action is a tool error with a code and a sentence, so the agent can fix it.
- The server only accepts localhost and the Render hostname.
- `track_order` without an id shows the newest order, because there is no tool that lists orders.
- The dataset is unchanged. The two label rules live in `safety.py`. I trust the dataset's Jain labels.

**Open**
- Not tested on the live link yet.
- An outside MCP client shows the preview itself, so we cannot check there that the user really said yes.
