---
base_model: HuggingFaceTB/SmolLM2-135M-Instruct
library_name: peft
pipeline_tag: text-generation
tags:
- lora
- grounded-retrieval
---

# Casa Fjib field selector

This adapter selects one catalog field used by Casa Fjib's typed answer renderer. It is never allowed to generate catalog facts. The backend retrieves and validates a record, then emits the value and exact source ID.

The adapter is tied to the processed release recorded in `run.json`. Re-train it after changing the release. For reproducible evaluation, run `python -m src.model.evaluate`.
