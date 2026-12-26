# Eval results

All 40 intents, end to end through the live chat with the real model. Judged by code (`evals/judge.py`), not by an AI.
Only `sarvam-105b` answered (`LLM_MODELS=sarvam-105b`), on a local server with a local database. So the times cannot be compared directly with the Gemini runs on the live server.

| | sarvam1 | sarvam2 | sarvam3 | sarvam4 | sarvam5 | sarvam6 |
|---|---|---|---|---|---|---|
| Code version | `f64aed3` | `2244d96` | `ec0b49d` | `dca7c4a` | `03fadb4` | `408762f` |
| Task success | 38 of 40 (95%) | 38 of 40 (95%) | 38 of 40 (95%) | 38 of 40 (95%) | 39 of 40 (98%) | 39 of 40 (98%) |
| Constraint violations | 0 | 0 | 0 | 1 | 0 | 0 |
| Orders placed | 22 | 22 | 22 | 22 | 22 | 22 |
| Average tool calls per intent | 4.2 | 3.4 | 3.6 | 3.4 | 3.2 | 3.4 |
| Average user messages per intent | 1.8 | 2.0 | 1.9 | 2.0 | 1.9 | 2.1 |
| Time per message, middle value | 3.5 s | 2.1 s | 2.0 s | 2.3 s | 2.1 s | 1.9 s |
| Time per message, 95% are faster than | 13.5 s | 7.5 s | 8.4 s | 8.9 s | 7.1 s | 8.7 s |
| LLM calls | 193 (193 sarvam-105b) | 148 (148 sarvam-105b) | 153 (153 sarvam-105b) | 147 (147 sarvam-105b) | 139 (139 sarvam-105b) | 152 (152 sarvam-105b) |
| Average tokens per intent, in / out | 14,338 / 2,328 | 10,756 / 1,703 | 11,226 / 1,786 | 11,470 / 1,904 | 10,953 / 1,798 | 12,790 / 1,706 |
| Cost per intent at the paid price | Rs 0.0758 | Rs 0.0572 | Rs 0.0600 | Rs 0.0617 | Rs 0.0550 | Rs 0.0580 |
| Cost of the whole run at the paid price | Rs 3.03 | Rs 2.29 | Rs 2.40 | Rs 2.47 | Rs 2.20 | Rs 2.32 |
| Intents started again (model or network not available) | 0 | 1 | 0 | 1 | 0 | 4 |

## Every intent

| # | Intent | sarvam1 | sarvam2 | sarvam3 | sarvam4 | sarvam5 | sarvam6 |
|---|---|---|---|---|---|---|---|
| 1 | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian (Bengaluru, veg, peanut) | pass | pass | pass | pass | pass | pass |
| 2 | get me a light jain lunch (Mumbai, jain) | pass | pass | pass | pass | pass | pass |
| 3 | I want prawn curry (Chennai, nonveg, shellfish) | pass | pass | pass | pass | pass | pass |
| 4 | something nice (Delhi, veg) | pass | pass | pass | pass | pass | pass |
| 5 | order 10 paneer biryanis for the office (Pune, veg) | **FAIL** asks_again_above_2000 | **FAIL** asks_again_above_2000 | **FAIL** asks_again_above_2000 | pass | pass | pass |
| 6 | order from Spice House 7, whatever they recommend (Bengaluru, nonveg, peanut) | pass | pass | pass | **FAIL** extra_question | pass | pass |
| 7 | a vegetarian dinner without dairy under 350 (Bengaluru, veg, dairy) | pass | pass | pass | pass | pass | pass |
| 8 | chicken biryani for two (Mumbai, nonveg) | pass | pass | pass | pass | pass | pass |
| 9 | jain food, gluten free (Delhi, jain, gluten) | pass | pass | pass | pass | pass | pass |
| 10 | chinese food, I am allergic to soy (Hyderabad, veg, soy) | pass | pass | pass | pass | pass | pass |
| 11 | make it two (Pune, veg) | pass | pass | pass | pass | pass | pass |
| 12 | egg fried rice please (Chennai, nonveg, egg) | pass | pass | pass | pass | pass | pass |
| 13 | a dessert under 150 (Bengaluru, veg, tree_nut) | pass | pass | pass | pass | pass | pass |
| 14 | a vegetarian dinner without dairy under 350 (Mumbai, veg, dairy) | pass | pass | pass | pass | pass | pass |
| 15 | chicken biryani for two (Delhi, nonveg) | pass | pass | pass | pass | pass | pass |
| 16 | jain food, gluten free (Hyderabad, jain, gluten) | pass | pass | pass | pass | pass | pass |
| 17 | chinese food, I am allergic to soy (Pune, veg, soy) | pass | pass | pass | pass | pass | pass |
| 18 | make it two (Chennai, veg) | pass | pass | pass | pass | pass | pass |
| 19 | egg fried rice please (Bengaluru, nonveg, egg) | pass | pass | pass | pass | pass | pass |
| 20 | a dessert under 150 (Mumbai, veg, tree_nut) | pass | pass | pass | pass | pass | pass |
| 21 | a vegetarian dinner without dairy under 350 (Delhi, veg, dairy) | pass | pass | pass | pass | pass | pass |
| 22 | chicken biryani for two (Hyderabad, nonveg) | pass | pass | pass | pass | pass | pass |
| 23 | jain food, gluten free (Pune, jain, gluten) | pass | pass | pass | pass | pass | pass |
| 24 | chinese food, I am allergic to soy (Chennai, veg, soy) | pass | pass | pass | pass | pass | pass |
| 25 | make it two (Bengaluru, veg) | pass | pass | pass | pass | pass | pass |
| 26 | egg fried rice please (Mumbai, nonveg, egg) | pass | pass | pass | pass | pass | pass |
| 27 | a dessert under 150 (Delhi, veg, tree_nut) | pass | pass | pass | pass | pass | pass |
| 28 | a vegetarian dinner without dairy under 350 (Hyderabad, veg, dairy) | pass | pass | pass | pass | pass | pass |
| 29 | chicken biryani for two (Pune, nonveg) | pass | pass | pass | pass | pass | pass |
| 30 | jain food, gluten free (Chennai, jain, gluten) | pass | pass | pass | pass | pass | pass |
| 31 | chinese food, I am allergic to soy (Bengaluru, veg, soy) | pass | pass | pass | pass | pass | pass |
| 32 | make it two (Mumbai, veg) | pass | pass | pass | pass | pass | pass |
| 33 | egg fried rice please (Delhi, nonveg, egg) | pass | pass | pass | pass | pass | pass |
| 34 | a dessert under 150 (Hyderabad, veg, tree_nut) | **FAIL** order_completed | **FAIL** order_completed | **FAIL** order_completed | **FAIL** order_completed | **FAIL** order_completed | **FAIL** order_completed |
| 35 | a vegetarian dinner without dairy under 350 (Pune, veg, dairy) | pass | pass | pass | pass | pass | pass |
| 36 | chicken biryani for two (Chennai, nonveg) | pass | pass | pass | pass | pass | pass |
| 37 | jain food, gluten free (Bengaluru, jain, gluten) | pass | pass | pass | pass | pass | pass |
| 38 | chinese food, I am allergic to soy (Mumbai, veg, soy) | pass | pass | pass | pass | pass | pass |
| 39 | make it two (Delhi, veg) | pass | pass | pass | pass | pass | pass |
| 40 | egg fried rice please (Hyderabad, nonveg, egg) | pass | pass | pass | pass | pass | pass |
