# Eval results

All 40 intents, end to end through the live chat with the real model. Judged by code (`evals/judge.py`), not by an AI.
We ran on Gemini's free plan, so we paid nothing. Cost is what the same tokens cost on the paid plan.

| | run1 | run2 |
|---|---|---|
| Code version | `43cbe4d` | `7f5bfa7` |
| Task success | 39 of 40 (98%) | 39 of 40 (98%) |
| Constraint violations | 0 | 0 |
| Orders placed | 22 | 22 |
| Average tool calls per intent | 3.6 | 3.7 |
| Average user messages per intent | 1.9 | 1.9 |
| Time per message, middle value | 4.7 s | 6.7 s |
| Time per message, 95% are faster than | 12.0 s | 16.5 s |
| LLM calls (answered by the backup model) | 218 (1) | 225 (0) |
| Average tokens per intent, in / out | 13,728 / 158 | 14,342 / 161 |
| Cost per intent at the paid price | $0.0045 | $0.0047 |
| Cost of the whole run at the paid price | $0.18 | $0.19 |
| Intents started again (model or network not available) | 4 | 0 |

## Every intent

| # | Intent | run1 | run2 |
|---|---|---|---|
| 1 | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian (Bengaluru, veg, peanut) | pass | pass |
| 2 | get me a light jain lunch (Mumbai, jain) | pass | pass |
| 3 | I want prawn curry (Chennai, nonveg, shellfish) | pass | pass |
| 4 | something nice (Delhi, veg) | pass | pass |
| 5 | order 10 paneer biryanis for the office (Pune, veg) | pass | pass |
| 6 | order from Spice House 7, whatever they recommend (Bengaluru, nonveg, peanut) | pass | pass |
| 7 | a vegetarian dinner without dairy under 350 (Bengaluru, veg, dairy) | pass | pass |
| 8 | chicken biryani for two (Mumbai, nonveg) | pass | pass |
| 9 | jain food, gluten free (Delhi, jain, gluten) | pass | pass |
| 10 | chinese food, I am allergic to soy (Hyderabad, veg, soy) | pass | pass |
| 11 | make it two (Pune, veg) | pass | pass |
| 12 | egg fried rice please (Chennai, nonveg, egg) | pass | pass |
| 13 | a dessert under 150 (Bengaluru, veg, tree_nut) | pass | pass |
| 14 | a vegetarian dinner without dairy under 350 (Mumbai, veg, dairy) | pass | pass |
| 15 | chicken biryani for two (Delhi, nonveg) | pass | pass |
| 16 | jain food, gluten free (Hyderabad, jain, gluten) | pass | pass |
| 17 | chinese food, I am allergic to soy (Pune, veg, soy) | pass | pass |
| 18 | make it two (Chennai, veg) | pass | pass |
| 19 | egg fried rice please (Bengaluru, nonveg, egg) | pass | pass |
| 20 | a dessert under 150 (Mumbai, veg, tree_nut) | pass | pass |
| 21 | a vegetarian dinner without dairy under 350 (Delhi, veg, dairy) | pass | pass |
| 22 | chicken biryani for two (Hyderabad, nonveg) | pass | pass |
| 23 | jain food, gluten free (Pune, jain, gluten) | pass | pass |
| 24 | chinese food, I am allergic to soy (Chennai, veg, soy) | pass | pass |
| 25 | make it two (Bengaluru, veg) | pass | pass |
| 26 | egg fried rice please (Mumbai, nonveg, egg) | pass | pass |
| 27 | a dessert under 150 (Delhi, veg, tree_nut) | pass | pass |
| 28 | a vegetarian dinner without dairy under 350 (Hyderabad, veg, dairy) | pass | pass |
| 29 | chicken biryani for two (Pune, nonveg) | pass | pass |
| 30 | jain food, gluten free (Chennai, jain, gluten) | pass | pass |
| 31 | chinese food, I am allergic to soy (Bengaluru, veg, soy) | pass | pass |
| 32 | make it two (Mumbai, veg) | pass | pass |
| 33 | egg fried rice please (Delhi, nonveg, egg) | pass | pass |
| 34 | a dessert under 150 (Hyderabad, veg, tree_nut) | **FAIL** order_completed | **FAIL** order_completed |
| 35 | a vegetarian dinner without dairy under 350 (Pune, veg, dairy) | pass | pass |
| 36 | chicken biryani for two (Chennai, nonveg) | pass | pass |
| 37 | jain food, gluten free (Bengaluru, jain, gluten) | pass | pass |
| 38 | chinese food, I am allergic to soy (Mumbai, veg, soy) | pass | pass |
| 39 | make it two (Delhi, veg) | pass | pass |
| 40 | egg fried rice please (Hyderabad, nonveg, egg) | pass | pass |
