# Where real yard inventory can come from

Checked 2026-12-31. This is an engineering summary, not legal advice.

Lookup, matching and alerts all work, but only against made-up yards. **No real yard's stock is in the
app, and none is added until a yard or its software company agrees.** Scraping yard websites is
ruled out, and so are the third-party tools that do it for you.

No official public feed or API for yard inventory turned up in a short search, so this needs asking.

| Who | Why ask them | What was found |
|---|---|---|
| **A local self-service yard** | One owner can say yes for their own stock. Smallest first step. | Nothing needed but their agreement and a regular file, such as a spreadsheet export |
| **YardSmart** | One company's software runs many self-service yards | [Based in Richmond, Virginia](https://autorecyclingworld.com/yardsmart-revolutionizing-auto-recycling-operations-with-cloud-based-technology/), site www.yardsmartapp.com. The article doesn't mention an API |
| **Row52 / Pick-n-Pull** | Row52's site lists 51 yards and about 48,000 vehicles | Its site says it's ["now exclusive with Pick-n-Pull"](https://row52.com/GotInventory), so this is one company to ask. No API is mentioned |

Their terms of service haven't been reviewed, and nobody has been contacted.

## What to ask for

1. Permission, in writing, to show their vehicles in the app and to email users about them.
2. How often it can be updated. Alerts are only as fresh as the feed, so ask for daily or better.
3. For each vehicle: stock number, year, make and model. Better with row, arrival date and body
   style. **Engine and VIN would help most** with parts that year and model can't settle.
4. What happens to the data if the agreement ends.

## Adding one

Each source gets its own adapter in `backend/app/sources/`, registered in `registry.py`. It only
fetches and translates. Matching, alerts and the checks for a broken feed already apply to it.
