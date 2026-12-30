# Security Setup Guide - KaliGPT & Desktop Defender

## Overview

This guide provides instructions for securely configuring the KaliGPT backend and Desktop Defender applications after the security audit fixes have been applied.

## Critical Security Changes

### 1. Backend Admin Password (KaliGPT)

**What Changed:**
- The hardcoded default admin password `"Admin@123"` has been removed
- A cryptographically secure random password is now generated on first startup
- The password is displayed **only once** in the console and logs

**Setup Instructions:**

1. **Start the backend server:**
   ```bash
   cd backend
   python main.py
   ```

2. **Look for the password in the console output:**
   ```
   ======================================================================
   DEFAULT ADMIN USER CREATED - SECURE THIS IMMEDIATELY
   ======================================================================
   Username: admin
   Password: xK9#mP2$vL5@nQ8!
   ======================================================================
   ⚠️  ACTION REQUIRED: Change this password after first login!
   ⚠️  This password will NOT be shown again!
   ======================================================================
   ```

3. **Save the password securely** (password manager, encrypted file, etc.)

4. **Login and change the password immediately:**
   - Use the `/api/login` endpoint or web interface
   - Login with username `admin` and the generated password
   - Navigate to user settings
   - Change to a strong, unique password

5. **If you lose the password:**
   - Restart the backend with `RESET_ADMIN=true` environment variable
   - This will regenerate a new admin password
   - **Warning:** This will reset any admin user data

### 2. Owner Passwordless Access via GitHub App (KaliGPT)

The owner/admin account (`sashasmith-syber` by default) signs in **without a password**. The
backend uses GitHub App user authorization (OAuth device flow) and only issues an owner session
after GitHub confirms the approving account is the configured owner **and** that the GitHub App
authorization grants access to the protected repository.

**Setup:**

1. **Create a GitHub App** (GitHub → Settings → Developer settings → GitHub Apps → New GitHub App):
   - Homepage URL: your KaliGPT URL (any valid URL works for device flow)
   - Webhook: uncheck **Active**
   - Optional features: enable **Device flow**
   - Repository permissions: **Metadata: Read-only** (required to verify repository access)
2. **Install the App** on the protected repository (`sashasmith-syber/kali-gpt`).
3. **Copy the App's Client ID** (public identifier — no client secret is needed or stored) and set
   it on the **backend**:
   ```bash
   GITHUB_APP_CLIENT_ID=<your GitHub App Client ID>
   GITHUB_OWNER_USERNAME=sashasmith-syber     # optional, this is the default
   GITHUB_OWNER_REPO=sashasmith-syber/kali-gpt # optional, this is the default
   ```
4. **Start the backend** (or restart it) and click **Sign In → Continue with GitHub** in the UI.
   Approve the one-time code on GitHub as `@sashasmith-syber`. The header then shows the username
   with an **OWNER** badge.

**How it is enforced:**

- The device code never reaches the browser; clients only receive an opaque flow id and the
  human-readable one-time code. Each flow id is single-use and expires with GitHub's window.
- Sessions are only issued when `GET /user` returns the configured owner login and
  `GET /repos/{GITHUB_OWNER_REPO}` succeeds for that GitHub App token. Any other GitHub account
  is rejected with a 403.
- Owner accounts are created without a password hash and are refused by `/api/auth/login`, so the
  owner role can never be obtained through password authentication. The owner username is also
  reserved in the user store.
- The owner role is accepted anywhere an admin role is required (`ADMIN_ROLES = {"admin", "owner"}`).
- If `GITHUB_APP_CLIENT_ID` is not set, the owner flow fails closed with HTTP 503 and a setup hint.
- Set a real `SECRET_KEY` (32+ chars) on the backend in production; otherwise an ephemeral key is
  generated per process and sessions end when the backend restarts.

### 3. Desktop Defender Agent Token

**What Changed:**
- The hardcoded default token `"change-me-local-token"` has been removed
- A cryptographically secure random token is now generated on first startup
- The token is saved to `~/.desktop-defender-agent-token` with restricted permissions (600)

**Setup Instructions:**

1. **Start the Desktop Defender agent:**
   ```bash
   cd desktop-defender/agent
   python main.py
   ```

2. **Look for the token in the console output:**
   ```
   ======================================================================
   DESKTOP DEFENDER AGENT TOKEN GENERATED - SECURE THIS IMMEDIATELY
   ======================================================================
   Token: dd_a1B2c3D4e5F6g7H8i9J0...
   Token file: ~/.desktop-defender-agent-token
   ======================================================================
   ⚠️  ACTION REQUIRED: Save this token in your environment or client configuration!
   ⚠️  This token will NOT be shown again!
   ======================================================================
   ```

