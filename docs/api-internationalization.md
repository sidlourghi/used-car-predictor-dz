# API and languages

## Endpoints

| Endpoint | Returns |
|---|---|
| `GET /countries` | all 249 countries: names, currency, symbol, distance unit, status |
| `GET /markets` | countries with a dataset, a model or a known reason for having none |
| `GET /markets/{code}` | status, reasons, datasets with source and licence, datasets examined |
| `GET /markets/{code}/options` | the form: fields, limits, brands and car models. 409 if the country is closed |
| `GET /markets/{code}/model-info` | version, metrics, comparison, errors by group, checks |
| `POST /markets/{code}/predict` | a price range |

`GET /health`, `GET /options`, `POST /predict`, `GET /model-info` and `GET /datasets` keep their original behaviour. Training, activation and
rollback of countries are not on the network at all: they exist only on the command line.

## Example

```bash
curl -X POST http://127.0.0.1:8000/markets/IT/predict -H "Content-Type: application/json" \
  -d '{"brand": "fiat", "model": "panda", "year": 2019, "mileage": 60000, "fuel": "petrol", "gearbox": "manual"}'
```

The answer has `price`, `low`, `high`, `currency`, `as_of`, `listings` (ads for this car model), `assumed`, `complete` (every optional field was given), `median_error_pct`, `model_version`,
`dataset_id`, `dataset_version` and `logged`. Algeria also gets `price_million_centimes`. `mileage` is in the country's own unit: miles for GB
and US.

## Errors

`{"detail": {"code": "...", "message": "...", "field": "..."}}`. The frontend translates `code`; `message` is English for developers.

| HTTP | Codes |
|---|---|
| 404 | `unknown_country`, `no_model` |
| 409 | `market_unavailable`, with `status` and `reasons` |
| 422 | `field_required`, `field_not_supported`, `unknown_brand`, `unknown_model`, `unknown_option`, `out_of_range`, `currency_mismatch` |
| 503 | `model_mismatch` |

Unknown JSON keys are refused with 422, so a request cannot ask for another model.

## Languages

English, Arabic, French, Spanish, Italian and German, in `frontend/i18n/<language>.json`. Language and country are independent choices. Arabic
sets `dir="rtl"`; the CSS uses logical properties (`margin-inline-start`), so there is no second stylesheet. Numbers, money and dates go through
the browser's `Intl`. Brand and car model names are never translated; Korean model names appear in Korean, as in the ads.

**Add a language**: copy `en.json`, translate the values, keep the `{placeholders}`, add it to `LANGUAGES` in `frontend/common.js` and in
`src/markets/countries.py`, then run `python scripts/build_country_metadata.py` for the country names and `pytest tests/test_frontend.py`.

The translations were written by an AI assistant. A native speaker should read them before a public launch.

**Add or change a currency**: currencies and minor units come from CLDR and ISO 4217 through `scripts/build_country_metadata.py`. If a country
changes currency, rebuild that file, then ingest a new dataset in the new currency. Old models stay tied to the old one and will be refused.

**Configure a market**: nothing to do in the frontend. Fields, units, limits and region names come from the dataset. A new kind of region needs
one text, `region.<kind>`, in each language.
