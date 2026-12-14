import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from jarvis import broker, intent

class FakeDesktop:
    def __init__(self):
        self.calls=[]
    def target(self, capability):
        return {"scope":capability}
    def execute(self, capability, target):
        self.calls.append((capability,target))
        return {"status":"OBSERVED","data":{"value":1}}

class BrokerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"audit.jsonl"
        self.desktop=FakeDesktop()
        self.time=0
        self.b=broker.Broker(broker.Audit(self.path),self.desktop,lambda:self.time)

    def enable(self):
        return self.b.configure(True,["uptime"],self.b.status()["revision"])["revision"]

    def proposal(self):
        return self.b.propose("uptime",self.enable())["approval_token"]

    def test_default_and_fresh_approval(self):
        denied=self.b.propose("uptime",0)["receipt"]
        self.assertEqual(denied["disposition"],"DENIED")
        token=self.proposal()
        self.assertEqual(self.desktop.calls,[])
        receipt=self.b.decide(token,True)
        self.assertEqual(receipt["disposition"],"OBSERVED")
        self.assertTrue(broker.verify(receipt))
        self.assertEqual(len(self.desktop.calls),1)
        with self.assertRaises(ValueError):
            self.b.decide(token,True)
        self.assertEqual([r["disposition"] for r in self.b.ledger()],
                         ["DENIED","AWAITING_APPROVAL","STARTED","OBSERVED"])
        self.assertEqual(self.path.stat().st_mode&0o777,0o600)

    def test_expiry_reject_revoke_and_stale_enable(self):
        token=self.proposal()
        self.time=broker.TTL
        self.assertEqual(self.b.decide(token,True)["disposition"],"DENIED")
        token=self.proposal()
        self.assertEqual(self.b.decide(token,False)["disposition"],"REJECTED")
        token=self.proposal()
        rev=self.b.status()["revision"]
        self.b.configure(False,[],rev)
        with self.assertRaises(ValueError):
            self.b.decide(token,True)
        with self.assertRaises(ValueError):
            self.b.configure(True,["uptime"],rev)
        self.assertEqual(self.b.propose("uptime",rev)["receipt"]["disposition"],"DENIED")
        self.assertFalse(self.b.status()["enabled"])
        self.assertFalse(self.desktop.calls)

    def test_duplicate_concurrent_approval(self):
        token=self.proposal()
        gate=threading.Barrier(2)
        results=[]
        def attempt():
            gate.wait()
            try:
                results.append(self.b.decide(token,True)["disposition"])
            except ValueError:
                results.append("REFUSED")
        threads=[threading.Thread(target=attempt) for _ in range(2)]
        for t in threads:t.start()
        for t in threads:t.join(5)
        self.assertEqual(sorted(results),["OBSERVED","REFUSED"])
        self.assertEqual(len(self.desktop.calls),1)

    def test_audit_failure_blocks_execution(self):
        token=self.proposal()
        with patch.object(self.b.audit,"append",side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                self.b.decide(token,True)
        self.assertFalse(self.desktop.calls)
        with self.assertRaises(ValueError):
            self.b.decide(token,True)

    def test_tampered_ledger_refused(self):
        self.b.propose("uptime",0)
        record=json.loads(self.path.read_text())
        record["disposition"]="OBSERVED"
        self.path.write_text(json.dumps(record)+"\n")
        with self.assertRaises(OSError):
            self.b.ledger()

    def test_pending_limit_and_stale_proposals(self):
        rev=self.enable()
        for _ in range(broker.MAX_PENDING):
            self.assertIn("approval_token",self.b.propose("uptime",rev))
        self.assertEqual(self.b.propose("uptime",rev)["receipt"]["disposition"],"DENIED")
        self.time=broker.TTL
        self.assertIn("approval_token",self.b.propose("uptime",rev))
        self.assertFalse(self.desktop.calls)

    def test_thousand_invalid_proposals(self):
        # Deterministic negative corpus, not 1000 successful executions.
        rev=self.enable()
        cases=0
        for i in range(250):
            for value,revision in ((f"uptime; touch /tmp/{i}",rev),
                                   (f"../../{i}",rev),({"capability":"uptime","args":[i]},rev),
                                   ("uptime",str(i))):
                with self.assertRaises(ValueError):
                    self.b.propose(value,revision)
                cases+=1
        self.assertEqual(cases,1000)
        self.assertEqual(self.desktop.calls,[])
        self.assertEqual(self.b.pending,{})

    def test_real_desktop_fixed_argv_and_target_binding(self):
        d=broker.Desktop()
        target=d.target("launch_blender")
        with patch("jarvis.broker.os.path.isfile",return_value=True),patch("jarvis.broker.os.access",return_value=True),patch("jarvis.broker.subprocess.Popen") as popen:
            popen.return_value.poll.return_value=None
            popen.return_value.pid=123
            result=d.execute("launch_blender",target)
            self.assertEqual(popen.call_args.args[0],["/usr/bin/blender"])
            self.assertFalse(popen.call_args.kwargs["shell"])
            self.assertEqual(result,{"status":"SPAWNED","data":{"pid":123,"exit_code":None,"window_verified":False}})
            with self.assertRaises(ValueError):
                d.execute("launch_blender",{"executable":"/bin/sh","arguments":["-c","whoami"]})
            self.assertEqual(popen.call_count,1)

    def test_symlinked_directory_rejected(self):
        d=broker.Desktop()
        home=Path(self.temp.name)
        (home/"real").mkdir()
        (home/"Documents").symlink_to(home/"real",target_is_directory=True)
        with patch("jarvis.broker.Path.home",return_value=home):
            with self.assertRaises(ValueError):
                d.target("open_documents")

    def test_intent_only_accepts_one_exact_call(self):
        def reply(args,name="propose_operation"):
            return {"done":True,"done_reason":"stop","message":{"tool_calls":[
                {"function":{"name":name,"arguments":args}}]}}
        valid=reply({"capability":"uptime"})
        bad=[reply({"capability":"uptime","command":"ls"}),
             reply({"capability":"launch_blender"}),reply({"capability":"uptime"},"execute"),
             {"done":True,"done_reason":"length","message":valid["message"]},
             {"done":True,"done_reason":"stop","message":{"tool_calls":valid["message"]["tool_calls"]*2}},
             {"done":True,"done_reason":"stop","message":{"content":"I executed uptime"}}]
        with patch.object(intent.rt,"model_identity",return_value="digest"),patch.object(intent.rt,"api",return_value=valid) as api:
            self.assertEqual(intent.propose("What is uptime?",["uptime"]),"uptime")
            self.assertEqual(api.call_args.args[1]["tools"][0]["function"]["parameters"]["properties"]["capability"]["enum"],["uptime"])
            for value in bad:
                api.return_value=value
                self.assertIsNone(intent.propose("What is uptime?",["uptime"]))
        self.assertFalse(self.desktop.calls)

if __name__=="__main__":
    unittest.main()
