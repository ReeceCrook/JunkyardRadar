# Where interchange data can come from

Checked 2026-12-31. This is an engineering summary, not legal advice.

The shared library (`backend/data/interchange.yaml`) has 2025 parts for 1955–74 Chrysler Corp. cars,
1947–56 Power Wagons, 1978–81 Dodge light trucks and 1960–65 Ramblers, read by eye from the maker's parts books. No single free source covers classic vehicles broadly. The rest of
this page is what was looked at, and how to fill the library properly.

## Usable

| Source | What it gives | Terms | Limits |
|---|---|---|---|
| **The maker's own parts books** (best) | The same part number listed against several models and years | The books are copyrighted. Individual facts, such as "this number fits this model", generally aren't ([ATC v. Whatever It Takes, 6th Cir. 2005](https://law.justia.com/cases/federal/appellate-courts/F3/402/700/510128)). Look facts up and write them in our own words; don't copy pages or whole tables. | Has to be read by a person. Scans don't extract reliably. |
| **First-hand reports** | "I swapped one", with who and when | The person's own knowledge | One person's experience; options may differ |
| **Wikipedia** | Which vehicles used a type of axle or gearbox | CC BY-SA, with credit | Says "uses a Dana 44", not "these two interchange". Treat as `secondhand`. |

### Factory parts books online

Found 2026-12-31 from the sites' listings. **Only the MyMopar books below have been opened.** No page read
stated that the maker gave permission, so take facts from them and don't copy or host pages.

| Makes | Years | Where |
|---|---|---|
| Chrysler, Dodge, Plymouth | 1955–1974, a book per year or two | [MyMopar](https://mymopar.com/parts-manuals/) |
| "Mopar parts interchange manual" | 1950–1965 | MyMopar. **Don't use:** see below |
| Dodge trucks | 1948–56 Power Wagon, 1978–81 | MyMopar |
| Rambler | 1960–1965 | MyMopar. The scan stops after the clutch group |
| Chevrolet | 1946–1976 | [Automotive History Preservation Society](https://autohistorypreservationsociety.org/factory-documents/). Its page says only paying members ($35 a year) can open the book |
| Buick | 1940–1972 | same |
| Pontiac | 1961–1962 | same |
| Ford cars | 1965–1972 | [ford-torino.de](https://www.ford-torino.de/en/master-parts-catalog/) |
| Ford light trucks | 1980–1989, titled "OCR" | [Internet Archive](https://archive.org/details/fordmpcmasterpartscatalogfps8472atext1980through1989lighttruckmarch1994ocr3490pages) |

**The interchange manual isn't Chrysler's.** Its abbreviations cover Ford, GM and Studebaker too, and
it has its own interchange numbers, so it looks like a commercial interchange. The scan doesn't
name the publisher. We don't copy from those.

**The 1973 book reads well by machine.** It's a clean 1,276-page scan with a column for each car
line, and page INF-7 says which models each line covers. `tools/parts_books/read_1973_mopar.py`
was first compared by eye on four pages (about 150 rows):

- The car-line marks were right on every row. Two part numbers had a wrong digit (neither is in the
  book's own number index, so checking against it catches them), and a few rows were missed.
- On the mechanical half of the book it found about 2,800 part numbers, also in the book's own
  number index, that are marked for more than one car line. Many are small parts nobody hunts for.
- It doesn't read the conditions beside each number ("w/8 3/4 gear", "except station wagon"). They
  decide whether the part fits, so each entry still has to be checked against the page.
- One book covers one year. A part gains other years only when their books list the same number.

**The first batch** (2026-12-31) covers axles, brakes, suspension, steering, transmissions and steel
wheels on 17 models. All 136 parts were read from the 1973 book. The same groups in the 1972
and 1974 books were then read by eye for those numbers, which gave 116 parts more than one year.
A part that shows only 1973 had no match on those pages, or one that wasn't clear.

- Each entry was read from the page image, then compared with the machine's separate reading of
  the 1973 page. Where the machine disagreed or missed a row, the page was looked at again.
- A car line covers several models. If the page's condition rules one out (a four-door spring on
  a Duster, a 340 gearbox on a Satellite), it's left out, using the book's own model chart.
- The 1972 model chart has no engines. A 1972 engine or gearbox entry names a model only when the
  chart or the rear spring page shows it came with that engine, so some models are missing.
- Left out as unclear: 1974 strut 3402863 (overwritten by hand), 1974 carrier 3723072 (listed for
  cars whose housing isn't), and some 1972 carriers marked "P2, D2".

**The second batch** (2026-12-31) is the 1978–81 Dodge light truck book: 114 new parts, and trucks
added to two car axle shafts. The scan is clean and already has a text layer.

- Its pages use codes. D1 and W1 are the half-tons, D2 and W2 the three-quarter-tons, B the vans and
  A the Ramcharger and Trail Duster (AD two-wheel drive, AW four). Pages INF-5 to INF-8 say which
  models existed each year. A row without a year covers 1978–81.
- Each number was read by eye, then looked for in two machine readings. Four that neither found were
  enlarged and read again.
- Left out: rows for one model only, one-ton pickups and motor homes, 4013913 (probably a misprint), and
  4116514 and the NP435 gearboxes, whose years aren't clear.

**The third batch** (2026-12-31) is the 1970–71 car book: years added to the 31 parts already in the
library, and 264 new parts. The new numbers were then looked for in the 1972 to 1974 books,
which gave 89 of them later years as well.

- Every claim was read by eye. A separate program then measured which car columns are marked
  beside each number. It agreed on 297 of the 326 rows it was given; three it misread and 26 it
  couldn't isolate were checked by eye again. It doesn't cover the two axle ratio charts, which
  name car lines in words and were read twice instead.
- A row with no year covers both 1970 and 1971 (page INF-4). A digit after a line's letter is the
  engine: R1 is a six, R2 a V8.
- The book never says what its three Chrysler columns are. The second is the 300 (its Hurst wheel is
  marked there). The first was taken as Newport and the third as New Yorker. Only entries marked
  for some of the three depend on that.
- The book marks car lines, not models. For an engine or body only some models had, the others were
  left out. That only ever makes a claim narrower than the book's.
- Left out: rows for one model only (so most Fury and all Imperial-only parts), export gearboxes,
  housing 3507246, whose years clash with its replacement, and C-body rear springs.

**The fourth batch** (2026-12-31) is the 1969 car book, plus the 1970–72 heavy-duty springs the
third batch had skipped. It works the same way, with these differences:

- The program agreed on 172 of the 181 rows it was given. Seven differed: six because it merged
  Canadian or export rows (left out here) or a car line with no such engine, one a misread. Two it
  couldn't isolate. All nine were checked by eye again. The two axle ratio charts were read twice.
  The spring rows added late (1969 heavy-duty convertible and 1970–72) were checked by eye only.
- The Barracuda was still an A-body in 1969, and has its own column.
- The axle pages warn that some early 1969 cars have 1968 axles. The affected parts say so.

**The fifth batch** (2026-12-31) is the 1968 car book. This one prints the number under the name of
each group of cars instead of marking columns, so its layout is easier to read.

- Every number was read by eye, then a program found each one on its page and checked which column
  it's printed in. All but 12 of the 216 rows were confirmed; those 12 (mostly a symbol printed against
  the number, or a second copy missed) were checked by eye again.
- Shaft 2585551 is also printed for B-bodies, next to a different B-body shaft with the same axle.
  Only the C-body claim was kept.
- Numbers first met in the 1968 and 1969 books were then searched for in the 1969 to 1972 books.

**The sixth batch** (2026-12-31) is the 1967 car book, in the same layout as 1968. The program
confirmed the printed column for 185 of the 189 rows; the other four were checked by eye again.
Left out: the A-745 gearbox for 1967 A-body sixes, because the book's wording may mean export only.

**The seventh batch** (2026-12-31) is the 1966 car book, in the same layout. The program confirmed
the printed column for 195 of the 200 rows; the other five were checked by eye again.

- Someone corrected this copy by hand. The printed numbers were used and the handwriting ignored. A
  crossed-out number was still the one fitted when the car was new.
- The new numbers were searched for in the 1967 to 1972 books. That added 1967 to 1969 for four wagon
  springs and 1967 for a wheel, each read by eye. Three four-speeds appear only in the 1967 book's number index, which
  doesn't say what they fit, so they stay 1966 only.
- Some wagon springs swap sides: the same number is the left one on one car and the right on another.
  The side is in each entry's note, not in the name.
- **Correction to 1966 and 1967:** the model charts (1966 INF-6 to INF-8, 1967 INF-6 and INF-7) show the
  Satellite was V8 only and never a station wagon until 1968, and that the Belvedere also came as a convertible.
  43 six-cylinder and wagon claims for the Satellite were removed and the missing Belvedere convertibles
  added. Check each year's model chart before entering its book.

**The eighth batch** (2026-12-31) is the 1965 car book, in the same layout. The program confirmed the
printed column for 172 of the 177 rows; the other five were checked by eye again.

- Read with its own model chart: no Charger yet, the Satellite was V8 only, and the wagons were Fury,
  Polara, Newport and New Yorker. The Dodge Custom 880 was added with the eleventh batch.
- Front disc brakes on the big cars are listed for police Fury and Polara only.
- Left out: gearbox numbers marked "cancelled", Plymouth-only and Dodge police springs, and springs
  2585237 and 2585582 for 383 and 413 cars, because the page doesn't say which car line.

**The ninth batch** (2026-12-31) is the 1964 car book. It has three columns, not four: Valiant and
Dart, Plymouth and Dodge, Chrysler and Imperial. The program confirmed the printed column for 164 of the
172 rows; the other eight were checked by eye again.

- In 1964 the Fury and Polara were mid-size cars, so they share parts with the Belvedere, not with the
  Chrysler. The Savoy, Dodge 330, 440 and 880 were added with the eleventh batch.
- Which body styles each car came in was read from the book's own model and trim charts.
- Imperial numbers from 1964 that the 1965 and 1966 books repeat were added for those years too.
- "300-K only" and "Polara 500" are check notes, because the catalog has one 300 and one Polara.

**The tenth batch** (2026-12-31) is the 1963 car book, in the same three columns as 1964. The program
confirmed the printed column for 156 of the 162 rows; the other six were checked by eye again.

- "Suburban" in this book means a station wagon. The Valiant and Dart were six-cylinder only.
- Several rear springs differ from side to side, and the sides are swapped between the Valiant and the
  Dart, so each entry says which side it is.
- Rows that leave out the Polara 500 carry "Not a Polara 500" on the Polara entry.

**The eleventh batch** (2026-12-31) is the 1962 car book. The program confirmed the printed column for
147 of the 164 rows; the other 17 were checked by eye again.

- The catalog gained the Plymouth Savoy, the Dodge Lancer, the 1960–62 Dart, and the Dodge 330, 440 and
  880. The 1963 and 1964 pages were read again for them, and the 1965 Custom 880 was added.
- In 1965 the Custom 880 is code D2-H. It's listed where a row covers every D2 car or the D2 wagons, not
  where a row is limited to the 318, a police car or the plain Polara.
- The 1962 Dart was a mid-size car and shares no A-body parts. The A-body Dodge that year was the Lancer.
- Some rows cover only the Newport or only the New Yorker wagon. Those say so on the Town & Country entry.

**The twelfth batch** (2026-12-31) is the 1961 car book, in five columns: Valiant, Plymouth, DeSoto,
Chrysler and Imperial. The program confirmed the printed columns for 112 of the 121 rows; the other nine
were checked by eye again.

- This book has no Dodge column, so no 1961 Dodge is claimed, even where the 1962 book suggests one.
- The scan has no text page for the front sway bar, so 1961 sway bars are missing.
- The catalog gained DeSoto, the Chrysler Windsor and the Chrysler Saratoga.

**The thirteenth batch** (2026-12-31) is the 1960 car book. It's laid out differently: one part number
per row, with a "60" under each make. The program confirmed the makes for 99 of the 104 numbers; the other
five were checked by eye again.

- Codes such as PC1 or PD4 narrow a make to one series. A row without codes means every car of that make.
- "PC3-300" is the 300-F. It's listed with the New Yorker (PC3) rows, except where the book gives the 300
  its own row or where the front brake plates suggest it differs.
- Where two rows disagree about a Dodge, only the narrower claim is entered.
- The Valiant isn't in this book, so there's no 1960 Valiant yet.

**The fourteenth batch** (2026-12-31) is the 1959 car book, laid out like 1960's. The program confirmed the
makes for 101 of the 132 numbers; the other 31 were checked by eye again and all matched.

- The Plymouth Suburban (1956–61) and Dodge Sierra (1957–59) were wagon models of their own, so they're
  separate in the catalog. This batch also gives the Suburban its 1960 and 1961 parts.
- "MC3-300" is the 300-E. The Adventurer takes the Fireflite (MS3) rows unless the book names it.
- Rear springs for cars with the optional air suspension are left out.

**The fifteenth batch** (2026-12-31) is the 1955–58 car book: one part number per row, with years such as
"57-58" under each make. The program confirmed the makes and years for 172 of the 204 numbers; it couldn't
read the other 32, which were checked by eye again. The model codes in every row were compared too.

- Model codes run from P26 to LY1; the book's own model chart gives the cars behind them.
- Left out: leaf, coil and torsion springs (split by body, side and serial number, so too easy to get
  wrong), the Crown Imperial limousine, and rows whose text and columns disagree.
- The Plymouth Plaza (1954–58) was added to the catalog.
- A part that changed mid-year says "Early car" or "Later car" and names the other number.

**The sixteenth batch** (2026-12-31) is American Motors' own 1960–65 Rambler book: 358 parts, with slugs that
start `amc-`. A program found 323 of the numbers in the scanned text of the cited page, and their rows were
compared; it couldn't read the other 35, which were checked by eye again at a larger size.

- The scan stops after group 5 (clutch), so there are no Rambler axles, brakes, steering or transmissions.
- Rows name a year and a series: 01 is the American, 10 the Six (1960) or Classic, 20 the Rebel V8 (1960) or
  Classic V8 (1961), 80 the Ambassador. The book says 65 10 rows also fit the 1965 Marlin unless noted,
  so the Marlin is listed there, except on 199 six rows, because the model chart gives it no 199.
- Canadian, export and right-hand-drive rows are left out, and so are the 196 six crankshafts, which split
  by transmission and engine code.
- RAMBLER is an alias of AMC in the catalog, because yards may use either.

**The seventeenth batch** (2026-12-31) is the Dodge Power Wagon parts list of April 1956: 140 parts. A program
found 97 of the numbers both on the cited page and in the book's own numerical index, and 41 in one of the
two. The other two were checked by eye.

- The book lists only the Power Wagon, so these entries match one model over several years. Nothing is
  claimed about military WC trucks or other Dodge trucks, even where they look alike.
- Rows name a series, not a year: WDX is 1947–48, B-1 1948–49, B-2 1950, B-3 1951–53, B-4 1953, C-1 1954 and
  C-3 1955–56 (page INF-2). The book gives no 1946, so none is claimed.
- Where a part changed at a serial or engine number, the entry says so.

Every free book found on MyMopar has now been read.

Not found free: Oldsmobile, Cadillac, most Pontiac, Jeep, 1973–79 Ford, 1972–77 Dodge trucks.
Imports weren't searched properly.

### Fits shared by users

Any user can share a library part, and others vote on whether each vehicle fits. It's labelled
unconfirmed until two others agree. This needs no license, but grows only as people join.

## Needs money or an agreement

- **Hollander Interchange** is the standard the yards use. See [below](#hollander-in-detail).
- **Old printed Hollander manuals** aren't a way round that. US works from 1964–77 are
  [protected for 95 years](https://www.copyright.gov/circs/circ15a.pdf). Editions from before 1964
  may have lapsed if they weren't renewed, which needs a renewal search for each edition, and they
  can't cover a 1973 truck.
- **Auto Care Association VCdb/ACES** lists vehicles and the format for fitment data. Its page
  doesn't mention interchange. From [$2,500 a year for members, $4,410 for others](https://www.autocare.org/subscriptions/).

### Hollander in detail

Checked 2026-12-31. No one at Hollander has been contacted.

- **Coverage:** Hollander says it tracks [mechanical and body parts "from the 1920s until
  today"](https://hollandersolutions.com/?p=74). One software vendor describes the database as
  [mostly cars and light trucks since 1965](https://wikido.isoftdata.com/index.php/Hollander_Interchange).
  Not confirmed: that the licensed database includes the 1973 W100, or its axles.
- **Do they license it?** Yes, to other companies. The FTC said in 2013 that Hollander
  [maintains the database and licenses it to third parties](https://www.ftc.gov/news-events/news/press-releases/2013/07/ftc-order-restores-competition-market-software-used-automotive-recycling).
  The known cases are yard software. No example of a license for a small consumer app was found.
- **No right to one:** the 1997 FTC order that required some licensing ended in 2017. A
  [2013 order](https://ftc.gov/sites/default/files/documents/cases/131024solerado.pdf) covered one
  named company and ended in October 2023.
- **Price of a data license:** not published. Quotes depend on the products and business size.
- **Terms:** the only public contract found is [Hollander Australia's](https://hollanderau.com/terms/),
  so US terms may differ. It allows internal business use only. It bars third-party access without
  written consent and any derivative works, renews yearly, lets Hollander end it on 30 days'
  notice, and requires all copies returned or destroyed. Terms like those would rule out this app
  without a negotiated exception.
- **Books they sell:** [Hollander's eBay store](https://www.ebay.com/usr/hollandersales) listed Classic
  Search Volume IV (1965–1979) at $166 and an eBook at $820 (years not given) on 2026-12-21. Buying
  a book gives someone a reference to read. It isn't permission to load its contents into the app.
- **Contact:** sales@hollanderparts.com, 800-825-0092 ([their site](https://www.hollandersolutions.com)).

Questions to ask them:

1. Do you license Interchange data to a small consumer app, not a yard or yard software?
2. Does it cover 1965–1979 light trucks, such as a 1973 Dodge W100 rear axle?
3. May the app's users see which vehicles match, or only the results of a match?
4. What are the setup, yearly and per-user costs, and the minimum term?
5. How is it delivered and updated, and what must be deleted if the license ends?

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
