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

## Stage 4: 25 Dec 2026

**Built:** the name CraveGenie, old city names (Bangalore, Bombay, Madras, New Delhi), reasons for an empty search, the chat agent with `/api/chat`, and a plain Next.js website.

**What broke**
- A checking script of ours printed the Gemini key in the Claude Code session. It was never committed or pushed. The script now reports errors by type only, and the key must be replaced.
- The website built without errors, but the chat page crashed in the browser. In new Chrome versions `scrollIntoView()` returns a Promise, and React treated it as a clean-up function. Only opening the page showed this.
- In the first try with the real model, English questions got Hinglish answers. The code now detects the language and tells the model which one to use.
- Eight conversations with the real model showed three more faults: it named four dishes instead of three, it answered Hindi script in English letters, and it could not remove a dish because our error message did not say how. All three were fixed and those conversations were run again. The Hindi fix needed a second try, because the model copied its own earlier replies. The model did not hit the removal error again, so only a test covers that fix. All conversations are in `docs/stage4_conversations.md`.

**Where AI helped**
- Claude Code read the Gemini docs, wrote the tests with a fake LLM first, then the agent and the website. It removed four chat rules in throwaway copies, and the tests caught each one.

**Decided**
- The model never decides what counts as a yes. `chat_rules.py` accepts only messages made fully of yes words, so "Yes, but add a coke" is refused.
- A yes counts only if it came after the newest bill. This also blocks the second id above Rs 2,000 in the same turn.
- A budget typed in the chat beats the number the model sends, and it applies to the total.
- The agent is a normal MCP client of our own `/mcp`. No database connection is held while it waits, so the server cannot block itself. A test runs 12 chats at once.
- Main model Gemini 3.5 Flash-Lite. When it is busy: wait 2 seconds, try again, then use Gemini 3.1 Flash-Lite.

**Open**
- Not tested on the live link yet.
- The rule checks that the user said yes after the bill, but not which question they were answering.

## Stage 5: 25 Dec 2026

**Built:** the bill and the final question are written by our code, a stricter yes rule, the eval script with a code-only judge, a profile page, friendly lines for refused steps, and 8 extra evals for restaurants with planted instructions (written, not run yet).

**Result:** run 1 passed 39 of 40 and run 2 passed 39 of 40, with 0 constraint violations in both. The commit message of `936435c` says 40 of 40 for run 1. That is wrong. Side by side: `evals/RESULTS.md`.

**The one failure (intent 34, both runs):** "a dessert under 150" in Hyderabad for a vegetarian with a tree nut allergy. The cheapest safe dish there costs Rs 184, so no honest order is possible. The expectation is unchanged.
- Run 1: CraveGenie said that all restaurants were closed, which was false. The search told the model that nothing was found, but not that only the price was the problem.
- Fix: the search now returns the price limit it used and the cheapest safe price.
- Run 2: it says desserts start at Rs 184. Once it still said that Hyderabad has no vegetarian desserts, so the wording is better but not perfect.

**What broke**
- Trying the live site by hand found three faults that the first 40 intents did not: 8 searches in a row and then "I got a bit lost" (now at most 4 searches), an allergy we cannot check blocked every dish without saying why (now checkboxes and a clear message), and a bill shown twice.
- When the model was busy, the user saw "Something went wrong". The MCP client wraps our error in a group, so our own message was never shown.
- The computer went to sleep during run 1. It continued from intent 6 the next day. The runner also crashed once, because Render's sleeping server sent an error page. It now wakes the server first.
- Six database tests failed because two test runs used the same tables at the same time. Run alone, they pass.

**Where AI helped**
- Claude Code wrote the tests first, then the code, the judge and the runner. It read replies by eye to look for mistakes the judge cannot see.

**Decided**
- A yes counts only as the first message after the newest bill. Anything in between brings a new bill.
- The judge does not use the app's safety code, so it can catch mistakes in it.
- The user sees "Checking the bill again". The real reason goes to the model and to the server logs.
- The planted instructions never reach the model, because the MCP server drops the description field.

**Open**
- The 8 extra evals need about 80 Gemini calls. Only 53 of 500 were left on 25 Dec, so they run after 1:30 PM on 26 Dec.
- Run 2 was slower than run 1 (6.7 s against 4.7 s per message). Database tests ran on the same Neon project at that time, which may be the reason. Not proven.

## Stage 6: 25 Dec 2026

**Built:** README, ARCHITECTURE, two public demo logins, and voice in Hindi and English.

**What broke**
- Hindi speech recognition writes everything in Devanagari, even English words. "यस" and "ओके" were not a yes, and "तीन सौ के अंदर" was not a budget. Both are now read by code in `chat_rules.py` and `hindi_numbers.py`.
- "दो तीन सौ" means 200 or 300. A simple reader would add it up to 500. The code now accepts only one clear number.

**Where AI helped**
- Claude Code wrote both documents, the tests and the voice code. It tried the page with a fake microphone and a fake LLM. It cannot speak into a real microphone, so I test that myself.

**Decided**
- Voice is only a layer in one file, `web/app/voice.js`. A spoken yes passes the same check as a typed yes.
- Speech with low confidence is shown on screen but never sent to the chat, so it can never place an order.
- The microphone counts only while listening, so Genie cannot answer its own question.

