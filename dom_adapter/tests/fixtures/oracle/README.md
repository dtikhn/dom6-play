# Oracle fixtures

Raw evidence from host experiments, one JSON object per line per topic
(`prices.jsonl`, `host_matrix.jsonl`, `recruit.jsonl`, `format_bits.jsonl`),
written by `dom_adapter.oracle.experiment.Experiment.record`. Each entry
carries the experiment name, date, exe version, game, turn and the host-log
lines that justify it. `tools/oracle/promote.py <topic>` merges reviewed
entries into `src/dom_adapter/constraints/data/measured/<topic>.json`, which
the knowledge layer reads at runtime.
