# Weekly $1.5M+ pulse

One file per week, named for the Friday it publishes: `2026-12-11.json`. Copy `_template.json`, fill in the numbers, commit.
The next Netlify build adds a "This week" block to the top of /luxury-index/ and to /luxury-index/data.json.
With two or more weeks it also shows a table of the last 8 weeks.

- counties: Davidson and Williamson counts for the week, $1.5M+ only
  - new_listings: new to market (public MLS)
  - pending: went under contract
  - closed: closed sales
  - price_cuts: price reductions
- private_homes: Compass Private Exclusives and Coming Soon at $1.5M+ seen that week (no addresses are published)
- notable: optional one-line notes, e.g. "Top sale: $6.2M in Belle Meade". Never an address of a private home.
- headline: one sentence; leave "" to skip

Pull the counts from a saved RealTracs/Compass search the same way every week so the numbers stay comparable.
Files that don't start with a digit (like `_template.json`) are ignored.
