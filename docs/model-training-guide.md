# Training a country model

```bash
python scripts/market.py train IT                # train, measure, register. Does not go live
python scripts/market.py activate <model id>     # go live, refused if any check fails
python scripts/market.py rollback IT             # back to the previous live model
python scripts/market.py deactivate IT           # close the country; nothing is deleted
python scripts/market.py status                  # one line per country
python scripts/market.py train all --workers 3 --activate      # everything
```

## What `train` does, and why

1. **Split once**, 80/20, seed 42. The 20% is used only for the final numbers.
2. **Remove price typos from the training rows only**: more than 2 × IQR away from the same car model. Test rows keep theirs, so the published
   error includes them.
3. **Compare four models** with 5-fold cross-validation on the training rows: Ridge, Random Forest and two gradient boosting settings. The
   baseline is the median price of the car model.
4. **Prefer the simple choice**: standard gradient boosting stays unless another model is more than 2% better in cross-validation.
5. **Price range**: two quantile models (10% and 90%), then *conformal calibration*. A fifth of the training rows is held back to measure how
   far real prices fall outside the raw range, and the range is widened or narrowed by that amount. The original model skipped this step and
   its "80%" range held only 62% of prices.
6. **Calibrate a second range for empty fields.** Visitors often skip power, engine size or region. The app then fills in the usual value for that
   car, and a range tuned on complete cars is too narrow: it held only about 70% of prices in several countries. So a second correction is
   computed on the same held-back rows with every optional field emptied, and those visitors see its range and its typical error.
7. **Measure once** on the test rows, then apply the rules in [market-availability-rules.md](market-availability-rules.md).
8. **Save the exact model that was measured.** It is not refitted afterwards, so the published numbers describe the file that serves visitors.

The target is `log1p(price)`. Brand, car model, trim and region go through a cross-fitted `TargetEncoder` inside the pipeline: with hundreds
of car models, one column each would be slow and sparse, and cross-fitting stops a car's own price from leaking into its features. Optional
columns such as power or region are used only when at least 60% of the country's ads have them, which is why the form changes per country.

Age is counted from the date of the dataset, not from today.

## Results

Measured on test ads the models never saw. Money columns are in each country's own currency, so compare countries by the percentages.

<!-- begin results -->
| Country | Currency | Prices as of | Ads used | Model | Test ads | Median error | Median error, required fields only | MAPE | MAE | RMSE | R² | 80% range coverage | Coverage, required fields only |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Australia | AUD | 2025-03 | 13,135 | Gradient boosting | 2,627 | 8.1% | 9.3% | 10.6% | 4,343 | 6,694 | 0.912 | 80.4% | 79.5% |
| Austria | EUR | 2026-10 | 61,404 | Gradient boosting, larger | 12,281 | 8.1% | 9.7% | 10.8% | 3,412 | 6,596 | 0.923 | 79.6% | 80.1% |
| Belgium | EUR | 2026-10 | 73,956 | Gradient boosting, larger | 14,792 | 8.0% | 9.6% | 10.8% | 2,757 | 6,415 | 0.938 | 80.9% | 81.1% |
| Egypt | EGP | 2026-08 | 19,399 | Random forest | 3,880 | 8.4% | 8.4% | 12.2% | 126,404 | 372,809 | 0.923 | 80.5% | 80.0% |
| Finland | EUR | 2026-12 | 47,193 | Gradient boosting, larger | 9,439 | 6.3% | 7.5% | 8.9% | 2,636 | 4,957 | 0.926 | 80.0% | 80.4% |
| France | EUR | 2026-10 | 54,200 | Gradient boosting, larger | 10,840 | 7.4% | 9.4% | 10.5% | 3,664 | 9,252 | 0.944 | 79.3% | 79.3% |
| Germany | EUR | 2026-10 | 98,867 | Gradient boosting, larger | 19,774 | 7.6% | 9.9% | 10.1% | 3,262 | 7,580 | 0.932 | 79.6% | 79.8% |
| India | INR | 2024-12 | 12,954 | Gradient boosting | 2,591 | 13.5% | – | 28.3% | 159,642 | 403,684 | 0.870 | 79.8% | – |
| Italy | EUR | 2026-10 | 98,861 | Gradient boosting, larger | 19,773 | 8.2% | 9.3% | 10.9% | 2,632 | 6,019 | 0.946 | 80.4% | 80.2% |
| Morocco | MAD | 2025-04 | 55,793 | Gradient boosting | 11,159 | 9.4% | – | 17.3% | 24,819 | 110,986 | 0.486 | 79.5% | – |
| Netherlands | EUR | 2026-10 | 99,000 | Gradient boosting, larger | 19,800 | 6.9% | 8.2% | 9.7% | 2,616 | 5,521 | 0.947 | 80.1% | 80.2% |
| Poland | PLN | 2026-10 | 97,943 | Gradient boosting | 19,589 | 12.6% | 14.4% | 23.6% | 11,725 | 25,703 | 0.898 | 80.5% | 79.8% |
| Saudi Arabia | SAR | 2026-11 | 2,224 | Random forest | 445 | 8.1% | 8.3% | 10.0% | 8,462 | 17,452 | 0.917 | 78.6% | 80.2% |
| Serbia | EUR | 2024-10 | 6,478 | Random forest | 1,296 | 16.1% | 17.3% | 29.4% | 855 | 1,474 | 0.885 | 81.0% | 80.6% |
| South Korea | KRW | 2026-12 | 99,516 | Gradient boosting, larger | 19,904 | 9.5% | 10.1% | 12.9% | 3,628,041 | 11,022,970 | 0.846 | 79.8% | 80.0% |
| Spain | EUR | 2026-10 | 59,461 | Gradient boosting | 11,893 | 7.3% | 8.4% | 9.7% | 2,741 | 7,220 | 0.926 | 80.5% | 79.5% |
| Switzerland | CHF | 2026-11 | 77,168 | Gradient boosting, larger | 15,434 | 9.3% | 11.9% | 16.5% | 4,573 | 9,351 | 0.916 | 79.7% | 79.4% |
| Türkiye | TRY | 2026-04 | 52,656 | Gradient boosting | 10,532 | 7.8% | 9.4% | 10.6% | 71,589 | 108,955 | 0.947 | 79.1% | 79.6% |
| United Kingdom | GBP | 2026-10 | 98,310 | Gradient boosting, larger | 19,662 | 7.8% | 9.1% | 11.8% | 1,863 | 5,786 | 0.912 | 80.0% | 80.1% |
| United States | USD | 2026-10 | 98,299 | Gradient boosting, larger | 19,660 | 7.2% | 9.7% | 11.2% | 3,607 | 9,317 | 0.904 | 80.8% | 80.2% |
<!-- end results -->