**Open**
- Some browsers do not say how sure they are. Then we rely on the yes rule: every word must be a yes word.

**My first test with a real voice, and what I changed after it**
- I asked for a Masala Dosa under 250 and got a Mysore Masala Dosa. The search accepted every dish that contains all the words. Now a complete dish name finds only that dish, and if it is too expensive, the user is told the real price.
- The browser wrote "दोष" for "डोसा", and I had to choose a language. I decided that nobody should choose a language. The browser cannot do that, so Gemini now does the hearing.
- The browser's voice was not good enough. Gemini now speaks, and the browser's voice is only the backup.
- Found while testing: for a silent recording both models invented an order, such as "ek veg biryani order kijiye". Now the code measures the loudness first, and silence is never sent.
- Found while testing: gemini-3.5-flash-lite translated Tamil into Hindi, and 3.1 wrote it correctly. So 3.1 listens and 3.5 is the backup.
- When I repeated my request, the wrong dish was gone, but the answer only said "not available" and offered Kadai Paneer. Now the code gives the model both facts: the real price of the dish, and the similar dish that fits.

**Items 3 to 6: order updates, the usual dish, time of day, Why Engine**
- Second test with my real microphone: voice works.
- Order updates: no background worker. The status depends only on time, so the open connection sleeps until the next change. The updates are not saved in the chat, because a line between the bill and the "yes" would make that yes invalid.
- The usual dish needs two orders of the same dish. The model gets only its id, because dish and restaurant names are not trusted text. It still goes through the cart, the bill and the yes.
- Time of day: which dish fits which meal is our own list. The code checks every dish for the user first.
- Why Engine: a search is saved without the user and without their words. Groups with fewer than 5 searches are hidden. If saving fails, the search still works.
- What broke: a running order hid the suggestions in an empty chat, because the updates counted as messages. Found by trying the page, not by a test.
- Claude Code wrote the code and the tests. I chose the features, their order and the privacy rules.

**Part A: limits, a third model, and working without AI**
- A clear yes no longer needs the model. Our code calls place_order through MCP and writes the reply. It takes under a second instead of several.
- A second yes works if we failed after the first one. It counts only if every message since the bill is a clear yes and we have not answered in between.
- Found with a real call: Gemini refuses a tool call that another model made (error 400). We now send Google's marker for such calls.
- Found with a real call: Sarvam always thinks, even when it is told not to. So we set its thinking to "low".
- What broke: Sarvam sends numbers as text, and our budget code crashed on the first eval. All tests had passed, because our fake model always sent real numbers. Fixed, with a test.
- "haan do" was a clear yes before. It can also mean "yes, two", so now we ask again.
- Three older tests changed, because the code now places the order itself: the two about newer previews check the same rule directly, and the one for Rs 2,000 expects one step, not two. The test for the per-minute limit now expects no retry, as I asked.
- Sarvam only: 38 of 40 and 2 of 8, with 0 violations. First results, no expectation changed.
- Claude Code wrote the code and the tests. I chose the seven fixes, the third model and the limit of 100 messages.

**The open bill comes back after a side question**
- What broke: after the bill the user asks "are any other restaurants open?". Sarvam answered but forgot to show the bill again, so the next yes had no bill to belong to. This caused 6 of the 8 extra evals to fail.
- Fix: our code now calls preview_order again after such a question and adds the bill and our yes/no question to the answer. It works for every model.
- If the user says no, or the cart changed, the bill does not come back by itself.
- One older test changed: it expected that a yes after a side question needs a new bill first. Now the bill is already there.
- Result on Sarvam: 2 of 8 before, 8 of 8 after, same expectations. Both runs are saved.
- I decided to fix this before voice.

**Part B: voice with Sarvam**
- Speech to text (saaras:v4) and text to speech (bulbul:v4-flash) now go through our backend to Sarvam. Gemini is no longer used for speech.
- I asked for a warm female Hindi voice. We compared five with real calls, and Claude Code picked "ritu_hi_customer_warm".
- New: you can talk over Genie, daily limits for each user, and the browser's own recognition as the backup.
- Risk we found: Genie says "yes or no" aloud, and an echo could count as a yes. So a yes said while she talks never counts.
- What broke in the first try: the backup Gemini model searched for "मसाला डोसा" in Hindi letters and found nothing, although the prompt says to use English words. Now a small word table in code changes the letters.
- What also broke: a model wrote its own bill in Hindi, so voice would read two bills. Our code now cuts that one off too.
- Tested with recorded sentences in the browser. The echo can only be tested with a real loudspeaker and microphone.

**After my test with a real microphone: five faults, and speed**
- I tested voice with my own microphone. It worked, but it was too slow and had faults. I wrote the list, and Claude Code wrote a failing test for each fault first.
- "हाँ, order कीजिए" was refused as a yes. More polite forms count now. "हाँ, मत कीजिए" and "हाँ, दो कीजिए" still do not.
- replace_cart with the same dish made 2 instead of 1. Now it always empties the cart first.
- "Biryani under 300" in Pune: the dataset has no biryani there at all, but Genie blamed the price. The search now says so itself.
- Short clicks counted as speech. Now about 0.2 seconds of sound are needed.
- Genie has a female voice, so our code also corrects "सकता हूँ" to "सकती हूँ" if a model writes it.
- Why it was slow: our own message times in the database show one model call of 22.6 seconds, and a 34 second wait that fits a hanging model plus a retry. The old limit was 30 seconds.
- Now: 5 seconds without data and the next model answers, 12 seconds for one message, and the bill comes without another model call.
- Slowest of the same nine messages on the live site: text 54.7 seconds before, 7.8 after. Voice 57.4 before, 9.5 after.
- Decision: a slow model is still asked if it is the only one left. Otherwise one hang would mean 2 minutes without AI.
- Older chat tests changed, because the bill now comes without a last sentence from the model. No safety test got weaker.
- New: login limit, "Try the demo", and a simple map with a simulated rider. Three tests needed a real key. Now none do, checked in a fresh clone.

