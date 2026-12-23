# How the country markets work

```text
publisher's file -> adapter -> common table -> quality rules -> 80/20 split -> candidate models -> test -> validation rules -> activate
      |                              |                                                                                          |
   checksum                     row numbers                                                                              one live model
                                                                                                                         per country
```

## Files

| Path | Job |
|---|---|
| `data/reference/countries.json` | 249 ISO 3166-1 countries: codes, names in six languages, currency (ISO 4217), km or miles |
| `src/markets/countries.py`, `currency.py` | look up countries and currencies, round prices, dinars to millions of centimes |
| `src/markets/sources.py` | one entry per dataset: origin, licence, columns, adapter |
| `src/markets/normalize.py` | words of many languages to one vocabulary ("Essence", "Benzin", "بنزين" to `petrol`) |
| `src/markets/pipeline.py` | download, extract, clean, check |
| `src/markets/policy.py` | every limit a dataset or a model must respect |
| `src/markets/training.py` | split, compare, calibrate, measure, save |
| `src/markets/registry.py` | `data/markets/registry.json`: datasets, models, what is live, history |
| `src/markets/service.py` | status, form options and predictions for the API |
| `src/features.py` | the only place where features are computed, for training and for the API |

## Decisions

**A separate registry.** The original registry (`data/datasets/registry.json`) allows one active dataset for the whole app and replaces one
`model.joblib`. Twenty countries need twenty live models at once, so markets have their own registry. The original one, its scripts, its pages
and its endpoints work as before.

**A JSON file, not a database.** Few writes, made from the command line, readable in a pull request. Writes go to a temporary file that then
replaces the old one. Limit: run one command at a time.

**One model per country, always local.** There is no fallback to a neighbour. Taxes, import rules and wages make the same car cost very
different amounts. Two countries that share the euro still have separate data and models.

**The server decides.** A visitor sends a car, never a model or dataset. An optional `currency` is only compared and refused if wrong.

**A mismatch closes the country.** Before each prediction: file checksum, country, currency, dataset version, feature list, scikit-learn
version and age of the data. When one is wrong the country shows "Temporarily unavailable"; the others keep working.

**Empty optional fields** are filled with the usual value for that car, and the answer lists what was assumed. Such an estimate uses its own,
wider range and reports its own typical error, both measured with every optional field empty.

**Honest precision.** Prices have three significant figures: 14,600, not 14,613.42.

## Prediction log

Each market prediction is stored in Supabase with country, currency, dataset id and version, model version, car, price and range. No visitor
data. Row Level Security stays on without any policy, so only the server's key can read or write.

- New project: run `supabase/schema.sql`.
- Existing project: run `supabase/migrations/20261223_international_markets.sql` in the SQL editor. It only adds columns and can run twice.

The migration was tested on a local Postgres (PGlite) with the old table and data. It has **not** been run on a live Supabase project. It also
repairs an old problem: the first table required dinar columns, so it refused every row the API sent for another currency.

## Pages

| Page | Content |
|---|---|
| `index.html` | choose a country, describe the car, get a range, or read why the country is closed |
| `markets.html` | all countries with their status |
| `market.html?country=IT` | dataset, licence, limits, checks, model comparison, where it is weak |
| `settings.html` | language, country, links to the owner's tools |
| `original.html`, `datasets.html`, `add-dataset.html` | the original single-model tools, English only |

Plain JavaScript, no build step. Fields come from the API, so a new country needs no frontend change.
