# s3_bucket_provisioning

Ansible role that creates a single S3 bucket with required tags and versioning enabled, for the `dev` environment.

## 1. Spec Link

- Spec: [`specs/AUTO-2026-0100-s3-bucket-provisioning.md`](../../../specs/AUTO-2026-0100-s3-bucket-provisioning.md) — status: `approved`
- Spec hierarchy applied (in order):
  1. [`specs/templates/BEST-PRACTICES-SPEC.md`](../../../specs/templates/BEST-PRACTICES-SPEC.md) (v4.0) — universal baseline
  2. [`specs/team-overrides/TEAM-AWS-overrides.md`](../../../specs/team-overrides/TEAM-AWS-overrides.md) (v1.0) — `team: aws`
  3. `specs/AUTO-2026-0100-s3-bucket-provisioning.md` (v1.2) — this spec (no `use_case:` override applies)

## 2. Variables

All variables are defined in `defaults/main.yml` and trace to spec §4 Inputs. Variable names are role-prefixed (`s3_bucket_provisioning_*`) per `REQ-S2`.

| Variable | Type | Required | Default | Description |
|---|---|---|---|---|
| `s3_bucket_provisioning_bucket_name` | string | yes | — | Name of the bucket to create. Validated as non-empty before any AWS API call — REQ-1 / REQ-6. |
| `s3_bucket_provisioning_aws_region` | string | yes | — | AWS region to create the bucket in (e.g. `us-east-1`). Validated as non-empty before any AWS API call — REQ-1 / REQ-6. |
| `s3_bucket_provisioning_environment` | string | no | `dev` | Target environment tag. Must be `dev` for this spec version. |
| `s3_bucket_provisioning_dry_run` | bool | no | `false` | Preview only; no AWS API calls that create/modify resources are made when `true`. |
| `s3_bucket_provisioning_created_by` | string | no | `{{ tower_job_template_name \| default('unknown') }}` | Sourced automatically from the AAP job template context; populates the `created_by` tag. |

The following variables are **not** runtime inputs — they are fixed identifiers for this automation, set in `defaults/main.yml` per `REQ-AWS-10`, and are not exposed as AAP survey fields:

| Variable | Value | Purpose |
|---|---|---|
| `s3_bucket_provisioning_spec_id` | `AUTO-2026-0100` | `spec_id` tag |
| `s3_bucket_provisioning_managed_by` | `ansible` | `managed_by` tag |
| `s3_bucket_provisioning_team` | `aws` | `team` tag |

**Required tag set applied at creation time** (REQ-2, REQ-AWS-10/REQ-AWS-11):

```yaml
tags:
  spec_id: "AUTO-2026-0100"
  managed_by: "ansible"
  team: "aws"
  environment: "{{ s3_bucket_provisioning_environment }}"
  created_by: "{{ s3_bucket_provisioning_created_by }}"
```

**Credentials**: AWS credentials are never a role variable. Per `REQ-AWS-1`, they are supplied exclusively via the AAP Amazon Web Services Credential type, which injects `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` / `AWS_SESSION_TOKEN` as environment variables at job-run time.

## 3. Testing

### A. Dry run (check mode)

```bash
ansible-playbook examples/playbooks/s3_bucket_provisioning.yml \
  --check --diff \
  -i localhost, \
  -e @dev-vars.yml
```

Example `dev-vars.yml`:

```yaml
s3_bucket_provisioning_bucket_name: "my-team-dev-bucket-01"
s3_bucket_provisioning_aws_region: "us-east-1"
s3_bucket_provisioning_environment: "dev"
s3_bucket_provisioning_dry_run: true
```

Note: this role also implements its own `s3_bucket_provisioning_dry_run` flag independent of `--check`, per spec §4 — set it to `true` to preview intended changes without making any AWS API call that creates or modifies a resource (read-only pre-flight lookups still run so the preview reflects real bucket state).

### B. With ansible-navigator (inside EE)

```bash
ansible-navigator run examples/playbooks/s3_bucket_provisioning.yml \
  --mode stdout \
  --execution-environment-image registry.redhat.io/ansible-automation-platform/ee-supported-rhel9:latest \
  --inventory localhost, \
  --extra-vars @dev-vars.yml \
  --check
```

AWS credentials must be present in the EE's environment (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN`) when running outside AAP — export them locally for a manual test run, or rely on AAP's credential injection when launched from a job template.