3. **Configure the token in the Desktop Defender Electron app:**
   - Open the Desktop Defender application
   - You will see a security warning if the token is not configured
   - Enter the token in the "Agent Token" field
   - Click "Save Config"
   - The warning should disappear

4. **Alternative: Set via environment variable:**
   ```bash
   export DESKTOP_DEFENDER_AGENT_TOKEN="dd_a1B2c3D4e5F6g7H8i9J0..."
   ```

5. **If you lose the token:**
   - Check the token file: `cat ~/.desktop-defender-agent-token`
   - If the file is lost, delete it and restart the agent to generate a new one
   - **Warning:** You will need to reconfigure all clients with the new token

## Security Best Practices

### Password Requirements

The backend enforces strong password policies:
- Minimum 8 characters
- At least one uppercase letter
- At least one lowercase letter
- At least one digit

**Recommended:** Use passwords with:
- 16+ characters
- Mix of uppercase, lowercase, numbers, and special characters
- No dictionary words or personal information
- Unique to this application

### Token Security

- Tokens are 32+ character cryptographically secure random strings
- Store tokens in environment variables or secure credential stores
- Never commit tokens to version control
- Rotate tokens periodically (every 90 days recommended)
- Use different tokens for different environments (dev, staging, prod)

### Network Security

- The backend runs on `0.0.0.0:8000` by default
- **Production:** Use a reverse proxy (nginx, Apache) with TLS/SSL
- **Production:** Restrict access using firewall rules
- **Production:** Use VPN or private network for agent communication
- Never expose the backend directly to the internet without TLS

### CORS Configuration

The backend has CORS configured with restricted origins:
- Default: `http://localhost:3000,http://localhost:5173`
- **Production:** Update `ALLOWED_ORIGINS` environment variable to only allow your frontend domain

### Rate Limiting

Rate limiting is enabled to prevent abuse:
- Authentication endpoints: 5 requests/minute
- Command execution: 10 requests/minute
- Chat endpoints: 30 requests/minute

## Environment Variables

### Backend (`.env` file)

```bash
# Required
SECRET_KEY=<generate with: python -c "import secrets; print(secrets.token_urlsafe(32))">
ALLOWED_ORIGINS=https://yourdomain.com,https://admin.yourdomain.com

# Owner passwordless sign-in (GitHub App with Device Flow enabled, installed on GITHUB_OWNER_REPO)
GITHUB_APP_CLIENT_ID=<GitHub App Client ID — public, no client secret needed>
GITHUB_OWNER_USERNAME=sashasmith-syber
GITHUB_OWNER_REPO=sashasmith-syber/kali-gpt

# Optional
LOG_LEVEL=INFO
LOG_FILE=kaligpt.log
MAX_COMMAND_TIMEOUT=300
LLM_PROVIDER=ollama
OLLAMA_HOST=http://localhost:11434
```

### Desktop Defender Agent

```bash
# Optional - if not set, token is read from ~/.desktop-defender-agent-token
DESKTOP_DEFENDER_AGENT_TOKEN=dd_your_token_here
```

## Security Checklist

- [ ] Backend admin password changed from default
- [ ] GitHub App created with Device Flow enabled, installed on the owner repository, and `GITHUB_APP_CLIENT_ID` set on the backend
- [ ] Desktop Defender agent token configured in Electron app
- [ ] Environment variables set for production
- [ ] TLS/SSL configured for production
- [ ] Firewall rules configured
- [ ] CORS origins restricted to known domains
- [ ] Rate limiting verified working
- [ ] Audit logging enabled
- [ ] Regular security audits scheduled

## Troubleshooting

### "Invalid agent token" error
- Verify the token is correctly entered in the Desktop Defender app
- Check that the agent is running and accessible
- Verify the token file exists: `cat ~/.desktop-defender-agent-token`

### "Could not validate credentials" error
- Verify you're using the correct admin password
- Check that the backend is running
- If password is lost, restart with `RESET_ADMIN=true`

### Security warnings persist
- Ensure all configuration is saved
- Restart the Electron app after configuration
- Check browser console for detailed error messages

## Contact & Support

For security-related issues or questions:
- Review the code in `backend/auth.py` and `desktop-defender/agent/main.py`
- Check the logs for detailed error messages
- Ensure all environment variables are properly set

---

**Last Updated:** After Security Audit Fixes  
**Security Level:** Hardened  
**Review Date:** 2026-01-10