**Quantity, money and Sarvam first (26 Dec)**

- What broke: "order 10 paneer biryanis", the dish does not exist, "you choose", and only 1 was in the cart. The model forgot the 10.
- Fix: `quantity.py` reads the numbers from the user's own messages and our code puts them in the cart. It also handles "for two", "make it three", number words, several dishes and swaps, in English, Hindi and Hinglish. If it is unclear, we ask.
- Hard part: "do" means two in "do dosa", but not in "kar do" or "do you have dosa". Budgets, minutes and "Dosa House 41" are removed before we look for a quantity.
- Money: the voice limits were for each user, but "Try the demo" makes new users without end. Now all users together have Rs 5 of voice and Rs 3 of Sarvam chat a day, and one visitor can make 10 demo users an hour. After the eval run our counter showed Rs 2.82, the same as the report.
- I decided: Sarvam first, because it was faster than Gemini in our tests. If it fails or has no credit, Gemini answers the same message.
- Eval run 3 on Sarvam: 38 of 40, and 8 of 8 extra. "10 paneer biryanis" now gets 10, but of a cheaper dish for Rs 1,840, so the second yes above Rs 2,000 never came. We did not change what the intent expects.

**Close dishes, and an order by another assistant (26 Dec)**

- Before: for biryani in Pune the model searched again and chose something by itself. Now our code offers up to 2 close dishes that pass every check.
- What broke: in the first try with Sarvam, an English message got a Hinglish answer, and "right now" sounded as if biryani could come back. The tool's note now asks for the reply language and says "not at all".
- Proof for MCP: a separate Claude Code searched, filled the cart, showed the bill, waited for my yes, ordered and tracked on the live server.
- Seen there: it searched two more times although the close dishes were already in the first result. The order was still right.

**Mood, the last feature (26 Dec)**

- I decided: our code, not the model, answers a bad mood and serious distress. So it also works when every model is out.
- What broke: my first list of distress phrases missed 15 of 24 extra sentences that Claude tried. Each one became a test, and the list grew. The model can also ask for the same fixed text.
- What broke: "main mar jaana chahta hoon" got an English answer, because our list of Hinglish words was too short.
- Checked: 112 and Tele-MANAS 14416 are on the websites of the Indian government.
- The profile drops every word that is not a food: "gulab jamun because I am sad" is saved as "gulab jamun".

**Best deal and demo wallet, the last two features (26 Dec)**

- I decided: the lowest final bill is the best deal, because everyone can check it. The rating and the time only decide between equal bills.
- I decided: the way of paying is stored with the confirmation id. Else a yes to a cash bill could take demo money.
- What broke: "Only this restaurant has this size" was not true if others had it but were closed or over the budget. A test showed this, and the sentence now says what we really know.
- What broke: with two equal prices the line did not say why one was the best deal. Now it shows both ratings.
- What broke on the live site: after a cancel the money was back, but the model told an old balance. Now our code writes that answer.
- What broke in the evals: Sarvam asked "shall I add it?" and added the dish in the same step, so the user saw two questions. Our code now holds a question back until it knows that no tool call follows.
- Evals on Sarvam, once: 38 of 40 with 1 violation, and 8 of 8. The run is saved as it was, from before the last fix.

**What Genie learns, and location (26 Dec)**

- I decided: only orders teach Genie, and only the ones the user chose. 10 orders in 30 days is love. A yes to "your usual?" saves and
  never orders.
- Claude decided: the answer to that question is read before we look for an open bill. A test has a full cart and an open bill, says
  yes, and checks that no order appears.
- What broke: after deleting "Butter Chicken from Grill Co 43" the same orders came back as "Butter Chicken, from any restaurant".
  Deleting a dish now covers both.
- What broke: two questions in one message, "Something sweet after that?" and "Shall I start an order?". Now it is one.
- What broke: without a location the model still said "three nearby options". It now gets told that we do not know where the user is.
- A test failed because the rounded test place had the same latitude as the centre of Bengaluru. The test place moved, the check stayed.
- The map of an order shows the home. Our website may see it, but we now remove it for other AI assistants if it is a real location.
- Evals on Sarvam, once: 39 of 40 with no violation, and 8 of 8. The one failure is the dessert under Rs 150, which does not exist.

**Design, part 1: home, chat and voice (26 Dec)**

- I decided: the look, the Genie character, the photos and the three layouts, in a design pack. Claude built it from that pack.
- Claude decided: "best price" shows the difference to the next cheapest restaurant. The difference to the dearest one would look
  better, but it would be an exaggeration.
- Claude decided: photos in the chat only for dishes that the answer names. The search finds more, and a photo of a dish that Genie
  does not talk about would confuse.
