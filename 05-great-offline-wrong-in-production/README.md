# 05. Great offline, wrong in production

A courier company in Karachi wanted to warn customers before a parcel turned up late. A data scientist trained a model on six months of deliveries, logged it to MLflow, and set up a simple rule: if the test AUC is 0.80 or better, the new version is promoted to `production` automatically. The dispatch app calls `serve.predict()` for every new delivery.

The model scored **0.837**. It was promoted. The tests pass.

After the first week live, operations sent over what actually happened. Of the 725 deliveries the model called low risk, 18.5% were late. Across all deliveries, 20.9% were late. The "low risk" label means almost nothing. Measured on that week, the AUC is **0.549**, barely better than a coin toss.

Nothing crashed. No error was logged. Your job is to find out why a model that looked this good offline is this bad live, fix it, and put checks in place so the next version can't reach `production` the same way.

## Setup

You need Python 3.10 or newer. No Docker, no cloud account.

```bash
cd 05-great-offline-wrong-in-production
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python train.py                  # trains, logs to MLflow, promotes if AUC >= 0.80
pytest                           # everything passes. That's the point.
python check_live.py             # scores last week's real deliveries
```

MLflow keeps its runs and the model registry in `mlflow.db` in this folder. To look at runs, versions and the `production` alias in the browser:

```bash
mlflow ui --backend-store-uri sqlite:///mlflow.db
```

To start again from nothing, delete `mlflow.db`, `mlruns/` and `driver_stats.csv`.

## The files

| File | What it does |
|---|---|
| `data/deliveries.csv` | 9,000 past deliveries, May to October 2026, one row per delivery. `late` is 1 if it arrived late. |
| `data/production_week1.csv` | 1,400 deliveries from the first week live, 2 to 8 November, as the dispatch app sent them, plus what actually happened (`late`). |
| `features.py` | Builds the training features. |
| `train.py` | Trains the model, logs it to MLflow, registers it and moves the `production` alias. |
| `serve.py` | What the dispatch app calls: loads the `production` model and returns the chance a delivery is late. |
| `check_live.py` | Runs last week's deliveries through `serve.predict()` and compares with what happened. |

## Your task

1. Explain why the offline AUC and the live AUC are so far apart. There's more than one reason. For each, say whether it makes the offline number too high, the live number too low, or both.
2. Make training and serving build features the same way, from one piece of code, so the two can't drift apart again.
3. Change how the model is evaluated so the offline number is one you'd trust before go-live.
4. Fix the promotion rule. Think about what "good enough to replace the current model" should mean, and what happens if the honest score is lower than 0.80.
5. Log enough to MLflow that someone can tell, six months from now, which data a version was trained on and how it was tested.
6. Add tests that would have caught each problem.

## Done when

- [ ] `pytest` passes, including your new tests.
- [ ] A test feeds the same deliveries through the training path and the serving path and gets identical features.
- [ ] A test proves a delivery's own outcome can't leak into its own features.
- [ ] The offline score comes from deliveries that happened after the ones the model was trained on.
- [ ] Your honest offline AUC and the live AUC from `check_live.py` are within 0.03 of each other.
- [ ] A new version only gets the `production` alias if it beats the current one on the same test data, and a test shows a worse model is refused.
- [ ] Each MLflow run records the date range trained on, the date range tested on, and a hash of the data file.
- [ ] You can explain to the operations manager, in two sentences, why the first model looked good and wasn't.

## Hints

Try these one at a time, only if you're stuck.

<details>
<summary>Hint 1</summary>

Take one delivery from `production_week1.csv`. Work out by hand what `features.py` would produce for it if it were in the training data, and compare with what `serve.features_for()` produces. Do all five numbers match?
</details>

<details>
<summary>Hint 2</summary>

Look at the timestamps. Training has `pickup_time`, the dispatch app sends `pickup_time_utc`. Karachi is UTC+5. What does the model think is happening at 08:00 if it's told 03:00?
</details>

<details>
<summary>Hint 3</summary>

Look at `driver_late_rate` in training. Most drivers have only a handful of deliveries. If a driver has 5 deliveries and one of them was late, what's their rate on that late delivery's own row? Where did that information come from?
</details>

<details>
<summary>Hint 4</summary>

`train_test_split` shuffles. So the test set has deliveries from May mixed with October, and the model has seen what happened after many of them. In production, the model always predicts the future. Split by date instead, and compute each driver's rate only from deliveries before the one you're predicting.
</details>

<details>
<summary>Hint 5</summary>

Once both bugs are fixed, the honest score is around 0.71. That's below the 0.80 rule, but it may still be far better than what dispatch has today, which is nothing. Compare a new version with the current `production` version on the same test dates, and with a simple baseline, rather than with a fixed number someone picked.
</details>

## Going further

- At least one live delivery is from a driver who joined after training. What does `serve.py` give them, and what should it give them?
- Add a daily job that compares the live feature distributions (hour, distance, driver rate) with training and warns when they drift.
- Package the feature code and the model together, as an MLflow `pyfunc` or a scikit-learn `Pipeline`, so serving only ever sends raw requests.

## Solution

There's a worked solution on the [`solutions`](https://github.com/kashif-se/data-problems-from-the-field/tree/solutions/05-great-offline-wrong-in-production) branch. Try it yourself first.
