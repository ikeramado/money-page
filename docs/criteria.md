# Criteria: Open Collective money page

Goals: for one Open Collective project, one page shows how much was promised, how much came in,
how much went to fees, and which recurring contributions stopped being charged. It splits those
into failed charges and chosen cancellations. Every figure opens the movements that prove it.
Everything comes from real data of the public API. It is built as a Docker image on GitHub
Actions and published daily to GitHub Pages.

Non-goals: a multi-collective dashboard, a server running all the time, a hosting account other
than GitHub, a Stripe integration, anything that writes to Open
Collective or contacts people, a live backend, or a place where anyone's name appears.

The repo is empty (greenfield), so there is no baseline to keep. The tests named below are
written by the cards that build each part. Where the table says "test", the plan names the file.

| # | Criterion | Checked by |
|---|---|---|
| C1 | Every figure on the page comes from a snapshot fetched from `api.opencollective.com/graphql/v2`, and the snapshot records the query, the collective and the time it was fetched. | Test: build the page from a recorded snapshot and assert each figure is computed from it. Assert the snapshot header. |
| C2 | "Came in" equals the sum of the collective's CREDIT contribution transactions in the period, and opening it lists exactly those transactions. | Test on a recorded snapshot: the figure equals the sum of the rows its link lists. |
| C3 | "Fees" equals the sum of `PAYMENT_PROCESSOR_FEE` and `HOST_FEE` transactions, each joined to its contribution by `group`, and opening it lists each fee beside its contribution. | Test: every listed fee has a contribution with the same `group`, and the sum matches. |
| C4 | "Promised" follows the one definition written on the page, and opening it lists the orders it adds up. | Test: the figure equals the sum of the listed orders under that definition. |
| C5 | Every recurring order that stopped (ERROR, PAUSED, EXPIRED, REJECTED, DISPUTED or CANCELLED) is in exactly one class: charge failed, cancelled by choice, paused or unknown. The class follows the rules on the decision page, in their order. | Test with recorded orders covering each rule, including an empty history and a cancellation whose `individual` is not the contributor, which both go to unknown. The class counts add up to the stopped total. |
| C6 | Each stopped recurring order on the page shows the activities that put it in its class. | Test: each row's listed activities are the ones the rule used. |
| C7 | No person's name, slug, avatar, email or logo appears in the page or the stored snapshot. Only ids used for joins are kept, and they are never displayed. | Test: the fetch queries ask for no name fields. A scan of the built page and the snapshot for the recorded accounts' names and slugs finds none. |
| C8 | The fetcher stays under the rate limit the API sends. When `x-ratelimit-remaining` is 0 it waits until `x-ratelimit-reset`, never more than 70 seconds. It retries an empty or non-JSON response at most 5 times per request, waiting until the reset between tries. After the fifth failure it stops with an error naming the query and the page, writes no partial snapshot, and leaves the previous snapshot as it was. A full fetch of webpack finishes without an error. | Test with a fake server that sends the headers: one that recovers on the third try, and one that never recovers, which ends in the error with the old snapshot unchanged. One manual run against the real API, with its log line. |
| C9 | Every figure links to its source on opencollective.com, and the page names Open Collective as the source and the date of the snapshot. | Test on the built page. |
| C10 | `docker build .` on a fresh clone builds the image with no other step. The image holds Python 3.12 and the project's code only, runs as a non-root user, and contains no secret and no snapshot. | Test: the Dockerfile's base image, `USER` line and `COPY` lines. The first green run of the build workflow (C11). |
| C11 | On each push to main, a workflow builds the image, runs the tests inside it, and pushes it to `ghcr.io` tagged with the commit and `latest`. It uses only `GITHUB_TOKEN`. | Test on the workflow file: its trigger, the test step before the push, the two tags, and no secret other than `GITHUB_TOKEN`. The human links the first green run. |
| C12 | A second workflow runs once a day and by hand (`schedule` and `workflow_dispatch`). It runs the published image, which writes the built page to a mounted folder, and publishes that folder to GitHub Pages. The public URL shows the page with the snapshot's date. | Test: the image's entry point, given a recorded snapshot and an output folder, writes `index.html` there with the date. Test on the workflow file: both triggers, the run step before the Pages deploy, a timeout of 30 minutes. The human opens the public URL after the first run. |
| C13 | When the fetch fails (C8), the entry point exits non-zero and writes nothing to the output folder, so the daily job stops before it publishes and the page online stays as it was. | Test with a fake fetcher that fails: the exit code, and the output folder left empty. Test on the workflow file: the deploy step runs only when the run step succeeded. |
| C14 | The README says how to run the same image anywhere: `docker run` with a mounted output folder, and how to serve that folder. | Test on the README's section on running the image: the `docker run` line and the mounted folder. |
