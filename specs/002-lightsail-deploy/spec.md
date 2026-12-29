# Feature Specification: Deploy Leavo to Aktivolabs' AWS on Lightsail (under $20 a month)

**Feature Branch**: `002-lightsail-deploy`  
**Created**: 2026-12-18  
**Status**: Draft  
**Input**: User description: "Create specs for future-task # Task 002: Deploy Leavo to Aktivolabs' AWS on Lightsail (under $20 a month)"  
**Source task**: [future-tasks/task-002-deploy-aws-lightsail.md](../../future-tasks/task-002-deploy-aws-lightsail.md)

## Overview

Leavo v1 (feature 001) is built and merged but runs only on developer machines. Aktivolabs has approved running it for its own employees, about 25 people. It will run in the company's AWS account on AWS Lightsail in the Singapore region, and the total monthly AWS bill for Leavo must stay **below $20**. After a three-week pilot with one team, everyone moves over, and the Keka subscription can be cancelled.

The code stays in its owner's personal, public repository. The company does not take ownership. Instead, the code is released under the **MIT licence**, and the company runs it from **its own fork** in the `aktivolabs` GitHub organisation, which produces the company's own release build. The company keeps this repository private, so the "fork" is a **private copy** rather than a GitHub fork (a fork of a public repository can't be private).

### Actors

| Actor | Who | Interest |
|-------|-----|----------|
| Operator | The engineer who deploys and maintains Leavo for Aktivolabs | A repeatable, documented deployment that is cheap and easy to keep running |
| Budget holder | The person at Aktivolabs who approved the spend | The bill never goes above $20 a month without warning |
| Upstream maintainer | The owner of the personal repository | Keeps ownership of the code; releases happen in their repository |
| HR admin | Khairiyah, Head of HR | A working Leavo at a company address, set up with Aktivolabs' policies |
| Employees and approvers | About 25 Aktivolabs staff, including approvers Susham and Hilar | Sign in, request and approve leave reliably, with emails that arrive |

## Clarifications

### Session 2026-12-28

- Q: Which key does the server use? → A: Its own IAM user, `leavo-backup`, with no console access, created by the AWS admin. It can only upload backups under `leavo/`, send email from the Leavo sender and publish the `Leavo/Backup` metric, and Leavo's SMTP password is derived from its key. This replaces the 2026-12-23 answer for the server key: the account turned out to be the company's main account, which also holds client data, so the server must not carry a key of the operator's user (FR-020). The operator's user stays the only human AWS login.
- Q: Is the AWS account used only for Leavo? → A: No, it's the company's main account. The budget is therefore filtered on `project=leavo` (FR-016), and the backup bucket denies deletes to everyone, so only its lifecycle rules remove copies (FR-020).

### Session 2026-12-23

- Q: Which sender address does Leavo use? → A: The existing team mailbox at aktivolabs.com, shown as "Leavo". There is no separate Leavo mailbox, and the team mailbox receives bounce and complaint notices and any replies. The address is kept in the vault and on the server, not in this repository.
- Q: Who holds AWS access, and which key does the server use? → A: One IAM user, the operator's, with MFA. No second IAM user for a backup admin: a backup admin, if named, holds the vault and repository access but no AWS login. ~~No second IAM user for the server either: it uses an access key of the operator's user, and its SMTP password is derived from that key, as an accepted risk (see FR-020).~~ Superseded 2026-12-28: the server has its own write-only user.

### Session 2026-12-21

- Q: Must the company's repository be private? → A: Yes. A fork of a public repository can't be private, so the company runs a private copy (an ordinary repository with the same history) instead of a GitHub fork. Releases reach it by pushing upstream's `main` (fast-forward only) and the release tag. Its image is private, and the server pulls it with a read-only token.

### Session 2026-12-18

- Q: How do administrators get remote access to the server? → A: Only through the Lightsail browser console, tied to the operator's AWS login with MFA. The remote-login port is closed to the internet.
- Q: What is the company web address for Leavo? → A: `leavo.aktivolabs.com`.
- Q: What are the office time zone and working hours? → A: Asia/Singapore (UTC+8), 09:00–18:00 Monday to Friday. Upgrades happen after 20:00 SGT or at weekends.
- Q: Which provider runs Aktivolabs' existing company email? → A: Google Workspace. Its SMTP relay is the fallback sender if Amazon's email approval is slow or refused.

### Checklist review 2026-12-18

All 40 items in [checklists/deploy.md](checklists/deploy.md) were settled with the defaults below. Four were kept as assumptions to confirm: the MIT copyright holder, 35-day backup retention against data-protection rules, a public build image (since replaced: the image is private, see Clarifications 2026-12-21), and whether GST applies.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Company-owned, licensed release (Priority: P1)

The operator needs a release of Leavo that the company is clearly allowed to run and that it controls. The upstream repository gains an MIT licence and a working release process. The company's fork in the `aktivolabs` organisation then produces its own verified build of the same release. That build lives under the company's account, not the maintainer's personal one.

**Why this priority**: Nothing can be deployed until a release build exists. The company also needs a clear legal right to run the code. Today the repository has no licence, and the release process has never succeeded.

**Independent Test**: Push a release tag to the company fork. A signed, scanned build appears under the `aktivolabs` account, and a test install from that build passes. This can be done with no server at all.

**Acceptance Scenarios**:

1. **Given** the upstream repository has no licence, **When** this story is done, **Then** it contains the MIT licence text, and every package in the project declares MIT.
2. **Given** a change is merged upstream, **When** the maintainer cuts a release, **Then** a versioned release is created upstream with its build and operator files, without manual repair.
3. **Given** the company fork is in step with upstream, **When** a release tag is pushed to the fork, **Then** the fork produces a build under the `aktivolabs` account with the version number and its major and minor aliases. The build is signed and has no unfixed critical vulnerabilities.
4. **Given** the fork exists, **When** any upstream-only activity would run (cutting releases, resetting the public demo, publishing the docs site), **Then** it does not run in the fork.
5. **Given** a later upstream release, **When** the operator syncs the fork, **Then** the sync completes with no conflicts, because the fork holds no changes of its own.
6. **Given** the first release, v0.1.0, **When** it's cut, **Then** the upstream release has its operator files attached. Builds exist under both accounts as `0.1.0`, `0.1` and `0`, for amd64 and arm64, signed and with no unfixed critical findings. The upgrade test reports "skipped: no previous release" rather than failing.
7. **Given** a release tag in the company fork, **When** the operator prepares a deployment, **Then** the fork's tag points at the same commit as the upstream tag of the same name, and the build's signature is checked against the fork's release workflow before the server uses it.

---

### User Story 2 - Employees use Leavo at a company address (Priority: P1)

The operator sets up one small server in the company's AWS account and starts Leavo from the company build. Employees open Leavo at a company web address over a secure connection. They get sign-in codes by email and can request and approve leave. The HR admin completes first-time setup with Aktivolabs' organisation details and policies.

**Why this priority**: This is the outcome the company approved. Without it, Keka can't be replaced.

**Independent Test**: An employee with an @aktivolabs.com address opens the company address on a phone and on a laptop, signs in with an emailed code, submits a request, and the approver receives the email and approves it.

**Acceptance Scenarios**:

1. **Given** the server is running, **When** anyone opens the company address, **Then** they reach Leavo over a secure connection with a valid certificate. An insecure address redirects to the secure one.
2. **Given** an employee enters their company email, **When** they ask for a sign-in code, **Then** the email arrives in their real inbox, not spam, within 30 seconds, and it is verifiably sent on behalf of aktivolabs.com.
3. **Given** a fresh installation, **When** the HR admin completes first-time setup, **Then** the organisation is Aktivolabs, the email domain is aktivolabs.com, the office time zone is Asia/Singapore, and HR's leave policies and holidays are in place.
4. **Given** the server is public, **When** someone scans it from the internet, **Then** only the secure and redirecting web ports answer. The database, the app's internal port, its metrics and administrative remote access are not reachable from the public internet.

---

### User Story 3 - The bill stays under $20 (Priority: P1)

The budget holder sees a bill of about $13–15 a month and is warned by email well before it could reach $20. The setup avoids every paid add-on that would push the bill over the cap on its own.

**Why this priority**: The spend was approved only on this condition. Going over the cap breaks the approval.

**Independent Test**: Review the cost setup. A budget with alerts exists and its recipients are confirmed, and the resources in use match the approved list. After the first full month, the actual bill is below $20.

**Acceptance Scenarios**:

1. **Given** the deployment is complete, **When** the budget holder checks the account's cost settings, **Then** a $20 monthly budget for Leavo exists. It has alerts at a forecast above $15, actual spend above $16 and actual spend above $20, sent to the operator and the budget holder.
2. **Given** the resources in use, **When** they are compared with the approved list, **Then** they match the allowed list in FR-017: one server and its static address, its snapshots, one private backup storage location, the email service, one readiness health check, and free alarms and alert topics. There is no managed database, load balancer, content delivery network, container service, extra disk or second server.
3. **Given** a temporary server was created for a restore test, **When** 8 hours have passed since it was created, **Then** it has been deleted.
4. **Given** the first full month of running, **When** the bill arrives, **Then** Leavo's share is below $20, including any applicable tax, and the figure is recorded in the task.

---

### User Story 4 - Data is backed up and can be restored (Priority: P1)

Leave records, balances and uploaded files are copied every day, to the server's own snapshots and to a separate storage location in the same AWS account. The operator proves before go-live that a working Leavo can be rebuilt from those copies.

**Why this priority**: Leave balances are disputed if they're lost. A single server has no redundancy, so backups are the only protection.

**Independent Test**: Rebuild Leavo on a temporary server from last night's copies. Records and attachments match production, and a user can sign in.

**Acceptance Scenarios**:

1. **Given** Leavo is running, **When** a day passes, **Then** a whole-server snapshot exists, and a database copy and an uploads copy exist in the separate storage location.
2. **Given** the separate storage location, **When** the server's backup identity is used, **Then** it can add new copies but cannot read or delete existing ones.
3. **Given** copies older than 35 days, **When** the retention period passes, **Then** they are removed automatically. Only the 7 most recent snapshots are kept.
4. **Given** last night's copies, **When** the operator runs the restore procedure on a temporary server running the Leavo version recorded with the copy, **Then** Leavo is working again in under 1 hour. "Working again" means:
   - the counts of employees, leave requests and balance ledger entries match the source copy
   - 3 sampled employees' balances match
   - one attachment opens
   - an admin signs in with an emailed code or the recovery login.
5. **Given** the nightly copy fails, **When** the failure happens, **Then** the operator finds out the same day.
6. **Given** no successful copy has been made for 26 hours, for any reason including a stopped timer or a server that's down, **When** that time passes, **Then** the operator gets an alert.

---

### User Story 5 - The operator hears about problems (Priority: P2)

When the server is overloaded, fails its health checks, or Leavo stops being ready, the operator is told by email without having to look.

**Why this priority**: With 25 users, an outage would otherwise be found only when someone complains.

**Independent Test**: Simulate each condition and confirm that an alert email arrives.

**Acceptance Scenarios**:

1. **Given** the server's processor stays above 80% for 10 minutes, or the server fails its status check, **When** that happens, **Then** the operator gets an email alert.
2. **Given** Leavo reports that it isn't ready (database unreachable or an update pending), **When** that lasts a few minutes, **Then** the operator can see it from a regular health check.

---

### User Story 6 - Upgrading to a new release (Priority: P2)

When the maintainer publishes a new release upstream, the operator brings it into the company fork, which produces the new company build. The operator then upgrades the server with a backup taken first and a known way back.

**Why this priority**: Security and bug fixes need a safe path to production, but no upgrade is needed for go-live.

**Independent Test**: Publish a test release upstream. Sync the fork, push the tag, upgrade the server, and confirm that Leavo is ready. Then roll back to the previous version.

**Acceptance Scenarios**:

1. **Given** a new upstream release, **When** the operator follows the documented upgrade steps after 20:00 SGT on a weekday or at a weekend, **Then** the server runs the new version, and Leavo is ready within 10 minutes of starting.
2. **Given** an upgrade misbehaves before employees are told it's finished, **When** the operator follows the rollback steps, **Then** the previous version runs again with the data as it was before the upgrade, and nothing is lost, because nobody used the new version.
3. **Given** a problem is found after employees have used the new version, **When** rolling back is considered, **Then** the operator first tries to fix forward. Rolling back needs the HR admin's agreement and a notice to employees listing what was entered since the upgrade and must be entered again.
4. **Given** a newer upstream version exists, **When** an admin opens the instance page in Leavo, **Then** it shows that a newer version is available, using the real upstream releases. This can appear before the company fork has built that version, and it prompts the operator to sync.

---

### User Story 7 - Pilot, then everyone moves over (Priority: P2)

Balances for one team are imported from Keka and checked by HR. That team uses Leavo for three weeks. After any fixes, everyone else is imported and moves over, and Keka is kept read-only until its contract ends.

**Why this priority**: This makes the deployment the actual replacement for Keka, but it depends on User Stories 1–4.

**Independent Test**: Import the pilot team's balances, and have HR compare them with Keka before they're shown to employees.

**Acceptance Scenarios**:

1. **Given** the Keka export for the pilot team, **When** it is imported, **Then** every imported balance matches Keka, or the differences are listed for HR before employees see them.
2. **Given** the three-week pilot ends, **When** HR reviews it, **Then** there are no unresolved balance disputes, and any issues found are recorded with what was done about them.
3. **Given** the full rollout, **When** it's complete, **Then** all about 25 employees can sign in and see correct balances, and nobody needs Keka for leave.

---

### Edge Cases

- **Email provider approval is slow or refused**: the deployment switches to the Google Workspace SMTP relay as the sender, without changing the sender address employees see. It switches back once approval arrives.
- **Address not resolving yet**: the secure certificate can't be issued until the company address points at the server. Setup waits for that, and the certificate is issued without manual steps once it does.
- **Server runs short of memory during an upgrade**: the server has enough headroom and spare swap for an upgrade to finish without stopping Leavo for longer than the upgrade itself.
- **The server is lost or deleted by mistake**: Leavo can be rebuilt on a new server from the latest copies, and the public address moved to it, in under 1 hour.
- **The nightly copy fails silently**: a failed copy is reported to the operator the same day. A copy that never ran is reported after 26 hours. A missing copy is never discovered only during a restore.
- **The server is down when the copy should run**: no failure email can be sent, but the readiness and status-check alerts fire first, and the missing-copy alert follows after 26 hours.
- **An urgent security fix or an outage during working hours**: the operator may upgrade or restart during working hours, with as much notice as possible, informing the HR admin.
- **Browser SSH is unavailable** (an AWS console outage): the operator or the backup admin may use the emergency key, after opening the remote-login port only to their own address for the session. They close it afterwards and record the use in the runbook.
- **Someone changes the fork directly**: the fork's main line refuses direct changes, so syncing with upstream keeps working.
- **The maintainer's personal account becomes unavailable**: the company fork keeps the full history, release tags and builds, and the MIT licence lets the company carry on from it. The operator and the budget holder decide to make the fork the main repository. Release cutting is then enabled there by changing the single upstream-repository name the workflows check, as described in the runbook.
- **The bill is forecast to exceed $15 mid-month**: the operator and budget holder are warned while there's still time to act.
- **The restore test server is forgotten**: deleting it the same day is a step in the procedure, and the budget alerts would show the extra cost.
- **Leave reasons and personal data in copies**: backup copies are stored encrypted, in a private location in the company's own account, and no one outside that account can read them.

## Requirements *(mandatory)*

### Functional Requirements

**Licence and release**

- **FR-001**: The upstream repository MUST include the MIT licence, and every package in the project MUST declare MIT as its licence.
- **FR-002**: Releases MUST be cut only in the upstream repository. A merged release request MUST produce a versioned release with its build and operator files, without manual repair.
- **FR-002a**: The first release (v0.1.0) MUST meet User Story 1 scenario 6 before any deployment.
- **FR-003**: A release tag pushed to either the upstream repository or the company fork MUST produce a build named after the repository that built it, tagged with the full version and its major and minor aliases.
- **FR-004**: Every release build MUST be signed and scanned for vulnerabilities.
  - A build with unfixed **critical** findings MUST NOT be deployed, unless the maintainer and the operator record a decision to accept that finding, with a reason and a date for fixing it.
  - Unfixed **high** findings MAY be deployed. They MUST be listed in an issue in the upstream repository and fixed in a later release.
- **FR-004a**: Before a build is used on the server, its signature MUST be checked against the company fork's release workflow.
- **FR-005**: In the company fork, only the continuous-integration checks and the tag-triggered image build MAY run. Every other automated job (today: cutting releases, resetting the public demo and publishing the documentation site) MUST be limited to the upstream repository. This applies to jobs added later as well.
- **FR-006**: The company fork's main line MUST accept no direct changes other than syncing from upstream.
- **FR-006a**: Only the fork's admins (the operator and the backup admin) MAY push release tags to it, and `v*` tags MUST be protected. A fork tag MUST point at the same commit as the upstream tag of the same name.
- **FR-007**: Leavo's "newer version available" check MUST look at the real upstream releases. In the fork, it is expected to report upstream versions before the company has built them.

**Hosting and access**

- **FR-008**: Leavo MUST run in Aktivolabs' AWS account, on one AWS Lightsail server in the Singapore region, from the company's build.
- **FR-009**: Leavo MUST be reachable at `leavo.aktivolabs.com` over a secure connection with an automatically renewed certificate, and insecure requests MUST redirect to it.
- **FR-010**: Only the secure and redirecting web ports MUST be open to the public internet.
  - Administrative remote access MUST go only through the provider's browser console, using the person's own AWS login with multi-factor authentication.
  - "Closed to the internet" for the remote-login port means it accepts connections only from the provider's browser-console address ranges, and appears filtered to any other address.
  - The database, the internal app port and metrics MUST NOT be publicly reachable.
- **FR-010a**: Only the operator's own IAM user holds AWS access to Leavo's resources, with multi-factor authentication (Clarifications 2026-12-23). The backup admin has no AWS login. The server's write-only user (FR-020) has no console access and isn't a login. The account root user MUST NOT be used. Access MUST be removed on the day a holder leaves the role.
- **FR-010b**: The instance's emergency key MAY be used only when browser SSH is unavailable, and only by the operator or the backup admin. Each use MUST open the remote-login port to the user's own address only for that session, close it afterwards, and record the date, person and reason in the runbook.
- **FR-011**: Secrets (database password, signing key, email credentials, backup credentials, emergency key) MUST be stored only on the server, readable only by its administrator, and in the company password manager. In the password manager they go in a Leavo production vault that only the operator and the backup admin can read. They MUST NOT be stored in either repository.
- **FR-011a**: The email credentials and the backup credentials MUST be rotated every 12 months, and whenever a person with access leaves the role. The signing key and database password MUST be rotated if compromise is suspected. Rotating the signing key signs everyone out, so it isn't done on a schedule.
- **FR-012**: The server's operating system MUST install security updates automatically. Any automatic restart MUST happen between 02:30 and 04:00 SGT. Its logs MUST be size-limited so they can't fill the disk.
- **FR-012a**: The secure web front MUST NOT keep its own access log. Leavo's request logs, which can include client addresses, MUST be capped at about 50 MB per service, rotating out the oldest, and readable only by the server's administrators.

**Email**

- **FR-013**: Leavo MUST send its email through a provider in the company's AWS account, from an aktivolabs.com sender, with the domain's sender verification in place so that messages pass authentication checks.
- **FR-014**: The email setup MUST allow sending to any employee address, not only to pre-verified test addresses, before the pilot starts.
- **FR-014a**: The aktivolabs.com sender records MUST authorise both Google Workspace and Leavo's email provider, so that the company's existing Gmail delivery keeps passing authentication. Changing the email provider MUST NOT affect employees' own email.
- **FR-014b**: If Amazon's email approval isn't granted before the pilot, Leavo MUST send through the Google Workspace SMTP relay from the same aktivolabs.com sender, and MUST move to Amazon's email service once approved.

**Cost**

- **FR-015**: The total monthly AWS cost of running Leavo MUST stay below $20, including any applicable tax.
  - It's judged on the invoice, after any tax shown there.
  - "Leavo's cost" is the cost of resources tagged `project=leavo`, plus untaggable usage of services that only Leavo uses in this account (SES sending in Singapore). If the account runs nothing else, it's the whole bill.
- **FR-016**: A monthly budget of $20 MUST exist, with email alerts to the operator and the budget holder at a forecast above $13.75, actual spend above $14.65 and actual spend above $18.35. The account is shared with other company work (Clarifications 2026-12-28), so the budget is filtered on `project=leavo`, with taxes included, and its thresholds are the $15, $16 and $20 marks divided by 1.09 to leave room for tax and for SES usage, which can't be tagged.
- **FR-016a**: Budget alerts trigger no automatic action. Within 2 working days of an alert, the operator MUST find the cause and remove anything not on the allowed list. They MUST then report the cause and the expected month-end figure to the budget holder.
- **FR-017**: The only paid resources allowed are:
  - one server and its static address
  - its automatic snapshots
  - one backup storage bucket
  - the email service
  - one readiness health check
  - alarms, alert topics and one custom metric (all within free allowances)
  - temporary restore-drill servers (FR-022).

  Anything else, including a managed database, load balancer, content delivery network, container service, extra disk or second permanent server, needs a new approval from the budget holder. All resources MUST be tagged as belonging to Leavo.

**Backup and recovery**

- **FR-018**: The whole server MUST be snapshotted daily at 02:00 SGT, keeping the 7 most recent snapshots.
- **FR-018a**: Snapshots hold the server's secrets, so they MUST be readable only by the people in FR-010a. They MUST NOT be exported, copied to another account or shared.
- **FR-019**: Every night at 01:30 SGT, a copy of the database and of the uploaded files MUST be stored in a private storage location in the company's account, separate from the server. It is encrypted at rest with keys managed by AWS; no company-managed key is required. Copies MUST be deleted automatically after 35 days.
- **FR-019a**: Each copy MUST record the Leavo version it was taken from, so it is restored onto that same version.
- **FR-020**: The identity the server uses for backups MUST be able only to add copies, and not read or delete them: the IAM user `leavo-backup`, with no console access, allowed only `s3:PutObject` under `leavo/` in the backup bucket, SES sending from the Leavo sender, and `cloudwatch:PutMetricData` in `Leavo/Backup`. Its key lives only in `/opt/leavo/backup.env` (root, mode 600) and the vault, also serves as Leavo's SES SMTP credentials, and is rotated under FR-011a. The bucket denies deletes to everyone, and it's versioned, so a copy the server overwrites stays recoverable for at least 7 days (Clarifications 2026-12-28; the 2026-12-23 deviation is withdrawn).
- **FR-021**: A failed nightly copy MUST be reported to the operator the same day.
- **FR-021a**: If no copy has succeeded for 26 hours, for any reason, the operator MUST be alerted, without depending on the server being able to send email.
- **FR-022**: Before go-live, and then every quarter, the operator MUST rebuild Leavo from the copies on a temporary server. The operator confirms the data and sign-in as defined in User Story 4 scenario 4, and deletes that server within 8 hours of creating it. The drill's cost counts toward the $20 cap.

**Monitoring and operations**

- **FR-023**: The operator MUST receive an email alert when the server's processor stays above 80% for 10 minutes, or when the server fails its status check.
- **FR-024**: Leavo's readiness MUST be checkable from outside the server.
- **FR-025**: There MUST be written procedures for:
  - bringing an upstream release into the fork
  - upgrading the server
  - rolling back
  - restoring from copies
  - rotating secrets
  - using the emergency key
  - making the fork the main repository.

  A one-page runbook MUST list where everything is, the named operator and backup admin, and who to contact.
- **FR-026**: A generic Lightsail installation guide, without company names, MUST be added to the project's public documentation for other self-hosters.

**Rollout**

- **FR-027**: First-time setup MUST create the Aktivolabs organisation with the aktivolabs.com domain, the office time zone Asia/Singapore, the Head of HR as the first admin, and HR's confirmed policies and holidays.
- **FR-028**: Keka balances MUST be imported and checked by HR before employees can see them, first for the pilot team and then for everyone.
- **FR-029**: The pilot MUST last three weeks with one team before the rest of the company moves over.
- **FR-030**: Planned upgrades and other maintenance that interrupt Leavo MUST happen only after 20:00 SGT on weekdays or at weekends.
  - They MUST be announced to employees at least 1 working day ahead, in the company's usual all-staff channel.
  - Each planned interruption MUST last no more than 15 minutes.
  - Exceptions: automatic security restarts (FR-012), and urgent security fixes or outage recovery (see Edge Cases).
- **FR-030a**: After an upgrade, the operator MUST complete the post-deploy checks before telling employees it's finished. Rolling back after employees have used the new version follows User Story 6 scenario 3.

### Key Entities

- **Upstream repository**: the maintainer's personal, public code repository. It is where development happens and where releases and version tags are created.
- **Company fork**: Aktivolabs' private copy in the `aktivolabs` organisation (an ordinary repository, not a GitHub fork). It has the same history as upstream, no changes of its own, and produces the company's builds. "Syncing" it means pushing upstream's `main` to it as a fast-forward.
- **Release build**: a signed, scanned, versioned build of Leavo, published under the account of the repository that built it.
- **Production server**: the single Lightsail server in Singapore that runs Leavo, its database and the secure web front.
- **Backup copies**: daily server snapshots (7 kept) and nightly database and uploads copies (kept 35 days) in the separate storage location.
- **Budget**: the $20 monthly cost limit with its alert thresholds and recipients.
- **Runbook**: the operator's document of locations, procedures and contacts.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Leavo's AWS cost is below $20 for every month, including tax. The expected figure is $13–15, confirmed on the first full monthly bill.
- **SC-002**: Budget warnings reach both recipients before spend can reach $20. There are three alert thresholds, and their recipients are confirmed.
- **SC-003**: 100% of the about 25 employees can sign in at the company address by the end of the rollout, and nobody uses Keka for leave after it.
- **SC-004**: 95% of sign-in codes arrive in the recipient's inbox within 30 seconds, and none land in spam during the pilot.
- **SC-005**: Dashboard pages load in under 1.5 seconds for 95% of visits during working hours (09:00–18:00 SGT, Monday to Friday). This is measured during the pilot in two ways: (a) at least 95% of Leavo's server requests in working hours complete within 1 second, which leaves room for network time; and (b) a timed check of three dashboard pages on a phone and on a laptop.
- **SC-006**: Leavo can be restored in under 1 hour, losing no more than 24 hours of data, by either route: from the latest whole-server snapshot, or from the latest off-server copy. The off-server route is proven by the drill before go-live and every quarter (FR-022). The snapshot route is proven once before go-live.
- **SC-007**: A scan of the server from any address outside the provider's console ranges finds only the two web ports open. The remote-login port appears filtered.
- **SC-008**: A new upstream release reaches production in under 1 hour of operator time. Every fork sync is a fast-forward: after syncing, the fork's main line equals the upstream main line, with no commits of its own.
- **SC-009**: The pilot team finishes three weeks with zero unresolved balance disputes, and imported balances match Keka for 100% of employees after HR review.
- **SC-010**: Leavo is available during working hours (09:00–18:00 SGT, Monday to Friday) on at least 99% of working days in the first quarter. This is measured by the outside readiness check. A working day counts as available when the check reports healthy for at least 99% of that day's working hours. Announced upgrades, which only happen outside those hours, don't count.

## Assumptions

- **Company address**: `leavo.aktivolabs.com` (confirmed 2026-12-18). Someone at Aktivolabs can add DNS records for aktivolabs.com, including the sender-verification records for email.
- **Office time zone and hours**: Asia/Singapore (UTC+8), 09:00–18:00 Monday to Friday (confirmed 2026-12-18).
- **Email provider**: Amazon's email service in the same region is used. The company email is Google Workspace (confirmed 2026-12-18), and its SMTP relay is the fallback if sending approval is slow. A Workspace admin can enable the relay and edit the domain's sender records.
- **Server size**: the 2 GB Lightsail plan (about $12 a month, including its public address and data allowance) is used, with the 1 GB plan as a fallback if costs need to drop.
- **Prices**: the cost figures use AWS's published Singapore list prices from December 2026. They are re-checked before anything is created.
- **Shared account** (corrected 2026-12-28): the AWS account is the company's main account, which also holds client data. Leavo's cost is therefore measured by the `project=leavo` tag (FR-015, FR-016), and the server's key is write-only (FR-020).
- **Tax**: Singapore GST of 9%, if it applies, still keeps the total under $20. Whether it applies is confirmed on the first invoice; the cap is judged after tax either way (FR-015).
- **Cost growth**: snapshot storage stays under about $3 a month, data transfer stays inside the plan's 3 TB allowance, and email stays under 10,000 messages a month. The budget alerts (FR-016) catch any departure.
- **1 GB fallback**: moving to the 1 GB plan is considered if the month-end forecast is above $18 for two months in a row, or if the budget holder lowers the cap.
- **Backup retention**: 35 days is assumed to fit the company's data-protection obligations (for example, Singapore's PDPA). HR or legal confirm this before go-live. The retention is the shortest period that still allows a month-old problem to be recovered.
- **Private build image**: the company's build image is private, because the company copy is private. The server pulls it with a read-only token (`read:packages` only), held in the vault and rotated before it expires.
- **Readiness endpoint over plain HTTP**: it is public and returns only "ready" or "not ready", with no version, data or error detail. This is accepted so the health check stays free.
- **Backup admin**: one named person besides the operator holds password-manager and repository access, but no AWS login (FR-010a), and is named in the runbook.
- **Visibility**: the company fork is a **private copy**, not a GitHub fork, because a fork of a public repository can't be private (decided 2026-12-21). Nothing secret or company-specific is committed to it all the same. Keyless signatures still go to Sigstore's public log, which names the repository.
- **MIT copyright line**: names the repository owner ("Saurabh Kashyap"). The owner confirms this before the licence change is merged.
- **Release fix**: the release fix and licence changes follow the project's test-first practice. Release and fork behaviour is verified with dry runs and a test tag before the real release.
- **Scale**: the user count stays around 25 during the period of this feature. Growth beyond a few hundred users is out of scope.
- **HR policies**: HR's confirmed leave policies and the Keka export are available before the pilot, as in feature 001.

### Out of Scope

- High availability, multiple servers or automatic failover.
- Moving uploaded files to separate object storage as the main store (a possible later improvement).
- Automatic deployment of new releases to the server, and automatic syncing of the fork.
- Single sign-on with Google Workspace (a later version of Leavo).
- Transferring the repository to the company's GitHub organisation (decided against on 2026-12-18).

### Dependencies

- Feature 001 (Leavo v1) built and merged, which was done in PR #1 on 2026-11-27.
- Company approval and access to AWS Lightsail in the company account, which is granted.
- An `aktivolabs` GitHub organisation owner to create and configure the fork.
- DNS access for aktivolabs.com.
- Email sending approval from the provider, which can take up to a day.
- HR-confirmed leave policies and the Keka export, before the pilot.
