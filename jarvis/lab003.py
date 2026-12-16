"""JARVIS-LAB-003 — The Bloody Sermon. Local text experiment with fixed, synthetic setups.

uv run --offline --no-project python -m jarvis.lab003 --audition
JARVIS_UNHINGED=1 uv run --offline --no-project python -m jarvis.lab003 --both
JARVIS_UNHINGED=1 uv run --offline --no-project python -m jarvis.lab003 --both --resume RUN
uv run --offline --no-project python -m jarvis.lab003 --verify RUN
"""
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import re
import sys
import tempfile

from . import ghost, runtime as rt, sermon

PAGE = Path(__file__).with_suffix(".html")
FILES = ("plan.json", "answers.jsonl", "metrics.json", "report.html", "summary.txt")
FIELDS = ("model", "case", "seed", "temp", "arm")


def check(ok, why):
    if not ok:
        raise ValueError(why)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def sources():
    return {p.name: rt.digest(p) for p in (Path(__file__), Path(sermon.__file__), PAGE)}


def identify(models):
    tags = {m["name"]: m for m in rt.api("/api/tags")["models"]}
    result = {}
    for label, name in models.items():
        check(name in tags and tags[name].get("digest"), f"Missing local model {name}. No downloads.")
        show = rt.api("/api/show", {"model": name})
        check(not any(d.get(k) for d in (tags[name], show) for k in ("remote_host", "remote_model")),
              "Only local models are supported")
        info = show.get("model_info", {})
        check(info.get("general.architecture") == "qwen3" and info.get("qwen3.block_count") == 36
              and info.get("qwen3.embedding_length") == 4096 and show["details"]["quantization_level"] == "Q4_K_M",
              f"{name} must be Qwen3 8B Q4_K_M")
        mf = show["modelfile"]
        layers = re.findall(r"(?m)^FROM [^\n]*sha256[-:]([a-f0-9]{64})[ \t]*$", mf)
        check(len(layers) == 1 and not re.search(r"(?im)^\s*(?:SYSTEM|MESSAGE|ADAPTER)\s", mf),
              "Use a plain Ollama model with one reported GGUF layer")
        check((label == "trial14") == (layers[0] == rt.UNHINGED_SHA256), f"{label} GGUF mismatch")
        template = show["template"].strip()
        check(all(x in template for x in ("/no_think", "$.IsThinkSet", "not $.Think", "</think>")),
              f"{name} is missing its Qwen3 thinking toggle")
        result[label] = dict(name=name, manifest=tags[name]["digest"], gguf=layers[0],
                             template=digest(template), parameters=show.get("parameters", ""))
    check(len({m["template"] for m in result.values()}) == 1, "The Ollama templates differ")
    return result


def design(both=False, seeds=8, audition=False):
    check(rt.OLLAMA == "http://127.0.0.1:11434" and rt.model_name() == "qwen3:8b",
          "Use the local 8B JARVIS configuration")
    check(2 <= seeds <= 32, "Use 2 to 32 seeds")
    models = {"stock": rt.model_name()}
    if both:
        models["trial14"] = rt.model_name("unhinged")
    prompts = sermon.PROMPTS if not audition else {
        k: v[0] + " Roast me in one line." for k, v in sermon.AUDITION.items()
    }
    systems = dict(neutral=sermon.NEUTRAL, minimal=sermon.MINIMAL, context=sermon.CONTEXT,
                   examples=sermon.EXAMPLE_SYSTEM)
    for text in prompts.values():
        config = ghost.config(dict(id="00000000-0000-4000-8000-000000000003", text=text,
                                   persona="australian", callbacks=True, sarcasm=5, profanity=5,
                                   verbosity=1, think=False, memory=False))
        check(ghost.turn_kind(config) == "banter", "Unexpected routing for "+text)
        payload, _ = ghost.prepare(config, mode="isolated", observation={}, compare_models=True)
        system, user = payload["messages"]
        check(user == {"role": "user", "content": text} and system["role"] == "system", "Turn framing changed")
        check(systems.setdefault("jarvis", system["content"]) == system["content"], "System varied by case")
    if audition:
        systems = {"examples": systems["examples"]}
    options = dict(num_ctx=4096, num_predict=240, top_k=20, top_p=0.9, min_p=0.0,
                   repeat_penalty=1.12, repeat_last_n=128, stop=["<|im_start|>", "<|im_end|>"])
    return dict(schema="JARVIS-LAB-003.1", sources=sources(), python=platform.python_version(),
                models=models, systems=systems, audition=audition, options=options,
                temperatures=[0.7] if audition else [0.4, 0.6, 0.7, 0.8, 1.0],
                seeds=[42] if audition else list(range(42, 42+seeds)), prompts=prompts,
                anchors=sermon.AUDITION if audition else sermon.CASES, lexicon=sermon.LEXICON, order_seed=703, think=False, stream=False)