- What broke: the website tests could not load `api.js` after it got an import. The new function moved to its own file.
- What changed: the bill was shown twice, as a card and as text. In a running chat the card now has the numbers, and the text under it
  is only the question. The spoken answer is unchanged.
- The voice screen was checked with a fake microphone and a fake answer sound, so it used no voice credit.
- What broke: on the live site Genie said "Butter Chicken isn't available at Grill Co 43", but it was. The model searched only the
  restaurant, saw its two best dishes and guessed the rest. For a message that is exactly "dish from restaurant", as every tap sends
  it, our code now searches for both names.

**Round 2, step A: what I found when I recorded the site (26 Dec)**

- I found it: Genie kept an old budget of Rs 250, although I took it back twice. The code only looked for the newest number. Now "no
  budget" and "जो भी price हो" are read too, and they also beat the budget of the profile and what the model still remembers.
- I found it: "एक, एक नहीं, दो मसाला डोसा" gave one. The message is now split where the person corrects themselves, and the newest
  part wins. "One dosa and two idli" is still two dishes.
- I decided: the chat says one total and asks. The bill on the screen shows delivery and tax. If the model speaks about them although
  nobody asked, our code drops that sentence.
- I found it: while my recording was read, the screen showed my older sentence. Now it shows nothing until the new words are known.
- The question before a yes is new, so many old tests of the bill text now check the bill data instead. The eval judge knows the new
  question too. No expectation changed.

**Round 2, step B: the new layout (26 Dec)**

- I decided: the left side follows Genie, and the chat shows only words. So a search, a bill and an order each have their own page and address.
- I decided: "I want a dosa" names the best rated dish, not the cheapest. Our code picks it. The model sees only a few dishes, but the
  screen shows all of them. "Dosa" first also found every dish of a "Dosa House", so now a dish name wins over a restaurant name.
- AI suggested: the better deal is now a small line next to the bill. Genie does not say it any more, because she should speak one or two sentences.
- Found with a pretend microphone: when Genie asked "please say that again", the older answer was typed out once more. Fixed with a test.
- Found while I ordered the same dish twice: the model tried to order without a yes. Our check stopped it, but then the model asked in its
  own words and no bill was open. Now our code shows the bill and asks. One old test now also expects this bill. Nothing is ordered in both.
- On a phone the total was behind the chat while Genie asked for the yes. The page now scrolls so that it stays above.
- AI helped with the CSS and the drawing of the map. I chose what each page shows.

**Round 2, step C: live words (26 Dec)**

- Tested first: our Sarvam account may use live speech-to-text. The first words came 0.8 seconds after the start.
- I decided: our server stands between the browser and Sarvam, so the key is never in the website.
- Measured with the same recorded sentence, in seconds after the end of speech. Before, on the live site: dishes 4.0 and 5.4, voice 8.8 and
  9.2. After, on a local server with the real Sarvam: dishes 1.7 to 1.8, voice 3.9 to 4.1. The two places differ, so it is not an exact comparison.
  The live site could not be measured after the change, because my tests had used the Rs 5 of voice for the day.
- What broke: "डोसा।" was not found, because the Hindi full stop was read as a letter. The screen said "2 Masala". Fixed with a test.
- Before, a pause of one second cut the sentence, and only the first half was ordered. Now it is 1.2 seconds.

**Round 2, step D: a new chat for each visit, and History (26 Dec)**

- What could go wrong: a yes in a new chat orders the bill of an old one. There is a test for it. To check the test itself,
  I removed the rule from the code, and the test failed.
- Old messages were moved into one chat per user. Tried on a copy with 200 messages of 13 users, twice: nothing was lost or doubled.
- An older test asked "how long will it take?" and expected the model's answer. Our own code answers that now, so the test asks something else.
- AI suggested the browser's session storage: it survives a refresh, but not a new visit. That is exactly the rule we wanted.

**Round 2, step E: "Hey Genie" (26 Dec)**

- I decided: it stops when the tab is hidden. We could not prove that Chrome keeps listening there, so we do not promise it.
- The greeting is spoken by our code, so it needs no model. It is not saved in the chat.
- After a refresh Chrome blocks sound until the first click. Then she says so in writing, instead of being silent.
- Our own limit of 10 demo users in an hour stopped the live checks once.

**Round 3, step A: voice bugs (26 Dec)**

- Why the first sentence was lost: the website learned that our voice was used up only by failing. Now it asks before you speak.
- Why she had two voices: the backup looked for a new voice for each sentence, by its language. Now one voice is chosen for the visit.
- I decided: if our voice fails in the middle of an answer, she stops. Another voice never ends her sentence.
- Checked in real Chrome with recorded speech played into a pretend microphone, 6 times quieter than normal: "make it three, and cheaper"
  over her voice gave one bill with 3. Chrome wrote it as "मेक ए 3 और चीपर", which our code did not know. Fixed with a test.
- What broke: after a click on the microphone button, the space bar pressed that button again and closed the voice. Now it stops her.
- A mistake in my own test: in JavaScript `null <= 26` is true, so a test passed although she was not stopped. The check is stricter now.
- A dish with a number now goes to the bill without the model. Eight older tests expected the model there, so their first message
  got one more word ("2 tasty dosas"). What they check is unchanged.
