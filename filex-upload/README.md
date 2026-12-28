# FileX Upload Worker

This folder contains an optional, separately deployed file-upload service for the [FileX repository](https://github.com/Madhur-Prakash/FileX/). It uses a Cloudflare Worker and an R2 bucket, plus a Python client for authenticated, resumable multipart uploads.

This service is independent of the FileX desktop app and CLI. Deploy it to your own Cloudflare account; the files uploaded with the client are stored in the R2 bucket configured for your Worker.

[Repository README](../README.md) · [Installation](../docs/INSTALLATION.md) · [Desktop app](../docs/DESKTOP_APP.md) · [CLI](../docs/CLI.md) · [Dependencies](../docs/DEPENDENCIES.md) · [Compression](../docs/COMPRESSION.md) · **Upload Worker** · [Security](../SECURITY.md) · [Changelog](../CHANGELOG.md) · [MIT License](../LICENSE.md)

## Table of Contents

- [Prerequisites](#prerequisites)
- [1. Clone the Repository](#1-clone-the-repository)
- [2. Install Dependencies](#2-install-dependencies)
- [3. Set Up Cloudflare and R2](#3-set-up-cloudflare-and-r2)
- [4. Configure the Worker](#4-configure-the-worker)
- [5. Configure the Upload Token](#5-configure-the-upload-token)
- [6. Run Locally](#6-run-locally)
- [7. Deploy to Cloudflare](#7-deploy-to-cloudflare)
- [8. Upload a File](#8-upload-a-file)
- [9. Update Your Worker](#9-update-your-worker)
- [10. View Logs](#10-view-logs)
- [11. Troubleshooting](#11-troubleshooting)
- [Security Guidelines](#security-guidelines)
- [Contributing](#contributing)
- [License](#license)

## Prerequisites

Before deploying the Worker, make sure you have:

- A [Cloudflare account](https://dash.cloudflare.com/sign-up).
- [Node.js](https://nodejs.org/) and npm, for Wrangler.
- Python 3 and pip, if you will use the included upload client.
- Git, if you will clone the repository.

## 1. Clone the Repository

Clone the repository:

```bash
git clone https://github.com/Madhur-Prakash/FileX.git
```

Navigate into the upload project directory:

```bash
cd FileX/filex-upload
```

## 2. Install Dependencies

Install the local Wrangler dependency from this folder:

```bash
npm install
```

Check the installed Wrangler version:

```bash
npx wrangler --version
```

## 3. Set Up Cloudflare and R2

1. Sign in to the [Cloudflare dashboard](https://dash.cloudflare.com/).
2. Authenticate Wrangler:

   ```bash
   npx wrangler login
   ```

A browser window opens; authorize Wrangler to use your account.

3. Verify the account:

   ```bash
   npx wrangler whoami
   ```

4. Create the R2 bucket expected by the checked-in Worker configuration. Skip this if it already exists in your account:

   ```bash
   npx wrangler r2 bucket create filex
   ```

The Worker config binds this bucket as `MY_BUCKET`. If you choose a different bucket name, update both the R2 binding in `wrangler.jsonc` and the bucket you create.

## 4. Configure the Worker

The Worker is configured by [`wrangler.jsonc`](wrangler.jsonc). It names the Worker `filex-upload`, uses `src/index.ts`, and binds the R2 bucket named `filex` as `MY_BUCKET`. Keep those values aligned with the resources in your Cloudflare account.

## 5. Configure the Upload Token

The Worker requires an upload authentication token.

Generate a secure random token using PowerShell:

```powershell
$bytes = New-Object byte[] 32
[System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
$UPLOAD_TOKEN = [Convert]::ToBase64String($bytes)
$UPLOAD_TOKEN
```

Keep the generated value private.

### Add the secret to Cloudflare

Run:

```bash
npx wrangler secret put UPLOAD_TOKEN --name filex-upload
```

When prompted, paste the generated token.

Cloudflare stores this secret and exposes it to the Worker as `env.UPLOAD_TOKEN`.

**Never commit the actual token to GitHub.**

The upload client also needs this token locally; configure that after deploying the Worker in [Upload a File](#8-upload-a-file).

## 6. Run Locally

Start the local development server:

```bash
npx wrangler dev
```

Wrangler will start a local development environment.

Open the local URL displayed in your terminal to test FileX.

For local Worker development, create a `.dev.vars` file in `filex-upload`:

Example:

```env
UPLOAD_TOKEN=your_local_development_token
```

Use your own local test token and do not commit `.dev.vars`. This file is for Wrangler's local Worker process; the Python client's `.env` file is configured separately.

## 7. Deploy to Cloudflare

Once the bucket and secret are configured, deploy the Worker:

```bash
npx wrangler deploy
```

Wrangler will:

1. Build the Worker if required by your configuration.
2. Upload the latest Worker code.
3. Deploy it to your Cloudflare account.
4. Display the deployed Worker URL.

Wrangler prints the deployed Worker URL. Save it for the upload client.

## 8. Upload a File

The included [`scripts/upload.py`](scripts/upload.py) client sends files to your deployed Worker. From the `filex-upload` directory, install its Python dependencies:

```powershell
python -m pip install requests python-dotenv
```

Copy `.env.example` to `.env`, then set the same token configured in Cloudflare and the deployed Worker URL:

```powershell
Copy-Item .env.example .env
```

Edit `.env` to set:

```env
UPLOAD_TOKEN=your_upload_token
CLOUDFLARE_WORKER_URL=https://your-worker.your-account.workers.dev
```

Keep `.env` private; it is ignored by Git. Run an upload:

```powershell
python scripts/upload.py "C:\path\to\file.zip"
```

The client uploads in 50 MiB parts, saves resumable progress in `.upload-state`, and can continue after an interruption. Use `--restart` to abandon the locally tracked upload and start it again, or `--abort` to abort a tracked incomplete multipart upload:

```powershell
python scripts/upload.py "C:\path\to\file.zip" --restart
python scripts/upload.py "C:\path\to\file.zip" --abort
```

The client checks for an existing object with the same filename and size before starting a new upload and avoids replacing it by default. The Worker implements authenticated upload and upload-status actions; it does not provide a file-download route.

## 9. Update Your Worker

Whenever you modify the source code, deploy the updated version using:

```bash
npx wrangler deploy
```

You do not need to create another Worker.

### Update an existing secret

If you want to change your upload token:

```bash
npx wrangler secret put UPLOAD_TOKEN --name filex-upload
```

Paste the new token when prompted.

Cloudflare will update the secret for your Worker.

## 10. View Logs

To monitor your deployed Worker:

```bash
npx wrangler tail filex-upload
```

This allows you to inspect runtime logs and troubleshoot errors.

To list deployments:

```bash
npx wrangler deployments list
```

To check your Cloudflare account:

```bash
npx wrangler whoami
```

## 11. Troubleshooting

### Error: This Worker does not exist on your account

Possible causes:

- You are logged into the wrong Cloudflare account.
- The Worker has not been deployed yet.
- The Worker name does not match your configuration.

Solutions:

```bash
npx wrangler whoami
```

Check your Worker configuration and verify its name.

Deploy the Worker if it does not exist:

```bash
npx wrangler deploy
```

Then configure the secret again:

```bash
npx wrangler secret put UPLOAD_TOKEN --name filex-upload
```

### Error: Authentication failed

Authenticate again:

```bash
npx wrangler login
```

### Error: Missing environment variable

Make sure the required secret has been configured:

```bash
npx wrangler secret put UPLOAD_TOKEN --name filex-upload
```

Also verify that your Worker reads the secret using the correct environment binding.

## Security Guidelines

Follow these guidelines when developing or deploying the Worker.

**Never commit or expose:**

- `.env` files.
- `.dev.vars` files.
- `.upload-state/` files, which can contain local paths and upload-session metadata.
- Cloudflare API tokens.
- Actual upload authentication tokens.
- Private keys or credentials.
- Other private configuration files.

Add the following entries to `.gitignore`:

```gitignore
# Environment secrets
.env
.env.*
!.env.example

.dev.vars
.dev.vars.*
.upload-state/

# Dependencies
node_modules/

# Build output
dist/

# Wrangler local state
.wrangler/

# Logs
*.log
```

Do not expose `UPLOAD_TOKEN` in frontend JavaScript, public API responses, or client-side configuration.

Cloudflare Worker secrets should remain server-side.

If you accidentally commit a secret, revoke or rotate it immediately. Deleting the file in a later commit does not remove it from Git history.

---

## Quick Reference

| Task | Command |
|---|---|
| Clone the repository | `git clone https://github.com/Madhur-Prakash/FileX.git` |
| Change to the upload project | `cd FileX/filex-upload` |
| Install dependencies | `npm install` |
| Login to Cloudflare | `npx wrangler login` |
| Check account | `npx wrangler whoami` |
| Create the R2 bucket | `npx wrangler r2 bucket create filex` |
| Start local server | `npx wrangler dev` |
| Deploy Worker | `npx wrangler deploy` |
| Add/update secret | `npx wrangler secret put UPLOAD_TOKEN --name filex-upload` |
| View logs | `npx wrangler tail filex-upload` |
| List deployments | `npx wrangler deployments list` |
| Upload a file | `python scripts/upload.py "path\to\file"` |

## Contributing

Contributions, bug reports, and suggestions are welcome.

Please ensure that no credentials, secrets, or private configuration files are included in pull requests.

## License

This project is distributed under the repository's [MIT License](../LICENSE.md).

---

[Repository README](../README.md) · [Installation](../docs/INSTALLATION.md) · [Dependencies](../docs/DEPENDENCIES.md) · [Desktop app](../docs/DESKTOP_APP.md) · [CLI](../docs/CLI.md) · [Compression](../docs/COMPRESSION.md) · **Upload Worker** · [Security](../SECURITY.md) · [Changelog](../CHANGELOG.md) · [MIT License](../LICENSE.md)
