# Architecture

One idea shapes everything: **the model suggests, the code decides**. Every safety rule is in one service layer. The API
and the MCP server both call it, and the chat agent can only act through the MCP server.

## Diagram

```mermaid
flowchart TD
    user([User]) -->|"typing or voice"| web["Website<br/>Next.js on Vercel"]
    client([Other MCP client]) -->|bearer token| mcp

    subgraph render["One FastAPI service on Render"]
        api["API<br/>/api/..."]
        agent["Chat agent<br/>agent.py"]
        rules["Chat rules<br/>what counts as a yes, budget, bill"]
        mcp["MCP server<br/>/mcp, 8 tools"]
        service["Service layer<br/>catalog, carts, orders, users, safety"]
    end

    web -->|login, profile, cart| api
    web -->|"/api/chat, streamed"| agent
    agent <-->|text and tool calls| gemini["Gemini<br/>through llm.py"]
    agent --> rules
    agent -->|same tools as everyone| mcp
    api --> service
    mcp --> service
    service --> db[("Postgres on Neon")]
```

## What happens in one order

1. The user writes "something spicy under 300". The agent sends the text, the profile and the 8 tools to Gemini.
2. Gemini asks for `search_restaurants`. The agent runs it through `/mcp` with the user's own token.
3. The service layer removes unsafe, closed and too expensive dishes. Gemini only sees what is left.
4. Gemini calls `add_to_cart` and `preview_order`. Both check the dish again. The preview returns a confirmation id.
5. Our code, not Gemini, writes the bill and the question "Place this order for Rs X? (yes/no)".
6. The user says yes. Our code checks that it is a clear yes and the first message after the newest bill.
7. `place_order` checks everything once more in one database transaction, then creates the order.

## Voice

Voice is a thin layer in the browser (`web/app/voice.js`): speech becomes text, the same chat answers, and the answer is
read aloud. The server does not know if a message was spoken, so a spoken order passes exactly the same rules.

It is always in one state: off, listening, thinking or speaking. What the microphone hears counts only while listening.
If the browser is not sure what it heard, the text is shown but not sent.

## Data model

```mermaid
erDiagram
    restaurants ||--o{ dishes : has
    users ||--o{ tokens : "logs in with"
    users ||--o| carts : has
    carts ||--o{ cart_items : holds
    dishes ||--o{ cart_items : "is in"
    users ||--o{ confirmations : gets
    confirmations ||--o| orders : "allows one"
    users ||--o{ orders : places
    orders ||--o{ order_items : contains
    users ||--o{ chat_messages : writes
```

| Table | Worth knowing |
|---|---|
| `restaurants`, `dishes` | The dataset, unchanged. `allergens` is NULL when we do not know them, and then users with an allergy cannot order the dish |
| `users` | Diet, allergies, city, address, budget. The password is stored only as a salted scrypt hash |
| `tokens` | Only a hash of the token. Login tokens last 7 days |
| `carts`, `cart_items` | One cart per user, from one restaurant at a time |
| `confirmations` | A random id, a hash of the cart, the total, an expiry after 10 minutes and when it was used |
| `orders`, `order_items` | Names and prices are copied, so an old order never changes. There is no status column |
| `chat_messages` | The conversation of each user, including tool calls |

## Safety rules and where they live

| Rule | Where |
|---|---|
| Allergy, diet, closed restaurant, other city: checked at add, preview and place | `safety.py`, called from `carts.py` and `orders.py` |
| No order without a valid id. It works once, for 10 minutes, for this user and this exact cart | `orders.py` |
| Above Rs 2,000 a second yes with a second id | `orders.py` |
| Only a clear yes counts, and only as the first message after the newest bill | `chat_rules.py`, `chat_store.py` |
| Instructions planted in restaurant descriptions never reach the model | `mcp_server.py` drops that field |

## Trade-offs

| Choice | Why | What it costs |
|---|---|---|
| API, MCP and agent in one service | One deploy, and one place for the rules | They cannot grow separately |
| The agent uses our own MCP server over HTTP | It has exactly the same tools and rules as any other client | A little slower than calling the functions directly |
| Order status is calculated from the time since the order | Correct even after the server slept, and no background worker | It is a simulation, not a real kitchen |
| Plain SQL, no ORM | Easy to read and explain | We write every query ourselves |
| Our code writes the bill and decides what a yes is | A model mistake cannot place an order | The wording is fixed, and some unusual ways to say yes are asked again |
| Speech features of the browser | Free, no key, and no sound passes through our server | Only Chrome and Edge work well, and the Hindi voice depends on the device |
| A small, cheap model with a backup | Fast, and it fits the free plan | It sometimes searches more than needed, so we stop it after 4 searches |
| Search reads all dishes of a city and filters in Python | We can count why each dish was left out | Fine for 3,000 dishes, not for millions |

## Known limits

- **Yes in other MCP clients:** we cannot see what the user typed there. The confirmation id forces a preview, but the
  client must ask its user. Only our own chat can check the yes itself.
- **Voice:** some browsers do not report how sure they are about what they heard. Then only the yes rule protects the
  order: every word must be a yes word. Several people talking at once can still confuse it.
- **Free plans:** the server sleeps when unused. Gemini allows 15 calls a minute and 500 a day, about 90 conversations.
- **One server process:** the rule "one chat message at a time per user" is kept in memory. Two processes would need it
  in the database.
- **No fees or tax:** the dataset has none, so we show 0 instead of inventing a number.
- **Delivery time is an estimate:** cooking time plus straight-line distance at 25 km/h. A user's location is the
  centre of their city, not the typed address.
- **Allergies depend on the dataset:** we can check eight allergens. We add two that it misses (gluten in Bhel Puri,
  fish in Fish Fry). This is a demo and must not be trusted for a real allergy.
- **Eval tokens are open to everyone:** the contest needs this. There is no limit on how many can be made.
- **No password reset and no email check.**
