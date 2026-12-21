# Casa Fjib held-out evaluation

Release `v1-ff5c0e8c266e`. One field question per held-out entity (492), plus three out-of-domain cases. The training and validation sets exclude these entity groups. Catalog records remain retrievable at inference time.

| System | Exact match incl. citation | Token F1 | ROUGE-L F1 | MiniLM cosine | Answered | Unsupported claims | Missed answerable |
|---|---:|---:|---:|---:|---:|---:|---:|
| Base + retrieval | 0.212 | 0.220 | 0.220 | 0.269 | 342 | 0 | 107 |
| Base + retrieval + guard | 0.451 | 0.451 | 0.451 | 0.464 | 59 | 0 | 272 |
| LoRA + retrieval + guard | 0.448 | 0.448 | 0.448 | 0.462 | 58 | 0 | 273 |

Expected abstentions: 164 of 495. Model training examples: 70; validation examples: 21. Validation losses: [2.4115609668550038, 2.2000817230769565, 2.1647386096772694].

Exact match requires the correct requested field value and source ID, or the specified abstention. Faithfulness checks every non-abstaining claim against its cited record using the closed field renderer. A wrong-field answer can be faithful and still fail exact match. Abstentions do not count as factual claims.

This is a named-record, templated QA benchmark. It does not establish open-ended conversational accuracy, real-world truth of estimated prices, or accuracy in every language. Compare the two guarded rows to isolate the measured effect of LoRA. Source data errors remain possible.
