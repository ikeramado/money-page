# Decision page: Money that slips away (Open Collective)

## Problem

The person who handles an Open Collective project's money cannot see four figures in one place:
how much was promised, how much came in, how much went to fees, and which recurring
contributions stopped being charged. Each figure means adding up hundreds of transactions by
hand, and nothing on the platform tells a failed charge apart from a contributor who chose to
leave. The page is also the owner's portfolio sample for Upwork clients who take payments
through Stripe, so it has to show a method that carries over to a Stripe account.

The page's story is where the money slips away between the promise and the bank. Fees take a
share of each contribution, and for many small contributions that share is large. Recurring
contributions stop, and part of what stops is failed charges that could have been recovered.

## Evidence

Checked against `https://api.opencollective.com/graphql/v2` with no key on 2026-12-21, using
webpack as the sample collective:

- The API answers without a key. Every response carries `x-ratelimit-limit: 10` and an
  `x-ratelimit-reset` about 60 seconds ahead. A burst of about ten queries in a row got empty
  bodies with `x-ratelimit-remaining: 0`, and a query sent after the reset was answered again.
- Fees are separate transactions (`PAYMENT_PROCESSOR_FEE`, `HOST_FEE`) joined to their
  contribution by `group`.
- webpack has 53,472 transactions, 144 active contributions, and 1,365 orders in ERROR, PAUSED,
  EXPIRED, REJECTED or DISPUTED.
- Counting only recurring orders (`onlySubscriptions: true`): ACTIVE 144, ERROR 8, PAUSED 5,
  EXPIRED 10, REJECTED 0, DISPUTED 0, and **CANCELLED 2,256**. CANCELLED is missing from the
  list of lapsed statuses above, but it is where most lapsed recurring contributions are.
- Each order has an `activities` list. A sample of the 40 most recent CANCELLED recurring
  orders:
  - 22 have no `SUBSCRIPTION_CANCELED`, and their last activity by `createdAt` is
    `PAYMENT_FAILED`. The platform stopped them after failed charges.
  - 17 have `SUBSCRIPTION_CANCELED` as their last activity, with no failure before it. In all
    17 the activity's `individual` id equals the order's `fromAccount` or `createdByAccount`
    id, so the contributor cancelled. The ids were compared, never printed.
  - 1 has only `ORDER_PROCESSED` and cannot be classified.
- The sampled ERROR orders show repeated `ORDER_PAYMENT_FAILED` / `PAYMENT_FAILED`. Some ERROR
  and PAUSED orders have an empty activity list, so the history is not complete for every order.
