# Visual Engineering bootstrap

The [bootstrap completion record](../../bootstrap-completion.toml) identifies the accepted operating paths and services. [The division charter](../../README.md) establishes the jurisdiction inherited from canonical Aptlantis City Hall on D:.

## Operating paths

| Work | Entry point |
| --- | --- |
| Generate themes and SVGs | [E: Logos-And-Theming](../../../PIPELINES/Logos-And-Theming/README.md) |
| Source artwork | [Creative assets](../../../CREATIVE-ASSETS/) |
| Generated collections | [Theme outputs](../../../THEME-OUTPUTS/) |
| SiYuan utilization and audit reports | [Evaluations](../../../EVALUATIONS/) |
| Local Atlas | [Bootstrap snapshot](../../../CHROMATIC-ATLAS/snapshots/bootstrap-2026-12-03/index.html) |
| MongoDB | `AptlantisVisualEngineeringMongoDB` at `mongodb://127.0.0.1:27018` |
| SiYuan | [THEME-WORKBOOK](../../../EVALUATIONS/THEME-WORKBOOK/) |
| Recovery | [Archive](../../../ARCHIVE/) |

Use the E: analyzer's default endpoint for the migrated theme catalogs. `MONGODB_URI` overrides it for a specific process. In SiYuan, select `E:\EVALUATIONS\THEME-WORKBOOK`. The installed desktop also accepts `--workspace=E:/EVALUATIONS/THEME-WORKBOOK`.

Audit sync previews use the existing E: tool and the migrated path map. The original audit manifest is preserved alongside the remapped manifest.

```powershell
python E:/EVALUATIONS/tools/sync_siyuan_audits.py `
  --workbook E:/EVALUATIONS/THEME-WORKBOOK `
  --manifest E:/EVALUATIONS/RECORDS/_runs/2026-11-18-full-audit/manifest.e-drive.json
```

## Evidence

- [Governance](governance.json) verifies nine workspace, container, and project manifests and the reciprocal D: registration.
- [File summary](file-migration.json) and [copy ledger](files.jsonl) record 178,024 source entries mapped to 121,729 verified destination files. Gen One has 63 runs, Gen Two has 42, and Gen Three has 50. Gen Two's `Aptlantis-Logo` run is outside the 41-run historical audit cohort. The ledger preserves both provenance paths for identical files shared by the E: and D: engineering copies.
- The [production source snapshot](../../../ARCHIVE/production-pipeline/) preserves the historical analyzer and generation commands. Use the ledger to resolve original paths to the migrated artwork, outputs, and evidence. The historical ungrouped output stays in `THEME-OUTPUTS\legacy`.
- [Checkout tests](pipeline-tests-final.log) and [installed-wheel tests](wheel-tests-final.log) each ran 151 tests successfully. The wheel test harness exposed source-only test helpers and verified that all 36 imported pipeline modules came from the installed wheel.
- The [fresh Ada verification](pilot-verification.json) checks 32 canonical colors, 16 targets, 152 target-file hashes, and zero contrast failures. It records one hue fallback drawn from the artwork. The [Atlas receipt](atlas.json) covers three selected runs and 31 offline examples. The [catalog comparison](../../../EVALUATIONS/siyuan-utilization-bootstrap-comparison/report.md) analyzed 104 artifacts from the E: MongoDB instance and matched their E: runs.
- [MongoDB restore](mongodb.json) compares live source and destination content, collection options, and indexes for 3,228 documents. The [analyzer round trip](mongo-analyzer-roundtrip.json) verified an idempotent derived write in a disposable namespace.
- [SiYuan offline verification](siyuan-offline-copy.json) covers 5,506 workspace files. The [live desktop verification](siyuan-live.json) covered four notebooks, 1,667 indexed audit documents, 104 theme rows, 1,560 report rows and tags, three filtered theme views, search, and a served asset. It also verified that all 2,324 migrated document files and both view data files retained their original bytes after opening. The [sync preview](siyuan-sync-preview.json) found zero new or changed reports.

## Recovery

For initial MongoDB recovery, the three verified BSON archives are under `E:\ARCHIVE\service-backups\mongo-2026-12-03`. The original endpoint remains available at `mongodb://127.0.0.1:27017`. Pause visual writers and reconcile E: writes from after cutover before reverting clients. The D: SiYuan workspace remains available at `D:\THEME-DESIGNER\THEME-WORKBOOK`. Close the E: workbook in SiYuan and preserve any newer edits before returning to that copy.

The D: engineering checkout remains available for current consumers and the existing hosting integration. The fresh specimen and Atlas checks are local evidence. Native theme acceptance and publication are tracked by the relevant project records.
