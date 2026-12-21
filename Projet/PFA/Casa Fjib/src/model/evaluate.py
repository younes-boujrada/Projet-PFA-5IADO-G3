"""Evaluate every held-out entity plus unsupported questions; preserve per-case evidence."""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter
from dataclasses import asdict
from pathlib import Path

import numpy as np

from .knowledge import ABSTAIN, ROOT, catalog_index, documents, embedding_model, release_path, tokens
from .qa import Answer, fact, prompt, render, requested_field, retrieve_one
from .train import BASE, DEFAULT, Selector

TEMPLATES = {
    "location": "Where is {n}?",
    "category": "Which category describes {n}?",
    "price": "Give me the price for {n}.",
    "hours": "What opening hours are recorded for {n}?",
    "duration": "What is the typical visit duration at {n}?",
    "date": "On what date is {n} scheduled?",
    "unknown": "Can you book a room at {n}?",
}


def metrics(expected: str, actual: str) -> tuple[float, float]:
    a, b = tokens(expected), tokens(actual)
    count = sum((Counter(a) & Counter(b)).values())
    row = [0] * (len(b) + 1)
    for token in a:
        prev = row.copy()
        for j, other in enumerate(b, 1):
            row[j] = prev[j - 1] + 1 if token == other else max(prev[j], row[j - 1])
    return 2 * count / max(1, len(a) + len(b)), 2 * row[-1] / max(1, len(a) + len(b))


def evaluate(base: str, adapter: Path, output: Path) -> None:
    release = release_path()
    index = catalog_index(release)
    cases = []
    run = json.loads((adapter / "run.json").read_text())
    if run["release"] != release.name:
        raise ValueError("Adapter belongs to another release")
    test = documents(release, "test")
    for i, record in enumerate(test):
        field = (
            "date"
            if record["kind"] == "event"
            else ["category", "location", "price", "duration", "hours", "unknown"][i % 6]
        )
        q = TEMPLATES[field].format(n=record["name"])
        expected = render(record, field, 1).answer
        cases.append(dict(query=q, source=record["id"], field=field, gold=expected))
    for q in [
        "Who won the World Cup?",
        "Price of the imaginary Atlantis Lunar Observatory?",
        "Give me a weather forecast for Mars.",
    ]:
        cases.append(dict(query=q, source=None, field="unknown", gold=ABSTAIN))
    rows = []
    inputs = []
    for case in cases:
        record, score = retrieve_one(index, case["query"])
        rows.append((record, score))
        inputs.append(prompt(record, case["query"]) if record else "Unavailable")

    def infer(net):
        preds = []
        for i in range(0, len(inputs), 8):
            preds.extend(net.predict(inputs[i : i + 8]))
        return preds

    net = Selector(base)
    prior = infer(net)
    from peft import PeftModel

    net.model = PeftModel.from_pretrained(net.model, str(adapter))
    net.model.eval()
    post = infer(net)
    summary = {}
    for name, preds, guard in [
        ("Base + retrieval", prior, False),
        ("Base + retrieval + guard", prior, True),
        ("LoRA + retrieval + guard", post, True),
    ]:
        values = []
        texts = []
        gold_texts = []
        answered = 0
        unsupported = 0
        missed = 0
        for case, (record, score), pred in zip(cases, rows, preds):
            answer = Answer()
            if record and (not guard or requested_field(case["query"]) == pred):
                answer = render(record, pred, score)
            correct = answer.answer == case["gold"]
            faithful = True
            if answer.source_id:
                answered += 1
                # Closed answer language: exact stored field rendering and exact retrieved ID.
                src = index.by_id.get(answer.source_id)
                faithful = (
                    src is not None
                    and record["id"] == answer.source_id
                    and fact(src, answer.field) is not None
                    and answer.answer == render(src, answer.field, 1).answer
                )
                unsupported += not faithful
            elif case["gold"] != ABSTAIN:
                missed += 1
            # Compare content with citations scored independently via exact match / entailment.
            a = answer.answer.split(" [")[0]
            g = case["gold"].split(" [")[0]
            values.append((correct, *metrics(g, a)))
            texts.append(a)
            gold_texts.append(g)
            case[name] = {**asdict(answer), "entailed": faithful, "exact": correct}
        unique = sorted(set(texts + gold_texts))
        emb = dict(zip(unique, embedding_model().encode(unique, normalize_embeddings=True)))
        em, f1, rouge = np.mean(values, axis=0)
        summary[name] = [
            em,
            f1,
            rouge,
            np.mean([np.dot(emb[a], emb[g]) for a, g in zip(texts, gold_texts)]),
            answered,
            unsupported,
            missed,
        ]
    output.mkdir(parents=True, exist_ok=True)
    (output / "eval_cases.jsonl").write_text(
        "".join(json.dumps(x, ensure_ascii=False) + "\n" for x in cases), encoding="utf8"
    )
    text = [
        "# Casa Fjib held-out evaluation",
        "",
        f"Release `{release.name}`. One field question per held-out entity ({len(test)}), plus three out-of-domain cases. The training and validation sets exclude these entity groups. Catalog records remain retrievable at inference time.",
        "",
        "| System | Exact match incl. citation | Token F1 | ROUGE-L F1 | MiniLM cosine | Answered | Unsupported claims | Missed answerable |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, vals in summary.items():
        text.append(
            "| "
            + name
            + " | "
            + " | ".join([f"{x:.3f}" for x in vals[:4]] + [str(x) for x in vals[4:]])
            + " |"
        )
    text += [
        "",
        f"Expected abstentions: {sum(x['gold'] == ABSTAIN for x in cases)} of {len(cases)}. Model training examples: {run['training_examples']}; validation examples: {run['validation_examples']}. Validation losses: {run['validation_loss']}.",
        "",
        "Exact match requires the correct requested field value and source ID, or the specified abstention. Faithfulness checks every non-abstaining claim against its cited record using the closed field renderer. A wrong-field answer can be faithful and still fail exact match. Abstentions do not count as factual claims.",
        "",
        "This is a named-record, templated QA benchmark. It does not establish open-ended conversational accuracy, real-world truth of estimated prices, or accuracy in every language. Compare the two guarded rows to isolate the measured effect of LoRA. Source data errors remain possible.",
    ]
    (output / "eval_summary.md").write_text("\n".join(text) + "\n", encoding="utf8")
    print("\n".join(text))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--base", default=os.getenv("CASA_SELECTOR_BASE", BASE))
    p.add_argument("--adapter", type=Path, default=DEFAULT)
    p.add_argument("--output", type=Path, default=ROOT / "reports")
    a = p.parse_args()
    evaluate(a.base, a.adapter, a.output)

