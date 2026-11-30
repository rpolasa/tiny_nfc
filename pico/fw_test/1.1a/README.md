# fw_test/1.1a — RC522 SPI timing fix (29 Nov 2026, M6 finding)

Symptom on 1.1: single `rd reg` reads/writes correct (VersionReg 82, write/read-back OK), but every
back-to-back sequence wrong: `rd init` version=EE, `rd cfg` txask=AA drive=10, every REQA `coll errreg=8C`
(CollErr + CRCErr + WrErr). Cause: the driver toggled NSS within ~7 ns between SPI transfers at 150 MHz,
below the MFRC522's NSS high / set-up / hold times, so the chip merged accesses.

1.1a (rc522.c only + version string):
- >= 200 ns NSS set-up and hold around every transfer, >= 1 us NSS high between transfers
- `rd init [kHz]` SPI rate (100..10000, default 4000); answer shows the rate actually set
- `rd spitest [n]` back-to-back write/read-back of ModWidthReg + TReloadRegL and VersionReg re-read,
  n rounds (default 256): errors=0 is the M6 SPI self-check

Tag code (core 1) unchanged: test_slots 300k OK, test_codec PASS, test_host PASS. Build: no warnings.
sha256 tiny_nfc_pico_1.1a.uf2: 1e085a025b46444c4ad5b5ce5795d31302d637184cd89546eda49e37f8088426
