# Money that slips away

Between what a project is promised and what reaches its bank, money slips away in two places:
fees, and recurring payments that stop. This page shows both for a real Open Collective
project (webpack), from public data, refreshed daily.

What prompted it, in a check made once on 2026-12-21 and not updated by the page: in webpack's
1,000 most recent transactions, **187 of 326 contributions lost more than 20% of their amount
to fees**. In a sample of 40 recurring contributions marked "cancelled", **22 stopped because a
charge failed**, not by choice. That is money that may still be recoverable, but the status
alone hides it. The page computes its own, current figures each day; the method and the
evidence for these two are in `docs/decision-page.md`.

The page opens with one headline over the last 365 days: promised, came in, lost to fees, and
stopped arriving per month, with the part from failed charges. Below it:

- **Charts.** Came in and fees by month, stopped per month by month and cause, and
  contributions counted by the share fees took. Each chart adds up to the figure it splits.
- **What a business on Stripe would do.** The fee, failed-charge and cancelled numbers again,
  each with the usual fix for a business that bills through Stripe.
- **Fee share.** How many contributions lost more than 20% to fees, out of how many, and each
  one with its share.
- **Stopped per month.** The monthly amount of recurring contributions that stopped in the
  period, split into *charge failed*, *cancelled by choice*, *paused* and *unknown*.
- **How much was promised.** Active recurring contributions over a year, plus the one-time
  contributions made in it.
- **How much came in.** The contributions actually received.
- **How much went to fees.** Payment processor and host fees, each shown beside the
  contribution it was taken from.

The same questions apply to any business that charges through Stripe or another processor: how
much do fees take, and how much revenue stops because a card failed rather than because a
customer left?

Every figure opens the movements that add up to it, and links back to its source on
opencollective.com. The data is real, read from Open Collective's public GraphQL API with no
key. No person's name, slug, avatar, email or logo is fetched, stored or shown.

Live page: https://ikeramado.github.io/money-page/, once the daily workflow has published it
(see the one-time setup below).

Image: `ghcr.io/ikeramado/money-page:latest`, the Docker image that builds the page (see
"Run the image" below).

## How a stopped contribution is classified

The order's status alone cannot tell a failed charge from a contributor who chose to leave, so
the class comes from the order's own activity history, and the first rule that matches wins:

1. **Charge failed:** the last activity is a failed payment, whatever the status.
2. **Cancelled by choice:** the last activity is a cancellation made by the contributor, with
   no failed payment since the last successful charge.
3. **Paused:** paused, with some history, and not ending in a cancellation.
4. **Unknown:** everything else, such as an empty history or a cancellation by someone else.
   It is counted on its own and never folded into another class.

In a sample of 40 cancelled recurring contributions to webpack, 22 had stopped after failed
charges, 17 had been cancelled by the contributor, and 1 had only a processed order in its
history and could not be classified (unknown). None was paused. The status said "cancelled" for
all 40.

The full rules and their evidence are in `docs/decision-page.md`. The checkable criteria are
in `docs/criteria.md`.

## How it runs

- **On each push to main**, GitHub Actions builds the Docker image, runs the test suite
  inside it, and only then pushes it to `ghcr.io`, tagged with the commit and `latest`.
- **Once a day, and after each build that pushed a new image**, a second workflow runs
  that image (after a build, the image tagged with that build's commit; otherwise `latest`).
  The image fetches a
  fresh snapshot within the API's rate limit (10 requests a minute without a key), builds
  the page and publishes it to GitHub Pages.
- **When the fetch fails**, the run stops before publishing. The page online stays as it was,
  and the failure shows red in Actions.

It uses only the Python 3.12 standard library, with no dependencies. The image runs as a
non-root user and holds no long-lived secret or stored credential. Only the short-lived
`GITHUB_TOKEN` that GitHub gives each workflow is available to it.

## Run the image

The same image runs anywhere Docker does:

```
mkdir -p site
docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/site:/out" ghcr.io/ikeramado/money-page:latest
```

Serve the folder:

```
python -m http.server -d site
```

To build from a snapshot you already have, without fetching:

```
python -m moneypage build --snapshot snapshot.json --out site
```

## Run the tests

```
python -m unittest
```

## One-time setup

1. Make the repo public.
2. Set the Pages source to GitHub Actions (Settings, Pages).
3. After the first build, make the `ghcr.io` package public (the package's settings on GitHub, Change visibility), so `docker run` works for anyone.
