# Create a private Cloudflare R2 test bucket

Use this guide for the Phase 01 storage check only. Suggested name **cykord-media-phase01-test**. No bucket, subscription or token was created by the local setup. Never upload client data, RAW media or project files here.

## 1. Check the account and billing

1. Sign in to the [Cloudflare dashboard](https://dash.cloudflare.com/) and choose the intended test account. In **Storage & databases → R2 → Overview**, check whether R2 is active.
2. If asked to subscribe, review the terms and checkout before accepting. Stop if you have no authority to enable billing. Cloudflare requires an [R2 subscription](https://developers.cloudflare.com/r2/get-started/). Usage above the included monthly allowance can incur charges.
3. Choose **Standard** storage for this test. As checked on December 30, 2026, the [pricing page](https://developers.cloudflare.com/r2/pricing/) lists monthly allowances of 10 GB-month, one million Class A requests and ten million Class B requests for Standard. Review existing usage in that account. A new bucket does not guarantee a free test.

## 2. Create and verify the bucket

1. From R2 Overview, select **Create bucket**. Enter `cykord-media-phase01-test`. If that name is in use, choose another unique lowercase name and substitute it in both the settings file and command below. Do not reuse a bucket with existing objects. See [bucket naming rules](https://developers.cloudflare.com/r2/buckets/create-buckets/).
2. Use automatic location and the default, unrestricted jurisdiction for this synthetic check. Select Standard and create the bucket. If policy requires a specific jurisdiction, stop here. The current adapter uses the default S3 endpoint. Cloudflare specifies [different endpoints for jurisdiction-restricted buckets](https://developers.cloudflare.com/r2/api/tokens/).
3. Open the new bucket and confirm it is empty. In **Settings**, leave the public development URL disabled and attach no custom domains. Do not add a Worker route or public gateway. These [public access options](https://developers.cloudflare.com/r2/buckets/public-buckets/) are independent. No DNS, browser CORS or website configuration is needed.
4. Return to R2 Overview and locate **Account ID** under account details. Use the 32-character account identifier, not a zone ID, bucket URL or S3 endpoint.

## 3. Create a restricted credential

1. In R2 Overview, go to **Account Details → API Tokens → Manage**. For this temporary personal test choose **Create User API token** and name it `cykord-phase01-probe`.
2. Choose **Object Read & Write**. Select access to specific buckets and select **only** the new test bucket. Avoid admin access and all-buckets access. Choose a short expiry covering your test session if offered. Review the scope before creating the token.
3. Record the **Access Key ID** and **Secret Access Key** immediately in a secure location. Cloudflare displays the secret only at creation. Do not use the general API token value in either field. See [R2 authentication](https://developers.cloudflare.com/r2/api/tokens/).

## 4. Configure this Mac

From the repository root open **.env.r2-test** in VS Code. The private file already exists on this Mac. On another Mac, the following command creates it only if absent.

```sh
(umask 077 && set -C && cat .env.r2-test.example > .env.r2-test)
```

Fill in the four fields using plain values after each equals sign. Omit quotes and spaces. Leave the tracked example blank apart from its suggested bucket name.

| Local field | Value |
|---|---|
| R2_TEST_ACCOUNT_ID | Cloudflare account identifier |
| R2_TEST_BUCKET | Exact new bucket name |
| R2_TEST_ACCESS_KEY_ID | Access Key ID from the scoped token |
| R2_TEST_SECRET_ACCESS_KEY | Secret Access Key from the same token |

Save the file. Keep credentials out of .env, desktop settings, screenshots and chat. Verify permissions and Git exclusion without displaying values.

```sh
chmod 600 .env.r2-test
git check-ignore .env.r2-test
```

The second command must print `.env.r2-test`. If it does not, resolve the Git exclusion before proceeding.

## 5. Verify and clean up

The following is a **live cloud operation**. It writes a small synthetic object and deletes only the object created by this run. Confirm the bucket name independently before running. To have Codex run it, authorize the live test by bucket name after saving the local file. Never send the keys.

```sh
APP_ENV=test .venv-web/bin/python apps/web/check_storage.py \
  --settings .env.r2-test \
  --confirm-test-bucket cykord-media-phase01-test
```

Allow at least seven seconds for expiry. Expected output is `Private upload, signed retrieval, expiration and cleanup passed.` Check the bucket's Objects view to confirm it is empty. The test checks only S3 access. Review public access settings independently.

- **Configuration failure** — Check the exact bucket name, four nonempty fields, private file permissions and account ID.
- **Access or signature failure** — Check token scope, expiry, account, system time and jurisdiction. Do not make the bucket public or grant admin access.
- **Interrupted check** — Inspect the isolated bucket for a synthetic 256-byte object under projects. Follow the [cleanup procedure](RECOVERY.md#private-r2-verification). Avoid bulk deletion.
- **After testing** — Revoke the temporary token in R2 token management, clear its local key values and retain only sanitized results. If retiring the test bucket, verify its identity and emptiness before [deleting it](https://developers.cloudflare.com/r2/buckets/delete-buckets/). Review billing separately. Deleting the bucket is not a subscription cancellation procedure.

Never reuse the write-capable probe token as the application download signer.
