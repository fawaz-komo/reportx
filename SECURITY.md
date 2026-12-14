# Security policy

## Supported versions
Only the latest release on `main` receives fixes. ReportX is an early release and has **not been independently audited**.

## Reporting a vulnerability
Please **do not open a public issue**. Use GitHub's private vulnerability reporting ("Security" tab → "Report a vulnerability") on the repository. If that is unavailable, contact the maintainer privately through the contact method on the repository owner's GitHub profile.

Include: affected version or commit, steps to reproduce, impact, and any suggested fix. Do not include real client data.

You can expect an acknowledgement within a few days and a status update as the issue is triaged. This is a volunteer project, so there is no guaranteed response time or bounty. Please allow reasonable time to fix before public disclosure.

## Scope
In scope: the code in this repository (backend, frontend, landing page, deployment files). Out of scope: third-party hosting platforms, your own deployment's configuration, and denial of service through resource exhaustion on unprotected instances.

## Known limitations (not vulnerabilities to report)
Two-factor authentication is optional per user and cannot be required by an administrator; no refresh tokens; token kept in `sessionStorage`; per-process rate limiting; no malware scanning or app-level encryption of evidence; no team sharing. These are listed in the README and roadmap.

## If you host ReportX
Use HTTPS, a strong `SECRET_KEY`, a dedicated PostgreSQL user, restricted `CORS_ORIGINS`, private persistent storage for evidence, encrypted backups, and `ALLOW_REGISTRATION=false` once your accounts exist. Never expose a demo instance that holds real data.
