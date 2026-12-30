# ScaleAhead AI on Cloudflare Pages

This is a release procedure. Only the local checks are safe to run without additional authorization. Obtain approval before publishing code, changing provider settings or DNS, dispatching a deployment, switching indexing or retiring the old site. Never paste credentials into chat, issues, source, logs or Vite variables.

## Build and review locally

Start at the repository root with Python 3.12, uv 0.11.26, Node 24 and Chrome. These builds regenerate the public synthetic B3 matrix from the bundled inputs. They do not run the formal studies. Public tests intercept submissions and block unexpected browser traffic. A regular preview has a working form, so leave **Send inquiry** alone.

```sh
uv sync --locked
npm --prefix frontend ci
export VITE_FORMSPREE_FORM_ID=mjyrzvlr
export SITE_CANONICAL_TARGET=github
SITE_TARGET=github npm --prefix frontend run test:public
uv run --offline python frontend/scripts/verify_public.py
SITE_TARGET=cloudflare npm --prefix frontend run test:public
uv run --offline python frontend/scripts/verify_public.py
SITE_TARGET=cloudflare npm --prefix frontend run preview:public -- --host 127.0.0.1 --port 4173 --strictPort
```

Open [the local preview](http://127.0.0.1:4173/). Stop with Control-C. Both targets overwrite `frontend/dist`. Always build and preview with the same target. For GitHub, use `SITE_TARGET=github` and [the project path](http://127.0.0.1:4173/AgentLoadLab/). To rehearse cutover, repeat with `SITE_CANONICAL_TARGET=cloudflare`. See [public website](PUBLIC_WEBSITE.md) for local development and fallback tests.

[Deployment settings](../frontend/deployment.ts) read process environment variables. Both selectors default to `github` when absent and reject other values outside this table. The workflows also treat an empty canonical repository variable as unset.

| Value | SITE_TARGET origin | Base | SITE_CANONICAL_TARGET URL |
| --- | --- | --- | --- |
| github | https://omiechoudhary.github.io | /AgentLoadLab/ | https://omiechoudhary.github.io/AgentLoadLab/ |
| cloudflare | https://scaleahead.ai | / | https://scaleahead.ai/ |

Canonical, Open Graph URL and sitemap select one page regardless of query or fragment. The social image belongs to the build origin. Scenario links use the current browser host and path. The secondary copy has a noindex directive. Crawling stays enabled so crawlers can see it. Only the root host controls robots.txt. The [Cloudflare headers file](https://developers.cloudflare.com/pages/configuration/headers/) also keeps the production pages.dev alias out of search after cutover.

## Prepare the release

1. After repository approval, publish the branch, review changes and merge into protected main. Review the changes and require passing Quality checks, especially for workflow changes. The existing **Pages** push workflow still publishes GitHub Pages. Verify [the current site](https://omiechoudhary.github.io/AgentLoadLab/) and leave its custom domain setting unchanged.
2. In GitHub **Settings → Secrets and variables → Actions → Variables**, confirm repository variable `VITE_FORMSPREE_FORM_ID` equals `mjyrzvlr`. Keep `SITE_CANONICAL_TARGET` unset or `github`. The Cloudflare job fails if the approved form ID is absent.
3. In **Actions → Cloudflare Pages → Run workflow**, select **main**, leave **Request production upload after review** unchecked and run. This credential-free path runs the reusable Quality workflow, installs locked dependencies, builds and tests the root site and saves `scaleahead-static` for three days. Inspect its index, metadata, assets and integrity log. Deploy must be skipped. No push or pull request triggers Cloudflare.
4. Under **Settings → Environments**, create `cloudflare-production`. Configure **Selected branches and tags** with the branch `main` only. Set **OmieChoudhary** as the required reviewer. Leave **Prevent self-review** disabled while there is only one maintainer. Disable administrator bypass and save. This lets the maintainer dispatch a run and manually authorize the production job in a separate step. Enable independent review once a second maintainer is available. If protection is unavailable, keep credentials out and use build-only. The workflow names the environment, but [review rules](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) must be configured in GitHub.

## Create the project and credentials

1. Confirm the correct Cloudflare account owns the active scaleahead.ai zone. Record existing DNS and redirects for rollback. **Keep the GitHub ownership verification TXT record intact throughout**, including after retirement. Preserve mail and unrelated records. Do not change nameservers.
2. Select [Pages Direct Upload](https://developers.cloudflare.com/pages/get-started/direct-upload/) by creating an empty project with Wrangler. From an operator terminal in an empty directory, authenticate interactively, confirm the account and run the following only after account authorization. This method sets the production branch explicitly. Avoid Connect to Git and dashboard drag-and-drop. Direct Upload projects cannot switch in place to Git integration.

   ```sh
   npx --yes wrangler@4.177.0 login
   npx --yes wrangler@4.177.0 whoami
   npx --yes wrangler@4.177.0 pages project create scaleahead-ai --production-branch=main
   ```

3. Open **Workers & Pages → scaleahead-ai**. Confirm production branch `main` and assigned host `scaleahead-ai.pages.dev`. If a different alias is assigned, update the host in the Vite headers rule and its test through review before proceeding. GitHub builds the site, so no Cloudflare build command or repository integration is needed.
4. Follow [Cloudflare's CI instructions](https://developers.cloudflare.com/pages/how-to/use-direct-upload-with-continuous-integration/). Open **API Tokens → Create Token → Custom token → Get started**. Name it for this deployment. Grant only **Account → Cloudflare Pages → Edit**. Under Account Resources include only the owning account. This permission covers Pages in that account. Grant no DNS or zone editing. Set an expiry and rotation reminder, review the summary and create. Transfer the token directly to the protected GitHub environment.
5. In the Cloudflare zone **Overview → API**, copy **Account ID**. Alternatively search for [Copy account ID](https://developers.cloudflare.com/fundamentals/account/find-account-and-zone-ids/) in the correct account. The zone ID is a different value.
6. In GitHub **Settings → Environments → cloudflare-production → Environment secrets → Add secret**, save `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` separately. Keep both scoped to this environment. Do not duplicate them at repository level. Rotate by replacing the environment token, verifying an approved release and revoking the old token.

## First approved upload

1. Obtain production approval even for the temporary host. Run **Actions → Cloudflare Pages → Run workflow** on main with the upload checkbox selected. This is a public production deployment. Review the main SHA, passing quality and browser jobs, canonical settings and artifact before **OmieChoudhary** manually selects **Review deployments → cloudflare-production → Approve and deploy**.
2. The deploy job downloads that run's tested files on a fresh runner, checks main is still at the selected commit and invokes Wrangler installed from the reviewed lockfile with lifecycle scripts disabled against `frontend/dist`. Only the upload step receives the Cloudflare secrets. If main advanced or the artifact expired, start a fresh run. Record the deployment ID, immutable URL, Git SHA and prior known-good release.
3. Open [the temporary address](https://scaleahead-ai.pages.dev/) and run the checks below before touching DNS. Expect GitHub canonical, HTML noindex and an X-Robots-Tag containing noindex. The social image URL targets the future apex. Check its file locally on the temporary host until DNS is active.

## Connect both domains and TLS

1. Review existing apex and www records for conflicts. Stop for explicit approval of any replacement. In **Workers & Pages → scaleahead-ai → Custom domains → Set up a custom domain**, enter `scaleahead.ai`, select Continue, review the proposed DNS record and activate. Repeat separately for `www.scaleahead.ai`. Use the [Pages domain association](https://developers.cloudflare.com/pages/configuration/custom-domains/) for each name before relying on DNS. Confirm proxied records to the assigned Pages hostname with apex flattening. Never point GitHub Pages at the same names.
2. Wait for both statuses to become Active. Under **SSL/TLS → Edge Certificates**, verify Universal SSL covers both names and HTTPS works without certificate warnings. If pending, inspect CAA and certificate validation status before changing any record. Check other zone hosts before enabling [Always Use HTTPS](https://developers.cloudflare.com/ssl/edge-certificates/additional-options/always-use-https/), which affects the entire zone. If other hosts require HTTP, scope an HTTP-to-HTTPS redirect to the apex instead.
3. Under **Rules → Redirect Rules → Create rule → Single Redirect**, use the [www redirect pattern](https://developers.cloudflare.com/rules/url-forwarding/examples/redirect-www-to-root/) scoped to this host. Match wildcard `http*://www.scaleahead.ai/*`, target `https://scaleahead.ai/${2}`, enable **Preserve query string**, and use 302 for testing. The second wildcard captures the path. Test both schemes and a scenario in a browser. After approval change to 301. Fragments stay in the browser. Check for loops and validate the TXT record against the pre-change snapshot.
4. In Formspree open the project and approved form, review domain restrictions, spam settings, notification configuration and quota. If restricted, retain `omiechoudhary.github.io` during overlap and allow `scaleahead.ai` before cutover. Check whether www is covered if it serves content directly. Avoid granting all pages.dev hosts. If the plan cannot allow overlapping domains, resolve routing before switching. Test only through the mocked suite. An actual delivery check requires separate permission.

## Verify each host and switch indexing

Run these read-only checks first with the temporary host, then with `base=https://scaleahead.ai`. Inspect status, content types and response bodies. A fallback HTML response with status 200 is a failed asset check.

```sh
base=https://scaleahead-ai.pages.dev
curl -fsSI "$base/"
curl -fsS "$base/" | grep -E 'canonical|robots|og:url|og:image'
curl -fsS "$base/robots.txt"
curl -fsS "$base/sitemap.xml"
for file in favicon.png favicon.svg apple-touch-icon.png social-preview.png scaleahead-ai.svg dashboard-scenario.png; do
  curl -fsSI "$base/$file"
done
curl -fsS "$base/AgentLoadLab-demo-captioned.mp4" | shasum -a 256
curl -fsS "$base/scaleahead-ai-brand-kit.zip" -o /tmp/scaleahead-kit.zip
unzip -t /tmp/scaleahead-kit.zip
curl -fsSIL 'https://www.scaleahead.ai/?topology=invoice-inference&agents=8&workers=3'
```

Run the last command only after domain activation. The MP4 digest must be `dbb7a549a4a6a2d51d6d7c9eb09d740e6827ee6e56d1d2e26f56e25cc0c7dfac`. In browser Network, copy the deployed hashed forecasts JSON URL and pipe its curl output through `shasum -a 256`. Expect `1581daf5180f4e883e5d2f04a4eebf14e2324a886b7ed28918dad940a35da282`. Confirm 16 ZIP entries, playback and seeking through 85 seconds, icons, social image, licenses, desktop/tablet/phone navigation, scenario copy and reload, and `/?inquiry=pilot#contact` without sending. Confirm three workflow families, seven topologies, 336 points, 333 numerical forecasts, three guarded results, four studies and the historical operational NO-GO.

Once apex HTTPS, redirects and assets pass and cutover is approved, pause other main releases. Set the GitHub repository variable `SITE_CANONICAL_TARGET` to `cloudflare`. This alone does not rebuild anything. Run and approve **Cloudflare Pages** first. Verify apex is indexable, has no noindex header, and canonical, Open Graph URL, sitemap and robots point to the apex. Verify pages.dev still sends noindex. Then run **Actions → Pages → Run workflow → main** to refresh GitHub with apex canonical and noindex. Verify existing project-path links still load and submit the apex sitemap to the search service only if authorized.

## Rollback and retirement

Keep GitHub live through acceptance. Before each change record the last working production deployment, DNS, redirect and canonical settings. For a broken release use **Workers & Pages → scaleahead-ai → Deployments → All deployments → … → Rollback to this deployment** on a [previous production deployment](https://developers.cloudflare.com/pages/configuration/rollbacks/). Preview deployments are ineligible. Repeat the host checks. On the first upload there is no previous version, so withhold domain attachment until verification passes.

A Pages rollback does not undo DNS, redirects, Formspree settings or repository variables. For a full reversal restore `SITE_CANONICAL_TARGET=github`, rebuild **Pages** from trusted main, verify GitHub indexing and restore the prior Cloudflare migration build or redeploy with approval. Restore affected routing from the snapshot under separate DNS authorization. Keep ownership TXT intact.

After stable operation and explicit retirement approval, keep the old address as a compatibility page linking to the apex or replace it with research documentation. Preserve query strings and hashes on scenario links. Review the Pages workflow change before merging so future main pushes cannot restore the commercial copy. If unpublishing instead, disable publishing first and use repository **Settings → Pages → Unpublish site**. This breaks old links. Keep repository history, package, studies and releases.

## Capacity and cost

The [Free plan](https://developers.cloudflare.com/pages/platform/limits/) allows 20,000 files and 25 MiB per asset. The integrity check enforces both on the uncompressed output. This site has no Functions. [Static asset requests](https://developers.cloudflare.com/pages/functions/pricing/) are free and unlimited. Estimated incremental Pages hosting is $0/month within these limits. Domain renewal, Formspree usage and any GitHub Actions costs are separate.
