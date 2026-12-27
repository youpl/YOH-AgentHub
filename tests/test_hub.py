import json
import os
import shutil
import subprocess
import sys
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

    def test_claude_denials_reported(self):
        d=h.metric("claude",json.dumps(dict(result="ok",is_error=False,permission_denials=[
            dict(tool_name="Bash",tool_input=dict(command="./gradlew build")),dict(tool_name="WebFetch")])))
        self.assertEqual(d["denied"],["Bash: ./gradlew build","WebFetch"])
    def test_build_rule_only_for_claude_edit(self):
        def cmd(provider,**kw):
            with patch.object(h,"cli_path",return_value=[provider]):
                return h.command(h.parse_agent(dict(name="A",provider=provider,**kw)),"./gradlew build")
        dev=cmd("claude",role="developer",access="edit")
        self.assertIn("Bash(./gradlew build)",dev[dev.index("--allowedTools")+1].split(","))
        self.assertNotIn("--allowedTools",cmd("claude",role="reviewer"))
        self.assertNotIn("--allowedTools",cmd("codex",role="developer",access="edit"))
    def test_npm_layouts(self):
        with tempfile.TemporaryDirectory() as tmp:
            def put(entry,data=b"x"):
                p=Path(tmp)/"node_modules"/entry;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);return str(p)
            exe=put("@anthropic-ai/claude-code/bin/claude.exe",b"echo not installed")
            self.assertIsNone(h.npm_command("claude",tmp,"node"))
            put("@anthropic-ai/claude-code/bin/claude.exe",b"MZ\x90")
            self.assertEqual(h.npm_command("claude",tmp,None),[exe])
            old=put("@google/gemini-cli/dist/index.js")
            self.assertEqual(h.npm_command("gemini",tmp,"node"),["node",old])
            new=put("@google/gemini-cli/bundle/gemini.js")
            self.assertEqual(h.npm_command("gemini",tmp,"node"),["node",new])
            self.assertIsNone(h.npm_command("codex",tmp,"node"))
    def test_build_command_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            for bad in ("a && b","a; b","a *","a(b)","a,b",'"a" b',"a  b","a\nb","$(a)","missing-tool-xyz build"):
                with self.subTest(bad=bad),self.assertRaises(ValueError): h.resolve_build(bad,tmp)
            tool=Path(tmp)/("gradlew.bat" if os.name=="nt" else "gradlew");tool.write_text("")
            if os.name=="nt": (Path(tmp)/"gradlew").write_text("unix script")
            else:
                with self.assertRaises(ValueError): h.resolve_build("./gradlew build",tmp)
                tool.chmod(0o755)
            self.assertEqual(h.resolve_build("./gradlew build",tmp),[str(tool.resolve()),"build"])
    def test_failure_reasons(self):
        r=h.failure_reason
        text=r("claude",json.dumps(dict(type="result",subtype="error_max_turns",is_error=True,errors=["Reached maximum number of turns (6)"],total_cost_usd=.2)),"",1)
        self.assertIn("turn limit",text);self.assertIn("(6)",text);self.assertIn("$0.2000",text)
        self.assertIn("cost cap",r("claude",'{"subtype":"error_max_budget_usd","is_error":true}',"",1))
        self.assertIn("Please run /login",r("claude",'{"subtype":"success","is_error":true,"result":"Not logged in. Please run /login"}',"",1))
        self.assertIn("unknown option",r("claude","","error: unknown option '--x'",1))
        self.assertIn("quota hit",r("codex",'{"type":"turn.started"}\n{"type":"turn.failed","error":{"message":"quota hit"}}',"progress noise",1))
        self.assertIn("bad auth",r("gemini","",'{"error":{"message":"bad auth"}}',41))
        self.assertIn("no explanation",r("claude","","",1))
        self.assertNotIn("abcdefgh",r("claude","","key sk-ant-abcdefghijk refused",1))
        self.assertLess(len(r("claude",json.dumps(dict(is_error=True,result="x"*9000)),"",1)),1700)
    def test_run_build(self):
        run=lambda code,timeout=30:h.run_build([sys.executable,"-c",code],Path.cwd(),timeout,threading.Event(),lambda p:None)
        self.assertTrue(run("print('fine')")[0])
        ok,report=run("print('x'*20000);print('BUILD FAILED');raise SystemExit(3)")
        self.assertFalse(ok);self.assertIn("exit code 3",report);self.assertIn("BUILD FAILED",report)
        self.assertLess(len(report),h.MAX_BUILD_OUTPUT+200)
        ok,report=run("import time;time.sleep(30)",1)
        self.assertFalse(ok);self.assertIn("stopped after 1 s",report)
    @unittest.skipUnless(shutil.which("git"),"git required")
    def test_git_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIn("unavailable",h.git_evidence(tmp))
            git=lambda *a:subprocess.run(["git","-c","user.name=t","-c","user.email=t@example.org","-c","commit.gpgsign=false",*a],cwd=tmp,check=True,capture_output=True)
            git("init");f=Path(tmp)/"a.txt";f.write_text("old\n");git("add",".");git("commit","-m","x")
            self.assertIn("none",h.git_evidence(tmp))
            f.write_text("new\n");(Path(tmp)/"b.txt").write_text("b")
            text=h.git_evidence(tmp)
            self.assertIn("+new",text);self.assertIn("b.txt",text)
            f.write_text("z\n"*h.MAX_DIFF)
            text=h.git_evidence(tmp)
            self.assertIn("truncated",text);self.assertLess(len(text),h.MAX_DIFF+1000)

class HubTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.hub=h.Hub(self.root,self.root/"state")
    def tearDown(self):
        self.hub.close();self.tmp.cleanup()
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
    def fake(self,**kw):
        return dict(dict(answer="done",input=1,output=1,cache_read=None,cache_write=None,cost_usd=.1),**kw)
    def test_denied_action_needs_attention(self):
        ids=[self.hub.save_agent(dict(name=n,role="planner",provider="claude")) for n in ("a","b")]
        with patch.object(h,"run_provider",side_effect=[self.fake(denied=["Bash: ./gradlew build"]),self.fake()]) as r:
            self.hub.submit(dict(task="t",agents=ids));self.wait()
            self.assertIn("./gradlew build",r.call_args_list[1].args[2])
        s=self.hub.snapshot()
        self.assertEqual({x["agent"]:x["status"] for x in s["runs"]},{"a":"attention","b":"complete"})
        self.assertEqual(s["totals"]["5h"][0]["runs"],2)
    def test_tester_gets_build_result(self):
        ident=self.hub.save_agent(dict(name="t",role="tester",provider="claude"))
        self.hub.build_argv=[sys.executable,"-c","print('BUILD FAILED');raise SystemExit(1)"]
        with patch.object(h,"run_provider",return_value=self.fake()) as r:
            self.hub.submit(dict(task="t",agents=[ident]));self.wait()
            self.assertIn("BUILD FAILED",r.call_args.args[6])
        run=self.hub.snapshot()["runs"][0]
        self.assertEqual(run["status"],"attention");self.assertIn("exit code 1",run["answer"])
    def test_stop_during_build(self):
        ident=self.hub.save_agent(dict(name="t",role="tester",provider="claude"))
        self.hub.build_argv=[sys.executable,"-c","import time;time.sleep(30)"]
        with patch.object(h,"run_provider") as r:
            self.hub.submit(dict(task="t",agents=[ident]))
            end=time.monotonic()+10
            while self.hub.process is None and time.monotonic()<end: time.sleep(.01)
            self.hub.cancel();self.wait();r.assert_not_called()
        self.assertEqual(self.hub.snapshot()["runs"][0]["status"],"cancelled")
    def test_second_instance_refused(self):
        self.hub.db.execute("INSERT INTO runs(id,status,started) VALUES('x','running',1)");self.hub.db.commit()
        with self.assertRaises(RuntimeError): h.Hub(self.root,self.root/"state")
        self.assertEqual(self.hub.snapshot()["runs"][0]["status"],"running")
        self.hub.close()
        self.hub=h.Hub(self.root,self.root/"state")
        self.assertEqual(self.hub.snapshot()["runs"][0]["status"],"interrupted")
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
