from datetime import datetime,timezone,timedelta
from pathlib import Path
import tempfile,json,unittest
from telemetry import ClaudeTelemetry

class TelemetryTest(unittest.TestCase):
    def test_metadata_only_deduplicates_and_windows(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);sub=root/"subagents";sub.mkdir()
            recent=datetime.now(timezone.utc).isoformat()
            older=(datetime.now(timezone.utc)-timedelta(days=2)).isoformat()
            def msg(i,time,n):
                return {"type":"assistant","timestamp":time,"message":{"id":i,"model":"example","usage":{"input_tokens":n,"output_tokens":2},"content":"private fixture"}}
            (sub/"sample.jsonl").write_text("\n".join(map(json.dumps,[msg("a",recent,3),msg("a",recent,5),msg("b",older,10)])))
            result=ClaudeTelemetry(root).snapshot()
            a=result["windows"]["5h"][0]
            self.assertEqual((a["messages"],a["input"],a["output"],a["agent"]),(1,5,2,"Subagent"))
            self.assertEqual(result["windows"]["7d"][0]["input"],15)
            self.assertIsNone(a["cache_read"])
            self.assertNotIn("private fixture",json.dumps(result))
            self.assertNotIn(str(root),json.dumps(result))
