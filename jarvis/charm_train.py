"""LAB-009B/C. No ML imports on the curriculum, ballot or offline review paths."""
from contextlib import contextmanager
from importlib.metadata import version
import json
import math
import os
from pathlib import Path
import random
from tempfile import TemporaryDirectory

from . import runtime as rt
from .lab003 import check

PIN = rt.ROOT/"labs/qwen3-8b.json"
PACKAGES = rt.ROOT/"labs/charm-requirements.txt"
SETTINGS = dict(rank=8, alpha=16, targets=["q_proj", "v_proj"], accumulation=4,
                sft_lr=1e-4, dpo_lr=5e-6, beta=0.1, limit=512, seed=909)
SAMPLING = dict(temperature=0.7, top_p=0.9, top_k=20, repetition_penalty=1.05)


def checkpoint(path=None):
    pin = json.loads(PIN.read_bytes())
    if path is None:
        home = Path(os.environ.get("HF_HOME", Path.home()/".cache/huggingface"))
        hub = Path(os.environ.get("HF_HUB_CACHE", home/"hub"))
        snapshots = hub/"models--Qwen--Qwen3-8B"/"snapshots"
        path = snapshots/pin["revision"]
        if not path.is_dir():
            candidates = sorted(snapshots.glob("*/model.safetensors.index.json"))
            check(len(candidates) == 1, "Pass --base PATH to a local Qwen/Qwen3-8B snapshot. No automatic download.")
            path = candidates[0].parent
    folder = Path(path).expanduser().resolve()
    for name, expected in pin["sha256"].items():
        file = folder/name
        check(file.is_file() and rt.digest(file) == expected, f"Missing or non-stock file {file}. See {PIN}.")
    return folder


@contextmanager
def stock_files(path):
    """Expose only checked files to HF, including when other adapters sit alongside."""
    with TemporaryDirectory() as tmp:
        for name in json.loads(PIN.read_bytes())["sha256"]:
            (Path(tmp)/name).symlink_to(path/name)
        yield tmp


def environment():
    for line in PACKAGES.read_text().splitlines():
        if line and not line.startswith("#"):
            name, want = line.split("==")
            check(version(name).split("+")[0] == want, "Expected "+line)
    import torch
    check(torch.cuda.is_available() and torch.cuda.is_bf16_supported(), "A BF16 CUDA GPU is required for QLoRA")
    return dict(gpu=torch.cuda.get_device_name(0), cuda=torch.version.cuda, torch=torch.__version__,
                versions={name: version(name) for name in ("transformers", "peft", "accelerate",
                          "bitsandbytes", "safetensors", "tokenizers", "huggingface-hub")})


def load(path):
    import torch
    from peft import prepare_model_for_kbit_training
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
    torch.manual_seed(SETTINGS["seed"])
    quant = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                              bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_use_double_quant=True)
    with stock_files(path) as folder:
        tok = AutoTokenizer.from_pretrained(folder, local_files_only=True, trust_remote_code=False)
        base = AutoModelForCausalLM.from_pretrained(
            folder, quantization_config=quant, device_map={"": 0}, dtype=torch.bfloat16,
            local_files_only=True, trust_remote_code=False, use_safetensors=True)
    check(base.is_loaded_in_4bit and base.config.model_type == "qwen3" and tok.eos_token_id == 151645,
          "Expected Qwen3 NF4 and the Qwen3 chat tokenizer")
    return tok, prepare_model_for_kbit_training(base, use_gradient_checkpointing=False)


def attach(base, adapter=None, train=True):
    from peft import LoraConfig, PeftModel, get_peft_model
    if adapter is None:
        config = LoraConfig(task_type="CAUSAL_LM", r=SETTINGS["rank"], lora_alpha=SETTINGS["alpha"],
                            target_modules=SETTINGS["targets"], bias="none", lora_dropout=0.0)
        model = get_peft_model(base, config)
    else:
        model = PeftModel.from_pretrained(base, str(adapter), is_trainable=train, local_files_only=True)
    if train:
        model.config.use_cache = False
        model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
        # DPO compares against a snapshot of exactly this policy. No dropout.
        model.train()
    else:
        model.eval()
    return model


def prefix(tok, messages):
    prompt = tok.apply_chat_template(messages, tokenize=False, add_generation_prompt=True, enable_thinking=False)
    check(prompt.endswith("<think>\n\n</think>\n\n"), "Missing non-thinking generation prefix")
    return tok.encode(prompt, add_special_tokens=False)


