"""Protocol tests only. Simulated responses carry no editorial or inference qualification."""
from collections import Counter
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from jarvis import consequences as acts, industrial as ir, lab016, lab021, lab022 as lab
from jarvis import punchlines, returns as cuts, runtime as rt, tribunal as t, tribunal022 as jury
from jarvis.lab003 import digest, encode
from test_lab018 import identities, reply
from test_lab019 import sample


def archive():
    rows,pools = [],{}
    for cast,(boss,_) in t.CASTS.items():
        for key in acts.FAMILIAR:
            opening = f"Forward form {boss} to the committee today."
            group = f"B/{key}/{boss}/0"
            pools[group] = dict(winner=0,takes=[dict(answer=opening)])
            cut = dict(lines=[opening,"Archived employee reply."],reason="spoken",groups=[group])
            rows.append(dict(cast=cast,scene=key,arms={"F":cut}))
    return dict(rows=rows,pools=pools,controls=cuts.analyze(*sample())["controls"],draws=807)


def observation(body):
    data = json.loads(body["messages"][1]["content"])
    if "format" in body:
        winner = "left" if encode(data["left"])<encode(data["right"]) else "right"
        return reply(body,encode(dict(vote=winner)))
    tag = digest(encode(body))[:10]
    line = [f"Reserve desk {tag} for our orientation.",
            f"The invoice {tag} requires a second accountant.",
            f"Reassign voucher {tag} to the clerical department."][len(data["dialogue"])]
    return reply(body,line)


