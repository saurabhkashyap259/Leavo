# Deployment Requirements Checklist: Deploy Leavo to Aktivolabs' AWS on Lightsail

**Purpose**: Check that the requirements for security and access, cost, backup and recovery, upgrades, and the release and fork pipeline are complete, clear, consistent and measurable before `/speckit-tasks` and `/speckit-implement`. This tests the requirements, not the deployment.
**Created**: 2026-12-18
**Feature**: [spec.md](../spec.md) · [plan.md](../plan.md) · [research.md](../research.md) · [contracts/](../contracts/)
**Depth**: pre-implementation gate, standard depth. **Audience**: the author and the PR reviewer.

## Security and access

- [x] CHK001 Is "closed to the internet" for the remote-login port defined precisely enough to tell apart "no rule at all" and "open only to the provider's browser-console address ranges"? The plan's R8 chooses the second. [Ambiguity, Spec §FR-010, Clarifications Q1] → **Resolved**: FR-010 now defines it as open only to the browser-console ranges.
- [x] CHK002 Do SC-007 ("only the two web ports open") and FR-010 agree on how a port restricted to the console ranges should appear in an outside scan (filtered or closed)? [Consistency, Spec §SC-007] → **Resolved**: SC-007 now says 22 shows as filtered from outside; network-surface updated.
- [x] CHK003 Does the spec say who may hold AWS console access to the Lightsail instance, and that multi-factor authentication is required for every such person, not only "the operator"? [Gap, Spec §FR-010] → **Resolved**: New FR-010a: two named people, MFA, no root, access removed on leaving.
- [x] CHK004 Is the emergency use of the instance's default key pair (stored in the password manager) defined: who may use it, when, and how that use is recorded? [Gap, Plan §R8] → **Resolved**: New FR-010b; research R8 and network-surface give the temporary /32 rule.
- [x] CHK005 Does FR-011 say which company password manager holds the secrets and who may read those entries? [Clarity, Spec §FR-011] → **Resolved**: FR-011: a Leavo production vault readable only by the operator and the backup admin.
- [x] CHK006 Are rotation intervals stated as requirements for each credential: the signing key, the database password, the SES SMTP credentials and the backup access key? FR-025 asks only for a procedure. [Gap, Spec §FR-025] → **Resolved**: New FR-011a: SES and backup keys yearly and on leaving; signing key and DB password on suspected compromise.
- [x] CHK007 Is the data-protection requirement for whole-server snapshots stated? Snapshots include `.env` and `backup.env` with secrets, so who can read or copy them needs defining. [Gap, Spec §FR-018] → **Resolved**: New FR-018a; research R13 and data-model.
- [x] CHK008 Is "encrypted" in FR-019 specific about who holds the key (AWS-managed or a company-managed key)? [Clarity, Spec §FR-019] → **Resolved**: FR-019: SSE-S3 with AWS-managed keys; research R13.
- [x] CHK009 Is the decision to serve the readiness endpoint over plain HTTP to the public documented as an accepted exposure, saying what it reveals? [Assumption, Plan §R9, Contracts network-surface] → **Resolved**: Spec Assumptions and network-surface: it returns only ready or not ready.
- [x] CHK010 Are requirements stated for web-proxy access logs, which hold employee IP addresses: whether they're kept, for how long, and who can read them? [Gap, Spec §FR-012] → **Resolved**: New FR-012a: no Caddy access log, container logs ≤50 MB, root-only; deploy-kit test added (R17).
- [x] CHK011 Is the scope of FR-012's "security updates automatically" defined, including whether automatic reboots are allowed and in which window? The plan's 03:00 SGT reboot should match FR-030. [Consistency, Spec §FR-012 vs §FR-030] → **Resolved**: FR-012: reboots 02:30–04:00 SGT; R14 03:00 SGT; FR-030 lists the exception.

## Cost and budget

