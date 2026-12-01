# Recall and scheduling research report

## Questions and outcomes

1. **Does personalization improve predictions over generic or pooled estimates?** Personalized HLR improved aggregate NLL slightly relative to pooled HLR, with an interval that included zero. It had higher event MAE. Logistic regression had the lowest NLL.
2. **Under equal budgets, does the adaptive scheduler retain more items than baselines?** In the reference eight-minute scenario, the uncertainty-aware policy retained more expected items than the point-estimate policy and trailed both fixed intervals and SM-2. Results across all budget and forgetting scenarios are included in the aggregate JSON.
3. **Does game routing improve delayed recall or engagement?** This remains open. The prototype supports delayed unaided checks and a pilot schema. A consented controlled comparison is needed.

## Source and data preparation

The public Duolingo dataset has 12,854,226 events as counted by the reader. The source file has a Dataverse MD5 of `0a1cae5eb7ad4b0bd9c0de91d74fcced`. The traces are licensed CC BY-NC 4.0. Attribute Duolingo and cite Settles and Meeder when using the data. The GitHub implementation has separate MIT terms. [Dataset record](https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/N8XJME) · [Data dictionary and reference code](https://github.com/duolingo/halflife-regression) · [HLR paper](https://aclanthology.org/P16-1174/)

| Field | Use |
| --- | --- |
| `timestamp` | UTC Unix event time, sorted before splitting |
| `delta` | Prior gap in seconds, converted to days |
| `user_id`, `lexeme_id` | Deterministically pseudonymized learner and item IDs |
| `history_seen`, `history_correct` | Prior counts. Features use log1p of right and wrong counts |
| `session_seen`, `session_correct` | Exercise counts for weighted binomial likelihood |
| `p_recall` | Fractional event recall, checked against current counts within a .015 rounding tolerance |
| Language fields and lexeme strings | Retained by the upstream source. Excluded from this model |

The script validates IDs, types, count ranges and label agreement, and deduplicates exact event keys within the sample. Sampling keeps every row for learners whose deterministic hash falls in the first one percent. It yielded 117,119 rows before excluding held-out learners from pretest data. The outcome from the current event is used only to fit or evaluate the target. The future holdout begins after the 85th-percentile timestamp. The earlier 70% timestamp cut separates training and validation. A deterministic learner mask withholds roughly one fifth of learner IDs from training and validation. Cold-start bands count prior observed study-session timestamps in the sampled chronology and can differ from complete lifetime history.

The sample contains 1,086 learners and 6,362 lexemes, with no duplicate or invalid sampled rows. The median prior gap was 0.98 days, and mean observed recall was 89.75% per event and 90.47% per exercise.

## Held-out evidence

| Model | NLL / exercise | Event MAE | Accuracy / exercise |
| --- | ---: | ---: | ---: |
| Population exponential curve | 0.5768 | 0.1489 | 88.04% |
| Logistic regression | 0.3089 | 0.1650 | 90.60% |
| Half-life regression | 0.5715 | 0.1466 | 88.18% |
| Personalized HLR | 0.5699 | 0.1693 | 86.93% |

The run used 63,362 train events, 12,519 validation events and 17,545 future test events with 32,434 test exercises. The test includes 4,440 events from the explicitly held-out learner cohort. L2 strength 16 was selected over 4 by validation NLL before inspecting the test. Zero-centered user and lexeme effects handle unseen IDs. The 95% paired bootstrap interval, clustered by learner, for personalized HLR’s NLL gain relative to pooled HLR was −0.01324 to +0.01392. Removing the learner effect yielded 0.5757 NLL and 0.1666 MAE. The JSON includes cold-start rows, calibration bins and sample counts. The compact programming model available in the application uses a heuristic uncertainty band.

This benchmark highlights two choices. NLL weights exercises and heavily penalizes confident errors. Event MAE weights each review event equally. Near-zero gaps also restrict what an exponential forgetting curve can predict, because it tends toward one as the gap tends to zero. The binomial metric omits the model-independent combinatorial constant and uses probabilities clipped away from zero and one.

Exercise accuracy counts correct recall and forget predictions at a 50% recall threshold. Each event supplies one predicted probability and the counts of recalled and forgotten exercises. Its prediction applies to each exercise in that event. The confusion matrix uses actual outcomes as rows and predicted outcomes as columns. The accuracy of always predicting recall is shown alongside the model scores because recalls are more common in this test set.

## Scheduler simulation

Thirty common random seeds model 40 items with heterogeneous true half-lives and gains over 28 practice days. Policies get exactly the same one-minute review slots within each scenario. The endpoint is expected number recalled 48 hours after practice ends.

| Policy | Expected retained / 40 | 95% interval at 8 min/day |
| --- | ---: | --- |
| Fixed intervals | 21.47 | 20.90–22.04 |
| SM-2 | 21.16 | 20.57–21.74 |
| Adaptive threshold | 18.90 | 18.15–19.65 |
| Uncertainty-aware | 19.69 | 19.13–20.26 |
| Adaptive without mastery gate | 18.90 | 18.15–19.65 |

The eight-minute scenario used 224 minutes per policy. Uncertainty-aware scheduling’s paired difference against SM-2 was −1.46 expected items, with a 95% interval of −1.69 to −1.23. Removing the mastery gate had no effect in this scenario. The most at-risk items receive review slots, so high-readiness application opportunities can be rare. The simulator uses a simplified version of the review policies, homogeneous time slots and no user engagement. Its results depend on the assumed forgetting and learning gains. Historical assignment logs alone cannot establish what would have happened at alternative review times.

## Model card

| Topic | Detail |
| --- | --- |
| Vocabulary artifact | `duolingo-hlr-1` contains proportional label models, feature schema, learned intercepts and weights, and L2-regularized learner and item effects |
| Vocabulary inference | Reuses the same feature functions and uses zero for missing ID effects |
| Live model | `python-prior-1` is a bounded, interpretable prior updated by unaided Python practice. It starts at two days and shrinks the recent success history toward a population assumption |
| Intended use | Low-stakes study scheduling and an educational research demo |
| Evidence boundary | Vocabulary results estimate predictive performance on the benchmark. Python learning effects, engagement, accessibility outcomes and other transfer claims require direct evidence |
| Limitations | Benchmark behavior is tied to the source product and observation window. The application uses heuristic uncertainty and does not diagnose memory conditions |

## Reproduce

Download the official data file into `research/data/duolingo.csv.gz`. Verify the file hash before training. Install `research/requirements.txt` and run from the repository root.

```powershell
Get-FileHash -Algorithm MD5 research/data/duolingo.csv.gz
python -m research.train research/data/duolingo.csv.gz --sample-percent 1 --out research/runs
python -m research.simulate
```

The ignored `research/runs` folder holds the fitted model, deterministic split row IDs and full reproducible benchmark output. Tracked [benchmark aggregates](../research/results/benchmark.json) and [simulation aggregates](../research/results/simulation.json) supply the dashboard. To update benchmark aggregates, copy only `research/runs/benchmark.json` into `research/results`. Do not commit raw files or learned per-ID effects.

## Pilot protocol

Ask the supervisor to review the research plan, items, consent and deletion procedure before recruitment. Randomize consenting participants between fixed game rotation and memory-aware routing, with comparable content and time. Run a baseline, scheduled practice, and a 48-hour or seven-day unaided test with equivalent prompts. Record assignment and consent in pseudonymous form, report attrition and baseline balance, and report effect sizes with uncertainty intervals. A class-size sample is exploratory and should be described accordingly.

## References

- Settles and Meeder (2016), *A Trainable Spaced Repetition Model for Language Learning*. [ACL Anthology](https://aclanthology.org/P16-1174/)
- Duolingo, *Learning Traces for Half-Life Regression*. [Harvard Dataverse](https://dataverse.harvard.edu/dataset.xhtml?persistentId=doi:10.7910/DVN/N8XJME)
- Roediger and Karpicke (2006), *Test-Enhanced Learning*. [DOI](https://doi.org/10.1111/j.1467-9280.2006.01693.x)
- Zaidi et al. (2020), *Adaptive Forgetting Curves for Spaced Repetition Language Learning*. [PubMed Central](https://pmc.ncbi.nlm.nih.gov/articles/PMC7334729/)
- Anki, *Frequently Asked Questions about FSRS*. [Anki documentation](https://faqs.ankiweb.net/frequently-asked-questions-about-fsrs.html)
