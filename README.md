# hungryhop
End-to-end HungryHop lakehouse + support agent (Databricks Free Edition). The project space is `End to End Project hungryhop/`; the deployment bundle is `hungryhop_bundle/`. Requirements R1-R15 map one-to-one to the numbered notebooks and evidence files.

## Setup

1. Open the space notebook `Setup` and run both cells: cell 1 creates the `hop` catalog (schemas `raw, bronze, silver, gold, analytics, genai, gov` and volume `raw.landing`), cell 2 loads the landing CSVs and JSON files from `/Volumes/hop/raw/landing/` into `hop.raw.*` and `hop.genai.*`.
2. Notebooks run on serverless SQL. The only manual prerequisites are the membership-tier SOP docs already in the landing volume and the account-level group `admin_users` used by R5 grants.

## Run order

Run the space notebooks in this order (each is one requirement):

1. `R1_Auto Loader Bronze+file arrival trigger` - bronze order events + file-arrival job.
2. `R2_Lakeflow pipeline: rebuild orders+quarantine` - silver orders + quarantine (pipeline `hop_pipeline`).
3. `R3_Restaurant_SCD2_history` - `hop.silver.dim_restaurant_scd2`.
4. `R4_Gold_orders_enriched` - `hop.gold.orders_enriched` (28 spec columns).
5. `R5_Governance_masks_grants_lineage` - masks, grants, lineage evidence.
6. `R6_Star_schema_and_metric_view` - `hop.analytics` star schema + metric view.
7. `R7_Ops_Dashboard` then `R8_Genie_Space_and_Benchmarks` - dashboard and Genie space + benchmark replay.
8. `R9_Class_Mix_Shift_and_Insight_Memo` - mix-shift table + insight memo.
9. `R10_Ticket_Classification_and_SOP_Chunks` - SOP chunking + vector index (needed by the agent rounds).
10. `R11_Hybrid_RAG_rerank_eval`, `R12_ai_query_compensation_classifier` - SOP answering and the compensation rules.
11. `R13_Tool_Calling_Agent_and_Guardrails`, `R14_Supervisor_Multi_Agent` - the support agent, its guardrails and the supervisor.

## Bundle deploy

The `hungryhop_bundle/` Declarative Automation Bundle deploys the silver pipeline and a `hop_daily` refresh job to two targets, each with its own catalog:

```bash
cd hungryhop_bundle
databricks bundle validate -t dev
databricks bundle deploy -t dev --auto-approve
databricks bundle run hop_daily -t dev
databricks bundle deploy -t prod --auto-approve
databricks bundle run hop_daily -t prod
```

`dev` targets catalog `hop_dev`, `prod` targets catalog `hop_prod`; everything runs on serverless compute. A transcript of a full validate/deploy/run sequence is in `End to End Project hungryhop/evidence/r15_bundle_log.txt`.

## App

`hop-support-app` is the support-staff chat app. It reuses the agent's Unity Catalog tools (`hop.genai.lookup_order`, `hop.genai.search_sop`) and the same guardrails (PII, off-topic and unsolicited-money-promise refusals) from R13. Source lives in `hungryhop_bundle/app/`; deploy with the Databricks Apps CLI (`databricks apps deploy hop-support-app --source-code ...`). Free Edition stops an app after 24 hours - start it again before grading.


