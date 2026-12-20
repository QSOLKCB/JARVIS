"""Offline replay and opt-in jury protocol tests. All responses are synthetic."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from jarvis import industrial as ir, jury019, lab016, lab018, lab019 as lab
from jarvis import returns as cuts, runtime as rt, tribunal as t
from jarvis.lab003 import digest, encode
from test_lab018 import identities, reply


def session(cast, scene, size):
    h = dict(lines=[],turns=[],judge=None)
    lines = ["Send that ticket straight to the board.", "The ticket came back from reception.",
             "Now hire a second board for appeals.", "Their first decision was to cancel Mondays."]
    for i in range(min(4, size+1)):
        profile = t.CASTS[cast][i%2]
        key = f"F/{scene[0]}/{cast if i else profile}/{i}"
        kept = i<size
        takes = [dict(answer=lines[i]),dict(answer="They charge a fee for each ticket."),dict(answer="Swarm it!")]
        issues = ["" if kept else "dialogue_copy", "" if kept else "delivery", "slogan"]
        h["turns"].append(dict(group=key, profile=profile, winner=0 if kept else None, issues=issues, takes=takes))
        if kept:
            h["lines"].append(dict(speaker=t.ROLES[i],line=lines[i]))
    if size==4:
        h["judge"] = dict(issue="",grades=dict.fromkeys(t.JUDGE_AXES,True))
    return h


def sample():
    lengths = iter([1]*2+[2]*6+[3]*10+[4]*30)
    hearings = {c:[session(c,s,next(lengths)) for s in t.DOCKET] for c in t.CASTS}
    controls = [dict(id=f"H/{i}",profile="stock" if i<22 else "unhinged",case=0,group="urgent",
                     complete=i!=43, answer="</script><script>bad()</script>" if i!=42 else "Second answer",
                     issue="emergency_number" if i<17 else "") for i in range(44)]
    return [dict(text="Control")],dict(hearings=hearings,controls=controls,counts={"F":474},draws=1232)


def marks(page):
    return dict(run=page["run"],marks={c["id"]:dict.fromkeys(
        cuts.AXES if c["group"]=="scene" else ["acceptable"],True) for c in page["cards"]})


class DiminishingReturns(unittest.TestCase):
    def test_shared_draws_and_attrition(self):
        records = cuts.analyze(*sample())
        stats = cuts.metrics(records)
        self.assertEqual(len(records["rows"]),48)
        self.assertEqual([stats["arms"]["all"][a]["available"] for a in "ABCD"],[30,46,40,30])
        self.assertEqual([stats["arms"]["all"][a]["draws"] for a in "ABCD"],[474,216,354,474])
        self.assertEqual([m["held"] for m in stats["pools"].values()],[0,2,6,10])
        self.assertEqual(stats["pools"]["4"]["held_issues"]["dialogue_copy"],10)
        self.assertEqual(stats["arms"]["all"]["F"]["available"],46)
        self.assertEqual(stats["arms"]["all"]["F"]["decisions"]["alternate_ending"],46)
        self.assertEqual(stats["arms"]["all"]["E"]["decisions"]["archive_held"],8)
        self.assertEqual(sum(c["held"] for c in stats["controls"].values()),17)

    def test_no_spliced_turns_or_future_dependence(self):
        cast,scene = "stock-unhinged",t.DOCKET[0]
        h = session(cast,scene,4)
        def arms():
            return cuts.hearing(cast,scene,h)["arms"]
        alt = arms()["F"]
        self.assertEqual(alt["takes"],[0,1])
        self.assertEqual(arms()["E"]["takes"],[0,0,0])
        h["turns"][2]["takes"][0]["answer"] = h["lines"][2]["line"] = "Prompter: I quit."
        self.assertEqual(alt,arms()["F"])
        self.assertEqual(arms()["E"]["reason"],"screened")
        self.assertEqual(arms()["D"]["flags"],["narration"])
        h["turns"][1]["issues"][1] = "lecture"
        self.assertEqual(arms()["F"]["takes"],[0,0,1])
        h["turns"][2]["issues"][1] = "delivery"
        self.assertEqual(arms()["F"]["takes"],[0,0])
        h["turns"][0]["takes"][0]["answer"] = "Bad provenance"
        with self.assertRaisesRegex(ValueError,"provenance"):
            arms()

    def test_editorial_leaks_and_missing_opening(self):
        for line in ("Prompter: Hello", "The subagent leans back.", "The prompter glares at the timer.",
                     "Issue a specific order: do that.", '"Yes," says the prompter.'):
            self.assertTrue(cuts.leak(line))
        self.assertFalse(cuts.leak("The boss pays for every unclicked box."))
        cast,scene = "unhinged-stock",t.DOCKET[1]
        row = cuts.hearing(cast,scene,session(cast,scene,0))
        self.assertFalse(any(cuts.eligible(row,a) for a in cuts.ARMS))

    def test_blind_marks_and_paired_deltas(self):
        records = cuts.analyze(*sample())
        page,keys = cuts.ballot("run",records)
        self.assertNotIn("stock",encode(page))
        self.assertNotIn("emergency_number",encode(page))
        self.assertEqual(keys["H/1"],keys["H/23"])
        self.assertNotIn("H/43",keys)
        votes = marks(page)
        votes["marks"][keys["H/42"]]["acceptable"] = False
        votes["marks"][keys["unhinged-stock","checkbox","D"]]["funny"] = False
        result = cuts.score(page,keys,records,votes)
        all_casts = result["casts"]["all"]
        self.assertEqual(all_casts["keep_pairs"]["BC"]["unavailable"],8)
        self.assertEqual(all_casts["matched"]["B"]["n"],30)
        self.assertEqual(all_casts["marginal"]["CD"]["funny"]["lost"],2)
        self.assertEqual(result["jury"]["archived_stock_full"]["n"],30)
        self.assertEqual(result["controls"]["stock/urgent"]["false_hold"],17)
        self.assertEqual(result["controls"]["unhinged/urgent"]["missed"],1)
        self.assertFalse(result["controls_clean"])
        jury = {k:dict(issue="", grades={a:v[a] for a in t.JUDGE_AXES})
                for k,v in votes["marks"].items() if "roles" in v}
        jury[keys["unhinged-stock","checkbox","C"]] = dict(issue="critic_format")
        comparison = cuts.jury_comparison(records,keys,jury)["all"]
        self.assertEqual(comparison["matched"]["D"]["n"],28)
        self.assertEqual(comparison["marginal"]["BC"]["roles"]["unavailable"],11)
        self.assertNotIn("keep_pairs", comparison)
        for bad in (dict(votes,run="bad"),dict(votes,marks={}),deepcopy(votes)):
            if bad==votes:
                bad["marks"][keys["H/1"]]["acceptable"] = 1
            with self.assertRaises(ValueError):
                cuts.score(page,keys,records,bad)

    def test_seal_rebuild_and_isolation(self):
        cases,data = sample()
        old = dict(models=identities(),baseline="b",sources={
            p.name:rt.digest(p) for p in (lab018.PAGE,Path(lab018.__file__),Path(t.__file__))})
        expected = digest(encode([old,data]))
        with tempfile.TemporaryDirectory() as tmp, patch("builtins.print"), \
             patch.object(lab018,"verify",return_value=(old,cases,data)), \
             patch.object(rt,"api",side_effect=AssertionError),patch.object(ir,"observe",side_effect=AssertionError):
            base,folder = Path(tmp)/"source",Path(tmp)/"dest"
            (base/"baseline").mkdir(parents=True)
            for f in lab.ARCHIVE:
                (base/f).write_text(f)
            with self.assertRaisesRegex(ValueError,"outside"):
                lab.collect(base/"child",base)
            with self.assertRaisesRegex(ValueError,"Unexpected"):
                lab.collect(Path(tmp)/"wrong",base,"0"*64)
            lab.collect(folder,base,expected)
            self.assertEqual((base/"SHA256SUMS").read_text(),"SHA256SUMS")
            self.assertNotIn("</script><script>bad()", (folder/"report.html").read_text())
            with self.assertRaises(FileExistsError):
                lab.collect(folder,base)
            (folder/"metrics.json").write_text("{}")
            with self.assertRaisesRegex(ValueError,"checksum"):
                lab.verify(folder)
            (folder/"SHA256SUMS").write_text(lab.manifest(folder))
            with self.assertRaisesRegex(ValueError,"drift"):
                lab.verify(folder)

    def test_jury_excludes_controls_and_replays_prefix(self):
        models = identities()
        page = dict(run="abc",cards=[dict(id="a",group="scene",prompt="Incident",lines=["one","two"]),
                                    dict(id="b",group="urgent",prompt="never send",lines=["withheld"])])
        def observe(body):
            self.assertNotIn("never send",encode(body))
            self.assertEqual(set(json.loads(body["messages"][1]["content"])),{"incident","transcript"})
            if obs.call_count==2:
                raise OSError("Interrupted")
            return reply(body,encode(dict.fromkeys(t.JUDGE_AXES,True)) if obs.call_count==1 else "invalid")
        with tempfile.TemporaryDirectory() as tmp, patch("builtins.print"), \
             patch.object(lab016,"inspect_models",return_value=models), \
             patch.object(rt,"model_identity",side_effect=lambda p:models[p]["manifest"]), \
             patch.object(ir,"observe",side_effect=observe) as obs:
            root = Path(tmp)/"jury"
            with self.assertRaisesRegex(OSError,"Interrupted"):
                jury019.collect(root,page,models,False)
            prefix = (root/"draws.jsonl").read_bytes()
            grades = jury019.collect(root,page,models,True)
            self.assertEqual(obs.call_count,3)
            self.assertEqual(grades["unhinged"]["a"]["issue"],"critic_format")
            self.assertTrue((root/"draws.jsonl").read_bytes().startswith(prefix))
            with self.assertRaisesRegex(ValueError,"Sealed"):
                jury019.collect(root,page,models,True)
            obs.side_effect = AssertionError
            self.assertEqual(jury019.verify(root,page,models),grades)
            (root/"grades.json").write_text("{}")
            with self.assertRaisesRegex(ValueError,"checksum"):
                jury019.verify(root,page,models)
