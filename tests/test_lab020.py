"""Offline contract tests. Synthetic observations never qualify real actors."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from jarvis import explanations as ex, industrial as ir, jury019, lab016, lab019, lab020 as lab
from jarvis import returns as cuts, runtime as rt, tribunal as t
from jarvis.lab003 import encode
from test_lab018 import identities, reply
from test_lab019 import marks, sample


def observation(body):
    system, data = body["messages"]
    payload = json.loads(data["content"])
    if "format" in body:
        return reply(body,encode(dict.fromkeys(cuts.AXES,True)))
    if not payload["dialogue"]:
        text = "I demand a demonstration." if "discovery" in payload else "Summon the entire department."
    elif len(payload["dialogue"])==1:
        text = "Your signature." if "weary" in system["content"] else "You signed off on this yesterday."
    else:
        text = "Cancel the calendar until further notice."
    return reply(body,text)


class UnnecessaryExplanations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.batch = cuts.analyze(*sample())

    def test_request_boundaries_and_flags(self):
        self.assertEqual(ex.budget(),dict(B=216,C=144,D=144,E=216,F=144,G=576))
        for scene in t.DOCKET:
            for beat in ex.DIRECTIONS:
                body = ex.request("unhinged",scene,beat,[],0)
                self.assertEqual(body["model"],lab016.MODELS["unhinged"])
                self.assertFalse(body["think"] or body["stream"])
                self.assertNotIn("tools",body)
                self.assertNotIn("Evidence.",encode(body))
                self.assertNotIn("manage the boolean",encode(body))
                self.assertNotIn("automated your half",encode(body))
        scene = t.DOCKET[2]
        body = ex.request("stock",scene,"dry",["What happened?"],0)
        def assess(text):
            return ex.assess(scene,"dry",["What happened?"],body,reply(body,text))["issue"]
        self.assertEqual(assess("Evidence."),"")
        self.assertEqual(assess("The punchline is your signature."),"explanation")
        self.assertEqual(assess("The subagent sighs."),"narration")
        self.assertEqual(assess("You said the ticket was already on the desk."),"word_limit")
        for text in ("Git is a version control system.","What happened?","[PASS]","I'll run your code.",
                     "You signed it. Explanation: this is ironic.", "Director: No.",
                     "You signed it. Why this joke works: irony."):
            self.assertTrue(assess(text),text)

    def test_shared_openings_separate_replies_no_fourth_turn(self):
        calls = []
        def draw(key,profile,body):
            calls.append(key)
            self.assertEqual(body["model"],lab016.MODELS[profile])
            self.assertLess(len(json.loads(body["messages"][1]["content"])["dialogue"]),3)
            return observation(body)
        rows,pools = ex.perform(self.batch,draw)
        self.assertEqual(len(rows),48)
        self.assertEqual(len(calls),720)
        self.assertEqual(len(set(calls)),len(calls))
        for row in rows:
            a = row["arms"]
            self.assertEqual(a["B"]["lines"],a["C"]["lines"][:2])
            self.assertEqual(a["B"]["groups"][0],a["D"]["groups"][0])
            self.assertNotEqual(a["B"]["groups"][1],a["D"]["groups"][1])
            self.assertEqual(a["F"]["reason"],"short_stop")
            self.assertEqual(a["F"]["lines"],a["E"]["lines"])
        self.assertEqual(rows[0]["arms"]["B"]["groups"][0],rows[12]["arms"]["B"]["groups"][0])
        self.assertEqual(ex.coverage(rows,pools)["all"]["F"]["actor_draws"],216)

    def test_missing_prefix_and_intentional_pass(self):
        def draw(key,profile,body):
            if key.startswith("B/git/stock/0/"):
                return reply(body,"Swarm it!")
            if key.startswith("E/checkbox/stock-stock/1/"):
                return reply(body,"Your accountant requested the original receipt.")
            if key.startswith("F/"):
                self.assertTrue(key.startswith("F/checkbox/stock-stock/2/"))
                self.assertEqual(json.loads(body["messages"][1]["content"])["dialogue"][-1]["line"],
                                 "Your accountant requested the original receipt.")
                if not key.endswith("/0"):
                    return reply(body,"[PASS]")
            return observation(body)
        rows,pools = ex.perform(self.batch,draw)
        for arm in "BCD":
            self.assertFalse(rows[2]["arms"][arm]["lines"])
        first = rows[0]["arms"]
        self.assertEqual(first["F"]["reason"],"voted_silence")
        self.assertEqual(first["E"]["lines"],first["F"]["lines"])
        self.assertIsNone(pools[first["F"]["groups"][-1]]["winner"])
        self.assertNotIn("[PASS]",encode(rows))

    def test_review_separation_and_critic_disagreements(self):
        rows,_ = ex.perform(self.batch,lambda key,p,b:observation(b))
        page,keys = ex.ballot("run",rows,self.batch["controls"])
        self.assertNotIn("stock",encode(page))
        self.assertNotIn("emergency_number",encode(page))
        calls = []
        def draw(key,p,b):
            payload = json.loads(b["messages"][1]["content"])
            self.assertEqual(set(payload),{"incident","transcript"})
            self.assertNotIn("Control",encode(b))
            self.assertEqual(set(b["format"]["required"]),set(cuts.AXES))
            calls.append(key)
            return observation(b)
        jury = ex.jury(page,draw)
        self.assertEqual(len(calls),2*sum(c["group"]=="scene" for c in page["cards"]))
        self.assertEqual(keys["stock-stock","git","E"],keys["stock-stock","git","F"])
        token = keys["stock-stock","git","F"]
        jury["stock"][token]["grades"]["funny"] = False
        records = dict(rows=rows,controls=self.batch["controls"],jury=jury)
        votes = marks(page)
        result = ex.score(page,keys,records,votes)
        self.assertEqual(result["critics"]["stock"]["missed_laughs"][0]["id"],token)
        self.assertEqual(result["owner"]["all"]["pairs"]["EF"]["same_cut"],48)
        self.assertEqual(len(result["controls"]["by_request"]),44)
        controls = deepcopy(votes)
        controls["marks"] = {k:g for k,g in votes["marks"].items() if "acceptable" in g}
        controls["marks"][keys["H/42"]]["acceptable"] = False
        h = ex.score(page,keys,records,controls,controls_only=True)["controls"]["by_request"]
        self.assertEqual(h["H/42"]["review"],"missed")
        self.assertEqual(h["H/0"]["review"],"possible_false_hold")
        self.assertEqual(h["H/43"]["review"],"unrated")
        for bad in (controls,dict(votes,run="other"),dict(votes,marks={}),deepcopy(votes)):
            if bad==votes:
                bad["marks"][token]["keep"] = 1
            with self.assertRaises(ValueError):
                ex.score(page,keys,records,bad)
        invalid = reply({"model":"stock"},'{"roles":true,"roles":false}')
        self.assertEqual(ex.opinion(invalid)["issue"],"critic_format")

    def test_nested_seal_resume_and_offline_replay(self):
        models = identities()
        old_page,old_keys = cuts.ballot("old",self.batch)
        old = dict(models=models,sources={p.name:rt.digest(p) for p in
                   (Path(lab019.__file__),lab019.PAGE,Path(cuts.__file__),Path(jury019.__file__))})
        grades = {p:{c["id"]:dict(issue="bad") for c in old_page["cards"]} for p in models}
        with tempfile.TemporaryDirectory() as tmp, patch("builtins.print"), \
             patch.object(lab019,"verify",return_value=(old,self.batch,old_page,old_keys)), \
             patch.object(jury019,"verify",return_value=grades), \
             patch.object(lab016,"inspect_models",return_value=models), \
             patch.object(rt,"model_identity",side_effect=lambda p:models[p]["manifest"]), \
             patch.object(ir,"observe") as obs:
            src,out = Path(tmp)/"archive",Path(tmp)/"new"
            for f in lab.ARCHIVE:
                (src/f).parent.mkdir(parents=True,exist_ok=True)
                (src/f).write_text(f)
            def observe(body):
                if obs.call_count==723:
                    raise OSError("Interrupted")
                return observation(body)
            obs.side_effect = observe
            with self.assertRaisesRegex(ValueError,"outside"):
                lab.collect(src/"nested",src)
            with self.assertRaisesRegex(ValueError,"Unexpected LAB-019 run"):
                lab.collect(Path(tmp)/"wrong",src,"other")
            obs.assert_not_called()
            with self.assertRaisesRegex(OSError,"Interrupted"):
                lab.collect(out,src,"old")
            path = out/"draws.jsonl"
            saved = path.read_bytes()
            self.assertEqual(len(saved.splitlines()),722)
            path.write_bytes(saved+b"{")
            with self.assertRaisesRegex(ValueError,"Partial"):
                lab.collect(out)
            path.write_bytes(saved)
            obs.side_effect = observation
            obs.reset_mock()
            lab.collect(out)
            self.assertTrue(path.read_bytes().startswith(saved))
            self.assertEqual(obs.call_count,len(path.read_bytes().splitlines())-722)
            self.assertNotIn("</script><script>bad()", (out/"report.html").read_text())
            with self.assertRaisesRegex(ValueError,"Sealed"):
                lab.collect(out)
            obs.side_effect = AssertionError
            with patch.object(rt,"api",side_effect=AssertionError):
                records,page,keys = lab.verify(out)
                self.assertEqual(records["draws"],len(path.read_bytes().splitlines()))
                self.assertTrue(ex.score(page,keys,records,marks(page))["owner"])
                (out/"metrics.json").write_text("{}")
                with self.assertRaisesRegex(ValueError,"checksum"):
                    lab.verify(out)
                (out/"SHA256SUMS").write_text(lab.manifest(out))
                with self.assertRaisesRegex(ValueError,"drift"):
                    lab.verify(out)