- [x] CHK012 Is it defined how "including any applicable tax" in FR-015 is judged when it isn't yet known whether Singapore GST applies to the account? [Ambiguity, Spec §FR-015, Assumptions] → **Resolved**: FR-015: judged on the invoice after tax; GST assumption updated.
- [x] CHK013 Is "Leavo's share" of the bill (SC-001, User Story 3) defined so it can be measured when some usage can't be tagged, such as SES sending? [Measurability, Spec §SC-001, Plan §R15] → **Resolved**: FR-015: tagged cost plus SES in Singapore; research R15.
- [x] CHK014 Do the spec's budget alert thresholds (forecast > $15, actual > $16, actual > $20) match exactly in the spec, the plan, the data model and the task file? [Consistency, Spec §FR-016] → **Resolved**: Checked: $15 forecast / $16 / $20 match in the spec, research, data model, quickstart and task 002.
- [x] CHK015 Does the spec say what must happen after a budget alert fires: who acts, in what time, and what may be switched off? Or is "alert only, no automatic action" stated as intended? [Gap, Spec §FR-016] → **Resolved**: New FR-016a: alerts only; the operator acts within 2 working days.
- [x] CHK016 Is the cost of temporary restore-drill servers counted within the $20 cap, and is a maximum running time per drill stated? [Completeness, Spec §FR-022, §FR-017] → **Resolved**: FR-022 and FR-017: ≤8 h per drill, counted within the cap; plan cost table.
- [x] CHK017 Are limits stated for cost drivers that can grow: snapshot storage as data grows, data transfer above the bundle allowance, and SES volume? [Gap, Spec §FR-015] → **Resolved**: Spec Assumptions (cost growth): snapshots ≤$3, transfer within 3 TB, SES <10k a month.
- [x] CHK018 Does the list of banned resources in FR-017 cover every paid add-on named in the plan's rejected alternatives? Is it clear whether the Route 53 health check, which may cost $0.75, is allowed? [Consistency, Spec §FR-017, Plan §R10] → **Resolved**: FR-017 rewritten as an allowed list that includes the health check, alarms, metric and drills.
- [x] CHK019 Is the fallback to the 1 GB plan stated as a requirement with a trigger, such as a forecast above a threshold, or is it only an assumption? [Clarity, Spec §Assumptions] → **Resolved**: Spec Assumptions: forecast >$18 for two months in a row; plan cost section.

## Backup, recovery and upgrades

- [x] CHK020 Are the recovery point (24 hours) and recovery time (1 hour) objectives stated for both recovery routes, from a snapshot and from the off-server copy? [Completeness, Spec §SC-006] → **Resolved**: SC-006 covers both routes; quickstart F.8 adds the snapshot-route check.
- [x] CHK021 Is "Leavo is working again" in User Story 4 scenario 4 defined with checkable conditions: which records are compared, and how sign-in is proven? [Measurability, Spec §US4] → **Resolved**: US4 scenario 4 lists counts, 3 balances, one attachment and admin sign-in.
- [x] CHK022 Do FR-022 (drill before go-live) and SC-006 (repeated quarterly) agree, and is the quarterly drill stated as a functional requirement? [Consistency, Spec §FR-022 vs §SC-006] → **Resolved**: FR-022 now says before go-live and every quarter.
- [x] CHK023 Does the spec say that a database copy can only be restored onto the same Leavo version it came from, and how that version is recorded with each copy? [Gap, Data model §5] → **Resolved**: New FR-019a; object names end in -vX.Y.Z (server-env, data-model, R13).
- [x] CHK024 Is it specified how the operator learns about a backup failure when the server itself is down or can't send email? [Edge Case, Spec §FR-021] → **Resolved**: Edge case added: status and readiness alarms fire first, then the missing-copy alarm.
- [x] CHK025 Is there a requirement to detect missing backups (no new copy for more than 24 hours), as well as failed ones? [Gap, Spec §FR-021] → **Resolved**: New FR-021a and US4 scenario 6; R10 BackupSucceeded metric and alarm via leavo-alerts-sg.
- [x] CHK026 Is the 35-day retention for copies holding personal data (leave reasons, attachments) justified against the company's data-protection obligations, or recorded as an assumption to check? [Assumption, Spec §FR-019] → **Resolved**: Spec Assumptions: 35 days, for HR or legal to confirm under PDPA.
- [x] CHK027 Does the spec say what happens to leave data entered between an upgrade and a rollback, given that rollback restores the pre-upgrade copy? [Gap, Spec §US6 scenario 2] → **Resolved**: US6 scenario 3 and FR-030a: roll back only before the finish is announced; after that, fix forward or restore with HR's agreement.
- [x] CHK028 Is an exception to the maintenance window defined for urgent security fixes or outages during working hours? [Gap, Spec §FR-030] → **Resolved**: Edge case and FR-030 exceptions: urgent fixes and outages at any time, with the HR admin informed.
- [x] CHK029 Is the "Leavo is ready within 10 minutes of starting" target in User Story 6 linked to a stated maximum interruption that employees are told about? [Clarity, Spec §US6, §FR-030] → **Resolved**: FR-030: at most 15 minutes of interruption (covers the 10-minute ready target).
- [x] CHK030 Does the spec say how far in advance, and through which channel, employees are told about maintenance? [Clarity, Spec §FR-030] → **Resolved**: FR-030: at least 1 working day ahead, in the all-staff channel.

