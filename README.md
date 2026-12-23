# SIMBA store map (unofficial)

A better view of https://simba.sg/walk-in: a map of SIMBA's 341 walk-in locations in Singapore. Not affiliated with SIMBA.

**Source of store information:** https://simba.sg/walk-in (locations, postal codes and services, last checked 23 Dec 2026). The list is checked automatically on the 1st of each month.

## What it does

- Finds the closest stores to a 6-digit postal code, or to your current location
- Shows each store's address, whether it offers prepaid and postpaid service, and a directions link
- Filters by service centre, authorised dealer, COURTS store or Buzz shop
- Searches by mall or street

Postal codes are looked up in the browser. Nothing is sent anywhere unless you tap Directions.

## Limits

- Opening hours are shown only for the 12 COURTS stores and the AMK Hub dealer. Other stores link to Google Maps.
- Distances are straight lines, not walking routes.
- Some newer postal codes are missing. The map then uses the closest code in the same area and says so.
- A few pins are approximate, and their details say so.

## Run it

Open `index.html` in a browser. It is the whole site: no build step, server or API key.

## Monthly updates

`.github/workflows/update-stores.yml` runs `scripts/update_stores.py` on the 1st of each month. It reads SIMBA's page, updates the stores in `index.html`, notes what was added, removed or changed in `CHANGELOG.md`, and rebuilds the site.

- If the page can't be read, its layout changes, or many stores vanish at once, nothing is updated and the job opens an issue.
- To run it any time: Actions → Update store list → Run workflow.
- Opening hours and Google Maps links are not refreshed. A new store gets a Google Maps search link.

## Other data sources

- Hours: [COURTS](https://www.courts.com.sg/storelocator/) and [AMK Hub](https://sg.linkreit.com/malls/amk-hub/stores/simba/)
- Coordinates and postal codes: OneMap (Singapore Land Authority), via [xkjyeah/singapore-postal-codes](https://github.com/xkjyeah/singapore-postal-codes)
- Planning area boundaries: URA, via [yinshanyang/singapore](https://github.com/yinshanyang/singapore)
- MRT lines: [cheeaun/sgraildata](https://github.com/cheeaun/sgraildata)

The MIT license covers the code in this repo, not the store list or map data. SIMBA, COURTS and Buzz names belong to their owners.