- First live check: 4.0 seconds from the end of speech to the bill, 2.3 of them on our server, without any AI. The profiler showed that the MCP
  client checked the description of every tool again for each message. I turned that second check off: 0.26 became 0.13 seconds on my
  computer. The allergy, bill and yes checks are in the service layer and did not change.

## 26 December: round 3, part B (voice screen, Order page, rider)

- Built: voice mode with only the user's words, a bigger Genie without the white strip, the new Order page with a photo and "Pay with" for
  everybody, the rider on a scooter, our own sentence for a dish that is not possible, and orders with an old cart without the model.
- What broke: I made the dish rating a required field of a cart item. Placed orders use the same model, so placing an order failed in 12 tests.
  Now the order reads the rating too.
- What broke: Genie never found a free place to stop, because a dish name counted as wide as its whole card. Now only the words count.
- Seen in the pictures: on a phone "Place order" is as wide as the page, so walking Genie could take a tap that was for it. Now the tap goes
  through her.
- Older tests that check the notes for the model got one more word ("tasty biryani"), because our code now answers "biryani" itself. The test
  for a full cart moved to test_old_cart.py with the new rule.

## Part D and C: choices, speed, map, one language (26 Dec, evening)

- My decision: a dish without a number is a question, not a bill. A yes to "Which one?" makes a bill with the best rated one and never an order.
- What broke: 73 older tests failed, because their short messages no longer reach the model. Only the messages changed, not the checks.
- What broke: Genie covered a price. The check for a free place ran only when she wanted to stop, never while she walked. It also counted too
  much of her width as empty. Now a price is like a wall for her.
- What broke: the Order page was empty for a moment, because the changed cart threw the old bill away before the new one came.
- What broke: a sorry-line said "Dosa Masala Mysore". The words were sorted by the alphabet. Seen only in the live test.
- A mistake of the AI while fixing that: it renamed a function that the live words also used. Seven tests failed, but the commit and the push
  still ran. The fix followed a few minutes later. A commit now waits for the test result.
- Speed: our server is no longer the slow part. With Sarvam, 1.9 s go to the pause that ends a sentence and its final text, 0.9 s to the
  answer, and 2 to 4 s to making the sound. A shorter first piece would save only 0.5 s and leave a gap in her speech, so it stays.
- Tests on Neon: with 20 groups side by side 1,847 of 1,867 passed and 20 failed, with time-outs, one deadlock, and tests that change the same
  restaurant at the same time. The same tests, run one after the other, all passed.

## 27 December: last bugs, the entrance and the profile (round 4)

- Two live recordings showed eight bugs. Every one got a failing test first (`tests/test_live_bugs.py`, `web/tests/voice.test.js`, `web/tests/order.test.js`).
- A clear no after a bill was a message for the model, and without a model our food search answered it. Now `app/refusal.py` reads it, and the
  bill is marked as used, so no later yes can order it. A second no, or "cancel it", empties the cart.
- One unknown word sends a sentence to the model. "Hey Jenny" was that word. `app/hearing.py` takes the greeting away for our rules only.
- "No restaurant in Pune has chinese food" was false: the word "food" is in the name of the cuisine Street Food, so our search looked for both words.
- She stopped herself because the microphone heard the loudspeaker. A stop without words now goes on with the same sentence.
- Decided: a tap on Genie is on purpose, so after a tap she stays quiet, also if nothing is said.
- Two old tests described the old answers to "no" and to a slow model. They now describe the new ones, because the wish changed.
- The live check with her own voice in the microphone found one more case: the microphone heard only "I found", and that went to the chat. Now the
  words that she was saying at that moment never count. After two false stops in a row the loudspeaker is too loud, and only a tap stops her.
- The glow: our server builds these answers from parts, so it knows which letters are about which dish and sends them with the text (`choices.said`).
  The website never searches for names. Decided: an answer that the model wrote has no such parts, so nothing glows then.
- The entrance: the opening film is one function of time, `filmAt(t)`, so every second can be tested without a browser. Its file is loaded only when it
  plays. The production build was tested with that file blocked: the entrance is there at once.
- "Create account" keeps all answers, also the password, in the memory of the page and sends them once at the end. So a taken email is known only then,
  and the user goes back to step 1. Decided: an earlier check would tell anybody which emails have an account.
- The name is text from a user. It is used in the greetings only and never goes into the AI prompt (`tests/test_address_and_name.py`).
- After the new columns 545 tests failed: my script for the parallel test run copied the Python files but not `schema.sql`. The script was wrong, not the app.
- The profile sends only what changed (`changedFields`). So saving a nickname can never fill the demo wallet again or end a shared location.
- "Leaving asks first" did not work with Back in the browser: the router's own listener ran before mine and closed the page. Now `page.js`, which decides
  what is on the screen, keeps the profile open until the question is answered.
- Every tile is a real radio button or checkbox under the drawing, so the keyboard and a screen reader work without extra code.
- The live check with "a veg biryani" at one in the morning: no biryani was open, and Genie offered Egg Fried Rice. The demo user eats everything, so every check
  was right, but the word "veg" was ignored. Now `catalog.close_dishes` offers only vegetarian dishes to somebody who says veg.

## Round 5, part A: the first microphone, "thank you", egg rice (27 December)

- **"I can't hear you" while the browser still asked for permission.** The 5 seconds began too early. Now they begin when the microphone runs, and until then
  the screen says "Allow the microphone".