### C. Molecule tests

Authored by the `test-author` sub-agent (2026-07-01). Three scenarios cover every current requirement (REQ-4 is intentionally not tested — removed in spec v1.1):

| Scenario | Covers | Approach |
|---|---|---|
| `default` | REQ-1, REQ-2, REQ-3, spec §5 idempotency | Converges twice against a hermetic `moto[server]` mock; verify re-queries `amazon.aws.s3_bucket_info` independently |
| `empty-inputs` | REQ-6 (negative) | No AWS endpoint configured at all — role must refuse before any AWS call for both empty `bucket_name` and empty `aws_region` |
| `tag-conflict` | REQ-5 (negative) | Pre-seeds a `moto[server]`-mocked bucket with a conflicting `team`/`created_by` tag; role must refuse before any tag-modifying call |

**Hermetic/mocked, NOT real AWS.** All AWS-calling scenarios (`default`, `tag-conflict`) run against `moto[server]` — an in-memory fake AWS HTTP endpoint — not a real or sandboxed AWS account. This was a deliberate choice: real-AWS testing would create billable resources and require live credentials wired into CI, which was ruled out in favor of a free, hermetic, CI-safe suite. **A green Molecule run is evidence the role's Ansible logic is correct — it is not proof the role works against real AWS.**

Empirical fidelity check performed 2026-07-01 using `moto[server]` 5.2.2 + ansible-core 2.21.1 + `amazon.aws` 11.4.0: this role's actual `tasks/main.yml` was run live against moto and confirmed to correctly exercise the `bucket_tagging`/`bucket_versioning` return shape of `amazon.aws.s3_bucket_info` (the exact shape whose absence caused the earlier real bug) and idempotent `amazon.aws.s3_bucket` re-apply semantics. No fidelity gap was found for the surface this spec's acceptance criteria exercise. See `molecule/default/molecule.yml` for full fidelity notes, scope limits, and the recommendation to still run a real-AWS smoke test before a first production-adjacent rollout.

**Setup**: install `molecule/test-requirements.txt` into the same Python environment that runs `molecule`/`ansible-playbook`. The standard EE image referenced in this repo's `.vscode/settings.json` does not bundle `moto` by default — either build a test-only EE variant that includes `test-requirements.txt`, or run Molecule outside the EE with those requirements installed in a plain venv.

- Via VS Code Ansible extension: open Testing panel (`Ctrl+Shift+T`) and run a scenario
- Via CLI: `cd examples/roles/s3_bucket_provisioning && pip install -r molecule/test-requirements.txt && molecule test --all`

## 4. AAP Usage

### Job Template settings

| Field | Value |
|---|---|
| Playbook | `examples/playbooks/s3_bucket_provisioning.yml` |
| Credentials | Amazon Web Services Credential (injects `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` / `AWS_SESSION_TOKEN`) |
| Inventory | `localhost` / a minimal control-node-only inventory — this playbook calls the AWS API directly and does not target remote managed hosts |
| Execution Environment | `ee-supported-rhel9` (latest) |
| Verbosity | 1 (Normal) |

### Survey fields

| Survey label | Variable | Type | Required | Default |
|---|---|---|---|---|
| Bucket Name | `s3_bucket_provisioning_bucket_name` | string | yes | — |
| AWS Region | `s3_bucket_provisioning_aws_region` | string | yes | — |
| Environment | `s3_bucket_provisioning_environment` | string | no | `dev` |
| Dry Run | `s3_bucket_provisioning_dry_run` | boolean | no | `false` |

`created_by` is intentionally **not** a survey field — it is sourced automatically from `tower_job_template_name` at job-run time (spec §4).

### Launching via AAP CLI

```bash
aap job launch \
  --job-template "s3-bucket-provisioning-dev" \
  --extra-vars '{"s3_bucket_provisioning_bucket_name": "my-team-dev-bucket-01", "s3_bucket_provisioning_aws_region": "us-east-1", "s3_bucket_provisioning_environment": "dev", "s3_bucket_provisioning_dry_run": false}'
```

## 5. Generated by

- Spec: `AUTO-2026-0100`, version `1.2`
- Generated: 2026-07-01 (originally generated against v1.0; reconciled against v1.2 — REQ-4 removed, REQ-6 added)
- Agent: `playbook-author`
