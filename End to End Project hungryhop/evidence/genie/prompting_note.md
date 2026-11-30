# R8 prompting note — HungryHop Orders Genie space

Space: **HungryHop Orders**
Data source: `hop.analytics.fact_orders` (the only table the workspace lets this space serve —
adding `dim_customer`, `dim_date`, `dim_restaurant`, `dim_zone` via the API was silently pruned on
every attempt, even though the trusted SQL examples that join them are accepted).
Full configuration: `evidence/genie/space.json` (9 trusted SQL examples, 4 sample questions,
one text instruction with the business rules). Benchmarks: `evidence/genie/benchmark_run.json`.
Every `genie_sql` was executed and compared with the ground truth; screenshot evidence is
`evidence/screenshots/r8_genie_benchmarks.png`.

## Instruction story — which instruction fixed which question

The space starts from raw access to `fact_orders` alone. Two rules were added, then refined:

1. **Per-class late thresholds** ("late = minutes_past_promise > threshold; 5 min for instant,
   20 min for standard; cancelled orders are never late").
   Fixed **B03** (instant late share 0.1581) and made **B04** and the late-rate *math* of **B09**
   correct. Without it the model had to guess a threshold, which it did inconsistently.
2. **Accepted-event timing** ("delivery time = actual_minutes, measured accepted → delivered;
   exclude cancelled orders"). Secured **B05** (instant 11.85 / standard 37.18) and stopped the
   model from recomputing delivery time from `placed` timestamps.
3. **Rounding rule** ("round rates/shares to 4 dp, money to 2 dp, like the trusted examples").
   Fixed **B04**'s last failure: 0.03049608… → 0.0305, matching the ground truth exactly.

## Benchmark results (final sweep)

| ID | Question | Result | Genie answer |
|----|----------|--------|--------------|
| B01 | Orders placed in August 2026 | PASS | 4,962 |
| B02 | Cancellation rate by city | FAIL | overall 0.0695 — cannot reach city (needs dim_zone) |
| B03 | Delivered Instant late share | PASS | 0.1581 |
| B04 | Delivered Standard late share | PASS | 0.0305 |
| B05 | Avg delivery time by class | PASS | instant 11.85, standard 37.18 |
| B06 | Restaurant with most delivered orders | FAIL | returns `restaurant_sk` 125 (150) — needs dim_restaurant for `RST-069` (157) |
| B07 | Delivered value by customer tier | FAIL | overall ₹15,461,583.84 — needs dim_customer tier split |
| B08 | Delivered orders by zone type, July 2026 | FAIL | groups by `zone_sk` — needs dim_zone zone_type |
| B09 | Late rate by city | FAIL | overall 0.0703 — per-class math correct, city grouping unreachable |
| B10 | hop_pro customers with ≥1 order | FAIL | 2,000 (all customers) — tier only exists in dim_customer |

**Score: 4 / 10 (B01, B03, B04, B05).**

## Diagnosis

Every failing question has the same root cause: the answer must group by an attribute that lives
in a dimension table (city, zone_type, tier, restaurant_id), and the space can only query
`fact_orders`. The per-class threshold and accepted-event instructions prove the pattern — when a
rule is *in* the space, Genie applies it reliably; when the knowledge is in a table the space
cannot reference, no prompt fixes it. B09 is the sharpest illustration: its late-rate logic is
exactly right (per-class CASE thresholds), but it reports a single overall rate because `city`
is unreachable.

**Recommended fix:** add the four `hop.analytics` dimension tables to the space's data sources and
promote the three join-based trusted examples (B02/B07/B08 patterns are already saved as examples
15–17 in `space.json`). That would make B02, B06, B07, B08, B09, B10 answerable and expected to
pass; the platform rejected the change through the API, so it needs to be done once in the Genie
UI (Add data → tables).

## Reproduction

Each benchmark question was sent as a new conversation against the space via
`POST /api/2.0/genie/spaces/{id}/start-conversation`; the completed message's query attachment
was extracted verbatim into `benchmark_run.json` and executed against the same warehouse as the
ground-truth query from `genie_benchmarks.json` for comparison.


---

# Addendum (2026-11-30) - space recreated, benchmarks 10/10

The original space (`01f1ec2b2593123c959ea358b2c40a08`) was deleted. **HungryHop Orders** was
recreated the same day (new space id `01f1ecaa6b921458b38343705a4d02f6`) directly from the saved
definition in `space.json` via `POST /api/2.0/genie/spaces` + `PATCH .../serialized_space` - and
this time **all five tables were accepted through the API** (`fact_orders` + the four dims), so the
recommended fix above is now in place without any Genie-UI step.

**B01-B10 were re-run against the recreated space (Genie benchmark run
`01f1ecac9e3219e6ac72e5e18d6aad0b`): 10/10 correct, every question scored 100.** Each genie_sql now
groups by the right dimension and applies the per-class thresholds (B02/B09 group by city,
B07 by tier, B08 by zone_type with the July filter, B10 counts distinct `customer_id` of hop_pro
= 244, B06 resolves restaurant_id = RST-069). The refreshed queries are in `benchmark_run.json`;
the ten benchmarks are also registered in the space with these SQLs as expected answers.

Verification: every `genie_sql` was executed against the same warehouse and cross-checked
(B01 = 4,962 August orders; instant late share 15.81%, standard 3.05%; avg delivery 11.85 min
instant / 37.18 min standard).
