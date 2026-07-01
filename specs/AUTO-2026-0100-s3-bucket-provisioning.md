---
spec_id: AUTO-2026-0100
title: S3 Bucket Provisioning
status: approved
version: "1.2"
owner: cloud-platform@company.com
team: aws
use_case:
target_environments: [dev]
created: 2026-07-01
---

# Spec: S3 Bucket Provisioning

> **Inherits from**: `BEST-PRACTICES-SPEC.md`, `TEAM-AWS-overrides.md`

---

## §1 Intent

Reduce manual effort and configuration drift in provisioning S3 buckets by automating creation with consistent tagging and versioning, ensuring every bucket created in dev is auditable and traceable to its owning spec.

---

## §2 Scope

### In scope

- Creating a new S3 bucket in the `dev` environment (name and region supplied at runtime)
- Applying required tags at creation time (`spec_id`, `managed_by`, `team`, `environment`, `created_by`) per `REQ-AWS-10`/`REQ-AWS-11`
- Enabling versioning on the bucket
- Verifying post-creation bucket state (tags, versioning) matches intent

### Out of scope

- Bucket deletion (`state: absent`) — a separate, more sensitive spec
- Bucket policy or ACL changes (public access, cross-account access) — plain private-bucket creation only
- Staging and production environments — this spec targets `dev` only
- Bucket content management (object upload, lifecycle rules)

---

## §3 Requirements

- **REQ-1**: When the playbook is invoked with a bucket name and region, the system shall create an S3 bucket with that name in that region if it does not already exist — *acceptance: `amazon.aws.s3_bucket_info` confirms a bucket named `bucket_name` exists in `aws_region` after the run*.
- **REQ-2**: When the bucket is created, the system shall apply the required tags (`spec_id`, `managed_by`, `team`, `environment`, `created_by`) using the `tags:` parameter on the creating module — *acceptance: `amazon.aws.s3_bucket_info` shows all five required tags present with correct values*.
- **REQ-3**: When the bucket is created, the system shall enable versioning on the bucket — *acceptance: `amazon.aws.s3_bucket_info` reports `versioning: Enabled`*.
- **REQ-5**: If a bucket with the given name already exists with tags that conflict with the required tag set, then the system shall fail rather than silently overwrite them — *acceptance: pre-flight tag check via `amazon.aws.s3_bucket_info` detects a conflicting tag value and the run fails before any tag-modifying API call is made*.
- **REQ-6**: If `bucket_name` or `aws_region` is empty, then the system shall fail with a clear error message before attempting bucket creation — *acceptance: invoking with an empty `bucket_name` or `aws_region` results in a failed task identifying which input is missing, with no AWS API call made*.

> **Removed in v1.1**: REQ-4 (bucket-name naming-rule validation) was dropped as not required. The requirement numbering intentionally keeps a gap at REQ-4 rather than renumbering REQ-5, to avoid unrelated churn in already-tagged code (`req:REQ-5`).
>
> **Added in v1.2**: REQ-6 (non-empty `bucket_name`/`aws_region` check) was re-added as a standalone requirement, narrower than the removed REQ-4 — it validates input presence only, not naming rules or environment.

---

## §4 Inputs

> These become the AAP job template survey fields.

| Variable | Type | Required | Default | Validation | Description |
|---|---|---|---|---|---|
| `bucket_name` | string | yes | — | S3 naming rules: lowercase, 3–63 chars, no underscores/uppercase | Name of the bucket to create |
| `aws_region` | string | yes | — | must be a valid AWS region string (e.g. `us-east-1`) | Region to create the bucket in |
| `environment` | string | yes | `dev` | must be `dev` for this spec version | Target environment tag |
| `dry_run` | bool | no | `false` | — | Preview only; no AWS API calls that create/modify resources |
| `created_by` | string | no | AAP job template name | — | Sourced automatically from the AAP job template context (e.g. `tower_job_template_name`), not a manual survey field; used to populate the `created_by` tag per `REQ-AWS-10` |

