# Where interchange data can come from

Checked 2026-12-31. This is an engineering summary, not legal advice.

The shared library (`backend/data/interchange.yaml`) is empty. No source was found that is free
to use, covers classic vehicles, and could be checked well enough to put our name to. The rest
of this page is what was looked at, and how to fill the library properly.

## Usable

| Source | What it gives | Terms | Limits |
|---|---|---|---|
| **The maker's own parts books** (best) | The same part number listed against several models and years | The books are copyrighted. Individual facts, such as "this number fits this model", generally aren't ([ATC v. Whatever It Takes, 6th Cir. 2005](https://law.justia.com/cases/federal/appellate-courts/F3/402/700/510128)). Look facts up and write them in our own words; don't copy pages or whole tables. | Has to be read by a person. Scans don't extract reliably. |
| **First-hand reports** | "I swapped one", with who and when | The person's own knowledge | One person's experience; options may differ |
| **Wikipedia** | Which vehicles used a type of axle or gearbox | CC BY-SA, with credit | Says "uses a Dana 44", not "these two interchange". Treat as `secondhand`. |

MyMopar hosts a [1978–81 Dodge truck parts book](https://mymopar.com/parts-manuals/). No
statement of permission was found there, so link to it rather than copying it. No free copy
covering 1973 turned up.

## Needs money or an agreement

- **Hollander Interchange** is the standard the yards use. It's copyrighted and licensed, and
  [Car-Part.com's notice](https://car-part.com/copy) forbids copying or recreating a substantial
  part of it. An [FTC order](https://www.ftc.gov/sites/default/files/documents/cases/1997/10/autoinfo_0.htm)
  that once forced some licensing ended in 2017. No public price was found.
- **Old printed Hollander manuals** aren't a way round that. US works from 1964–77 are
  [protected for 95 years](https://www.copyright.gov/circs/circ15a.pdf). Editions from before 1964
  may have lapsed if they weren't renewed, which needs a renewal search for each edition, and they
  can't cover a 1973 truck.
- **Auto Care Association VCdb/ACES** lists vehicles and the format for fitment data. Its page
  doesn't mention interchange. From [$2,500 a year for members, $4,410 for others](https://www.autocare.org/subscriptions/).

## Not usable

- **NHTSA vPIC** is free, but has [no data before 1980 and no interchange](https://vpic.nhtsa.dot.gov/api/home/index/faq).
- **[OpenCarDB](https://github.com/ejohnnyro/opencardb)** is the right idea (open licence, a source
  on every fitment), but has no public data yet and starts with common European cars.
- **Parts retailers and the owner's employer** are ruled out by this project's rules, as is
  scraping yard sites. Several retailers publish detailed axle charts; none were used.

## The example: a 1973 Dodge W100 axle

No other vehicle could be confirmed as carrying the same rear axle, so the app doesn't claim any.
What turned up shows why year, make and model don't settle it:

- The [1978–81 factory book's rear axle pages](http://www.chrysler300clubinc.com/jholst/78-81-dodge-parts-manual/rear-axle.pdf)
  list different axle shafts by year and by wheel bolt circle, on the same family of axle. The
  scan was too garbled to trust the part numbers, and it doesn't cover 1973.
- [Wikipedia](https://en.wikipedia.org/wiki/Dodge_Ramcharger) says the Ramcharger's wheel bolt
  pattern depended on the type of four-wheel drive, not just the year.

To add it: find a 1972–74 Dodge truck parts book, read the number off the rear axle group for
W100, note every other model with that number, and enter them with the page.

## Adding to the shared library

Edit `backend/data/interchange.yaml`; the rules and an example are at the top. People can also
add private parts in the app under **Part library**.
