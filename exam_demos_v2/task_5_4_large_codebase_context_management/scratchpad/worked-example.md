# Scratchpad — worked-example

Created: 2026-07-02T10:02:09.600873+00:00


## phase_1_orient
- Entry point is cmd/server/main.go (cobra root command)
- Config loaded from config/server.yaml via viper
- HTTP routes registered in internal/api/router.go

## phase_2_refund_flow
- POST /v1/refund → internal/api/refund.go::Create
- Create() calls service.RefundService.Process (internal/service/refund.go:42)
- Process() wraps a DB transaction with repo.RefundRepo.Insert + ledger.Debit
- Validation lives in internal/validate/refund.go; amount > 0, currency in allowlist

## phase_3_bug_hunt
- validate.Refund() returns nil for amount == 0 — boundary off by one
- Found 1 test (refund_test.go::TestNegative) covering negative but NOT zero
- ledger.Debit treats 0 as a no-op — silent acceptance compounds the bug