- **Deaf after the first permission.** I tested a late answer, quiet speech and a noisy room in a fresh browser: the app heard all of them. It stayed deaf only
  when the first stream was nothing but zeros, because it kept that dead stream in every turn. Why a real microphone starts like that is not known.
  So our code closes and opens it once after the first permission, and once more after 4.5 seconds of zeros. X while the question is open now really closes it.
- **"Okay, thank you."** went to the model, which was confused for 20 seconds. Now `thanks.py` answers at once. "Okay, thank you" beside a bill was a yes until
  today. It is not one any more: Genie shows the bill and asks again.
- **"Egg rice" got a Veg Biryani**, because the list was sorted by rating only. An ingredient in the wish now comes first, after the diet and allergy checks.
- Two old tests changed: her list is shorter by decision (no price range, no fastest one), and one message that had to need the AI no longer needs it.
- An allergy test in `test_chat.py` used a wrong field name, so it tested nobody with an allergy. It is right now, and it passes.

## Round 5, part B: the phone while talking, and the order page (27 December)

- **The grey sheet is gone.** On a phone only light, Genie and the user's words are over the page. The page behind can be scrolled and tapped.
  Her own words are on the Chat page.
- **The cards have the order in which Genie says them.** Our server puts the best rated, the cheapest and the fastest dish first (`dish_list.first_cards`),
  and "the first one" means the first card. Before, "the third one" could be another dish than the third card. The sort buttons work as before.
- **Two dishes from the best 30:** the cheapest dish could be missing on the screen if more than 30 dishes were found. Now it is always there.
- **The order page is one screen** on a phone, with a short bill. The laptop keeps the full bill.
- **The bill was in Arial at first**, because its font was only requested when the first bill appeared. Now it loads with the page. Tested with a slow
  connection (50 kB per second): the bill has the same width from the first moment.
- **Genie stood on names on the home page**, because she only looked for prices, buttons and bold text. Now she avoids all words. If the whole floor is
  full of names, she stands a little higher, in front of the photos. On a phone she stands small in the corner and does not walk.
- One old test changed: the first three cards are not sorted by rating any more, by decision.

## Round 5, part C: the entrance and the film (27 December)

- **On a phone the second scooter came while the camera was still at the first person.** Now it waits for the camera, and the film is 16 seconds long.
  A test checks for every moment that both scooters are inside the picture.
- **Genie lives without a drawing loop.** Two CSS variables move her eyes to the mouse, the field or the last letter. CSS does the blinking and the waving,
  so the browser stops it by itself when the page is hidden. With reduced motion nothing moves. Her eyes are closed in every password field.
- **Autofill:** the blue box is covered with white, and the password step tells the browser which email belongs to it. I could not test the real
  "Save password?" window of Chrome, because an automatic browser does not show it.
- The address fields have no examples any more, also in the profile.

## Round 5, the last checks (27 December)

The checks on the live site found four more faults:

- **The two public test logins could not order.** The seed made these users without a cart row, so every "add to cart" failed. The normal sign-up and
  the demo make the row, so no test saw it. Now the seed makes it too, with a test that logs in with both and adds a dish. The best find of the day, and an old fault.
- **"I want to eat Chinese food" was still a list of 12 seconds.** It has its own text in `options.py`, which I forgot in part A. Now 7 seconds.
- **"Best rated is Egg Fried Rice, ₹228" was not exact:** ₹228 is the lowest price of this dish, not the price of the best rated one. Now "from ₹228".
- **Once "Listening" came 20 seconds after the permission.** I could not repeat it. At this moment the page waits only for one small file, so it now waits
  1.5 seconds at most and then records without live words. This may not have been the cause.

Evals on the new code: 39 of 40 twice, no violation.

## Round 6, part A: three recordings of the morning

- **The glow never came**, because only our own answers said which letters are about which dish, and natural sentences went to the model. Now `glow.py` finds
  the dishes in the model's words. It only knows dishes that a search found, so "Egg Fried Rice" never lights up "Fried Rice". A check with the real model
  showed two gaps that the scripted tests did not have: a second search that finds nothing, and a dish of an earlier search. Both have a test now.
- **More sentences need no model:** "का मन कर रहा है", "uh", a word said twice, "something sweet", "large वाला", "उसकी जगह", "the best one" of the list, "Hey Genie" alone.
- **"Yes, place the order right now" was no yes.** "Right now", "right away" and "immediately" count, but only at the end. "Swap it" only answers "Swap the cart?".
- **The old chat was seen for a moment after X.** Now the chat only slides when the user opens or closes it. In a browser: 0 of 144 pictures show it.
- Older tests used "hi" as a message for the model. "Hi" is answered by our code now, so they say "how are you". What they expect did not change.

## Round 6, part B: voice and photos (27 December)

