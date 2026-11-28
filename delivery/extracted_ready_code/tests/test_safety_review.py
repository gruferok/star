"""Separate invariant-focused review pass; not an independent AI agent."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'app'))
import unittest
import tempfile
from concurrent.futures import ThreadPoolExecutor
from killer_execution import protocol
from killer_router import RouterQueue


class SafetyReview(unittest.TestCase):
    def test_protocol_grid(self):
        for minutes in (0,15,50,55,56,100):
            for pct in (0,90,99,100):
                for context in (0,400000,400001):
                    for continuing in (False,True):
                        value=protocol(continuing=continuing,minutes_left=minutes,pct=pct,context_tokens=context)
                        must_close=(not continuing or context>400000 or (pct>=100 and minutes>55))
                        self.assertEqual(value,'КОНЕЦ ОКНА' if must_close else 'ПАУЗА')

    def test_parallel_reservation_never_spends_reserve(self):
        with tempfile.TemporaryDirectory() as temp:
            project=Path(temp)/'project';project.mkdir()
            database=Path(temp)/'queue.sqlite'
            queue=RouterQueue(database)
            for _ in range(30):
                queue.enqueue(project=project,kind='черновик',model='m',payload={},max_tokens=1)
            def run(_):
                return RouterQueue(database).run_one(client=lambda **kw:'text',access=[project],model='m',
                    day='one',now=1000,daily_limit=10,external_used=0,rpm=100,tpm=100)
            with ThreadPoolExecutor(max_workers=8) as pool:
                result=list(pool.map(run,range(30)))
            self.assertEqual(sum(x is not None for x in result),8)
            self.assertEqual(sum(j['status']=='done' for j in queue.jobs()),8)


if __name__=='__main__': unittest.main()