class UnintendedConsequences(unittest.TestCase):
    def test_full_design_roles_blinding_and_budget(self):
        counts,requests = Counter(),{}
        def draw(key,profile,body):
            self.assertNotIn(key,requests)
            self.assertFalse(body["think"] or body["stream"])
            self.assertNotIn("tools",body)
            self.assertEqual(body["model"],lab016.MODELS[profile])
            self.assertNotIn("bad()",encode(body))
            counts[key[0]] += 1
            data = requests[key] = json.loads(body["messages"][1]["content"])
            if key.startswith("H/"):
                self.assertEqual(set(data),{"incident","left","right"})
                self.assertEqual(body["options"]["temperature"],0)
                if key.endswith("/1"):
                    first = requests[key[:-1]+"0"]
                    self.assertEqual(first["left"],data["right"])
                    self.assertEqual(first["right"],data["left"])
            else:
                self.assertNotIn("format",body)
                self.assertNotIn("Archived employee",encode(body))
                self.assertEqual(set(data),{"incident","delivery","dialogue"})
            return observation(body)
        rows,pools = acts.perform(archive(),draw)
        self.assertEqual(len(rows),96)
        self.assertEqual(len(pools),504)
        trials = jury.convene(rows,draw)
        self.assertEqual(len(trials),576)
        self.assertEqual(dict(counts),acts.budget())
        self.assertEqual(sum(counts.values()),3816)
        self.assertTrue(all(v["decision"] in ("left","right") for v in trials.values()))
        for row in rows:
            a = row["arms"]
            boss,worker = t.CASTS[row["cast"]]
            self.assertEqual("A" in a,row["section"]=="familiar")
            self.assertEqual(len({s["lines"][0] for s in a.values()}),1)
            self.assertEqual(a["E"]["lines"][:2],a["F"]["lines"])
            for arm in "BCDFE":
                group = a[arm]["groups"][-1]
                self.assertEqual(pools[group]["profile"],boss if arm=="E" else worker)
                data = requests[group+"/0"]
                self.assertEqual([x["line"] for x in data["dialogue"]],a[arm]["lines"][:-1])
        result = jury.tallies(dict(rows=rows,trials=trials))
        for section,groups in result.items():
            self.assertEqual(set(groups),{"all",*t.CASTS})
            for pair,values in groups["all"]["pairs"].items():
                self.assertIn(pair,acts.PAIRS[section])
                self.assertEqual(sum(values["consensus"].values()),48)

    def test_missing_prefix_and_held_baseline(self):
        old = archive()
        old["rows"][0]["arms"]["F"].update(lines=[],reason="held")
        def draw(key,p,body):
            self.assertFalse(key.startswith("E/familiar/checkbox/stock-stock/"))
            if key.startswith(("J/unseen/queues/stock/","F/familiar/checkbox/stock-stock/")):
                return reply(body,"Paper.")
            return observation(body)
        rows,_ = acts.perform(old,draw)
        arms = rows[0]["arms"]
        self.assertEqual(arms["E"]["reason"],"missing_prefix")
        self.assertEqual(arms["B"]["reason"],"spoken")
        queue = next(r for r in rows if r["scene"]=="queues" and r["cast"]=="stock-stock")
        self.assertTrue(all(c["reason"]=="missing_prefix" for c in queue["arms"].values()))
        jury.comparisons(rows)
        self.assertEqual(rows[0]["matches"]["AB"]["status"],"missing")
        self.assertEqual(rows[0]["matches"]["BC"]["status"],"paired")

    def test_soft_penalties_and_hard_delivery(self):
        key = "checkbox"
        prior = ["Fix that checkbox."]
        body = acts.request("stock",acts.FAMILIAR[key],"B",prior,0)
        def screen(line):
            return acts.screen(key,acts.FAMILIAR[key],prior,body,reply(body,line),Counter({"did you know":1}))
        self.assertTrue(screen("Checkbox.")["issue"])
        self.assertTrue(screen("We can execute your code.")["issue"])
        weak = screen("Did you know the checkbox requires another invoice?")
        good = screen("The checkbox now requires another invoice.")
        self.assertFalse(weak["issue"] or good["issue"])
        self.assertTrue(all(weak["flags"][k] for k in ("question","rhetorical","repeated_opening")))
        self.assertGreater(good["rank"],weak["rank"])

    def test_strict_votes_and_order_sensitivity(self):
        for raw in ('[]','{}','{"vote":1}','{"vote":"left","vote":"right"}',
                    '{"vote":"both","score":0}','{"vote":"maybe"}','left'):
            self.assertEqual(jury.parse(dict(done=True,reason="stop",thinking=False,raw=raw)),"invalid")
        for change in (dict(done=False),dict(reason="length"),dict(thinking=True)):
            row = dict(done=True,reason="stop",thinking=False,raw='{"vote":"both"}')
            row.update(change)
            self.assertEqual(jury.parse(row),"invalid")
        for a,b,result in (("left","right","left"),("right","right","position"),("left","both","unstable"),
                           ("both","both","both"),("neither","neither","neither"),
                           ("abstain","abstain","abstain"),("invalid","left","invalid")):
            self.assertEqual(jury.reconcile(a,b)["result"],result)
        for a,b,result in (("left","right","disagree"),("both","both","both"),
                           ("position","right","position"),("abstain","left","abstain")):
            self.assertEqual(jury.consensus(dict(stock=dict(result=a),unhinged=dict(result=b))),result)

    def test_duplicate_pairs_and_owner_isolation(self):
        def sample_row(cast,x,y):
            return dict(scene="git",section="familiar",cast=cast,
                        arms={a:dict(lines=v) for a,v in zip("ABCDEF",([x],[y],[y],[],[],[]))})
        rows = [sample_row("stock-stock","a","b"),sample_row("stock-unhinged","b","a")]
        trials = jury.convene(rows,lambda k,p,b:observation(b))
        self.assertEqual(len(trials),1)
        self.assertEqual(rows[0]["matches"]["BC"]["status"],"identical")
        self.assertEqual(rows[0]["matches"]["AB"]["order"],rows[1]["matches"]["AB"]["order"][::-1])
        records = dict(trials=trials,controls=archive()["controls"])
        page,keys,aliases = jury.ballot("run",records)
        self.assertEqual(len(keys),1)
        self.assertNotIn("stock",encode(page))
        self.assertNotIn("decision",encode(page))
        self.assertNotIn("bad()",encode(page["pairs"]))
        marks = dict.fromkeys(keys,"skip")
        votes = dict(run="run",marks=marks)
        def score(section):
            return jury.score(page,keys,aliases,records,votes,section)
        self.assertEqual(score("pairs")["owner"]["skip"],1)
        with self.assertRaises(ValueError):
            score("all")
        marks.update(dict.fromkeys(aliases.values(),"accept"))
        self.assertEqual(score("controls")["controls"]["by_request"]["H/0"]["review"],"possible_false_hold")
        marks[next(iter(keys))] = "accept"
        with self.assertRaises(ValueError):
            score("all")
        votes["run"] = "foreign"
        with self.assertRaises(ValueError):
            score("controls")


    def test_interrupted_jury_resume_and_offline_verification(self):
        models = identities()
        spec = dict(models=models,sources={p.name:rt.digest(p) for p in
                    (lab021.PAGE,Path(lab021.__file__),Path(punchlines.__file__))})
        # Exercise the complete receipt sequence with a cheap stand-in for lexical checks.
        def screened(key,incident,prior,body,row,history):
            return dict(answer=row["raw"],opening="test",issue="",rank=0,flags={})
        with tempfile.TemporaryDirectory() as tmp, patch("builtins.print"), \
             patch.object(lab021,"verify",return_value=(archive(),dict(run="prior"),{},{})), \
             patch.object(rt,"ALLOW_UNHINGED",True),patch.object(lab016,"inspect_models",return_value=models), \
             patch.object(rt,"model_identity",side_effect=lambda p:models[p]["manifest"]), \
             patch.object(acts,"screen",side_effect=screened),patch.object(ir,"observe") as obs:
            src,out = Path(tmp)/"source",Path(tmp)/"result"
            for name in lab.ARCHIVE:
                (src/name).parent.mkdir(parents=True,exist_ok=True)
                (src/name).write_text(name)
            (src/"plan.json").write_text(encode(spec))
            with self.assertRaisesRegex(ValueError,"outside"):
                lab.collect(src/"child",src)
            with self.assertRaisesRegex(ValueError,"Unexpected LAB-021 run"):
                lab.collect(Path(tmp)/"wrong",src,"wrong")
            obs.assert_not_called()
            def interrupted(body):
                if obs.call_count==1514:
                    raise OSError("jury interrupted")
                return observation(body)
            obs.side_effect = interrupted
            with self.assertRaisesRegex(OSError,"jury interrupted"):
                lab.collect(out,src,"prior")
            path = out/"draws.jsonl"
            prefix = path.read_bytes()
            self.assertEqual(len(prefix.splitlines()),1513)
            self.assertTrue(json.loads(prefix.splitlines()[-1])["key"].startswith("H/"))
            path.write_bytes(prefix+b"{")
            with self.assertRaisesRegex(ValueError,"Partial"):
                lab.collect(out)
            path.write_bytes(prefix)
            obs.side_effect = observation
            obs.reset_mock()
            lab.collect(out)
            self.assertEqual(obs.call_count,2303)
            self.assertTrue(path.read_bytes().startswith(prefix))
            self.assertNotIn("</script><script>bad()", (out/"report.html").read_text())
            with self.assertRaisesRegex(ValueError,"Sealed"):
                lab.collect(out)
            with patch.object(rt,"api",side_effect=AssertionError):
                records,page,lookup,_ = lab.verify(out)
                self.assertEqual(records["draws"],3816)
                self.assertEqual(len(page["pairs"]),12)
                self.assertEqual(Counter(records["trials"][k]["section"] for k in lookup.values()),
                                 {"familiar":6,"unseen":6})
                (out/"metrics.json").write_text("{}")
                with self.assertRaisesRegex(ValueError,"checksum"):
                    lab.verify(out)
                (out/"SHA256SUMS").write_text(lab.manifest(out))
                with self.assertRaisesRegex(ValueError,"drift"):
                    lab.verify(out)
