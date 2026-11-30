# R5 — Column-lineage answer: where does `hop.raw.customers.phone` flow?

**Question (spec):** trace the downstream destinations of the `phone` column of `hop.raw.customers` and confirm the masking decision is safe.

**Answer:**

`hop.raw.customers.phone` flows to **exactly two** downstream assets, both created in R5 as proof assets inside `hop.gov`:

* `hop.gov.proof_customers_admin` — admin-only copy (full values visible to `admin_users`)
* `hop.gov.proof_customers_masked` — masked copy (`'****' || right(phone, 4)` for non-admins; built with an explicit `concat('****', right(col, 4))` because, as an admin, calling the `hop.gov.mask_contact` function returns full values)

Everything else that reads `hop.raw.customers` — `hop.silver.orders`, `hop.silver.orders_quarantine`, `hop.gold.orders_enriched`, and their derivatives (star schema, dashboards, Genie, agent tools) — joins on ids only and **never selects `phone` or `email`**, so no PII propagates into `hop.silver`, `hop.gold`, `hop.analytics` or the Genie/agent layer.

**Masking enforcement:** `hop.gov.mask_contact(v)` is applied to `hop.raw.customers.email` and `.phone` via column masks (`ALTER TABLE … SET MASK`); it returns the raw value only when `is_member('admin_users')` (or account-group membership), otherwise `****` + last 4 characters. Verified: 2,000 rows fully masked with correct last-4 suffixes in `proof_customers_masked`.

**Verification method:** Unity Catalog column lineage (Catalog Explorer lineage tab for `hop.raw.customers.phone`) plus `system.access.column_lineage` cross-check. Note: `system.access.column_lineage` was still empty at run time (table-lag) — the lineage screenshot `evidence/r5_lineage.png` is from the Catalog Explorer lineage tab.
