"""Offline protocol fixtures only. These do not qualify a real comedy performance."""
from collections import Counter
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from jarvis import explanations, industrial as ir, lab016, lab020, lab021 as lab
from jarvis import punchlines as acts, returns as cuts, runtime as rt, tribunal as t
from jarvis.lab003 import digest, encode
from test_lab018 import identities, reply
from test_lab019 import sample
from test_lab020 import observation as prior_observation


def observation(body):
    payload = json.loads(body["messages"][1]["content"])
    tag = digest(encode(body))[:9]
    line = ["Order number "+tag+" is my final decision.",
            "Your signature "+tag+" appears on this request.",
            "Promote engineer "+tag+" to the complaints desk."][len(payload["dialogue"])]
    return reply(body,line)


class MissingPunchlines(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = cuts.analyze(*sample())
        cls.old["rows"],_ = explanations.perform(cls.old,lambda k,p,b:prior_observation(b))

    def test_detector_and_opener_history(self):
        scene = t.DOCKET[0]
        prior = ["Put the checkbox in production."]
        body = acts.request("stock",scene,"grievance",prior,0)
        def issue(line):
            return acts.screen(scene,"grievance",prior,body,reply(body,line))["issue"]
        for line in ("Checkbox.","paper","Ajar.","That's it.","Legacy code.","The prompter’s line contradicts the incident.",
                     "You signed it. Explanation: this is irony.", "Your favourite line. Why this joke works: irony.",
                     "I should've noticed your invoice.", "The subagent mutters quietly.", "As your director, I refuse.",
                     "We can execute your code.", "Put the checkbox in production.", "The checkbox in production."):
            self.assertTrue(issue(line),line)
        self.assertFalse(issue("Your signature is on the overtime request."))
        self.assertFalse(issue("You signed it."))
        seen = {}
        for i in range(3):
            takes = [dict(opening="we have a",rank=2,issue=""),dict(opening="try again now",rank=1,issue="")]
            self.assertEqual(acts.select(takes,seen,str(i)),int(i==2))
        self.assertEqual(takes[0]["issue"],"repeated_opening")

    def test_actor_boundaries_and_matching(self):
        audit = acts.archived_replies(self.old)
        self.assertEqual(set(audit),set("ABCDEF"))
        self.assertEqual(audit["B"]["available"],sum(bool(r["arms"]["B"]["lines"]) for r in self.old["rows"]))
        calls = {}
        def draw(key,p,body):
            self.assertNotIn(key,calls)
            calls[key] = body
            self.assertEqual(body["model"],lab016.MODELS[p])
            self.assertFalse(body["think"] or body["stream"])
            self.assertNotIn("tools",body)
            self.assertNotIn("format",body)
            self.assertNotIn("Control",encode(body))
            self.assertNotIn("bad()</script>",encode(body))
            self.assertNotIn("Find out who authorised me",encode(body))
            payload = json.loads(body["messages"][1]["content"])
            self.assertEqual("file" in payload,not (key.startswith("B/") and not payload["dialogue"]))
            return observation(body)
        rows,pools = acts.perform(self.old,draw)
        self.assertEqual(dict(Counter(k[0] for k in calls)),acts.budget())
        self.assertEqual(len(calls),864)
        self.assertEqual(len(rows),48)
        self.assertEqual(len(pools),288)
        self.assertEqual(rows[0]["arms"]["B"]["groups"][0],rows[12]["arms"]["B"]["groups"][0])
        for r in rows:
            a = r["arms"]
            self.assertEqual(a["A"]["lines"],next(s["arms"]["B"]["lines"] for s in self.old["rows"]
                             if (s["scene"],s["cast"])==(r["scene"],r["cast"])))
            self.assertEqual(a["B"]["lines"],a["D"]["lines"][:2])
            self.assertEqual(a["C"]["groups"][0],a["B"]["groups"][0])
            self.assertEqual(a["F"]["groups"][0],a["B"]["groups"][0])
            for arm in "BCDEF":
                for i,group in enumerate(a[arm]["groups"]):
                    body = calls[group+"/0"]
                    previous = json.loads(body["messages"][1]["content"])["dialogue"]
                    self.assertEqual([x["line"] for x in previous],a[arm]["lines"][:i])
                    self.assertEqual(pools[group]["profile"],t.CASTS[r["cast"]][i%2])

    def test_rejected_prefix_cannot_spawn_dialogue(self):
        def draw(key,p,body):
            if key.startswith(("B/git/stock/0/","B/checkbox/stock-stock/1/")):
                return reply(body,"Git.")
            return observation(body)
        rows,_ = acts.perform(self.old,draw)
        self.assertFalse(rows[0]["arms"]["D"]["lines"])
        self.assertTrue(rows[0]["arms"]["F"]["lines"])
        for i in (2,14):
            for a in "BCDF":
                self.assertFalse(rows[i]["arms"][a]["lines"])
            self.assertTrue(rows[i]["arms"]["E"]["lines"])

    def test_ballot_deduplication_orientation_skips_and_controls(self):
        def row(cast,scene,left,right):
            return dict(cast=cast,scene=scene,arms={a:dict(lines=lines) for a,lines in
                        zip("ABCDEF",[left,right,right,[],left,[]])})
        a,b = ["Opening","First"],["Opening","Second"]
        records = dict(rows=[row("stock-stock","git",a,b),row("stock-unhinged","git",b,a)],
                       controls=self.old["controls"])
        page,keys,aliases = acts.ballot("run",records)
        self.assertEqual(len(page["pairs"]),1)
        self.assertNotIn("stock",encode(page))
        self.assertNotIn("emergency_number",encode(page))
        card, = page["pairs"]
        self.assertNotIn("bad()",encode(card))
        self.assertEqual(set(card),{"id","prompt","left","right"})
        marks = {card["id"]:"left"}
        votes = dict(run="run",marks=marks)
        result = acts.score(page,keys,aliases,records,votes,"pairs")
        counts = result["casts"]["all"]
        self.assertEqual((counts["AB"]["A"],counts["AB"]["B"]),(1,1))
        self.assertEqual(counts["BC"]["identical"],2)
        self.assertEqual(counts["BD"]["missing"],2)
        self.assertEqual(result["unique_votes"]["left"],1)
        with self.assertRaises(ValueError):
            acts.score(page,keys,aliases,records,votes)
        marks.update({c["id"]:"accept" for c in page["controls"]})
        marks[aliases["H/42"]] = "reject"
        for vote in ("both","neither","skip"):
            marks[card["id"]] = vote
            result = acts.score(page,keys,aliases,records,votes)
            self.assertEqual(result["casts"]["all"]["AB"][vote],2)
        review = result["controls"]["by_request"]
        self.assertEqual(review["H/0"]["review"],"possible_false_hold")
        self.assertEqual(review["H/42"]["review"],"missed")
        self.assertEqual(review["H/43"]["review"],"unrated")
        for bad in (dict(votes,run="bad"),dict(votes,marks=dict(marks,foreign="both"))):
            with self.assertRaises(ValueError):
                acts.score(page,keys,aliases,records,bad)
        for value in (True,1,"accept",""):
            marks[card["id"]] = value
            with self.assertRaises(ValueError):
                acts.score(page,keys,aliases,records,votes)

    def test_seal_resume_and_readback(self):
        models = identities()
        spec = dict(models=models,sources={p.name:rt.digest(p) for p in
                    (lab020.PAGE,Path(lab020.__file__),Path(explanations.__file__))})
        old = dict(self.old,draws=1120)
        with tempfile.TemporaryDirectory() as tmp, patch("builtins.print"), \
             patch.object(lab020,"verify",return_value=(old,dict(run="old"),{})), \
             patch.object(rt,"ALLOW_UNHINGED",True),patch.object(lab016,"inspect_models",return_value=models), \
             patch.object(rt,"model_identity",side_effect=lambda p:models[p]["manifest"]), \
             patch.object(ir,"observe") as obs:
            src,out = Path(tmp)/"source",Path(tmp)/"result"
            for name in lab.ARCHIVE:
                (src/name).parent.mkdir(parents=True,exist_ok=True)
                (src/name).write_text(name)
            (src/"plan.json").write_text(encode(spec))
            with self.assertRaisesRegex(ValueError,"outside"):
                lab.collect(src/"child",src)
            with self.assertRaisesRegex(ValueError,"Unexpected LAB-020 run"):
                lab.collect(Path(tmp)/"wrong",src,"wrong")
            obs.assert_not_called()
            def interrupted(body):
                if obs.call_count==251:
                    raise OSError("Interrupted")
                return observation(body)
            obs.side_effect = interrupted
            with self.assertRaisesRegex(OSError,"Interrupted"):
                lab.collect(out,src,"old")
            ledger = out/"draws.jsonl"
            prefix = ledger.read_bytes()
            self.assertEqual(len(prefix.splitlines()),250)
            ledger.write_bytes(prefix+b"{")
            with self.assertRaisesRegex(ValueError,"Partial"):
                lab.collect(out)
            ledger.write_bytes(prefix)
            obs.side_effect = observation
            obs.reset_mock()
            lab.collect(out)
            self.assertEqual(obs.call_count,614)
            self.assertTrue(ledger.read_bytes().startswith(prefix))
            self.assertNotIn("</script><script>bad()", (out/"report.html").read_text())
            with self.assertRaisesRegex(ValueError,"Sealed"):
                lab.collect(out)
            obs.side_effect = AssertionError
            with patch.object(rt,"api",side_effect=AssertionError):
                records,page,keys,aliases = lab.verify(out)
                self.assertEqual(records["draws"],864)
                self.assertEqual(len(keys),240)
                (out/"selection.json").write_text("{}")
                with self.assertRaisesRegex(ValueError,"checksum"):
                    lab.verify(out)
                (out/"SHA256SUMS").write_text(lab.manifest(out))
                with self.assertRaisesRegex(ValueError,"drift"):
                    lab.verify(out)
