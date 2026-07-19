# Frozen Outcome Taxonomy - v5

Frozen: 2026-07-19. Changes require a versioned migration and decision-log entry.

The funnel is ordered and monotonic for reporting:

1. `assigned`: the business was placed in a rep's non-overlapping book.
2. `visited`: the rep physically attempted the stop; a drive-by is not a visit.
3. `decision_maker_reached`: the rep spoke with a person who states they influence the business's real-estate decision. No personal name is retained.
4. `conversation_completed`: the rep completed the CRE discovery questions rather than only leaving contact information.
5. `follow_up_required`: a dated next action was agreed or operationally required, including a legitimate not-home retry.
6. `appointment_booked`: a specific future meeting was accepted.
7. `lead_created`: the business has a plausible CRE need, timing, and authorized next action sufficient for the firm's lead process.
8. `mandate`: a signed representation/advisory engagement. This is downstream of v5 and is not inferred from a lead.

The v1 supervised target is `lead_created`, using only `FIELD_OBSERVED`, non-quarantined records. It is close enough to revenue to be commercially meaningful and occurs often enough to be learnable before mandate volume. `appointment_booked` was rejected as the primary target because it can reward calendar-setting without qualification. `mandate` was rejected for v1 because the label is delayed and sparse. Composite interest scores were rejected because they are subjective and leak the current recommendation into training.

Time-based splits are mandatory. All features must be reconstructed as they were available before the visit; post-visit notes, follow-up outcomes, and future permit records are prohibited from the feature set. Simulated demo outcomes never train, calibrate, or validate production weights.