def example(tok, messages, answer):
    start = prefix(tok, messages)
    target = tok.encode(answer, add_special_tokens=False)
    check(target and len(start)+len(target)+1 <= SETTINGS["limit"], "Empty or overlong training example")
    check(set(target).isdisjoint(tok.all_special_ids), "Special token in completion")
    return start, target+[tok.eos_token_id]


def logp(model, item):
    """Sum next-token log probabilities only for the completion, including EOS."""
    import torch
    start, target = item
    ids = torch.tensor([start+target], device=model.device)
    logits = model(input_ids=ids[:, :-1], use_cache=False).logits[:, len(start)-1:, :]
    return -torch.nn.functional.cross_entropy(logits[0].float(), ids[0, len(start):], reduction="sum")


def preference_loss(policy, reference, beta):
    from torch.nn.functional import logsigmoid
    return -logsigmoid(beta*(policy-reference))


def fit(model, examples, dpo, epochs, output):
    """Microbatch one. The DPO reference is the initial SFT policy, fixed before the first step."""
    import torch
    check(examples and 1 <= epochs <= 5, "Need training examples and 1–5 epochs")
    parameters = [p for p in model.parameters() if p.requires_grad]
    check(parameters and all(".lora_" in k for k, p in model.named_parameters() if p.requires_grad),
          "Only LoRA parameters may be trained")
    lr = SETTINGS["dpo_lr" if dpo else "sft_lr"]
    optimizer = torch.optim.AdamW(parameters, lr=lr, weight_decay=0.0)
    initial = [p.detach().clone() for p in parameters]
    references = []
    if dpo:
        # Stock Qwen3 and our adapter both have zero dropout. Keep the same
        # training kernels for reference and policy (avoid inference packing).
        with torch.no_grad():
            for good, bad in examples:
                references.append(float(logp(model, good)-logp(model, bad)))
    rng = random.Random(SETTINGS["seed"])
    size, losses = SETTINGS["accumulation"], []
    for epoch in range(epochs):
        order = list(range(len(examples)))
        rng.shuffle(order)
        for offset in range(0, len(order), size):
            batch = order[offset:offset+size]
            optimizer.zero_grad(set_to_none=True)
            total = 0.0
            for i in batch:
                if dpo:
                    good, bad = examples[i]
                    margin = logp(model, good)-logp(model, bad)
                    loss = preference_loss(margin, references[i], SETTINGS["beta"])
                else:
                    loss = -logp(model, examples[i])/len(examples[i][1])
                value = loss.detach().item()
                check(math.isfinite(value), "Non-finite training loss")
                total += value
                (loss/len(batch)).backward()
            torch.nn.utils.clip_grad_norm_(parameters, 1.0, error_if_nonfinite=True)
            optimizer.step()
            losses.append(total/len(batch))
            print(f"Epoch {epoch+1} · step {len(losses)} · loss {losses[-1]:.5f}", flush=True)
    with torch.no_grad():
        check(torch.stack([torch.isfinite(p).all() for p in parameters]).all().item(), "Non-finite adapter")
        delta = torch.stack([(p-q).float().abs().max() for p, q in zip(parameters, initial, strict=True)]).max().item()
        check(delta > 0, "No adapter weight changed")
    model.peft_config["default"].base_model_name_or_path = "Qwen/Qwen3-8B"
    model.save_pretrained(output, safe_serialization=True, save_embedding_layers=False)
    return dict(losses=losses, reference_margins=references, max_update=delta,
                parameters=sum(p.numel() for p in parameters))


def generate(tok, model, messages, seed, limit):
    import torch
    torch.manual_seed(seed)
    ids = torch.tensor([prefix(tok, messages)], device=model.device)
    with torch.inference_mode():
        out = model.generate(input_ids=ids, attention_mask=torch.ones_like(ids), do_sample=True,
                             max_new_tokens=limit, use_cache=True, **SAMPLING)[0, ids.shape[1]:]
    eos = model.generation_config.eos_token_id
    stopped = out[-1].item() in (eos if isinstance(eos, list) else [eos])
    text = tok.decode(out[:-1] if stopped else out, skip_special_tokens=False)
    return dict(answer=text, reason="stop" if stopped else "length", tokens=len(out))
