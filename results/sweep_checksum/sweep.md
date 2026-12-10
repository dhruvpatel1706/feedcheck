# Checksum compare: cost against bucket shape (all_faults, seeds 0-2, mean per episode)

| Variant | Rows read at source | vs full compare | Rows transferred | vs full compare | Hashes transferred | Wrong rows at end |
|---|---|---|---|---|---|---|
| watermark `>=` only | 5,799.3 | 0.05x | 5,799.3 | 5.3% | 0 | 1,118.7 |
| full compare | 109,470.3 | 1.00x | 109,470.3 | 100.0% | 0 | 0 |
| checksum top=16 fanout=2 leaf=16 | 124,519.3 | 1.14x | 20,848.3 | 19.0% | 6,631 | 0 |
| checksum top=32 fanout=2 leaf=16 | 151,064.7 | 1.38x | 20,848.3 | 19.0% | 5,039.3 | 0 |
| checksum top=64 fanout=4 leaf=16 | 167,144 | 1.53x | 20,848.3 | 19.0% | 4,399.3 | 0 |
| checksum top=256 fanout=4 leaf=16 | 238,772.3 | 2.18x | 20,848.3 | 19.0% | 4,302.3 | 0 |
| checksum top=1024 fanout=8 leaf=16 | 260,731.3 | 2.38x | 20,848.3 | 19.0% | 4,581.3 | 0 |
| checksum top=64 fanout=4 leaf=8 | 175,008.7 | 1.60x | 13,664 | 12.5% | 6,389 | 0 |
