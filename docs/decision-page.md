# Decision page: Open Collective money page

## Problem

The person who handles an Open Collective project's money cannot see four figures in one place:
how much was promised, how much came in, how much went to fees, and which recurring
contributions stopped being charged. Each figure means adding up hundreds of transactions by
hand, and nothing on the platform tells a failed charge apart from a contributor who chose to
leave. The page is also the owner's portfolio sample for Upwork clients who take payments
through Stripe, so it has to show a method that carries over to a Stripe account.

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
- **Currencies.** Transactions can be in several currencies. Show the collective's own currency
  and the API's converted amounts; do not build our own exchange rates.
- **Refunds and disputes** change "what came in". Count them as their own movements and do not
  net them silently.
- **Who cancelled.** The rule above matches the activity's `individual` against the order's
  `fromAccount` and `createdByAccount`. Compare ids only, never print them, and do not try to
  tell an admin from anyone else: a cancellation by someone other than the contributor goes to
  Unknown.
- **Generalising to Stripe.** The sample stays Open Collective. A Stripe version is a later
  project, not a card in this one.

## No-gos

- Fake, sample or made-up data, or numbers typed in by hand.
- Any person's name, slug, avatar, email or logo, on the page or in the stored snapshot.
- Scraping the website, or using an account, token or private API.
- Writing back to Open Collective, contacting contributors, or sending reminders.
- More than one collective in the first version, and logins, dashboards, charts beyond what a
  figure needs, or a backend running all the time.

## Decision

**Go**, for one collective (webpack), from a snapshot of the public API. The two open questions
are settled above as rules the criteria check. Still for the human: whether to ask Open
Collective about the portfolio use before showing the page to a client.
