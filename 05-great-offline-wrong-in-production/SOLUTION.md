# Solution: great offline, wrong in production

## What was wrong

Two bugs, pulling in opposite directions, and a promotion rule that trusted the wrong number.

**1. Serving read the clock in the wrong time zone.** History has local Karachi times. The dispatch app sends UTC. `serve.py` took `.hour` straight from the UTC timestamp, so a delivery at 08:00, in the morning rush, reached the model as 03:00, the quietest hour of the night. Hour is one of the strongest signals in this data, and every live prediction had it five hours off. This made the live number too low.

**2. Training let each delivery see its own outcome.** `driver_late_rate` was the driver's late rate over *all* their deliveries, including the row being predicted and deliveries months later. Most drivers have about 7 deliveries, so one late delivery moves its own row's rate a lot. The model learned to lean on a feature that quietly contained the answer. This made the offline number too high.

**3. The test set was shuffled.** `train_test_split` mixed May with October, so the model was tested on deliveries from before things it had already seen. In production it only ever predicts the future.

Put together: offline 0.837, live 0.549. The 0.80 rule saw the first number and promoted the model automatically.

In plain words for operations: the model was marked against an exam it had seen the answers to, and in the real job it was reading the clock five hours wrong.

The original tests passed because they checked that training produced a high score and that `predict()` returned a number between 0 and 1. Neither compared training with serving, or offline with live.

## The fix

- **One feature function.** `features.build_features()` takes rows in the shape the dispatch app sends (`pickup_time_utc`) and converts to Karachi time itself. Training converts history to that shape first with `to_requests()`, then calls the same function. There is no second copy in `serve.py` to drift.
- **No leakage.** In training, `prior_driver_rates()` uses only the driver's *earlier* deliveries. A driver's first delivery gets the overall late rate. In serving, the rate comes from the history snapshot logged with the model, and drivers who aren't in it also get the overall rate instead of 0 ("never late").
- **Split by date.** Train on May to September, test on October. That's how the model is used: trained on the past, predicting what comes next.
- **A better promotion rule.** A new version gets the `production` alias only if it beats a simple baseline (driver late rate on its own) and the current production model, scored on the same October deliveries. If production was built on different feature code (`feature_version`), the scores aren't comparable, so it says so and doesn't compare. Retraining on the same data gives the same score and is not promoted.
- **Runs you can trace.** Each run logs the data file, its SHA-256, row count, train and test date ranges, feature list and version, baseline and champion scores, and a `promoted` tag.

## The tests that would have caught it

- `test_utc_request_gets_the_karachi_hour`: 08:15 Karachi as history and 03:15Z as a request both give hour 8.
- `test_training_and_serving_build_the_same_features`: 200 deliveries through both paths give identical features.
- `test_own_outcome_does_not_leak`: flip one delivery's outcome and its own `driver_late_rate` doesn't change.
- `test_test_set_is_after_training_set`: every test delivery is later than every training delivery.
- `test_worse_model_is_not_promoted`: the rule refuses a model below production or below the baseline.
- `test_run_records_data_and_dates`: the hash and date ranges are on the run.
- `test_offline_score_matches_live`: the logged test AUC and last week's live AUC are within 0.03.

## Results

| | Before | After |
|---|---|---|
| Offline AUC | 0.837 (shuffled, leaky) | 0.705 (October, no leak) |
| Live AUC, first week | 0.549 | 0.714 |
| Marked low risk, then late | 18.5% of 725 | 9.3% of 632 |
| Overall late rate | 20.9% | 20.9% |
| Promotion rule | AUC >= 0.80 | beats baseline and production on the same test dates |

The honest model is worse on paper than the first one and much better in practice. 0.71 is below the old 0.80 rule. That rule would have blocked the working model and let through the broken one. A fixed number someone picked isn't a release criterion. "Better than what's running now, on the same test" is.
