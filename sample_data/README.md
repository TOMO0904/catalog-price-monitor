# sample_data

`previous_snapshot_travel_poetry.csv` is **edited demo data**, not a real past scrape.

books.toscrape.com never changes its prices, so it was made from the real scrape in
`sample_output/books_details_travel_poetry.csv` with
`scripts/make_demo_previous_snapshot.py`, which:

- lowers 2 prices (It's Only the Himalayas −£3.00, A Light in the Attic −£5.25) → shown as `price_up`
- raises 2 prices (The Great Railway Bazaar +£4.50, Olio +£2.10) → shown as `price_down`
- removes 2 rows (Booked, Under the Tuscan Sun) → shown as `new`
- adds 1 invented row ("Discontinued Demo Title (invented for the demo)") → shown as `removed`
- sets every `scraped_at` to 2026-11-20T07:00:00Z

The invented row's URL does not exist on the site and is never requested.
