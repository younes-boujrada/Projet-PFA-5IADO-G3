"""Train an evidence-field selector with PEFT. Run with python -m src.model.train --help."""

import argparse
import json
import logging
import math
import os
import random
from pathlib import Path

import torch
from peft import LoraConfig, PeftModel, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer, get_cosine_schedule_with_warmup

from .knowledge import ROOT, documents, release_path
from .qa import FIELDS, prompt

BASE = "HuggingFaceTB/SmolLM2-135M-Instruct"
REVISION = "12fd25f77366fa6b3b4b768ec3050bf629380bac"
DEFAULT = ROOT / "artifacts" / "field-selector"
QUESTIONS = [
    ("Where is {n} located?", "Which neighborhood or venue lists {n}?"),
    ("What category is {n}?", "What kind of place is {n}?"),
    ("What are the opening hours of {n}?", "Tell me the verified hours for {n}."),
    ("What is the price of {n}?", "How much does {n} cost?"),
    ("How long is a visit to {n}?", "What visit duration is listed for {n}?"),
    ("What date is {n} scheduled for?", "Which day is the event {n}?"),
    ("Can I reserve a table at {n}?", "Does {n} have free Wi-Fi?"),
]


class Selector:
    def __init__(self, base: str = BASE, adapter: Path | None = None, training=False, quantize=False):
        device = "cuda" if torch.cuda.is_available() else "cpu"
        torch.set_num_threads(min(4, torch.get_num_threads()))
        kwargs = {"revision": REVISION} if base == BASE else {}
        self.tokenizer = AutoTokenizer.from_pretrained(base, **kwargs)
        self.tokenizer.pad_token = self.tokenizer.eos_token
        if quantize:
            if device != "cuda":
                raise ValueError("4-bit QLoRA requires a CUDA-enabled PyTorch installation")
            from transformers import BitsAndBytesConfig

            kwargs.update(
                quantization_config=BitsAndBytesConfig(
                    load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.float16
                ),
                device_map={"": 0},
            )
        model = AutoModelForCausalLM.from_pretrained(base, **kwargs)
        if not quantize:
            model = model.to(device)
        if training:
            if quantize:
                from peft import prepare_model_for_kbit_training

                model = prepare_model_for_kbit_training(model)
            model = get_peft_model(
                model,
                LoraConfig(
                    r=8,
                    lora_alpha=16,
                    lora_dropout=0.05,
                    target_modules=["q_proj", "v_proj"],
                    layers_to_transform=list(
                        range(model.config.num_hidden_layers - 4, model.config.num_hidden_layers)
                    ),
                    task_type="CAUSAL_LM",
                ),
            )
        elif adapter:
            model = PeftModel.from_pretrained(model, str(adapter))
        self.model = model
        self.labels = [self.tokenizer.encode(" " + c, add_special_tokens=False)[-1] for c in "ABCDEFG"]
        if len(set(self.labels)) != 7:
            raise ValueError("field tokens are not distinct")
        self.model.eval()

    def logits(self, texts):
        batch = self.tokenizer(texts, padding=True, return_tensors="pt", truncation=True, max_length=256).to(
            self.model.device
        )
        base = self.model.get_base_model() if isinstance(self.model, PeftModel) else self.model
        hidden = base.model(**batch, use_cache=False).last_hidden_state
        last = hidden[torch.arange(len(texts), device=hidden.device), batch.attention_mask.sum(1) - 1]
        return torch.nn.functional.linear(last, base.get_output_embeddings().weight[self.labels]).float()

    @torch.inference_mode()
    def predict(self, texts):
        return [FIELDS[i] for i in self.logits(texts).argmax(-1).tolist()]


def examples(records, limit):
    rng = random.Random(32)
    rows = records.copy()
    rng.shuffle(rows)
    result = []
    for i, r in enumerate(rows[:limit]):
        label = i % 7
        q = rng.choice(QUESTIONS[label]).format(n=r["name"])
        result.append((prompt(r, q), label))
    return result


def train(args):
    random.seed(32)
    torch.manual_seed(32)
    release = release_path()
    train_rows = examples(documents(release, "train"), args.samples)
    val = examples(documents(release, "validation"), args.validation_samples)
    net = Selector(args.base, training=True, quantize=args.four_bit)
    opt = torch.optim.AdamW((p for p in net.model.parameters() if p.requires_grad), lr=args.lr)
    sched = get_cosine_schedule_with_warmup(
        opt, 1, math.ceil(len(train_rows) / (args.batch * args.accum)) * args.epochs
    )
    best = float("inf")
    stale = 0
    history = []
    args.output.mkdir(parents=True, exist_ok=True)
    for epoch in range(args.epochs):
        random.shuffle(train_rows)
        net.model.train()
        opt.zero_grad()
        for i in range(0, len(train_rows), args.batch):
            inputs, labels = zip(*train_rows[i : i + args.batch])
            logits = net.logits(list(inputs))
            loss = torch.nn.functional.cross_entropy(logits, torch.tensor(labels, device=logits.device))
            (loss / args.accum).backward()
            if (i // args.batch + 1) % args.accum == 0 or i + args.batch >= len(train_rows):
                torch.nn.utils.clip_grad_norm_(net.model.parameters(), 1)
                opt.step()
                sched.step()
                opt.zero_grad()
        net.model.eval()
        total = 0
        with torch.inference_mode():
            for i in range(0, len(val), args.batch):
                inputs, labels = zip(*val[i : i + args.batch])
                out = net.logits(list(inputs))
                total += torch.nn.functional.cross_entropy(
                    out, torch.tensor(labels, device=out.device), reduction="sum"
                ).item()
        measured = total / len(val)
        history.append(measured)
        logging.info("epoch=%s validation_loss=%.4f", epoch + 1, measured)
        if measured < best - 1e-4:
            best = measured
            stale = 0
            net.model.save_pretrained(args.output)
        else:
            stale += 1
        if stale >= args.patience:
            break
    config = args.output / "adapter_config.json"
    data = json.loads(config.read_text())
    data["base_model_name_or_path"] = BASE
    data["revision"] = REVISION
    config.write_text(json.dumps(data, indent=2), encoding="utf8")
    (args.output / "run.json").write_text(
        json.dumps(
            dict(
                base=BASE,
                revision=REVISION,
                release=release.name,
                training_examples=len(train_rows),
                validation_examples=len(val),
                validation_loss=history,
                best_loss=best,
                optimizer="AdamW",
                scheduler="cosine",
                seed=32,
                lr=args.lr,
                batch=args.batch,
                accum=args.accum,
                patience=args.patience,
                four_bit=args.four_bit,
            ),
            indent=2,
        ),
        encoding="utf8",
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=os.getenv("CASA_SELECTOR_BASE", BASE))
    ap.add_argument("--output", type=Path, default=DEFAULT)
    ap.add_argument("--four-bit", action="store_true")
    for name, value in [
        ("samples", 224),
        ("validation-samples", 56),
        ("epochs", 4),
        ("batch", 4),
        ("accum", 2),
        ("patience", 2),
    ]:
        ap.add_argument("--" + name, type=int, default=value)
    ap.add_argument("--lr", type=float, default=0.001)
    train(ap.parse_args())
