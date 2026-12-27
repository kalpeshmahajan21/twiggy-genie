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
    agent <-->|text and tool calls| gemini["Gemini, then Sarvam<br/>through llm.py"]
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
5. The screen shows the bill. Our code, not Gemini, asks "Total ₹X. Shall I place the order?", at once, without another
   call to a model.
   If the user asks something first ("is it spicy?"), the model answers and our code shows the bill again.
   While this bill waits, `change_words.py` reads the newest message. Without a word of change the model's `add_to_cart` is refused, and the same bill is asked again.
6. The user says yes. Our code checks that it is a clear yes to the newest bill, and places the order itself
   through the same `place_order` tool. This step needs no AI. If we fail before we answer, the user can say yes again.
7. `place_order` checks everything once more in one database transaction, then creates the order.

## Voice

Voice is a thin layer: speech becomes text (live over the WebSocket `/api/voice/live`, or `POST /api/voice/hear` for a whole recording), the same chat answers, and the answer is read
aloud (`POST /api/voice/speak`). The chat does not know if a message was spoken, so a spoken order passes exactly the same
rules. The provider is in one file, `app/speech.py`. The website part is `web/app/voice.js`.

It is always in one state: off, listening, thinking or speaking.

- **End of speech:** the website measures the loudness 20 times a second. 0.7 seconds of quiet end a complete
  sentence, and 1.2 seconds end one that `complete.py` finds open ("and", "और", a number) and every yes.
  Speech is about 0.2 seconds of sound, so a short click does not count.
- **Live words:** the browser sends the sound to our server while the person speaks, and `live_speech.py` passes it to Sarvam. The key
  stays on our server. The first message holds the login, so it is never in an address, and only our own website may connect.
  The words that are not final are only for the screen. Only the final text is sent to the chat, once. Every second is counted before
  Sarvam gets it. If anything fails, the website sends the whole recording the old way, and after that the browser takes over.
- **Early search:** if a message is only one dish and a number, our code searches before the model starts. This saves one model call.
- **Orders without a model** (`shortcuts.py`): "2 masala dosa order karo", "यही order कर दो", "272 वाला" and "make it three, and cheaper"
  go straight to the cart and the bill, through the same tools and checks. One unknown word is enough to ask the model instead.
- **"Hey Genie"** (`wake.js`): the browser's own recognition listens for the words. It stops before Genie speaks, while the voice is
  on and when the tab is hidden, so she never hears herself. The words after "Hey Genie" go through the normal chat.
  It reads the browser's five best ideas of what was said, because Chrome often writes "hey Jini" or "hey Jenny" first.
- **What she says and what the page shows** (`spelling.js`): the voice gets its own spelling of the dish names. `dishNow` in `glow.js` uses the same
  spelling to find the dish she is at, so the right card glows. `glow.py` finds the dishes in an answer of the model, only among dishes that a search found.
- **Her name** (`learned_names.js`, `teacher.js`): the user says "Hey Genie" three times, and we save how the browser writes it, only in this browser.
  At most 6 spellings, never a dish, a yes, a no or a normal word. It does not recognise a person. On a phone `wake.js` starts again at most every 2 seconds and
  sleeps after 5 minutes without her name. If the microphone is still busy for the normal voice, `microphone.js` tries once more.
- **Speed** (`timing.py`, `voice_times.js`): every answer has a `Server-Timing` header, and the browser logs the times of a spoken sentence. Fixed sentences are saved sounds
  (`ready_sentences.json`). For other answers `speech.py` starts the sound of the first sentence before the browser asks for it, within the same limits. Dishes are still
  read from the database, not from memory: a search costs about 30 ms, and it is the place of the allergy checks.
- **Even loudness** (`sound_level.js`): every part of an answer is brought to the same loudness before it plays.
- **Photos** (`photo.js`): kept by the browser for a year under an address with a version, a small one for rows, and two more tries after a failure.
- **Talking over Genie:** while she speaks, the microphone waits for about a quarter of a second of loud speech. Then she stops, and
  the half second before that is kept too, so the first word is not lost. The browser removes most of her own voice from
  the microphone. In case some is left, a yes from such a recording does not count, and she asks again. The website sends
  `interrupted_at`, the share of the answer that was said. It is saved with the message, and the model is told where she stopped.