**Credentials**: AWS credentials are never a spec input or survey field. Per `REQ-AWS-1`, they are supplied exclusively via the AAP Amazon Web Services Credential type, which injects `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` / `AWS_SESSION_TOKEN` as environment variables at job-run time.

---

## §5 Acceptance Criteria

- REQ-1: `amazon.aws.s3_bucket_info` confirms a bucket named `bucket_name` exists in `aws_region` after the run.
- REQ-2: `amazon.aws.s3_bucket_info` on the created bucket shows tags `spec_id`, `managed_by`, `team`, `environment`, `created_by` present with correct values.
- REQ-3: `amazon.aws.s3_bucket_info` reports `versioning: Enabled` on the bucket.
- REQ-5: Invoking against an existing bucket with conflicting tags results in a failed task before any tag-modifying API call is made.
- REQ-6: Invoking with an empty `bucket_name` or `aws_region` results in a failed task identifying which input is missing, with no AWS API call made.
- Re-running the playbook with identical inputs against an already-provisioned bucket produces zero changed tasks.

---

## §6 Failure Modes

| Failure | How detected | Response | REQ |
|---|---|---|---|
| Bucket name already taken globally (S3 names are global, not per-account) | AWS API returns `BucketAlreadyExists` | Fail with clear error; do not auto-retry with a different name | REQ-1 |
| AWS credentials invalid or expired | AWS API returns `AuthFailure` / `InvalidClientTokenId` | Fail fast; no partial resource creation | REQ-1 |
| Region mismatch (bucket exists in a different region than requested) | Pre-check via `amazon.aws.s3_bucket_info` returns bucket in unexpected region | Fail with clear error rather than silently using the wrong region | REQ-1 |
| Tagging API call fails after bucket creation succeeds (partial effect) | Tag application task fails | Wrap creation + tagging in `block:`/`rescue:`; report clearly rather than leaving an untagged, non-compliant bucket silently | REQ-2 |
| Bucket already exists with tags that conflict with the required tag set | Pre-flight check via `amazon.aws.s3_bucket_info` compares existing tags against required set before any modification | Fail with a clear error identifying the conflicting tag(s); do not overwrite | REQ-5 |

**Rollback**: Automated deletion is out of scope for this spec (see §2). If this automation creates a bucket that is incorrect (wrong name/region), an operator on the cloud-platform team with appropriate AWS permissions must delete it manually out-of-band.

---

## §7 Approvals

- [ ] Team lead — cloud-platform team (cloud-platform@company.com) — pending review

**Not applicable** (scoping note, not a deviation — no rule below is violated, these AWS-override rule ranges simply have no surface in this spec):
`REQ-AWS-2` through `REQ-AWS-5` (IAM — this spec creates no IAM resources), `REQ-AWS-30` through `REQ-AWS-33` (networking — no VPC/security-group/route changes), `REQ-AWS-50` through `REQ-AWS-53` (destructive operations — no delete/terminate path in this spec's scope).

**Deviations from best practices**:

| Deviation | Rule | Justification | Accepted by |
|---|---|---|---|
| `meta/main.yml` does not carry `spec_id`/`spec_version` as `galaxy_info` keys as shown in CLAUDE.md's illustrative pattern. Instead, `spec_id`/`spec_version` are embedded in the `galaxy_info.description` string, with a single lowercase-alnum `galaxy_tags` entry (`auto20260100`) for grep-ability, plus an explanatory code comment. | CLAUDE.md "Required Code Patterns → Role meta/main.yml" (illustrative example, not itself a numbered REQ) | Both ansible-core's `RoleMetadata` parser and ansible-lint's non-skippable `schema[meta]` check (`additionalProperties: false`) reject any key outside the fixed Galaxy schema, at the top level and inside `galaxy_info`. `galaxy_tags` additionally requires lowercase alnum only (`meta-no-tags`), so `spec_id:`-style colon/dot tags are also rejected. This is a hard tooling constraint, not a stylistic choice — `REQ-T1` (ansible-lint production profile, zero violations) takes precedence per the override mechanism (§4, BEST-PRACTICES-SPEC.md: individual spec's technical constraints may document a justified deviation). | pending — flagged for team lead review alongside spec approval |
