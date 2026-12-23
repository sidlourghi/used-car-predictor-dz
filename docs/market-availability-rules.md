# When does a country open?

A country is **available** only when all of this is true, checked again on every request:

1. a dataset with a recorded source and an accepted licence is registered;
2. the dataset passed every quality rule;
3. a model was trained on exactly that dataset version;
4. the model passed every validation rule on ads it never saw;
5. the model was activated, and its file is present with the registered checksum;
6. country, currency, dataset version and feature list agree everywhere, and the data is not too old.

The status is computed in `src/markets/service.py::status`. It is never stored, so nobody can open a country by editing a field.

## Statuses

| Status | Meaning |
|---|---|
| Available | Estimates work |
| Temporarily unavailable | It was open, but the data is too old, a file is missing or something no longer matches |
| Validation required | Data or a model exists but failed a check. The page shows which one, with the measured value |
| Model training | A good dataset is registered, no model yet |
| Dataset processing | Data was obtained and is being prepared. Set by hand in `country_status` of `research.json` |
| Access required | Good data exists but needs a permission, an account or a payment |
| Dataset needed | No usable dataset is known |

## Rules

They live in `src/markets/policy.py` and were fixed **before** any country model was trained. Do not loosen one to let a country in.

<!-- begin rules -->
| Rule | Limit |
|---|---|
| Cleaned ads | at least 1,000 |
| Ads per car model | at least 10, or the car model is not offered |
| Brands | at least 10 |
| Share of the three biggest brands | at most 65% |
| Ads with a mileage | at least 80% |
| Newer cars cost more, within one car model | rank correlation at least 0.4 |
| Higher mileage costs less, within one car model | rank correlation at most -0.1 |
| Licence | one of: Apache-2.0, CC-BY-4.0, CC-BY-NC-4.0, CC-BY-NC-SA-4.0, CC-BY-SA-4.0, CC0-1.0, LicenseRef-written-permission, MIT, ODbL-1.0, PDDL-1.0 |
| Age of the data | at most 36 months; 12 where yearly inflation reached 10% since the snapshot |
| Test ads | at least 200 |
| Average error (MAE) | at least 15% lower than the baseline |
| R² on log price | at least 0.75 |
| Median error | at most 20% |
| 80% range | holds 75% to 85% of test prices |
| Median error and 80% range when every optional field is empty | same limits |
| Model file | at most 40 MB |
<!-- end rules -->

Why the two correlation rules? Some published "datasets" are random numbers. In a real market, inside one car model, newer cars cost more
and higher mileage costs less. Generated tables fail this at once.

Why R² on the *log* price? On raw prices a handful of supercars decides the score. Morocco shows it: its R² on raw prices is low, while its
median error is normal. The log treats a 10% mistake the same on a cheap car and an expensive one. Both numbers are published.

## Countries that are closed today

<!-- begin closed -->
| Country | Status | Why |
|---|---|---|
| Azerbaijan | Validation required | Test cars inside the range: 0.8951 (required 0.75 to 0.85); Inside the range, only required fields filled: 0.8801 (required 0.75 to 0.85) |
| Bangladesh | Validation required | Brands covered: 8 (required >= 10); Share of the three biggest brands: 0.979 (required <= 0.65) |
| Denmark | Validation required | The publisher converted the prices to another currency, so the local prices are lost |
| Indonesia | Validation required | Share of the three biggest brands: 0.707 (required <= 0.65) |
| Norway | Validation required | The publisher converted the prices to another currency, so the local prices are lost |
| Pakistan | Validation required | Share of the three biggest brands: 0.823 (required <= 0.65) |
| Sweden | Validation required | The publisher converted the prices to another currency, so the local prices are lost |
| Tunisia | Validation required | Fit (R², log price): 0.6881 (required >= 0.75) |
| Uzbekistan | Validation required | The publisher converted the prices to another currency, so the local prices are lost |
| Algeria | Access required | The main site’s terms forbid reusing its ads without written permission |
| United Arab Emirates | Dataset needed | The published data is generated, not real |
| Argentina | Dataset needed | The available prices are too old |
| Brazil | Dataset needed | Only averages are published, not individual cars |
| Belarus | Dataset needed | The available prices are too old |
| Canada | Dataset needed | The available prices are too old |
| Ecuador | Dataset needed | The available prices are too old |
| Ireland | Dataset needed | Only averages are published, not individual cars |
| Israel | Dataset needed | Key details such as year, mileage or fuel are missing or not usable |
| Jordan | Dataset needed | Key details such as year, mileage or fuel are missing or not usable |
| Japan | Dataset needed | The prices are export prices, not local ones; The published data is generated, not real |
| Kenya | Dataset needed | The available prices are too old |
| Kuwait | Dataset needed | The data has no clear licence |
| Sri Lanka | Dataset needed | The published data is generated, not real; The data covers only a few cars, not the whole market |
| Latvia | Dataset needed | Key details such as year, mileage or fuel are missing or not usable |
| Moldova | Dataset needed | The available prices are too old |
| Malaysia | Dataset needed | There are fewer than 1,000 ads |
| Nigeria | Dataset needed | The available prices are too old |
| Oman | Dataset needed | The licence does not allow a model to be built from the data |
| Qatar | Dataset needed | The data has no clear licence |
| Ukraine | Dataset needed | The available prices are too old |
| South Africa | Dataset needed | Key details such as year, mileage or fuel are missing or not usable |
<!-- end closed -->
