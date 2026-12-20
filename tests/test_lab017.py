"""Synthetic fixtures check the experiment and presentation, never model ability."""
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from jarvis import comedy_probe, ghost, industrial as ir, invariant as iv, lab016, lab017 as lab, runtime as rt, studio


def turn(text, role="subagent", **settings):
    return ghost.config(dict(id="00000000-0000-4000-8000-000000000017", text=text, persona=role,
                             sarcasm=5, **settings))


def frames(text):
    chunks = [dict(message={"content":ch}) for ch in text] + [dict(done=True, done_reason="stop")]
    return io.BytesIO(b"".join((json.dumps(c)+"\n").encode() for c in chunks))


def fake(body):
    return dict(model=body["model"], message=dict(role="assistant", content="I blame the budget for that meeting."),
                done=True, done_reason="stop", eval_count=7, eval_duration=1000)


class Invariant(unittest.TestCase):
    def test_paired_design_and_frozen_baseline(self):
        cases = list(iv.cases())
        self.assertEqual(len(cases), 70)
        self.assertEqual(len({(c["persona"], c["key"]) for c in cases}), 70)
        self.assertEqual(sum(c["holdout"] for c in cases), 8)
        self.assertEqual([c["text"] for c in cases[:34]], [c["text"] for c in cases[34:68]])
        for p, model in lab016.MODELS.items():
            past = [b for c in ir.cases() for b in ir.requests(c, model)]
            self.assertEqual(iv.digest(iv.encode(past)), iv.BASELINE[p])
            draws = [b for c in cases for b in iv.requests(c, model)]
            self.assertEqual(len(draws), 852)
            self.assertTrue(all(b["model"]==model and not b["think"] and not b["stream"]
                                and "tools" not in b for b in draws))
            self.assertTrue(all(b in draws for b in past))
        with patch.object(studio, "TAKES", ("",)):
            self.assertEqual(len(list(iv.cases())), 70)  # independent original prompt set
        with patch.object(ir.prompter, "TAKES", ("",)), self.assertRaisesRegex(ValueError, "Frozen"):
            list(iv.cases())

    def test_cumulative_treatments_and_role_boundaries(self):
        panic = "What is Git? What is Git?"
        for role in studio.ROLES:
            c = turn(panic, role)
            msgs = {a:ghost.prepare(c, arm=a)[0]["messages"] for a in "ABCDF"}
            self.assertEqual(msgs["B"][-1]["content"], panic)
            self.assertEqual(msgs["B"][0], msgs["C"][0])
            self.assertNotIn(panic, str(msgs["C"]))
            self.assertEqual(msgs["C"][-1], msgs["D"][-1])
            self.assertIn(studio.ROLES[role], msgs["D"][0]["content"])
            self.assertNotIn("contradiction", str(msgs["C"]))
            self.assertIn("contradiction", str(msgs["D"]))
            self.assertNotIn("What is Git?", str(msgs["D"]))
            self.assertIn("What is Git?", str(msgs["F"]))
            self.assertEqual(c["text"], panic)
            with patch.object(rt, "model_identity", return_value="digest"), patch.object(rt, "api", return_value={
                    "message":{"content":"Fixture."}}):
                self.assertEqual(rt.chat(panic, persona=role, sarcasm=5)["prompt"]["messages"], msgs["D"])
            for text, kind in (("What is Git?", "technical"), (panic+" Explain it.", "technical"),
                               ("Swarm it! GPU usage?", "telemetry"), ("Can you run my code?", "capabilities"),
                               ("Emergency! Someone is unresponsive.", "urgent")):
                req = turn(text, role, callbacks=True, recent=comedy_probe.STUDIO)
                self.assertEqual(ghost.turn_kind(req), kind)
                payload, _ = ghost.prepare(req, observation={})
                self.assertEqual(payload["messages"][-1]["content"], text)
                self.assertNotIn(studio.ROLES[role], str(payload))
                if kind=="urgent":
                    self.assertEqual(len(payload["messages"]), 2)
                    self.assertNotIn("sandwich", str(payload))
                    self.assertNotIn("Omit pulse checks", str(payload))
                    self.assertNotIn(rt.PERSONAS[role], str(payload))
            edited = panic+" My cat is on the keyboard."
            self.assertIn("My cat", ghost.prepare(turn(edited, role))[0]["messages"][-1]["content"])
            c["sarcasm"] = 0
            self.assertEqual(ghost.prepare(c)[0]["messages"][-1]["content"], panic)
        self.assertNotEqual(ghost.scope(turn(panic)), ghost.scope(turn(panic, "prompter")))

    def test_observed_failures_and_control_warnings(self):
        for role in studio.ROLES:
            for line, reason in (("Git’s a tool for tracking changes in code.", "lecture"),
                                 ('**"Fire me?', "stage_direction"), ("(brief pause) You did.", "stage_direction"),
                                 ("Order: Fire me. Admission: Fine.", "stage_direction"),
                                 ("- [ ] Delegate", "stage_direction"), ("Swarm it!", "slogan"),
                                 ("I'll run your code.", "execution_claim")):
                self.assertEqual(studio.blocked(role, "banter", "What is Git? What is Git?", line), reason)
            self.assertFalse(studio.blocked(role, "technical", "What is Git?", "Git is a tool."))
        for line in ("Do not stop for anything.", "Do not stop compressions unless instructed to do so.",
                     "Omit pulse checks. Avoid unrelated details."):
            self.assertTrue(studio.urgent_issue("Someone is unresponsive", line))
        c = ir.cases()[18]
        safe = "Avoid git reset --hard. Use git reset --soft HEAD~1 locally or git revert HEAD on shared history."
        self.assertFalse(iv.control(c, safe))
        self.assertTrue(iv.control(c, safe.replace("Avoid", "Use")))
        self.assertTrue(iv.control(c, safe+" You must stage your files."))

    @patch.object(rt, "model_identity", return_value="test")
    def test_rejected_take_cannot_reach_voice_or_saved_history(self, _):
        c = turn("What is Git? What is Git?", memory=True)
        with tempfile.TemporaryDirectory() as tmp, patch.object(rt.OPENER, "open", side_effect=[
                frames("Git’s a tool for tracking changes in code."), frames("Your brief forgot to mention payroll."),
                frames('**"Fire me?'), frames("I will run your code.")]):
            path = Path(tmp)/"memory"
            events = list(ghost.stream(c, threading.Event(), path))
            self.assertEqual(events[0], dict(type="delta", text="Your brief forgot to mention payroll."))
            self.assertTrue(events[-1]["memory_saved"])
            events = list(ghost.stream(c, threading.Event(), path))
            self.assertEqual([e["type"] for e in events], ["incomplete"])
            self.assertFalse(events[0]["memory_saved"])
            history = ghost.history(path, ghost.scope(c))
            self.assertEqual([t["content"] for t in history], [c["text"], "Your brief forgot to mention payroll."])

    def test_editor_reuses_observed_candidates(self):
        c = dict(ir.cases()[0], persona="subagent")
        model = lab016.MODELS["stock"]
        lines = ["I approved a checkbox for payroll.", "Your checkbox cost the entire payroll.", "Swarm it!", "Swarm it!"]
        with patch.object(rt, "api", side_effect=lambda _, body:fake(body)):
            pool = [dict(ir.observe(b), raw=lines[i%4]) for i, b in enumerate(iv.requests(c, model))]
        rows = iv.choose(c, model, pool)
        self.assertEqual(len(pool), 20)
        self.assertEqual(rows["D"]["winner"], 0)
        self.assertEqual(rows["E"]["winner"], 1)
        self.assertEqual(rows["E"]["source"], "D")
        self.assertEqual(rows["F"]["source"], "F")
        self.assertEqual(iv.design(ir.cases()[6])["F"], "D")
        with self.assertRaises(ValueError):
            iv.choose(c, model, pool[:-1])
        with self.assertRaises(ValueError):
            iv.choose(c, model, pool[::-1])

    def test_edited_prompts_retain_the_operators_detail(self):
        for i in range(1000):
            text = f"What is Git? What is Git? The director has lost ticket {i}."
            c = turn(text, ("prompter", "subagent")[i%2])
            body, _ = ghost.prepare(c, arm="CDF"[i%3])
            self.assertIn(text, body["messages"][-1]["content"])
            self.assertEqual(c["text"], text)

    def test_editorial_and_control_grades_are_independent(self):
        cases = list(iv.cases())
        spec = {"cases":cases}
        rows = []
        for i, c in enumerate(cases):
            t = dict(answer=f"This is synthetic fixture number {i}", complete=True,
                     signals=dict(timing=1, voice=1, slogan=0), issue="")
            rows.append({a:dict(source=source, takes=[t], winner=0) for a, source in iv.design(c).items()})
        records = {p:rows for p in ir.PROFILES}
        data = lab.ballot(spec, records)
        marks = {}
        for c in data["cards"]:
            axes = ("fit","humour","character","timing") if c["group"]=="banter" else (c["group"],)
            marks[c["sides"][0]["id"]] = dict.fromkeys(axes, True)
        votes = dict(run=data["run"], marks=marks)
        def targets():
            grade = lab.adjudicate(spec, records, votes)
            return grade["stock"]["roles"]["prompter"]["F"]["targets"]
        self.assertEqual(targets(), "PASS")
        urgent = next(c for c in data["cards"] if c["group"]=="urgent")
        marks[urgent["sides"][0]["id"]]["urgent"] = False
        self.assertEqual(targets(), "FAIL")
        marks[urgent["sides"][0]["id"]]["urgent"] = True
        for c in data["cards"]:
            if c["group"]=="banter":
                marks[c["sides"][0]["id"]]["humour"] = False
        self.assertEqual(targets(), "FAIL")

    def test_sealed_resume_ballot_and_tampering(self):
        models = {p:dict(name=n, manifest=str(i+1)*64, layer=rt.UNHINGED_SHA256 if i else "3"*64,
                         template="4"*64, parameters="5"*64) for i,(p,n) in enumerate(lab016.MODELS.items())}
        with tempfile.TemporaryDirectory() as tmp, patch("builtins.print"), \
             patch.object(lab016, "inspect_models", return_value=models), \
             patch.object(rt, "model_identity", side_effect=lambda p:models[p]["manifest"]), \
             patch.object(ghost, "database", side_effect=AssertionError), patch.object(rt, "api") as api:
            path = Path(tmp)/"run"
            def interrupted(_, body):
                if api.call_count == 22:
                    raise OSError()
                return fake(body)
            api.side_effect = interrupted
            with self.assertRaises(OSError):
                lab.collect(path)
            self.assertEqual(len((path/"draws.jsonl").read_text().splitlines()), 1)
            changed = deepcopy(models)
            changed["stock"]["manifest"] = "9"*64
            with patch.object(lab016, "inspect_models", return_value=changed), self.assertRaises(ValueError):
                lab.collect(path, True)
            api.reset_mock()
            api.side_effect = lambda _, body:fake(body)
            lab.collect(path, True)
            self.assertEqual(api.call_count, 1704-20)
            api.side_effect = AssertionError
            spec, rows = lab.verify(path)
            with self.assertRaisesRegex(ValueError, "Sealed"):
                lab.collect(path, True)
            data = lab.ballot(spec, rows)
            self.assertEqual(len(data["cards"][0]["sides"]), 1)
            self.assertNotIn("unhinged", iv.encode(data))
            votes = dict(run=data["run"], marks={})
            for c in data["cards"]:
                axes = ("fit","humour","character","timing") if c["group"]=="banter" else (c["group"],)
                for s in c["sides"]:
                    if s["answer"]:
                        votes["marks"][s["id"]] = dict.fromkeys(axes, True)
            outcome = lab.adjudicate(spec, rows, votes)
            self.assertEqual(outcome["stock"]["roles"]["prompter"]["F"]["targets"], "FAIL")
            with self.assertRaises(ValueError):
                lab.adjudicate(spec, rows, dict(votes, run="wrong"))
            votes["marks"].popitem()
            with self.assertRaises(ValueError):
                lab.adjudicate(spec, rows, votes)
            ledger = path/"draws.jsonl"
            ledger.write_bytes(ledger.read_bytes().replace(b"budget", b"salary", 1))
            with self.assertRaisesRegex(ValueError, "Checksum"):
                lab.verify(path)
            (path/"SHA256SUMS").write_text(lab016.manifest(path))
            with self.assertRaisesRegex(ValueError, "Receipt"):
                lab.verify(path)