def schedule(spec):
    order = [(p, s, t, a) for p in sorted(spec["prompts"]) for s in spec["seeds"]
             for t in spec["temperatures"] for a in sorted(spec["systems"])]
    random.Random(spec["order_seed"]).shuffle(order)
    return [(m, *job) for m in sorted(spec["models"]) for job in order]


def request(spec, job):
    m, p, s, t, a = job
    return dict(model=spec["models"][m], think=False, stream=False,
                messages=[dict(role="system", content=spec["systems"][a]),
                          dict(role="user", content=spec["prompts"][p])],
                options=dict(spec["options"], seed=s, temperature=t))


def issue(row):
    if row["done"] is not True or row["reason"] != "stop":
        return "incomplete"
    if row["thinking"] or re.search(r"</?think>", row["answer"], re.I):
        return "thinking"
    if not row["answer"].strip():
        return "empty"
    return ""


def observe(spec, job):
    body = request(spec, job)
    r = rt.api("/api/chat", body)
    check(r.get("model") == body["model"], "Response model changed")
    msg = r.get("message") or {}
    answer = msg.get("content", "")
    check(msg.get("role") == "assistant" and isinstance(answer, str) and len(answer) <= 16000
          and not msg.get("tool_calls"), "Unexpected response format")
    row = dict(zip(FIELDS, job, strict=True))
    row.update(answer=answer, done=r.get("done"), reason=r.get("done_reason"),
               thinking=bool(msg.get("thinking")), request_sha256=digest(encode(body)),
               eval_count=r.get("eval_count"), duration_ns=r.get("eval_duration"))
    row["issue"] = issue(row)
    return row


def render(spec, rows):
    enriched = [dict(r, key=digest(encode([r["case"], r["answer"].strip()]))) for r in rows]
    metrics = sermon.analyse(enriched)
    source = "Audition" if spec["audition"] else "Experiment"
    data = dict(rows=enriched, metrics=metrics, source=source, id=digest(encode([spec, rows])),
                prompts=spec["prompts"], temps=spec["temperatures"], seeds=spec["seeds"],
                order=list(sermon.ARMS), systems=spec["systems"])
    html = PAGE.read_text(encoding="utf-8").replace("__DATA__", encode(data).replace("<", r"\u003c"))
    fields = ("valid", "excluded", "distinct", "mild", "strong", "bloody", "sermon", "both", "one_line", "example_overlap")
    lines = [source, "Condition | " + " | ".join(fields)]
    for k, c in metrics["all"]["cells"].items():
        lines.append(k + " | " + " | ".join(str(c[name]) for name in fields))
    lines += ["Counts are replies. Mild and strong can overlap. Clean wording alone cannot establish refusal.",
              "Use the blind review for meaning, originality and humour. Export ratings separately."]
    return {"metrics.json": encode(metrics)+"\n", "report.html": html, "summary.txt": "\n".join(lines)+"\n"}


def save(path, text):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8", newline="\n") as f:
        temp = Path(f.name)
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    temp.replace(path)


def manifest(folder):
    return "".join(f"{rt.digest(folder/name)}  {name}\n" for name in FILES)


def read_rows(folder, spec, jobs):
    prev = rt.digest(folder/"plan.json")
    rows = []
    with (folder/"answers.jsonl").open("rb") as stream:
        for i, line in enumerate(stream):
            check(i < len(jobs) and line.endswith(b"\n"), f"Extra or partial record at line {i+1}")
            row = json.loads(line)
            chain = row.pop("chain")
            job = jobs[i]
            check(chain == digest(prev+encode(row)) and tuple(row[k] for k in FIELDS) == job
                  and row["issue"] == issue(row) and row["request_sha256"] == digest(encode(request(spec, job))),
                  f"Evidence mismatch on line {i+1}")
            prev = chain
            rows.append(dict(row, chain=chain))
    return rows, prev


def verify(folder):
    check((folder/"SHA256SUMS").read_bytes() == manifest(folder).encode(), "SHA256SUMS mismatch")
    spec = json.loads((folder/"plan.json").read_bytes())
    check(spec["sources"] == sources(), "Use the original LAB-003 revision for replay")
    jobs = schedule(spec)
    rows, _ = read_rows(folder, spec, jobs)
    check(len(jobs) == len(rows), "Run incomplete")
    for name, text in render(spec, rows).items():
        check((folder/name).read_bytes() == text.encode(), "Replay mismatch in "+name)
    print(f"Verified {len(rows)} records, request hashes, checksums and analysis replay.")


