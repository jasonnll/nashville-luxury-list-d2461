# Weekly $1.5M+ pulse

One file per week, named for the Friday it publishes: `2026-12-11.json`. Copy `_template.json`, fill in the numbers, commit.
The next Netlify build adds a "This week" block to the top of /luxury-index/ and to /luxury-index/data.json.
With two or more weeks it also shows a table of the last 8 weeks.

- counties: Davidson and Williamson counts for the week, $1.5M+ only
  - new_listings: new to market (public MLS)
  - pending: went under contract
  - closed: closed sales
  - price_cuts: price reductions
- counties[].private: Compass Private Exclusives + Compass Coming Soon homes at $1.5M+ in that county, as of the pull
- private_homes: the two counties' `private` added together (shown as the headline number)
- private_all_prices: optional, the same count at every price point, e.g. {"Davidson": 264, "Williamson": 93}
  (no addresses are ever published)
- notable: optional one-line notes, e.g. "Top sale: $6.2M in Belle Meade". Never an address of a private home.
- headline: one sentence; leave "" to skip

Pull the counts from a saved RealTracs/Compass search the same way every week so the numbers stay comparable.
Files that don't start with a digit (like `_template.json`) are ignored.

## How it gets filled (automatic)
The Friday "Weekly NLL Newsletter Draft" scheduled task does this at about 5:35 AM Central. Each Thursday night Jason emails
himself (jason@nashvilleluxurylist.com) with the subject "NLL Weekly Pulse", the RealTracs $1.5M+ export for Davidson and
Williamson attached (CSV or Excel), and a line in the body like "Private + Coming Soon $1.5M+: Davidson 87, Williamson 64. All prices: Davidson 264, Williamson 93".
The task counts the week (the 7 days ending Thursday), writes this folder's file for that Friday, commits it to main, and
puts a one-line pulse in the newsletter intro. A count it can't get from the export is written as null and shows as a dash.
