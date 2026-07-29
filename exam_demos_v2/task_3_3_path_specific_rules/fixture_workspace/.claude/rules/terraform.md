---
description: Terraform conventions
paths:
  - "terraform/**/*"
---

# Terraform conventions

<!-- ── CONCEPT: load-on-match saves context ──
These IaC conventions load only for terraform/ edits — a React edit
never pays their token cost. The context window is finite; rules should
load only where they apply. See CONCEPTS.md#context-window -->

Loaded only for files under `terraform/`.

## Layout

- One root module per environment under `terraform/<env>/` —
  `dev/`, `staging/`, `prod/`.
- Shared resources go in `terraform/modules/<name>/`. Modules expose
  variables in `variables.tf`, outputs in `outputs.tf`.

## State

- Remote backend only (S3 + DynamoDB lock). No local state.
- One state file per environment. NEVER share state across `dev` / `prod`.

## Resources

- Tag every resource with at minimum `Owner`, `Environment`, `CostCenter`.
- Names use kebab-case: `acme-prod-rds-orders` not `AcmeProdRdsOrders`.

## Plans and applies

- `terraform plan -out=tfplan` then `terraform apply tfplan`. Never apply
  without a saved plan in CI.
- Drift detection runs daily — fix drift by either updating the code OR
  reverting the manual change, never both at once.
