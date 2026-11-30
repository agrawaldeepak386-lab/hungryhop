# R9 insight memo — did delivery get faster?

To: HungryHop operations leadership · From: Analytics · As of: 2026-08-31 · Scope: delivered orders, 2026-07 and 2026-08 (hop.analytics.r9_mix_shift)

## Question

A manager claims average delivery time improved from July to August 2026. Is that true - and if the overall number says yes, what is really going on behind it?

## Overall

On the headline number the manager is right. Average delivery time (accepted to delivered, delivered orders only) fell from 31.93 minutes in 2026-07 to 24.25 minutes in 2026-08, a drop of 7.67 minutes (~24%). Volume was essentially flat (4,699 -> 4,617 delivered orders).

## By delivery class

Neither class got faster - both got slower:

| delivery_class | 2026-07 avg min | 2026-08 avg min | change |
| --- | --- | --- | --- |
| instant | 11.45 | 12.21 | +0.76 min (slower) |
| standard | 37.00 | 38.23 | +1.23 min (slower) |

Every order type took longer in August.

## Why the overall number misleads

This is Simpson's paradox through the delivery-class mix. The instant share of delivered orders jumped from 19.9% in 2026-07 (934 of 4,699) to 53.7% in 2026-08 (2,480 of 4,617). Instant orders are delivered in roughly a third of the time of standard orders (~12 vs ~38 minutes from the accepted event), so moving half the volume into the fast class drags the overall average down mechanically. Holding July's class times fixed but applying August's mix, the overall average would have been ~23.28 minutes: the mix shift alone is worth -8.65 minutes, more than the -7.67 actually observed. The residual +0.98 minute is the within-class slowdown the mix hid.

## Recommendation

1. Stop reporting the single overall average as the ops KPI. Monitor each class against its own baseline - the R6 metric view hop.analytics.mv_orders exposes per-class metrics and its avg_delivery_minutes measure is the right artifact.
2. Investigate the August slowdown itself: instant +0.76 min and standard +1.23 min, coinciding with the instant-order surge around 1 August. Rider capacity and kitchen handoffs, not the mix, are the real operational signal.
3. If one headline number is unavoidable, publish it beside the per-class table or a mix-adjusted index (August volumes at July class rates = 23.28 min) so future mix shifts cannot manufacture phantom improvements.

Answer to the manager: deliveries did not get faster - instant and standard both got slower; the improvement is a mix effect from the instant-order surge.

---

Method: figures from hop.analytics.r9_mix_shift (built from the R6 star schema: fact_orders x dim_date), delivered orders only, actual_minutes measured from the accepted event (SOP 02); cancelled orders excluded. Counterfactual = sum(August volumes x July class rates) / August total.