- Terms of Service (https://opencollective.com/tos, last updated 2026-12-15):
  - §11 forbids scraping, "except (i) through our official API".
  - §13(b) lets you "develop and use applications, including commercial ones, that access our
    Platform through our official API", subject to the API documentation. Apps may display API
    content "to the extent needed to provide their features and subject to the rights of the
    content's owners".
  - §11 and §8 forbid publishing third parties' personal information.
  - The ToS says nothing about rate limits. The API documentation was not read: the fetch was
    refused.
- Fee share, checked against the API on 2026-12-21: webpack's 1,000 most recent transactions
  (any kind, no key, the same `group` join as the fees above) hold 326 contributions with a
  positive amount, all in USD. 187 of them lost more than 20% of their amount to the fees of
  their own group. The owner had found the same 187 of 326 before step 0.

Guesses, not yet checked:

- That the 40-order sample's mix holds across all 2,256 cancelled orders.
- That showing the page to clients falls under the §13(b) carve-out.

## Decisions taken here

- **Failed charge or chosen cancellation.** A recurring order has *stopped* when its status is
  ERROR, PAUSED, EXPIRED, REJECTED, DISPUTED or CANCELLED. Its *last activity* is the one with
  the latest `createdAt` in its `activities`. The class comes from the activities, never from
  the status alone, and the first rule that matches wins:
  - *Charge failed*: the last activity is `PAYMENT_FAILED` or `ORDER_PAYMENT_FAILED`, whatever
    the status.
  - *Cancelled by choice*: the last activity is `SUBSCRIPTION_CANCELED`, its `individual` id
    equals the order's `fromAccount` or `createdByAccount` id, and no failed payment comes after
    the last `ORDER_PROCESSED`.
  - *Paused*: status PAUSED, at least one activity, and the last activity is not
    `SUBSCRIPTION_CANCELED`.
  - *Unknown*: anything else, whatever the status. That includes an empty history, and a last
    activity `SUBSCRIPTION_CANCELED` by anyone other than the contributor, such as an admin.

  Unknown is shown as its own count, never folded into another. Each class opens the orders and
  activities that put an order in it.
- **Terms of use.** The page reads only the official public API, with no scraping and no
  account. It shows amounts, dates, statuses and Open Collective links, and never a person's
  name, slug, avatar or logo. It caches what it read and stays under the rate limit. It links
  every figure back to opencollective.com and names Open Collective as the source. Its
  portfolio use is judged against §13(b); asking Open Collective is the human's call, and ride
  never contacts them.
- **Where the money slips away.** The page opens with one headline over the 365-day period:
  promised, came in, lost to fees, and stopped arriving per month. Then three measures:
  - *Fee share per contribution*: the sum of the fees whose `group` matches the contribution,
    divided by the contribution's amount, both in the collective's currency. A figure with
    another currency is refused, as it is everywhere else. The contributions are those of
    "came in" with an amount above 0; a contribution of 0 has no share and is left out. The page
    shows how many of them lost more than 20%, out of all of them, and the fees those
    contributions paid. The 20% threshold is fixed, and the page states it.
  - *Stopped per month*: each stopped recurring order counts at its monthly amount (MONTHLY as
    is, QUARTERLY divided by 3, YEARLY divided by 12, rounded down to the cent). Only orders
    whose last activity falls in the period count. Orders with an empty history are listed but
    left out of the amount, because their stop date is unknown. The amount is split by class.
  - *Recoverable per month*: the stopped-per-month amount of the *charge failed* class, named
    as money that failed rather than money that left.
  Each number opens the rows that make it up, like every other figure.
- **Charts and what a business would do.** Below the headline, tiles restate the figures and
  three charts split them: came in and fees by month, each row in the month of its own date;
  stopped per month by the month of the order's last activity and by class; and contributions
  counted by fee-share bin (0-5, 5-10, 10-15, 15-20, 20-30, 30-50 and above 50%, a share on an
  edge going to the lower bin, so the bins above 20% hold exactly the contributions over the
  threshold). Each chart adds up to the figure it splits. Three cards then restate the fee,
  failed-charge and cancelled-by-choice numbers, and name the usual fix for a business that
  bills through Stripe; the fix is advice, not a figure.
- **Deployment.** Everything runs on the owner's GitHub account, free for a public repo, with
  no other account and no secret beyond the workflow's own `GITHUB_TOKEN`:
  - On each push to main, a GitHub Actions workflow builds one Docker image from the repo, runs
    the tests inside it, and pushes it to GitHub Container Registry (`ghcr.io`), tagged with the
    commit and `latest`.
  - Once a day, by hand when wanted, and after each build on main that succeeded, a second
    workflow runs that image, so a push never publishes with the image it replaces. The image
    fetches a snapshot, builds the page into a folder, and the workflow publishes the folder to
    GitHub Pages. The public URL is the proof the client sees.
  - A failed fetch (C8) fails the job before it publishes, so the page online stays as it was
    and the failure shows red in Actions.
  - The same image runs anywhere with `docker run`, and writes the built page to a mounted
    folder. The README says how, so a client sees it can run on their own servers.
  - The image holds only Python 3.12 and the project's code, and runs as a non-root user.

## Appetite

A small project: one page and one collective first. The ceiling on time and cost comes from
ride's log, not from this page. If the four figures cannot be proved from real data inside that
ceiling, the work stops at what is proved.

## Rabbit holes

- **The rate limit.** Ten anonymous requests per window and 53,472 transactions for webpack.
  Stay out of trouble by fetching once into a local snapshot with pagination and back-off, and
  rendering the page from the snapshot, never live per visit.
- **"Promised".** Pledges, recurring amounts and one-time orders do not add up the same way.
  Fix one definition: the sum of each recurring order's amount per frequency over the period,
  plus one-time orders created in it. Write it on the page.
- **Currencies.** Transactions can be in several currencies. Every figure is in the collective's
  own currency, and a row in another currency stops the build with an error naming the row; no
  amount is converted and no exchange rate is built. webpack's transactions were all in USD on
  2026-12-21. If a collective needs another currency, converting is its own decision.
- **Refunds and disputes** change "what came in". Count them as their own movements and do not
  net them silently.
- **Who cancelled.** The rule above matches the activity's `individual` against the order's
  `fromAccount` and `createdByAccount`. Compare ids only, never print them, and do not try to
  tell an admin from anyone else: a cancellation by someone other than the contributor goes to
  Unknown.
- **Docker and GitHub in the line's check.** The check runs in a sandbox with no Docker daemon,
  no network and no GitHub, so it cannot build the image or run a workflow. The entry point is
  tested in Python with a fake fetcher, and the Dockerfile and workflows are tested as files.
  The first green run of each workflow and the public URL are checked by the human, once.
- **A full fetch every day.** With no stored snapshot, each daily run fetches everything again:
  about 60 requests for webpack at 10 a minute, so roughly 7 minutes. Keep the job's timeout at
  30 minutes, and do not add a cache between runs unless a run comes near it.
- **Generalising to Stripe.** The sample stays Open Collective. A Stripe version is a later
  project, not a card in this one.

## No-gos

- Fake, sample or made-up data, or numbers typed in by hand.
- Any person's name, slug, avatar, email or logo, on the page or in the stored snapshot.
- Scraping the website, or using an account, token or private API.
- Writing back to Open Collective, contacting contributors, or sending reminders.
- Any hosting account other than GitHub, a paid service, Kubernetes or Compose, or a secret
  the owner has to create.
- More than one collective in the first version, and logins, charts of anything the figures
  do not hold, or a backend running all the time.

## Decision

**Go**, for one collective (webpack), told as where the money slips away, from a snapshot of the public API, built as a Docker image
on GitHub Actions and published daily to GitHub Pages. The open questions (how to tell a failed
charge from a chosen cancellation, the terms of use, and how to measure what slips away) are
settled above as rules the criteria check. Still for the human: whether to ask Open
Collective about the portfolio use before showing the page to a client, and, once, making the
GitHub repo public and setting its Pages source to GitHub Actions.