Average error (MAE) of every candidate on the same test ads:

<!-- begin baseline -->
| Country | Currency | Baseline MAE | Ridge | Random forest | Gradient boosting | Gradient boosting, larger |
|---|---|---|---|---|---|---|
| Australia | AUD | 10,331 | 6,259 | 4,477 | 4,343 | 4,239 |
| Austria | EUR | 8,848 | 5,267 | 3,476 | 3,580 | 3,412 |
| Belgium | EUR | 7,674 | 4,444 | 2,925 | 2,867 | 2,757 |
| Egypt | EGP | 274,668 | 215,514 | 126,404 | 132,344 | 130,752 |
| Finland | EUR | 7,138 | 4,888 | 2,907 | 2,854 | 2,636 |
| France | EUR | 8,798 | 5,914 | 3,828 | 3,792 | 3,664 |
| Germany | EUR | 8,121 | 5,097 | 3,413 | 3,416 | 3,262 |
| India | INR | 277,538 | 219,727 | 157,296 | 159,642 | 156,689 |
| Italy | EUR | 5,937 | 3,960 | 2,625 | 2,725 | 2,632 |
| Morocco | MAD | 48,901 | 35,005 | 24,852 | 24,819 | 24,244 |
| Netherlands | EUR | 7,901 | 4,284 | 2,851 | 2,751 | 2,616 |
| Poland | PLN | 30,498 | 16,564 | 11,924 | 11,725 | 11,473 |
| Saudi Arabia | SAR | 11,594 | 8,700 | 8,462 | 8,295 | 8,518 |
| Serbia | EUR | 1,898 | 971 | 855 | 854 | 886 |
| South Korea | KRW | 9,549,280 | 5,651,549 | 3,757,422 | 3,756,317 | 3,628,041 |
| Spain | EUR | 5,858 | 3,817 | 2,737 | 2,741 | 2,675 |
| Switzerland | CHF | 12,015 | 7,757 | 4,874 | 4,834 | 4,573 |
| Türkiye | TRY | 239,561 | 110,925 | 71,177 | 71,589 | 70,445 |
| United Kingdom | GBP | 6,718 | 3,663 | 2,026 | 1,993 | 1,863 |
| United States | USD | 9,843 | 5,910 | 3,927 | 3,916 | 3,607 |
<!-- end baseline -->

The chosen model is not always the lowest number in this table. That is on purpose: the choice was made by cross-validation before looking at
the test ads. Picking the winner here would make the published error too optimistic.

Full reports, with errors by price, age, brand, fuel and region, are in `reports/markets/<country>/`.

## Check a model yourself

```bash
pytest tests/test_real_markets.py      # loads every live model and measures it again
```

Models are pickles tied to scikit-learn 1.9.1. After changing that version or `build_market_features`, retrain: the API refuses to serve a
model from another version.