- **Silence:** a speech model can invent an order for a silent recording. So the website and the server both measure the
  loudness first, and a recording without speech never reaches the model. Unclear speech has no text, so it is never a yes.
- **Noise:** the live words decide. An empty text means that nobody spoke, so the website listens on (`voice.js`). `createEndOfSpeech` ends a sentence when it
  stays loud but no new word came for 1.2 seconds. New words come about every 0.3 seconds, so a normal sentence is not cut.
- **She switches herself off:** the server sends the event `rest` after an order, thanks or bye if nothing is open. Then the browser waits 15 seconds for a word.
- **Fast start:** the website asks for the sound of the first sentence and of the rest at the same time, and plays the first
  as soon as it is ready. After 3 seconds without an answer it plays a short saved line, once.
- **Limits:** 25 seconds for a recording, and for each user 10 minutes of listening and 10,000 letters of speaking a day.
  For all users together Rs 5 a day, see "Money".
- **If Sarvam fails** (`voice_ears.js`): `GET /api/voice/status` says before the first word if our voice works today. If not, or after a
  failure, the browser speaks and listens for the rest of the visit. So one conversation has one voice. Our own code still measures the
  loudness and decides when a sentence is over. On a phone only one program can use the microphone, so there the words decide.
- **Hindi letters:** speech recognition writes "मसाला डोसा", but our data has only English letters. `hindi_food.py` changes
  the food words before every search.

## Order updates

The website keeps `GET /api/orders/updates` open while an order is on its way. There is no background worker: the status
depends only on the time, so the server knows when the next change comes, sleeps until then, reads the order again and
sends the news. In between it does not touch the database. The updates are not saved in the chat, so they can never come
between a bill and the user's yes.

The same connection moves the rider on the map every 5 seconds while the food is on its way. There is no real rider:
`rider_position` in `orders.py` draws a straight line from the restaurant to the user and uses only our server's clock. The website
shows the same share of the way along drawn streets. The streets and the rider's name are made up, and the page says so.

## When a model is not available

`llm.py` tries the models in this order: Sarvam 105B, Gemini 3.5 Flash-Lite, Gemini 3.1 Flash-Lite. `LLM_MODELS` changes the
list, so `LLM_MODELS=sarvam-105b` runs on Sarvam only.

| What happens | What we do |
|---|---|
| No data for 5 seconds | Next model at once, without a retry. Skip this model for 2 minutes, unless it is the only one left |
| Server busy (500, 503) | Wait 2 seconds and try the first model once more, then the next model |
| Wrong request or key, no money, no such model (400, 401, 402, 403, 404) | Next model at once, in the same message. After 401, 402 or 403, skip this model for 10 minutes. The key is never logged |
| Today's money for Sarvam chat is used up | Do not ask Sarvam. Gemini answers |
| Limit per minute (429) | Next model at once. Skip this model for as long as the answer says |
| Limit per day (429) | Next model at once. Skip this model until midnight in California, when Google's day ends |
| One message takes 12 seconds | Stop asking models, say honestly that it takes too long, and use the simple rules below. The cart stays |
| Every model is out | Say so in the user's language. Search, cart, bill, yes and tracking still work with simple rules (`no_ai.py`) |

The chat history is saved in Gemini's format. `sarvam.py` converts messages and tool calls in both directions. The list of
skipped models is only in memory, so after a restart each model is asked once again.

`timing.py` logs the time of every step (hearing, each model by name, each tool, speaking), without any text of the user.

## Money

Sarvam costs money, and "Try the demo" makes a new user on every click, so limits for one user are not enough.
`spending.py` counts rupees for all users together, on each day in India: Rs 5 for voice and Rs 3 for Sarvam chat. Both are
settings in Render. The price of voice is known before the call, so the limit is exact. The price of a chat call is known only
after it, so the last calls can go a little over. If a model hangs and never tells its price, we count an estimate.