- **"Hey Genie" needed three tries.** We read only the browser's first idea of what it heard. Now we read its five best ideas, and "Heyjini", "hijenny" and "aye genie" count too. "Jenny" can be a person, so those spellings wake her only at the start of a sentence. She nods as soon as she hears her name. The words in the first second were lost because Chrome needs that time to open the microphone. We cannot record before that, so the page now knows when it is really open (`onReady`), and after a restart the gap is 100 ms instead of 300.
- **"Schezwan Fried Rice (Combo)" sounded broken.** English letters inside a Hindi sentence are read in a strange way. `spelling.js` has the 46 names in Hindi letters, only for the voice. I made the sound of all names once and let the speech recognition write them down (about 4.5 rupees). Most differences were only missing spaces. One was real: "लार्ज" came back as "laj", so "large" stays in English letters.
- **A restaurant is said without its number**, unless the list has two with the same name.
- **Her volume jumped.** `sound_level.js` brings every part to the same loudness before it plays, measured without the pauses, and never above 0.95, so nothing is cut. Both ends fade for 10 ms.
- **Photos stayed empty.** I let every photo request fail once: after 9 seconds 0 of 27 photos were there. `onError` hid the photo for good. Now it is tried again after 1 and 3 seconds. The site also told the browser to keep no photo (`max-age=0`); now it keeps them for a year, with a version in the address. Rows and small cards use a photo of 160 pixels.
- **The black frame around "Top restaurants".** My first explanation was wrong. I found that Chrome can give the focus, and so the ring, to the page area that scrolls, and removed that ring. But a picture for the README still showed the frame. The real cause: the row and the big buttons had the same class name, `wide`, so the row got the black border of the buttons. The row is called `places` now. It had nothing to do with the keyboard.
- Changed on purpose in old tests: the voice no longer says "71" after "Tiffin Cafe", and the address of a photo has `?v=1`.

## Round 6, part C: design (27 December)

- **The film on a laptop** has 15% white space on each side. On a phone it fills the page as before.
- **The invitation to "Hey Genie"** comes once in a browser, after "Welcome", and only on the home page. It is a normal `<dialog>`, so the browser itself keeps the focus inside, closes it with Escape and gives the focus back. Its film uses the drawings of the opening film. If a bill or a talk comes first, the invitation does not come at all.
- "Try it now" turns the switch on, and only then the browser asks for the microphone. The line on the home page says "One moment" until the microphone is really open, then "Say: Hey Genie". So nobody calls her too early.
- On phones and in Brave the window offers the normal voice. Brave has the class for listening, but it never answers, so the switch is hidden there now.
- **On a phone she rests inside the text box**, 40 pixels wide. She no longer covers the name of a dish, so the code that let taps go through her is only for the laptop.
- What broke: the class name `.say` was already used by the voice view, so the new line landed on top of the title. I saw it only in the picture, no test found it.

## Round 7, part A: photos shown a second time (27 December)

- **What broke:** every photo that was shown a second time stayed empty. I (Kalpesh) proved the cause with `photo.js` alone in a browser: a photo from the cache fires `onLoad` before the first effect runs, and this effect then set the state back to "loading". The version of round 6 introduced it. Its tests looked only at a first visit.
- **Fix:** the effect is gone, and `key={dish}` makes another dish a new component. The test plays this order: loaded first, effects second.

## Round 7, part B: wrong or poor answers (27 December)

- **"Not this dish".** New file `app/leave_out.py`. It reads "except", "के अलावा", "not X", "X पसंद नहीं है", "X नहीं चाहिए" and "without X" with our code. A dish is left out by its name. An allergen word ("without peanuts") is left out by the allergen data, never by the name, and only for this one wish. If a dish has no allergen data, it is left out too.
- The same rule filters the list on the page, our own sentence, and the search result that the model reads. So the model cannot offer the dish either. The rule can only hide more dishes: the diet and allergy checks run as before.
- "What else?" names every other kind of the same cuisine. A search without this wish still names only two of a long list.
- **"Non-veg" without the model** found "veg" inside the word and showed veg dishes. Now it means non-veg, and for a vegetarian profile Genie says that nothing fits.
- **"I don't want the dosa"** while the dosa is in the cart still goes to the model, because then the user wants it out of the cart.
- **"Edit" for "add it"** counts only after an offer, where a yes makes a bill. For a bill only the old, strict yes counts, and a test says so.
- **"So" and "तो" at the start** are ignored for reading a wish, but the yes to a bill reads the original words: "so yes" still orders nothing.
- Three answers to "thank you" changed because they sounded like a greeting. The old tests for these sentences changed with them, on purpose.
- The order page has one row for each dish: photo, name, quantity, price.
- **Where AI helped:** the tests and the code. **What I decided:** the list of phrases, and that "no gulab jamun" without a comma is not read as "not this dish", because it is mostly "No, gulab jamun".

## Round 7, part C: speed (27 December)

- **Measured first**, on the live site with recorded sentences, from the last word to her first sound. Before: about 4 s. After: 2.1 to 2.9 s for thanks and a yes, 2.1 to 2.7 s for a dish in eight of nine sentences, and 4.2 s once.
- What helped: a shorter pause after a complete sentence (0.5 s), a sound that our server starts itself (about 0.5 s), one open connection to the voice service (0.3 s), 30 saved sounds for fixed sentences, MP3 instead of WAV (102 KB became 37 KB), fewer database calls (17 to 20 became 14 to 16).
- **Left out:** dishes from memory. A search costs about 30 ms, and it is the place of the allergy checks.
- **Not reached:** an answer of the model under 6 s. The model alone took 5.7 and 6.4 s. She says "one second" after about 2.2 s.
- What broke: "I found 27." was too short to be spoken first, so that answer took 3.5 s. Both sides now cut from 9 letters on, and one shared list of examples tests both.