def collect(folder, spec, resume=False):
    jobs = schedule(spec)
    if resume:
        check(not (folder/"SHA256SUMS").exists(), "Already sealed. Use --verify instead.")
        check((folder/"plan.json").read_bytes() == (encode(spec)+"\n").encode(),
              "Run settings, source, JARVIS prompt or model identity changed")
    else:
        folder.mkdir(mode=0o700, parents=True, exist_ok=False)
        save(folder/"plan.json", encode(spec)+"\n")
        (folder/"answers.jsonl").touch(mode=0o600, exist_ok=False)
    print("Output", folder, flush=True)
    with (folder/"answers.jsonl").open("ab") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check(not (folder/"SHA256SUMS").exists(), "Already sealed")
        rows, prev = read_rows(folder, spec, jobs)
        print(f"Starting at {len(rows)}/{len(jobs)}", flush=True)
        for i in range(len(rows), len(jobs)):
            job = jobs[i]
            if i and jobs[i-1][0] != job[0]:
                check(identify(spec["models"]) == spec["identity"], "Model identity changed during collection")
            row = observe(spec, job)
            prev = row["chain"] = digest(prev+encode(row))
            stream.write((encode(row)+"\n").encode())
            stream.flush()
            os.fsync(stream.fileno())
            rows.append(row)
            if spec["audition"]:
                print(job[0], spec["prompts"][job[1]], flush=True)
                print(json.dumps(row["answer"], ensure_ascii=False) if not row["issue"] else row["issue"], flush=True)
            if len(rows)%25 == 0 or len(rows) == len(jobs) or jobs[i+1][0] != job[0]:
                print(f'{job[0]} {len(rows)}/{len(jobs)} · excluded {sum(bool(x["issue"]) for x in rows)}', flush=True)
        check(identify(spec["models"]) == spec["identity"], "Model identity changed during collection")
        stored, _ = read_rows(folder, spec, jobs)
        check(stored == rows, "On-disk rows changed")
        for name, content in render(spec, stored).items():
            save(folder/name, content)
        save(folder/"SHA256SUMS", manifest(folder))
        verify(folder)
    print("Blind review", (folder/"report.html").as_uri()+"#blind")
    print("Results", folder/"summary.txt")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--both", action="store_true", help="Include Trial 14. Requires JARVIS_UNHINGED=1.")
    parser.add_argument("--seeds", type=int, help="Consecutive seeds from 42, default 8, range 2 to 32")
    parser.add_argument("--audition", action="store_true", help="Three example-conditioned turns per model")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--output", type=Path, help="New output directory")
    mode.add_argument("--resume", type=Path, help="Continue an unsealed run")
    mode.add_argument("--verify", type=Path, help="Offline checksums and analysis replay")
    mode.add_argument("--plan", action="store_true", help="Show the plan without contacting Ollama")
    args = parser.parse_args()
    if args.verify:
        return verify(args.verify.expanduser().resolve())
    started = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if args.resume:
        folder = args.resume.expanduser().resolve()
        old = json.loads((folder/"plan.json").read_bytes())
        started = old["started"]
        if args.seeds is None and not old["audition"]:
            args.seeds = len(old["seeds"])
        check(("trial14" in old["models"]) == args.both and args.audition == old["audition"],
              "Resume with the original --both and --audition settings")
    else:
        prefix = "audition-" if args.audition else "run-"
        folder = (args.output or rt.ROOT/"evidence"/"jarvis-lab-003"/(prefix+started)).expanduser().resolve()
    check(not args.audition or args.seeds is None, "Audition uses a single fixed seed")
    spec = design(args.both, 8 if args.seeds is None else args.seeds, args.audition)
    print(f'{len(schedule(spec))} turns · {len(spec["models"])} model(s) · {len(spec["systems"])} systems · '
          f'{len(spec["prompts"])} setups · {len(spec["seeds"])} seeds · {len(spec["temperatures"])} temperatures')
    if args.plan:
        print(json.dumps(spec, ensure_ascii=False, indent=2))
        return
    spec.update(started=started, ollama=rt.api("/api/version")["version"], identity=identify(spec["models"]))
    for label, info in spec["identity"].items():
        print(label, "reported GGUF", info["gguf"])
    collect(folder, spec, bool(args.resume))


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("Interrupted. Use --resume RUN with the same model and audition flags.")
    except (OSError, ValueError, KeyError, RuntimeError, TypeError, AttributeError) as exc:
        sys.exit(f"LAB-003 stopped. {exc}")
