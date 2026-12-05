# real-v2 validation and handoff

Fetched on 4 December 2026 from the pinned public URLs and Optimism Mainnet endpoints in `seed/source_manifest.json`. The reporting cutoff remains 1 December 2026. `real-v2` is a new frozen capture; `demo-v1` and the synthetic test fixtures remain available separately. The canonical bundle is `data/processed/real-v2/bundle.json`, with matching Member 2 and Member 4 exports beside it.

## Source checks

- The five pinned Optimism S8 DevTooling results files and seven pinned OSS Directory files were fetched again. All 12 raw hashes match the corresponding `demo-v1` captures. The 45 normalized grant award facts match the old snapshot.
- The pipeline freshly fetched Blockscout token-transfer pages and Optimism RPC chain ID, transaction, receipt and block data. All eight exported transfer events match their old immutable fields (chain, transaction, log, addresses, token, raw units, block and timestamp). The RPC response hashes match; eight Blockscout response bodies changed, but the normalized transfer facts did not.
- The new snapshot contains 139 captures: 136 successful and three HTTP 404 responses. Twelve captures are new GitHub pages; seven former GitHub 403 captures now succeed. Three deps.dev dependency endpoints still return 404 for `prettier-plugin-solidity@2.5.0`, `solady@0.1.27` and `ws@8.23.1`. These are missing observations, not evidence of zero dependencies.
- `data/processed/real-v2/source_comparison.json` records each capture's old/new status and hash plus row-by-row grant and transfer comparisons. A changed dynamic response body is recorded as `CHANGED_RESPONSE`, not silently treated as identical.

## Conservative funding method

Method `evidence-v2.0.0` requires a configured disburser, Optimism chain and approved OP/OPx asset, date consistency where an actual award date exists, and an explicit payout transaction reference before marking a particular grant payment `DOCUMENTED`. Equal amount alone cannot select a grant period. The source results have no observed award date, so the configured S8 period anchors are no longer exported as award timestamps. Award-only edges flag when `observed_at` is source fetch time.

The refreshed eight transfer events are on-chain verified, but no grant row supplies an explicit payout reference. Therefore all 45 awards remain allocation records, not confirmed period payments. Of 20 package funding inputs, 10 are `UNKNOWN` and 10 are `INSUFFICIENT_DATA`; all `known_attributed_amount` fields are null. The old snapshot's 25,000/100,000/125,000 OP package allocations are historical v1 method output and must not be presented as confirmed by v2. In particular, the Solhint amount match still does not resolve the wallet discrepancy. Project receipts and grant-period assignment should be shown separately.

## Reproduction and limits

`validate-release --snapshot-id real-v2` checks 139/139 raw hashes, 178 evidence pointers, source URLs, transfer RPC plus explorer provenance, and exact Member 2/4 export consistency. Two offline rebuilds produced the same canonical bundle hash:

`227c0f1e4c6811ceb2dc599cbfd2e12040bf34bd2b103af2da3c6580f2126de1`

The full Member 1 test suite passes (39 tests). This is a verified selected-transaction snapshot, not a full wallet-history census. The code still uses curated project mappings and candidate transaction hashes; published disbursement schedules, missing dependency versions, time-bounded GitHub activity, and package-level payment splits remain unresolved. No Member 2–4 implementation directories exist in this checkout, so their runtime consumers are not integrated or tested here. A bundle hash proves byte integrity, not independent truth of every source statement.

Before using this for a funding-gap ranking, obtain a published grant-to-payout reference or reviewed payment evidence, resolve the Solhint wallet conflict, and distinguish public activity counts from release permissions. Keep unknown external/private funding as null.
