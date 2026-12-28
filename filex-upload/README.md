# FileX

FileX is a file upload project powered by Cloudflare Workers.

This guide explains how to configure, run, and deploy FileX using your own Cloudflare account.

## Table of Contents

- [Prerequisites](#prerequisites)
- [1. Clone the Repository](#1-clone-the-repository)
- [2. Install Dependencies](#2-install-dependencies)
- [3. Create a Cloudflare Account](#3-create-a-cloudflare-account)
- [4. Configure Wrangler](#4-configure-wrangler)
- [5. Configure Environment Secrets](#5-configure-environment-secrets)
- [6. Run Locally](#6-run-locally)
- [7. Deploy to Cloudflare](#7-deploy-to-cloudflare)
- [8. Update Your Worker](#8-update-your-worker)
- [9. View Logs](#9-view-logs)
- [10. Troubleshooting](#10-troubleshooting)
- [Security Guidelines](#security-guidelines)

## Prerequisites

Before deploying FileX, make sure you have:

- A [Cloudflare account](https://dash.cloudflare.com/sign-up).
- [Node.js](https://nodejs.org/) installed.
- npm (included with Node.js).
- A Git installation (optional, for cloning the repository).

## 1. Clone the Repository

Clone the repository:

```bash
git clone https://github.com/YOUR_USERNAME/FileX.git
```

Navigate into the project directory:

```bash
cd FileX
```

## 2. Install Dependencies

Install the project dependencies:

```bash
npm install
```

If the project uses Wrangler as a local dependency, it will be installed automatically from `package.json`.

Otherwise, you can use Wrangler through `npx`.

Check the Wrangler installation:

```bash
npx wrangler --version
```

## 3. Create a Cloudflare Account

1. Visit https://dash.cloudflare.com/
2. Create an account or log in.
3. Open the Workers & Pages section.
4. Make sure your account is ready to deploy Workers.

Authenticate Wrangler with Cloudflare:

```bash
npx wrangler login
```

A browser window will open. Authorize Wrangler to access your Cloudflare account.

Verify authentication:

```bash
npx wrangler whoami
```

## 4. Configure Wrangler

Locate your Worker configuration file:

- `wrangler.toml`, or
- `wrangler.jsonc`, or
- `wrangler.json`.

Make sure the Worker name matches the name you intend to deploy.

Example `wrangler.toml`:

```toml
name = "filex-upload"
main = "src/index.js"
compatibility_date = "2026-12-28"
```

**Important:** This is an example configuration. Keep the actual entry point, compatibility settings, and any existing Cloudflare bindings required by the project.

The Worker name (`filex-upload`) is used when configuring secrets and identifying deployments.

## 5. Configure Environment Secrets

FileX requires an upload authentication token.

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

Cloudflare securely stores the secret and makes it available to your Worker through its environment bindings.

**Never commit the actual token to GitHub.**

If your application uses other secrets, configure them in the same way.

## 6. Run Locally

Start the local development server:

```bash
npx wrangler dev
```

Wrangler will start a local development environment.

Open the local URL displayed in your terminal to test FileX.

For local development, secrets can be configured using a `.dev.vars` file if required by your Worker.

Example:

```env
UPLOAD_TOKEN=your_local_development_token
```

Do not commit `.dev.vars` to GitHub.

## 7. Deploy to Cloudflare

Once everything is configured, deploy FileX:

```bash
npx wrangler deploy
```

Wrangler will:

1. Build the Worker if required by your configuration.
2. Upload the latest Worker code.
3. Deploy it to your Cloudflare account.
4. Display the deployed Worker URL.

Your application will be available at the URL provided by Cloudflare.

## 8. Update Your Worker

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

## 9. View Logs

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

## 10. Troubleshooting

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

If you are hosting this project publicly on GitHub, follow these guidelines.

**Never upload:**

- `.env` files.
- `.dev.vars` files.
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
| Install dependencies | `npm install` |
| Login to Cloudflare | `npx wrangler login` |
| Check account | `npx wrangler whoami` |
| Start local server | `npx wrangler dev` |
| Deploy Worker | `npx wrangler deploy` |
| Add/update secret | `npx wrangler secret put UPLOAD_TOKEN --name filex-upload` |
| View logs | `npx wrangler tail filex-upload` |
| List deployments | `npx wrangler deployments list` |

## Contributing

Contributions, bug reports, and suggestions are welcome.

Please ensure that no credentials, secrets, or private configuration files are included in pull requests.

## License

Add your preferred open-source license here.