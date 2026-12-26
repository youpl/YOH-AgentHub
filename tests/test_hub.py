import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import agenthub as h

def agent(**kw):
    return h.parse_agent(dict(name="Planner",provider="demo",role="planner",**kw))

class UnitTests(unittest.TestCase):
    def test_agent_defaults(self):
        a=agent()
        self.assertEqual(a["access"],"read")
        self.assertEqual(a["turns"],6)
    def test_input_validation(self):
        for values in (dict(model=";rm"),dict(timeout=0),dict(turns=True),dict(budget=float("nan")),dict(access="edit")):
            with self.subTest(values=values),self.assertRaises(ValueError): agent(**values)
    def test_invalid_provider(self):
        with self.assertRaises(ValueError):
            h.parse_agent(dict(name="a",provider="sh",role="planner"))
    def test_command_flags_and_stdin(self):
        for provider in ("claude","codex","gemini"):
            a=h.parse_agent(dict(name="A",provider=provider,role="reviewer",model="model-x"))
            with patch.object(h,"cli_path",return_value=[provider]):
                cmd=h.command(a)
                self.assertIn("model-x",cmd)
                self.assertNotIn("--yolo",cmd)
                self.assertNotIn("--dangerously-skip-permissions",cmd)
                if provider=="codex":
                    self.assertIn("read-only",cmd);self.assertEqual(cmd[-1],"-")
                else: self.assertIn("plan",cmd)
    def test_claude_budget_flag(self):
        with patch.object(h,"cli_path",return_value=["claude"]):
            a=h.parse_agent(dict(name="A",provider="claude",role="developer",access="edit",budget=0.25))
            cmd=h.command(a)
            self.assertEqual(cmd[cmd.index("--max-budget-usd")+1],"0.25")
            self.assertIn("acceptEdits",cmd)
    def test_claude_metrics(self):
        d=h.metric("claude",json.dumps(dict(result="ok",usage=dict(input_tokens=5,output_tokens=2,
                   cache_read_input_tokens=90,cache_creation_input_tokens=1),total_cost_usd=.01)))
        self.assertEqual((d["input"],d["output"],d["cache_read"],d["cache_write"],d["cost_usd"]),(5,2,90,1,.01))
    def test_unknown_not_zero(self):
        self.assertIsNone(h.metric("claude",'{"result":"ok"}')["cost_usd"])
        self.assertIsNone(h.metric("claude",'{"result":"ok"}')["input"])
    def test_codex_metrics(self):
        raw='{"type":"item.completed","item":{"type":"agent_message","text":"done"}}\n{"type":"turn.completed","usage":{"input_tokens":43,"cached_input_tokens":10,"output_tokens":5}}'
        d=h.metric("codex",raw)
        self.assertEqual((d["input"],d["output"],d["cache_read"],d["answer"]),(43,5,10,"done"))
        self.assertIsNone(d["cost_usd"])
    def test_gemini_metrics(self):
        raw=json.dumps(dict(response="done",stats=dict(models={"x":{"tokens":{"prompt":4,"candidates":2,"cached":1}},"y":{"tokens":{"prompt":3,"candidates":1,"cached":0}}})))
        d=h.metric("gemini",raw)
        self.assertEqual((d["input"],d["output"],d["cache_read"]),(7,3,1))
    def test_bad_output(self):
        for p,r in (("claude",'{"is_error":true}'),("codex",'{}'),("gemini","not json")):
            with self.subTest(p=p),self.assertRaises(ValueError): h.metric(p,r)
    def test_handoff_bounded(self):
        self.assertNotIn("A"*6001,h.build_prompt(agent(),"task","A"*9000))
    def test_no_cli(self):
        with patch.object(h,"cli_path",return_value=None),self.assertRaises(RuntimeError):
            h.command(h.parse_agent(dict(name="A",provider="codex",role="planner")))

class HubTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.hub=h.Hub(self.root,self.root/"state")
    def tearDown(self):
        self.hub.cancel();self.hub.pool.shutdown(wait=True);self.hub.db.close();self.tmp.cleanup()
    def wait(self):
        end=time.monotonic()+3
        while self.hub.active and time.monotonic()<end: time.sleep(.01)
        self.assertFalse(self.hub.active)
    def test_demo_pipeline(self):
        ids=[a["id"] for a in self.hub.agents()]
        self.hub.submit(dict(task="demo",agents=ids))
        self.wait()
        s=self.hub.snapshot()
        self.assertEqual(len(s["runs"]),4)
        self.assertEqual({r["status"] for r in s["runs"]},{"demo"})
        self.assertTrue(all(r["cost_usd"] is None for r in s["runs"]))
    def test_edit_opt_in(self):
        ident=self.hub.save_agent(dict(name="dev",role="developer",provider="demo",access="edit"))
        with self.assertRaises(ValueError): self.hub.submit(dict(task="test",agents=[ident]))
    def test_budget_limit_before_launch(self):
        ids=[self.hub.save_agent(dict(name=p,role="planner",provider=p)) for p in ("codex","gemini")]
        with self.assertRaises(ValueError): self.hub.submit(dict(task="test",agents=ids,daily_limit=1))
    def test_failure_stops_workflow(self):
        ids=[a["id"] for a in self.hub.agents()]
        with patch.object(h,"run_provider",side_effect=RuntimeError("test failure")) as r:
            self.hub.submit(dict(task="test",agents=ids));self.wait()
            self.assertEqual(r.call_count,1)
        self.assertEqual(sorted(r["status"] for r in self.hub.snapshot()["runs"]),["failed","skipped","skipped","skipped"])
    def test_duplicate_agents(self):
        ident=self.hub.agents()[0]["id"]
        with self.assertRaises(ValueError): self.hub.submit(dict(task="test",agents=[ident,ident]))
    def test_delete_validation(self):
        with self.assertRaises(ValueError): self.hub.delete_agent({})
    def test_http_real_entrypoint(self):
        server,key=h.make_server(self.hub);thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        origin=f"http://127.0.0.1:{server.server_port}"
        try:
            self.assertIn(b"AgentHub",urlopen(origin+"/").read())
            with self.assertRaises(HTTPError) as e: urlopen(origin+"/api/state")
            self.assertEqual(e.exception.code,403)
            req=Request(origin+"/api/state",headers={"X-AgentHub-Key":key})
            self.assertEqual(len(json.loads(urlopen(req).read())["agents"]),4)
            headers={"X-AgentHub-Key":key,"Content-Type":"application/json","Origin":origin}
            def post(path,data,headers=headers):return json.loads(urlopen(Request(origin+path,data=json.dumps(data).encode(),headers=headers)).read())
            with self.assertRaises(HTTPError) as e: post("/api/stop",{},dict(headers,Origin="https://example.org"))
            self.assertEqual(e.exception.code,403)
            ident=post("/api/agent",dict(name="custom",role="planner",provider="demo"))["id"]
            self.assertIn("ids",post("/api/run",dict(task="UI flow",agents=[ident])))
            self.wait()
            self.assertEqual(json.loads(urlopen(req).read())["runs"][0]["status"],"demo")
        finally: server.shutdown();thread.join();server.server_close()

if __name__=="__main__":unittest.main()