## Release and fork pipeline

- [x] CHK031 Is the MIT copyright holder defined, or recorded as an assumption that needs sign-off before the licence is merged? [Assumption, Spec §FR-001, Plan §R6] → **Resolved**: Spec Assumptions: "Saurabh Kashyap", signed off by the owner before merging.
- [x] CHK032 Does the spec say who may push release tags to the company fork, and that a tag in the fork must point at the same commit as the matching upstream tag? [Gap, Spec §FR-003, §FR-006] → **Resolved**: New FR-006a; release-pipeline fork protections; quickstart A.3 and A.4.
- [x] CHK033 Is "unfixed critical vulnerabilities" in FR-004 complete, saying how HIGH findings are handled and who may accept a known finding? [Clarity, Spec §FR-004] → **Resolved**: FR-004: CRITICAL blocks unless the maintainer and operator record acceptance; HIGH goes in an issue; release-pipeline table.
- [x] CHK034 Is there a requirement to check a build's signature before it's deployed to the server, as well as signing it at build time? [Gap, Spec §FR-004] → **Resolved**: New FR-004a; quickstart A.5 and H.1 use the exact workflow identity.
- [x] CHK035 Is "syncs with no conflicts" in SC-008 measurable as a stated condition, for example the fork's main being an ancestor of upstream main? [Measurability, Spec §SC-008, Data model §1] → **Resolved**: SC-008: fast-forward only, fork main equals upstream main.
- [x] CHK036 Are the activities that must not run in the fork listed completely, and is the rule worded so that new upstream-only workflows are covered too? [Completeness, Spec §FR-005] → **Resolved**: FR-005 is now an allow-list rule; release-pipeline and R4 test cover all workflows.
- [x] CHK037 Is it specified what the company does if the upstream personal account becomes unavailable: who decides that the fork becomes the main repository, and how release cutting moves to it? [Edge Case, Spec §Edge Cases] → **Resolved**: Edge case and new research R19; FR-025 adds the procedure.
- [x] CHK038 Is a public company build image consistent with the company's policies, or recorded as an assumption, given the private-token alternative in the plan? [Assumption, Plan §Quickstart A5] → **Resolved**: Spec Assumptions: public image, IT to confirm, with a private image and token as the fallback.
- [x] CHK039 Is FR-007 (update check against upstream releases) consistent with the fork model: should a fork instance report upstream versions that the company hasn't yet built? [Consistency, Spec §FR-007, §US6 scenario 3] → **Resolved**: FR-007 and US6 scenario 4: showing upstream versions early is expected and prompts a sync.
- [x] CHK040 Are acceptance criteria defined for the first release (v0.1.0) as a gate, including release assets, image tags and the upgrade test being correctly skipped? [Acceptance Criteria, Spec §US1, Plan §Delivery order 3] → **Resolved**: New FR-002a and US1 scenario 6; R20, release-pipeline and quickstart A.7.

## Notes

- Items are ticked when the spec, plan or task file is updated, or when the gap is consciously accepted. Record the decision next to the item.
- Traceability: 40 of 40 items cite a spec, plan, research, contract or data-model section, or use a Gap, Ambiguity or Assumption marker.
