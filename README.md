# Aid Atlas

[Open Aid Atlas](https://coolcode.ca/aidatlas/) · [Example project in Egypt](https://coolcode.ca/aidatlas/#project=P002365004)

Explore Global Affairs Canada’s international development projects. Compare payments and commitments by calendar year, find projects mentioning a country or purpose, then open the dated transactions and official profile. The browser needs no account or API token.

<!-- coolcode:guide -->
Try the Egypt example to see how one commitment in 2024 became two payments in 2025. Choose a country for projects that list it, then open the yearly comparison or download the filtered CSV. Country totals include only projects listing that country alone. Shared projects appear separately so a payment never counts in full for several places.
Choose Check IATI coverage to compare activity counts for a country across all years, then open the projects behind the Aid Atlas count.
<!-- /coolcode:guide -->

## Reading the results

- One project means one IATI activity, identified by its full CA-3 activity ID. The six public activity files cover Global Affairs Canada. Other Canadian aid providers are outside this collection. Historical coverage varies and the latest year is incomplete.
- The map starts with the calendar year preceding the source edition. Clear all to see all years. Annual filters use transaction dates. A project qualifies when it has a payment or a commitment in the selected year. Changing the map measure changes the ranking and sort order while retaining both project columns.
- A commitment is an obligation to provide funding. A payment is a disbursement, often to a partner. The two can occur in different years. They measure different events and cannot simply be added or subtracted to calculate impact or an outstanding balance. Negative disbursements reduce net payments. A dash or empty CSV cell means no corresponding transaction.
- The map colours projects with a single country or territory. Regional rankings include projects naming a single region or unspecified area. The picker, rankings and totals use the IATI country and region lists, including both Europe (89) and the Caribbean (1031). A saved link to a place missing from this edition shows an unavailable selection and no projects until you change it. Multiple-place projects remain a distinct group. The map continues to show the other places for comparison when a place is selected. The headline and yearly comparison for a selected place use only that place’s exclusive projects.
- Project lists and CSVs include all projects listing the selected place or broad DAC purpose, even where a share rounds to zero. These are **whole-project** values. To reproduce the headline, filter **Counts toward selected total** to **Yes** and sum the column for the selected measure. **Place filter** records which selection you downloaded. Avoid adding CSVs from overlapping selections. Source percentages describe projects, never the destination of individual payments. The short map labels round amounts. Project ledgers and annual tables show cents.
- For example, [the Social Justice Project in Jamaica](https://coolcode.ca/aidatlas/#year=2025&place=JM&query=P010384001) also lists an unspecified region. Its 2025 payment counts once under [Multiple places](https://coolcode.ca/aidatlas/#year=2025&place=shared&query=P010384001). Neither individual place receives that project’s value in its total.
- All years includes transactions with the placeholder date 1900-01-01. They appear as undated and stay out of specific years. The detail dialog always shows the full ledger. Source status describes the activity at the edition date. Exports preserve blanks and the source placeholder “Uncoded”. Neither generates a grant search. Use the partner button to see all projects with that exact name across years.
- Filters run locally, with no local storage. Copied URLs put the selection in a fragment, visible to anyone receiving the link. The shared CoolCode counter does not receive your search. Following an official project link sends its ID to Global Affairs Canada. Selecting a federal grant search sends the quoted partner name to the Government of Canada. Grant Trail links appear for reviewed matches to a recipient name or alias, ignoring case and accents. Matching names alone cannot identify an award.

To review those links, run `python3 scripts/recipient_links.py` after refreshing both tools and inspect the change to `web/config.json`. It reads only the public Grant Trail file and the local aid index. This optional step leaves the aid import independent of Grant Trail availability.

## Sources and validation

Contains information licensed under the [Open Government Licence – Canada](https://open.canada.ca/en/open-government-licence-canada). [Global Affairs Canada’s IATI Activity File](https://open.canada.ca/data/en/dataset/2f7e22f0-88f6-430c-9723-547043f898ad) is available through the [IATI Bulk Data Service](https://bulk-data.iatistandard.org/). The [manifest](web/data/manifest.json) identifies each original XML URL, edition, checksum and count. The UTC check time is separate from the source edition date.

[Code for IATI](https://codelists.codeforiati.org/) supplies labels. When an exact code lacks a label, the tool shows the broader sector with the original code. The map uses simplified, public-domain [Natural Earth](https://www.naturalearthdata.com/) country outlines at 1:110 million. It omits some islands and does not resolve territorial claims. Use the dropdown or ranking to find smaller places.

The collector checks the publisher, exact archive set, expected XML member, IATI hash, schema, publication dates, geography and purpose shares, unique activity IDs, and signed CAD amounts. It compares year and transaction type counts with the prior edition, and also compares the full multiset of activity ID, transaction date, type and amount. The source can report several entries with identical dates and amounts without individual transaction IDs. The import preserves each occurrence. This checks fidelity to the published rows, without assuming each row proves a distinct transfer. Prior dates moving backwards, missing history, excess turnover and stale online editions stop publication for review. The browser checks the transaction count and both signed totals before showing results. Tests independently regroup both measures by calendar year and recipient, check the full regional list and reconcile an exported regional total to the underlying ledger.

The project array stores each permanent ID without the common CA-3 prefix, English title, partner, status, place and purpose shares in basis points, and transaction triples of date, type and signed CAD cents. Type 2 identifies outgoing commitments and type 3 identifies disbursements. The repository’s Git history retains previously accepted editions.

## Comparing publication coverage

[Check IATI coverage](https://coolcode.ca/aidatlas/#coverage) compares the six dated Canadian files with the [IATI Datastore v3 activity index](https://iatistandard.org/en/iati-tools-and-resources/iati-datastore/how-to-use-the-datastore-api/). Pick any country or territory, or select **Different counts** to isolate differences. **See projects for all years** clears the map filters and opens matching local projects. The comparison uses all activity dates regardless of the map's transaction year, purpose and search.

A single Datastore query filters the reporting organisation to `CA-3` and requests a facet on `recipient_country_code`. It requests the reporter field for one result to confirm the query scope. The retained fields are only the total indexed activity count, positive country counts, a UTC check time and a check status. No activity details, transactions or names are imported from this query. The Canadian file edition date and the time when CoolCode checked the Datastore have different meanings. Either source may update first. Publication scope and validation can also differ. Equal counts cannot prove that the underlying IDs match.

The national total includes regional activities. A country counts each activity listing that code once, including multi-country activities and rounded zero shares. Each can contribute to more than one country. Never add country counts together. A country absent from a valid, complete positive count list has a zero count in that source. A failed lookup provides no new counts.

### Running the Datastore check

Set `IATI_API_KEY` as an Actions repository secret using the Datastore subscription in the [IATI API Gateway](https://iatistandard.org/en/iati-tools-and-resources/api-gateway/). The main workflow checks it on Wednesday, trusted pushes to main and manual runs. Leave **refresh_data** clear for a Datastore-only check. The browser reads only the saved [coverage report](https://coolcode.ca/aidatlas/data/coverage.json). Searches and country selections stay in the tab.

The collector rejects partial results, inconsistent totals, duplicate or invalid country codes, an unconfirmed reporter, a full facet limit, totals below `minimumProjects` in `sources.json` and declines over 10% in activities or listed countries from the last accepted check. Review changes to the publisher and [API contract](https://iatistandard.org/documents/10574/IATI_Datastore_version_3_API_Contract.pdf) before adjusting those thresholds in `scripts/datastore.py`. The public [API check](https://coolcode.ca/aidatlas/api-health.json) reports access, limits, availability and validation separately. When a Datastore check fails, the workflow retains the prior counts with their original time, publishes the warning after tests and flags the run. A failed bulk import or a failed build still prevents deployment.

## Expand or customize

1. Edit `web/config.json`. Add a preset such as `{"label":"Peru","place":"PE","year":"2024"}` to `examples`, adjust `pageSize` or `rankLimit`, or set `initialYear` to `all`. Keep three ascending CAD thresholds in `mapBreaksCAD`. Search, country, purpose and year choices come from the actual data.
2. Review the official files before changing the exact dataset list or validation thresholds in `sources.json`. The optional `python3 scripts/reference.py` rebuilds the checked-in map and labels from their public sources. Inspect changes before committing.
3. Run `python3 scripts/refresh_data.py` with Python 3.12 and network access. For a reproducible import from cached downloads use `python3 scripts/refresh_data.py --local /path/to/cache`. The cache must contain the IATI datasets-minimal response saved as `min.json` and each named ZIP. An archived local replay skips only the online age limit. Review both files under `web/data/`.
4. Test and build with the commands below. Serve the offline build at [localhost](http://localhost:8000/) to check the experience. The shared navigation and visit counter load only on CoolCode.
5. Commit the reviewed configuration and both generated data files together, e.g. `git add web/config.json sources.json web/data`, `git commit -m "Refresh Aid Atlas"`, then `git push origin main`. The Pages workflow tests and deploys the site. Keep `dist/` untracked. Update the CoolCode hub metadata and guide when coverage or instructions change.

The Pages workflow also collects every Wednesday at 05:17 UTC. For an on-demand collection run **Browser tool · Check and publish** on main with **refresh_data** checked. The workflow validates, tests, retains the two data files in Git, and publishes the tested build. A failed collection or test leaves the last good deployment in place. Review the workflow logs and compare the manifest with the IATI index before changing a guard. For schedule changes, regenerate the allowlist with `python3 scripts/add_schedule_guard.py --repository jsdyer/aidatlas .github/workflows/pages.yml` and update independent monitoring.

## Test and preview

The normal build uses Python’s standard library and the checked-in snapshot, with no network calls. Node 24 runs the model tests. Playwright and Chromium are test-only dependencies.

```sh
node --test tests/*.test.mjs
python3 -m unittest discover -s tests -v
python3 scripts/build.py
python3 -m pip install -r tests/browser-requirements.txt
python3 -m playwright install chromium
python3 tests/browser_smoke.py
python3 -m http.server 8000 --directory dist
```

The browser check also accepts an installed Chromium executable via `CHROME_BIN`. It blocks external traffic and verifies project subpaths, mobile layout, CSV export, signed data reconciliation, sharing, and a failed snapshot.
