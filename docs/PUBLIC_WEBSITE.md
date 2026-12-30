# Static playground

The public site lets visitors compare conditional forecasts from synthetic workflows. Python runs at build time. Browser controls select published points locally. The [full dashboard](DASHBOARD.md) remains available for custom runs.

## Run from source

Use Python 3.12, uv and Node.js 24. From the checkout root, install the locked dependencies once.

```sh
uv sync --locked
cd frontend
npm ci
```

Run the following commands from `frontend/`.

| Command | Purpose |
| --- | --- |
| `npm run dev:public` | Generate data and start [the development site](http://127.0.0.1:5173/AgentLoadLab/) |
| `npm run generate:public` | Regenerate the data and copy media and notices only |
| `npm run build:public` | Regenerate, type-check and build the static site |
| `npm run preview:public` | Serve the build at [the preview URL](http://127.0.0.1:4173/AgentLoadLab/) |
| `npm run test:public` | Rebuild and test the production site in Chrome on port 4180 |

Use the URL printed by Vite if a port is occupied. Stop a server with Control-C. For Playwright-managed Chromium, run `npm exec -- playwright install chromium` once and use `AGENTLOADLAB_BROWSER=default npm run test:public`.

## Data and hosting

[The generator](../examples/build_public_forecasts.py) uses the existing dashboard forecast function with controlled B3 replay, 25 simulated calibration workflows, declared timing and seed 9017. It checks each baseline against the bundled catalog and prints the result counts and data SHA-256. The build includes a separate projection of the published studies.

Each topology varies one service at 1, 2, 3, 4, 6 or 8 workers across 2, 4, 6, 8, 12, 16, 24 and 32 concurrent agents. Other declarations stay fixed. A guard can withhold a forecast even at a selectable point. The chart leaves gaps and the table shows a dash. Connecting lines supply no additional estimates. The playground’s illustrative 180 ms objective is independent of the registered 250 ms invoice follow-up threshold.

The [provider](../frontend/src/site/provider.ts) loads a versioned matrix and validates scenario links such as `/AgentLoadLab/?topology=invoice-inference&agents=8&workers=3#playground`. Hash links need no server routing rules. The captioned video loads on demand.

Publish only `frontend/dist/`. GitHub Pages at `/AgentLoadLab/` is the default. See [Cloudflare deployment](CLOUDFLARE_DEPLOYMENT.md) for root hosting, indexing and cutover. Both that directory and `frontend/site/generated/` are disposable build outputs. These commands do not deploy anything.

## Customer and research inquiries

The Vite root is `frontend/site/`. Set the following public value in its ignored `.env.local`, preserving any other settings. See [the example](../frontend/site/.env.example). Restart the development server or rebuild with `npm run build:public` and run `npm run preview:public`.

```dotenv
VITE_FORMSPREE_FORM_ID=mjyrzvlr
```

For Pages, use **Settings → Secrets and variables → Actions → Variables → New repository variable**. Set the same name and value before the next authorized build. The workflow passes it to Vite at build time. Never put credentials or a destination mailbox in a Vite variable. If the ID is missing or differs from the [approved ID](../frontend/src/site/inquiry.ts), the site shows Om’s GitHub profile and disables online inquiries. Changing the destination requires reviewing the approved ID in source too.

Open [Contact](http://127.0.0.1:4173/AgentLoadLab/#contact) or [a pilot inquiry](http://127.0.0.1:4173/AgentLoadLab/?inquiry=pilot#contact). Relative links also work with a root Vite base (`SITE_TARGET=cloudflare`). Topic links accept `capacity`, `regression`, `infrastructure`, `pilot`, `research`, `media`, `speaking`, `investment`, `open-source` and `other`. Scenario settings survive contact navigation. Never put form contents in a link.

### Submission and privacy

The form sends a [Formspree AJAX request](https://help.formspree.io/articles/building-your-form/submit-forms-with-javascript-ajax/) with native fetch, FormData and an application/json Accept header. The [email field](https://help.formspree.io/articles/building-your-form/email-reply-to-address) supplies Reply-To. Formspree documents the [subject field](https://help.formspree.io/articles/building-your-form/email-subject-line/) on all plans. A fixed topic supplies both the subject and the structured inquiry field. The public endpoint can still receive direct requests outside the site.

The page uses the [standard honeypot](https://help.formspree.io/articles/building-your-form/honeypot-spam-filtering), length checks and a single pending request. It does not persist or log entries. [Formspree processes submissions](https://formspree.io/legal/privacy-policy/) so Om can respond. Avoid sensitive information. A timeout after 15 seconds leaves delivery uncertain. The site keeps the fields on failure while the form is open and never retries automatically. Check the provider dashboard before resending an ambiguous request. [Rate limits](https://help.formspree.io/articles/form-and-project-settings/system-limits) and account allowances apply.

### Verification

Run `CONTACT_REVIEW=1 npm run test:public` from frontend with the approved ID to exercise the form and capture six states per viewport in ignored `runs/contact-review/`. Public browser tests intercept submissions and block unexpected network calls. Use `VITE_FORMSPREE_FORM_ID='' npm run test:public` to check the fallback, then rebuild with the approved ID.

Only for a separately authorized live check, open the pilot link, use a controlled reply address and a synthetic message, and press **Send inquiry** once. Check acceptance on the page, then separately verify the submission in Formspree and the notification subject and Reply-To in the recipient inbox. Provider acceptance alone cannot confirm inbox delivery.

The canonical page and sitemap cover the selected canonical URL. Hash destinations and forecast parameters share that canonical URL. A project subdirectory cannot set the host’s root robots.txt.