## How many

A model can forget "10" when the first dish is not possible. So `quantity.py` reads the numbers in the user's own messages and
remembers them until the dish is in the cart. `right_quantity` in `agent.py` then puts the user's number in every
`add_to_cart`, whatever the model wrote. Budgets, minutes, ratings and restaurant numbers are removed first. If the number is
unclear, such as "2 or 3 dosas", nothing is added and the user is asked. An order starts the count again.

## When a city does not have a dish

If no name in the city matches, `close_dishes` in `catalog.py` looks for other dishes: the screen gets all of them, the model at most 2. A dish is close if it shares a
word with the wish ("paneer") or is of the same kind ("biryani" and "rice"). The dataset does not say which dishes are alike,
so the kinds are a short list written by hand. Every offer passes the same rules as a normal search. The price rule checks one
dish, not the price times the quantity. The bill shows if the whole order is over the budget.

## Mood, illness and distress

`mood.py` looks at every message before the model does. It checks for distress first, then illness, then a bad mood.

- **Distress:** our code sends a fixed text and no food. For sentences that our list does not know, the model can call
  `show_care_message`. This is not an MCP tool. It only makes our code send the same text.
- **Bad mood:** our code writes the sentence and picks the dishes. It saves them in the chat like a search result, so the model
  knows which dish "the first one" is.
- **A message that also names a dish** goes to the model, with one extra line: be kind, and give no medical advice.
- **Health claims:** `remove_health_claims` drops a sentence of the model that says a food helps against an illness.
- **Comfort food:** `food_in` keeps only words from our dish names and a short list of other foods. So a mood or an illness cannot
  get into the profile.

## Suggestions

`GET /api/suggestions` returns the usual dish (ordered at least twice) and three dishes for the time of day in India. The
code checks diet, allergies, budget, city and opening every time. The website shows them as buttons, and a button only
sends a normal chat message. So the bill and the yes stay the same. The model gets the id of the usual dish, never its name.

## Home page and design

`GET /api/home` (`app/home.py`) uses the same `why_removed` check as the search. With a location, dishes come from the smallest
distance that has any (1, 3, 5, 10, 20 km), and the answer says which one was used, so the title is true. "Best price" compares the
same dish in the same size, and the difference is to the **next cheapest** restaurant, not to the dearest one.

A press on a dish sends a normal chat message, so there is no second way to order. The chat stream has one more event, `dishes`,
with every dish that matches (at most 30, from all open restaurants), and all of them passed the same checks as an order. Our code
(`dish_list.py`), not the model, decides which one Genie means: the best rated within the budget, or the cheapest or lowest rated if
the user asked for that. The model still gets only a few dishes. A press also sends the `dish_id`, so exactly that dish is added.

The website has one address per page (`/`, `/results`, `/order`, `/tracking`, `/history`, `/profile`, and `/chat` on a phone). The page next to the
chat follows the events of the chat: `dishes` opens the list, `preview` opens the bill, and a placed order opens the map. The buttons
"Place order" and "Cash on delivery" send a normal chat message, so there is still only one way to order.

Voice is a part of the chat (`web/app/voice_light.js`) and does not change the voice logic in `voice.js`. The meter that finds the end of a
sentence also gives the loudness, and Genie's own sound has a second meter. The loudness goes into CSS variables, so React draws
nothing again for it, and only `transform` and `opacity` move. Genie's mouth follows the loudness of her own sound, and her words appear
as far as the sound has been played.

## Why Engine

Our search is code, so it knows which rule removed which dish. Each search saves its city, if something was found, and how
many dishes each rule removed. It never saves the user or the words. `GET /api/insights` returns only totals of the last
7 days and hides every group with fewer than 5 searches. All data so far is simulated: it comes from tests and demo users.

## What Genie learns

All of it is in `learned.py`. Our code counts orders. The model decides nothing here, and it never sees the list.

