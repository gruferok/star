"""Regressions for defects found during the package review."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_isolated import ExecutionTests, RouterTests
from killer_execution import Session, protocol
from killer_router import RouterQueue


class ExecutionRegressions(ExecutionTests):
    def test_failed_removal_not_immediately_retried(self):
        attempts=[]
        def stop(*args):
            attempts.append(args)
            raise RuntimeError('ambiguous removal outcome')
        self.ex.stop=stop
        with self.assertRaises(ExceptionGroup):
            self.ex.emergency_stop(sessions=[self.worker],request_id='stop')
        self.assertEqual(len(attempts),1)

    def test_close_cannot_revert_to_pause(self):
        args=dict(sessions=[self.worker],window='one',now=100,minutes_left=15,pct=90)
        self.ex.finish(**args,continuing=lambda s:False)
        self.ex.finish(**args,continuing=lambda s:True)
        self.assertEqual(self.calls,[('КОНЕЦ ОКНА','worker')])

    def test_identifier_delimiters_do_not_collide(self):
        from killer_execution import operation_key
        self.assertNotEqual(operation_key('a:b','c','stop'),operation_key('a','b:c','stop'))
        with self.assertRaises(ValueError): operation_key('','c','stop')

    def test_completion_audit_failure_keeps_cooldown(self):
        def audit(e):
            if e['phase']=='completed': raise RuntimeError('audit down')
        self.ex.journal=audit
        with self.assertRaises(RuntimeError): self.ex.launch(**self.args)
        self.assertEqual(self.ex.last_spawn,1000)
        self.assertFalse(self.ex.launch(**{**self.args,'key':'second','now':1001}))

    def test_completion_audit_failure_keeps_pause_state(self):
        def audit(e):
            if e['phase']=='completed': raise RuntimeError('audit down')
        self.ex.journal=audit
        with self.assertRaises(RuntimeError):
            self.ex.finish(sessions=[self.worker],window='one',now=100,
                           minutes_left=15,pct=90,continuing=lambda s:True)
        self.assertEqual(self.ex.paused,{'worker':'one'})

    def test_close_clears_pause(self):
        args=dict(sessions=[self.worker],window='one',now=100,minutes_left=15,pct=90)
        self.ex.finish(**args,continuing=lambda s:True)
        self.ex.finish(**args,continuing=lambda s:False)
        self.ex.resume(sessions=[self.worker],window='two')
        self.assertEqual(self.calls,[('ПАУЗА','worker'),('КОНЕЦ ОКНА','worker')])

    def test_stop_latches_launch(self):
        self.ex.emergency_stop(sessions=[],request_id='stop')
        self.assertFalse(self.ex.launch(**self.args))

    def test_stop_survives_audit_outage(self):
        def audit(e): raise RuntimeError('audit down')
        self.ex.journal=audit
        with self.assertRaises(ExceptionGroup):
            self.ex.emergency_stop(sessions=[self.worker],request_id='stop')
        self.assertIn(('remove','worker'),self.calls)

    def test_rejected_send_not_deduplicated(self):
        self.ex.send=lambda *args:False
        with self.assertRaises(RuntimeError):
            self.ex.finish(sessions=[self.worker],window='one',now=100,
                           minutes_left=15,pct=90,continuing=lambda s:True)
        self.assertFalse(self.ex.done)
        self.assertFalse(self.ex.paused)

    def test_invalid_spawn_receipt(self):
        self.ex.spawn=lambda *args:Session('wrong','p','human')
        with self.assertRaises(RuntimeError): self.ex.launch(**self.args)
        self.assertEqual(self.ex.last_spawn,1000)

    def test_bad_protocol_range(self):
        for override in ({'pct':101},{'pct':-1},{'context_tokens':-1},{'continuing':'yes'}):
            with self.assertRaises(ValueError):
                protocol(**{**dict(pct=90,context_tokens=0,continuing=True,minutes_left=15),**override})


class RouterRegressions(RouterTests):
    def test_empty_db_rejected(self):
        with self.assertRaises(ValueError): RouterQueue('')

    def test_memory_db_rejected(self):
        with self.assertRaises(ValueError): RouterQueue(':memory:')

    def test_invalid_payload_nan(self):
        with self.assertRaises(ValueError):
            self.queue.enqueue(project=self.project,kind='черновик',model='m',
                               payload={'x':float('nan')},max_tokens=1)

    def test_empty_day_rejected(self):
        self.add()
        with self.assertRaises(ValueError): self.queue.run_one(**{**self.args,'day':''})

    def test_symlink_does_not_call_provider(self):
        self.add()
        (self.project/'.claude').symlink_to(self.root,target_is_directory=True)
        with self.assertRaises(ValueError): self.queue.run_one(**self.args)
        self.assertFalse(self.calls)

    def test_distinct_databases_cannot_overwrite_results(self):
        self.add();self.queue.run_one(**self.args)
        first=Path(self.queue.jobs()[0]['result_path'])
        other=RouterQueue(self.root/'other.sqlite')
        other.enqueue(project=self.project,kind='черновик',model='m',payload={},max_tokens=1)
        other.run_one(**{**self.args,'client':lambda **kw:'another result'})
        second=Path(other.jobs()[0]['result_path'])
        self.assertNotEqual(first,second)
        self.assertIn('draft',first.read_text())

    def test_generator_access_supported(self):
        self.add()
        self.assertEqual(self.queue.run_one(**{**self.args,'access':(p for p in [self.project])}),1)

    def test_relative_access_rejected(self):
        with self.assertRaises(ValueError): self.queue.run_one(**{**self.args,'access':['relative']})


def load_tests(loader, tests, pattern):
    import unittest
    suite=unittest.TestSuite()
    for cls in (ExecutionRegressions, RouterRegressions):
        for name in cls.__dict__:
            if name.startswith('test_'):
                suite.addTest(cls(name))
    return suite