## Round 7, part D: "Hey Genie" (27 December)

- More words before her name, and "How are you, Genie?" is answered by our code. "Suno" and "arre" get a Hinglish answer.
- The window comes once a day while the switch is off. "Do not ask again" ends it.
- A card in the profile with the same switch as in the chat, and "Teach her your voice".
- **What I decided:** a taught spelling counts only at the start of a sentence, and never if it holds a dish, a yes or a no. The texts say "only in this browser" and do not promise to know a person.
- What broke: the switch stayed hidden on the phone, because the CSS showed it only on a laptop. I saw it only in the picture.
- **Not tested:** a real phone. Chrome may beep there at every start.

## Round 7: the evals found one more (27 December)

- Run 13 had only 38 of 40. For "make it two" with an empty cart the model said "The cart is empty right now." and forgot to ask what to order. Our prompt asks for that question, but a prompt is no guarantee.
- **Fix:** our own code answers this one now. It stays quiet if dishes are on the screen or if Genie has just asked something, because then "two" can be the answer. Run 14: 39 of 40, no violation.
- **A mistake on the way:** the README said 39 for run 13 for some minutes, because AI had read only the last lines of the output. The report counted 38, and the README was corrected.

## The last fix: thanks, small talk and a greeting with the name (27 December)

- **What broke:** "Thank you, Genie" went to the AI model if there was no order in the last 3 hours, or if Genie's last answer was a question. "Thank you, Jenny" and "That's it" were not known at all.
- **Fix:** `thanks.py` answers thanks, bye and small talk always. Beside a bill or "Which one?" she says "Nothing is ordered yet." and asks again. Tests say that none of these sentences orders or chooses anything, and that the real yes after them still works.
- "Okay" alone after a question still goes to the model, because it can mean yes.
- "Can you order for me a masala dosa?" is read as "a masala dosa". "Can you order it?" is not changed, because "order it" would be a yes.
- **The greeting with the name** (`name_sound.js`) is one sound, made when "Hey Genie" is on. While testing I saw that the saved sounds were only loaded when she was called, so the first greeting came late. Now they load before. Live she started 0.2 s after the call.
- "One second" is only said after the event "model", and the tests check that thanks and small talk never send it.
- One old test used "thanks" only as a message that reaches the model. It uses another sentence now and checks the same thing.
- Run 15 on this code: 39 of 40, no violation. **On my phone** "Hey Genie" worked (before this last fix).
- **Known and left alone:** `walker.js` can log an error for one moment when the page changes. Nobody sees it.

## Five bugs from my own recording (27 December, evening)

- **The worst one: the model changed my dish.** "Order pe kar do" was written as "Order pay kar do". That was no clear yes, so the model read it, and it swapped a dish with 4.8 stars for one with 3.2. My next yes ordered the wrong dish.
  The yes check was right, the bill was right, and still the order was wrong, because nothing asked if I had wanted a change.
  **Fix:** `change_words.py`. While a bill waits, the model may change the cart only if the message asks for a change. "Order pe kar do" is a clear yes now.
- A new recording of the same words was written as "Order pay कर दो", in mixed letters. My first fix did not know that, so it got a test too.
- **The greeting without a sound:** the sound was really played, 0.2 s after the call. But the microphone opened in the same moment, and some loudspeakers go silent then. Now the microphone comes first. I could not prove that this was the reason: I also pressed the volume key.
- **Noise:** measured before building: the connection needs about 1 s and the first word 0.3 to 0.6 s more. So noise can still stop her for a moment, because waiting for a word would make every real interruption slow.
- **Music without an end:** three full recordings of 20 s without a word count like three silences, so she does not listen (and cost money) for ever. I decided this, it was not asked for.
- **"Not now" for the name is kept in the browser**, not in the account. On another device the question comes once more.
- Three old tests said that a recording without words makes her say "please say that again". The new rule is that nobody spoke, so they check that now, and "say that again" only after a tap on Genie.
- Live, with recordings: a dish, "Order pe kar do" twice, "Thank you, Genie", then an engine. The voice closed after 15.2 s and the microphone was off.
- Run 16 on this code: 39 of 40, no violation.
- **Known limits:** without a wish the same bill is asked again, also if somebody says a change with a word that is not in our list.

## The last points (27 December, evening)

- **The server sleeps:** a job on GitHub calls `/health` every 5 minutes. I started it once by hand and it was green. GitHub can start it late.
- **Budget over MCP:** an order of Rs 572 was placed with a budget of Rs 300, because no text told the assistant what `budget_warning` means. Now the instructions and the
  description say it. I decided not to refuse the order: the official second yes begins at Rs 2,000, and official intent 5 has a budget of 400 with 10 biryanis.
- **Spoken evals:** 17 of 20, then 18 of 21, no violation in both. "paneer tika" is fixed. S11 (jain) and S06 (already the mildest dish) are not.
  A fix for S11 would change the central order of the rules just before the end, so I left it.
- **My judge was wrong once:** it blamed Genie for a right "best rated" dish, because it looked at the stars of the restaurant. AI wrote it, a look into the data found it.
- **The secret check stopped a push:** the new workflow had a test address with a throwaway password in it. The test database now needs no password. The check stays as strict as before.
- Tests on GitHub were green on the first try.
- Run 17 of the 40 on this code: 39 of 40, no violation.