1. When our chat places an order, one word is saved with it: `dish`, `dish_budget`, `restaurant`, `usual` or `genie`. The message is
   not saved with the order. It is `genie` if the user did not name the dish before Genie did. Orders from the API, from other
   MCP clients and from eval users have no word, because we do not know how they were chosen. They do not count.
2. The orders are counted each time, so there is no second copy that can be wrong.

| Number | Value | Why |
|---|---|---|
| `LOVE_ORDERS` in `LOVE_DAYS` | 10 in any 30 days | Every third day. Two or three orders can be chance |
| `LOOK_BACK_DAYS` | 60 | Taste changes. But love from last month should survive a holiday |
| `PLACE_DISHES` | 3 different dishes | One dish ordered 10 times is love for the dish, not for the restaurant |
| `ASK_AGAIN_DAYS` | 30 | A no, or no answer, should not be asked about after each order |

| The user said | Counts for |
|---|---|
| "Butter Chicken", or "my usual" | this dish here, the restaurant, the kind of dish, the time of day |
| "something from Tadka Cafe" | the restaurant |
| "pav bhaji under 200" | the kind of dish and the time of day. The price chose the restaurant, not the user |
| "something nice", "something under 200" | nothing: Genie picked it |

- **The question** comes from our code, after an order that contains the thing it asks about. The answer is read before we look for an
  open bill. So a yes to it can only save, even with a full cart and an open bill.
- **"My usual"** takes the saved habit of this meal first, then a saved dish, restaurant or kind of dish, and then the old rule: the
  dish ordered most, at least twice. For a restaurant it offers the dish ordered most there and asks if they want another one.
- **A bad mood** offers the comfort food from the profile first, because the user typed that for exactly this. Then the usual.
- **Dessert** is offered after a main dish, once in 12 hours, as a separate order, because a cart holds one restaurant.
- Every offer passes the diet, allergy, budget, city and opening checks again, and the normal bill and yes follow.
- **Sample history** (`sample_history.py`) is about 65 made-up orders with `is_sample`. Those users are not counted in the Why Engine.

## Location

`location.py` and `RINGS` in `catalog.py`. The browser rounds the place to 3 decimals, about 100 metres, and the server rounds again.

- The nearest city centre within 40 km becomes the city. Farther away nothing is saved, and the user chooses a city.
- With a location, the search takes the smallest ring with a match: 3, 5, 10 or 20 km, nearest first. Without one, it sorts by rating.
- "What is good nearby?" is answered by our code: up to 3 open places rated 4.0 or more that have a dish for this user. They are called
  top rated. We have no data about who is famous.
- The model gets `km` and `within_km`, never the coordinates. For other AI assistants we also remove the map of an order, because it
  shows the home. The coordinates travel in the body of a request, so they are in no address and no log.
- Deleting the location also puts the city centre into old orders, which keep a copy for the map.
- Eval users cannot set a location, so they work exactly as before.

## Chats and own data

Everything that reads the conversation (the model, budget, quantity, language, open question and yes) reads only the chat of this
message. The cart, the orders and what Genie learned belong to the user. A yes needs a question in the same chat that is newer than the
bill, so an old chat can never order a new bill, or the other way round. Every query has the user id in it: the chat of somebody else
gives 404. `/api/chat` without a `chat_id` uses the newest chat, so other clients work as before.

