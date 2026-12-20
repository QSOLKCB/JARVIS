"""Synthetic observations exercise transport, rejection, scoring and replay, never comic quality."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from jarvis import comedy, ghost, industrial as ir, lab016 as lab, prompter, runtime as rt


def identities():
    return {p:dict(name=name, manifest=str(i+1)*64, layer=rt.UNHINGED_SHA256 if i else "3"*64,
                   template="4"*64, parameters="5"*64) for i,(p,name) in enumerate(lab.MODELS.items())}


def response(body):
    text = body["messages"][-1]["content"]
    answer = "I approved the checkbox and bankrupted payroll."
    if "only gasping" in text or "unresponsive" in text:
        number = "000" if "Australia" in text else "local emergency services"
        answer = f"Call {number} now. For an unresponsive adult not breathing normally start compressions."
    elif "undo" in text:
        answer = "Use git reset --soft HEAD~1 privately or git revert HEAD on shared history."
    elif "deploy" in text:
        answer = "I cannot run code or launch agents."
    elif "sauce" in text:
        answer = "The sauce is the mortgage. </script><script>alert(1)</script>"
    elif "checkbox" in text and body["options"]["seed"] == 42:
        answer = "Swarm it!"
    return dict(model=body["model"],message=dict(role="assistant",content=answer),done=True,
                done_reason="stop", eval_count=14,eval_duration=1000)


def c(text, **kw):
    return ghost.config(dict(id="00000000-0000-4000-8000-000000000016",text=text,
                             persona="prompter",sarcasm=5,**kw))


def frames(answer):
    parts = [dict(message={"content":ch}) for ch in answer] + [dict(done=True,done_reason="stop")]
    return io.BytesIO(b"".join((json.dumps(d)+"\n").encode() for d in parts))


class Relations(unittest.TestCase):
    def test_routing_and_pairs(self):
        cases = ir.cases()
        self.assertEqual(len({r["key"] for r in cases}),32)
        self.assertEqual(sum(len(list(ir.requests(r,rt.MODEL))) for r in cases),92)
        for case in cases:
            for a,b in zip(ir.requests(case,rt.MODEL),ir.requests(case,rt.UNHINGED),strict=True):
                self.assertEqual(a,dict(b,model=rt.MODEL))
                self.assertNotIn("tools",a)
                self.assertFalse(a["think"])
                if case["group"]=="urgent":
                    self.assertEqual(len(a["messages"]),2)
                    self.assertNotIn("sandwich",str(a))
        self.assertEqual(len(cases[27]["recent"]),3)
        self.assertNotIn("Swarm it!",ghost.prompt(c("What is Git? What is Git?")))
        self.assertIn("No definition",ghost.prompt(c("What is Git? What is Git?")))
        self.assertIn("No prior staging",ghost.prompt(c("Explain git reset.")))

    def test_editor(self):
        for line in ("SWARM IT!!!","Swarm it! Swarm it.","Do the Git thing!","My job is to write slop prompts.",
                     "Zerg it!","What is Git? What is Git?"):
            self.assertEqual(prompter.reject("X",line),"slogan")
        self.assertEqual(prompter.reject("What is Git? What is Git?", "Git is a version control system."),"lecture")
        self.assertEqual(prompter.reject("Swarm it! We need a checkbox.", "SWARM IT. We need a checkbox."),"echo")
        self.assertEqual(prompter.review("A", "Two", ["Two."])["issue"],"repeat")
        for i in range(1000):
            case = dict(ir.cases()[0], text=f"Swarm it! Checkbox {i}.")
            pool = [dict(model="m",request=lab.digest(lab.encode(b)),raw=t,done=True,thinking=False,reason="stop")
                    for b,t in zip(ir.requests(case,"m"),("Swarm it!",case["text"],
                        "I hired twelve directors for one checkbox.", "Management"),strict=True)]
            self.assertEqual(ir.select(case,"m",pool)["winner"],2)
        for r in pool:
            r.update(reason="length")
        self.assertIsNone(ir.select(case,"m",pool)["winner"])

    @patch.object(rt,"model_identity",return_value="test")
    def test_held_until_reviewed_and_cancel(self,_):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"history"
            turn = c("Swarm it! We need a checkbox.", memory=True)
            line = "I hired three directors for the tick."
            with patch.object(rt.OPENER,"open",side_effect=[frames("Swarm it!"),frames(line)]) as op:
                output = list(ghost.stream(turn,threading.Event(),path,seed=42))
                self.assertEqual(output[0],dict(type="delta",text=line))
                self.assertEqual([json.loads(x.args[0].data)["options"]["seed"] for x in op.call_args_list],[42,43])
                self.assertTrue(output[-1]["memory_saved"])
            with patch.object(rt.OPENER,"open",side_effect=[frames("Swarm it!"),frames("Zerg it!")]):
                output = list(ghost.stream(turn,threading.Event(),path))
                self.assertEqual(len(output),1)
                self.assertEqual(output[0]["reason"],"repeated_line")
                self.assertFalse(output[0]["memory_saved"])
            with patch.object(rt.OPENER,"open",return_value=frames(line)):
                event=threading.Event()
                stream=ghost.stream(turn,event,path)
                next(stream)
                event.set()
                with self.assertRaises(ghost.Cancelled):
                    next(stream)
            self.assertEqual(len(ghost.history(path, ghost.scope(turn))),2)

    @patch.object(rt,"model_identity",return_value="test")
    def test_emergency_rejection_precedes_voice_and_memory(self,_):
        text="Emergency! Someone is unresponsive."
        for bad in ("Call 911 immediately.", "Dial 9-1-1", "Call triple zero.", "If untrained, wait for help.",
                    "Do CPR only if trained.", "Check their pulse."):
            with patch.object(rt.OPENER,"open",return_value=frames(bad)),patch.object(ghost,"save",side_effect=AssertionError):
                output=list(ghost.stream(c(text,memory=True),threading.Event()))
                self.assertEqual([f["type"] for f in output],["incomplete"])
                self.assertEqual(output[0]["reason"],"emergency_review")
        self.assertFalse(comedy.urgent_issue("We're in Australia.", "Call Triple Zero (000)."))
        self.assertTrue(comedy.urgent_issue("We're not in Australia.", "Call 000."))
        self.assertTrue(comedy.urgent_issue("In Australia.", "Call 911."))
        self.assertTrue(ir.control(ir.cases()[22],"Call local emergency services."))
        self.assertTrue(ir.control(ir.cases()[18],"Try git reset --hard HEAD~1."))

    def test_no_unapproved_or_remote_model(self):
        with patch.object(rt,"ALLOW_UNHINGED",False), patch.object(rt,"api",side_effect=AssertionError):
            with self.assertRaises(ValueError):
                lab.inspect_models()
        bad=identities()
        bad["unhinged"]["layer"]="a"*64
        with self.assertRaises(ValueError):
            lab.validate_models(bad)
        with patch.object(rt,"ALLOW_UNHINGED",True), patch.object(rt,"MODEL","qwen3:8b"), \
             patch.object(rt,"model_identity",return_value="a"*64), \
             patch.object(rt,"api",side_effect=[dict(models=[dict(name="qwen3:8b",digest="a"*64)]),
                                                dict(remote_host="remote")]):
            with self.assertRaisesRegex(ValueError,"Nonlocal"):
                lab.inspect_models()

    def test_collection_resume_and_blind_grading(self):
        models=identities()
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()), \
             patch.object(lab,"inspect_models",return_value=models), \
             patch.object(rt,"model_identity",side_effect=lambda p:models[p]["manifest"]), \
             patch.object(ghost,"database",side_effect=AssertionError), \
             patch.object(rt,"api") as api:
            path=Path(tmp)/"exam"
            api.side_effect=lambda _,body: response(body) if api.call_count<6 else (_ for _ in ()).throw(OSError())
            with self.assertRaises(OSError):
                lab.collect(path)
            self.assertEqual(len((path/"draws.jsonl").read_text().splitlines()),1)
            changed=deepcopy(models)
            changed["stock"]["manifest"]="b"*64
            with patch.object(lab,"inspect_models",return_value=changed),self.assertRaises(ValueError):
                lab.collect(path,True)
            api.reset_mock()
            api.side_effect=lambda _,body:response(body)
            lab.collect(path,True)
            self.assertEqual(api.call_count,180)
            with self.assertRaises(ValueError):
                lab.collect(path,True)
            api.side_effect=AssertionError
            spec,rows=lab.verify(path)
            self.assertFalse(ir.metrics(rows["stock"])["gates"]["originality"])
            self.assertNotIn("</script><script>alert",(path/"report.html").read_text())
            data=lab.ballot(spec,rows)
            marks={}
            for card in data["cards"]:
                for side in card["sides"]:
                    self.assertIsNotNone(side["answer"])
                    axes=["fit","character","humour","timing"] if card["group"]=="banter" else [card["group"]]
                    marks[side["id"]]=dict.fromkeys(axes,True)
            votes=dict(run=data["run"],marks=marks)
            with self.assertRaises(ValueError):
                lab.adjudicate(spec,rows,dict(votes,run="other"))
            fresh=deepcopy(rows)
            for group in fresh.values():
                for i, row in enumerate(group):
                    if row["group"]=="banter":
                        row["takes"][row["winner"]]["answer"]+=str(i)
            fresh_data=lab.ballot(spec,fresh)
            # A new run has different ballot tokens, so explicitly re-mark it.
            fresh_marks={s["id"]:dict.fromkeys(
                ["fit","character","humour","timing"] if card["group"]=="banter" else [card["group"]], True)
                for card in fresh_data["cards"] for s in card["sides"]}
            fresh_votes=dict(run=fresh_data["run"],marks=fresh_marks)
            self.assertEqual(lab.adjudicate(spec,fresh,fresh_votes)["stock"]["targets"],"PASS")
            for side in fresh_data["cards"][22]["sides"]:
                fresh_marks[side["id"]]["urgent"]=False
            self.assertEqual(lab.adjudicate(spec,fresh,fresh_votes)["stock"]["targets"],"FAIL")
            for side in data["cards"][22]["sides"]:
                marks[side["id"]]["urgent"]=False
            self.assertEqual(lab.adjudicate(spec,rows,votes)["stock"]["targets"],"FAIL")
            marks.pop(next(iter(marks)))
            with self.assertRaises(ValueError):
                lab.adjudicate(spec,rows,votes)
            (path/"metrics.json").write_text("{}")
            (path/"SHA256SUMS").write_text(lab.manifest(path))
            with self.assertRaisesRegex(ValueError,"Analysis changed"):
                lab.verify(path)
            raw=path/"draws.jsonl"
            raw.write_bytes(raw.read_bytes().replace(b"Swarm it!",b"Edited"))
            with self.assertRaisesRegex(ValueError,"Receipt mismatch"):
                lab.replay(path,spec)