`own_data.py` answers questions about time, wallet, last order and spending from the database, before the model is asked.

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
    users ||--o{ chats : has
    chats ||--o{ chat_messages : contains
    users ||--o{ learned : "was asked about"
    users ||--o{ chat_usage : "has per day"
    users ||--o{ voice_usage : "has per day"
    search_events ||--o{ search_rejections : "has reasons"
```

| Table | Worth knowing |
|---|---|
| `restaurants`, `dishes` | The dataset, unchanged. `allergens` is NULL when we do not know them, and then users with an allergy cannot order the dish |
| `users` | Diet, allergies, city, address, budget, comfort food, and the limit and balance of the demo wallet. The password is stored only as a salted scrypt hash |
| `tokens` | Only a hash of the token. Login tokens last 7 days |
| `login_tries` | Failed logins for each email, as a hash. After 5 the email waits 15 minutes. It is the same for an email we do not know |
| `carts`, `cart_items` | One cart per user, from one restaurant at a time |
| `confirmations` | A random id, a hash of the cart, the total, the way of paying, an expiry after 10 minutes and when it was used |
| `orders`, `order_items` | Names and prices are copied, so an old order never changes. There is no status column |
| `learned` | What Genie asked about, and yes, no or deleted. What it learned is counted from `orders.chosen` |
| `chats` | One for each visit. Old messages from before were put into one chat per user |
| `chat_messages` | The messages of a chat, including tool calls. They are deleted with the chat |
| `chat_usage` | Messages per user and day in India. The limit is 100 |
| `spending` | Rupees for Sarvam on each day in India, for all users together |
| `demo_visitors` | Demo users of one visitor in this hour. Only a hash of the address, deleted after the hour |
| `voice_usage` | Seconds of listening and letters of speaking per user and day in India |
| `search_events`, `search_rejections` | The Why Engine. No user and no search words |

## Best deal

One rule, in `deals.py`: **the lowest final bill wins. If two bills are equal, the better dish rating wins, and then the faster one.**

- The whole cart is compared, with its quantities and all charges. A restaurant that lacks one of the dishes is not compared.
- Closed restaurants, other cities, and dishes against the diet or an allergy are left out first. So are bills over the budget.
- A different size is only compared if no offer is left in the same size. The line then says that it is another size, and it is never
  called a better deal.
- The search marks the best place for each dish with `best_deal`, by the same rule for one dish. The model is told to add that one,
  unless the user named a restaurant or wants the fastest or best rated. The bill then checks again and tells the truth, also if the
  model chose another one.
- A better deal elsewhere is mentioned once for each order. We never switch by ourselves.

## Demo wallet

It holds demo money only. `wallet_limit` is NULL when the wallet is off, and "add demo money" fills the balance up to the limit.

1. The preview stores the way of paying, wallet or cash, with the confirmation id. So a yes always pays the way the bill said.
2. `place_order` locks the cart and the user, checks the id, the cart and the balance, saves the order and takes the money, all in one
   transaction. If any step fails, the database undoes all of them.
3. The same id cannot pay twice, because it works once and `orders.confirmation_id` is unique.
4. The balance cannot go below zero: the UPDATE has `wallet_balance >= total` in its WHERE, and the table has a CHECK as well.
5. `cancel_order` locks the order. The first call marks it as cancelled and gives the money back. The next one sees that and stops.

"Cash on delivery", "add demo money" and the answer after a refund are written by our code, so the balance is always right. If the message also changes the cart, the model gets it.
Users of `/api/eval/token` have `is_eval`, so they can never have a wallet.

## Safety rules and where they live

| Rule | Where |
|---|---|
| Allergy, diet, closed restaurant, other city: checked at add, preview and place | `safety.py`, called from `carts.py` and `orders.py` |
| No order without a valid id. It works once, for 10 minutes, for this user and this exact cart | `orders.py` |
| Above Rs 2,000 a second yes with a second id | `orders.py` |
| Only a clear yes counts. Every message after the newest bill must be a clear yes, and we have not answered in between | `chat_rules.py`, `chat_store.py` |
| Instructions planted in restaurant descriptions never reach the model | `mcp_server.py` drops that field |

## Trade-offs

| Choice | Why | What it costs |
|---|---|---|
| API, MCP and agent in one service | One deploy, and one place for the rules | They cannot grow separately |
| The agent uses our own MCP server over HTTP | It has exactly the same tools and rules as any other client | A little slower than calling the functions directly |
| Order status is calculated from the time since the order | Correct even after the server slept, and no background worker | It is a simulation, not a real kitchen |
| Plain SQL, no ORM | Easy to read and explain | We write every query ourselves |
| Our code writes the bill and decides what a yes is | A model mistake cannot place an order | The wording is fixed, and some unusual ways to say yes are asked again |
| Sarvam for speech, not the browser's speech recognition | The browser needs one fixed language and wrote "दोष" for "डोसा". Sarvam finds the language itself, answers in under a second and has a warm Hindi voice | It costs about Rs 0.49 a minute for listening and Rs 2 for 1,000 spoken letters |
| A small, cheap model with a backup | Fast, and it fits the free plan | It sometimes searches more than needed, so we stop it after 4 searches |
| Search reads all dishes of a city and filters in Python | We can count why each dish was left out | Fine for 3,000 dishes, not for millions |

## Jobs on GitHub

- `awake.yml` calls `/health` every 5 minutes, because the free server sleeps after some quiet time. `/health` does not touch the database, so the database can still sleep.
- `tests.yml` runs all tests on every push, with a fresh Postgres that lives only during the run. There is no secret in it, and no paid model is called.

## Known limits

- **Budget over MCP:** `preview_order` only warns. The texts of the server tell the assistant to say the amount and to ask, but we cannot force another assistant to do it.

- **Yes in other MCP clients:** we cannot see what the user typed there. The confirmation id forces a preview, but the
  client must ask its user. Only our own chat can check the yes itself.
- **Voice:** it can write down Tamil and Kannada, but CraveGenie answers and understands a yes only in Hindi, English and
  Hinglish. Several people talking at once can confuse it. A longer reply can start to play only after up to 10 seconds,
  because the whole answer is written before the first sentence is spoken.
- **Without AI:** the simple rules know only dish names, and no wishes like "something light".
- **Free plans and money:** the server sleeps when unused. Rs 3 of Sarvam chat is about 50 conversations a day. After that
  Gemini answers, which allows 15 calls a minute and 500 a day for each model. Rs 5 of voice is about 15 spoken answers a day.
- **Quantity:** the rules know common ways to say a number in English, Hindi and Hinglish, not every one. For other sentences the
  model decides. The bill always shows the number before the user says yes. Other MCP clients send their own quantity.
- **One server process:** the rule "one chat message at a time per user" is kept in memory. Two processes would need it
  in the database.
- **Mood and distress:** lists of phrases are never complete, and a joke can get the care text. We prefer one care text too many.
  A very unusual sentence depends on the model, and without a model only the list is left.
- **Learning:** a dish counts as named only if its words are in the message. "The second one" counts as picked by Genie. So Genie
  learns a little too slowly, but it does not claim love that is not there.
- **Location:** the distance is a straight line. Below 20 km the nearest match wins, even if a better rated one is a bit farther.
- **No fees or tax:** the dataset has none, so we show 0 instead of inventing a number.
- **The best deal looks at the price first:** a dish that costs Rs 1 less wins, even if it is rated much lower or comes much later. The
  bill shows the other option, so the user can decide.
- **Delivery time is an estimate:** cooking time plus straight-line distance at 25 km/h. A user's location is the
  centre of their city, not the typed address.
- **Allergies depend on the dataset:** we can check eight allergens. We add two that it misses (gluten in Bhel Puri,
  fish in Fish Fry). This is a demo and must not be trusted for a real allergy.
- **Eval tokens are open to everyone:** the contest needs this. There is no limit on how many can be made.
- **Login limit:** someone who knows an email can block its login for 15 minutes. That is the price of a limit for each email.
- **Demo users are open to everyone:** there is no limit on how many can be made.
- **No password reset and no email check.**

## When a dish is not possible

`not_possible.py` writes the sentence, not the model: "Sorry, अभी Masala Dosa नहीं मिल रहा। उसकी जगह Mysore Masala Dosa देखेंगे?". Over the
budget it says the real lowest price. The close dish in it is saved as an offer, so a yes only makes a bill with it. It never orders.
For a longer message the model answers, and its note begins with the same sentence.

## "Which one?"

If a dish has no number and several versions fit, nothing is added and there is no bill. `choices.py` writes one question with at most
three dishes: best rated, cheapest, fastest. Every dish in it has already passed the diet, allergy, price and opening checks of the
search, and adding it checks them again. The question is saved with the message in the chat, so `chat_store.open_choice` can find it.

| The user says | What happens |
|---|---|
| "the 272 one", "second one", "cheapest", "Tiffin Cafe wala", or taps a dish | `choices.answer` finds it without AI, then the bill |
| A price that two dishes have | One more question, by rating or restaurant |
| "yes" | The best rated one, and **only a bill**. The order needs its own yes to the bill |
| A number, "for two", "you choose", "best" or "cheapest" at once, or only one match | Straight to the bill |
| A word that our code does not know | The model answers. If it tries to add one of several dishes, `must_ask` in `agent.py` asks instead |

## One language, and other scripts

`chat_rules.in_one_language` takes out each sentence of the model that is not in the user's language. If nothing is left, our own
sentence is used. A message in another script (Tamil, Telugu, Kannada and others) is never searched and never ordered. The answer says in
English and Hindi which languages Genie understands.

## Km on the screen

`distance_km` is still empty without a shared location, because the search rings and the 20 km limit use it. The screen has its own field,
`km`. Without a location it starts at the city centre, like the delivery time, and the list says so once. `GET /api/cart` and the MCP tools
did not change. The website reads `GET /api/cart/screen`.

## A cart from an earlier chat

If this chat has not touched the cart, "2 masala dosa" goes to the bill without the model. A cart of another restaurant, or with the same
dish, is replaced. Other dishes stay. Genie says which of the two happened, and the bill shows everything before the yes.

## Small rules of the Order page

`web/app/bill.js` has them, with tests: after the yes the bill stays, with its button switched off, until the map is ready. While a bill
waits for a yes, news about an older order is only in Tracking. `walk.js` lets Genie stop only where no price and no button is behind her,
and over those a tap goes through her. While she walks, a price is like a wall: she turns back. If the page scrolls one under her, she
hurries away. A changed cart makes the bill old, not empty: it stays on the page and cannot be ordered until the new one is there.

## The map

`tracking_page.js` draws the two pins, then the road, then the rider, and then he rides to the place from our server. "Rider starts at" is
the time of the same simulator as the status. "Preview the ride" is only a drawing in the browser: it sends nothing, and the numbers in the
card do not move. With reduced motion everything is there at once and the preview button is hidden.

**The microphone** (`microphone.js`): "Listening" and the "I can't hear you" timer start only when it really runs. After the first permission it is closed and
opened again once, and once more if there are only zeros for 4.5 seconds. The file for the live words has 1.5 seconds to load. After that the
recording starts without live words.

**Thanks** (`thanks.py`): "Okay, thank you" is answered by our code. While a bill waits it is not a yes: Genie asks for the yes again.

**The order of the cards** (`dish_list.first_cards`, `options.grouped`): the dishes that Genie names come first, so the page does not jump and "the first one"
is the first card.

## The entrance and the profile

- **Living Genie** (`live_genie.js`): two CSS variables move her eyes to the mouse, the field or the last letter. CSS does the blinking and waving, so React draws
  nothing again, and the browser stops it while the page is hidden.

- **Film** (`film.js`): `filmAt(t, width, height)` gives the whole picture for second t, so nothing has to be remembered and every second has a test.
  `film_page.js` draws it for each frame. `entrance.js` loads both with `import()` only when the film plays. An error, a file that does not load, "Skip" and
  Escape all end in the same place: the entrance.
- **Create account** (`steps.js`): six questions. The answers, also the password, are only in the memory of the page and go to
  `POST /api/auth/signup` once, after the last question. A taken email is known only then, because an earlier check would tell anybody which emails exist.
- **Name:** `callName` gives the nickname, else the name. It is shown as text in the greetings. It is never part of the prompt or of a tool answer to the model.
- **Address:** `orders.full_address` joins the first line, the second line and the PIN. The fingerprint of a bill contains it, so a change after the bill makes the
  bill invalid, and the order keeps the full text. We never turn an address or a PIN into a position.
- **Profile** (`profile_page.js`): `changedFields` compares the form with what our server has. Only the difference is sent. While there is a difference, `page.js`
  keeps the profile on the screen and asks before it closes, also for Back in the browser.
