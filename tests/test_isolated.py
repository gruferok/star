# -*- coding: utf-8 -*-
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
import tempfile
import unittest
from killer_execution import Executor, Session, protocol, prompt
from killer_router import RouterQueue


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.events, self.calls = [], []
        def spawn(project, model, text, key):
            self.calls.append(('spawn', key))
            return Session('new', project, 'killer')
        self.ex = Executor(spawn=spawn, send=lambda s,a,k:self.calls.append((a,s.sid)),
                           stop=lambda s,k:self.calls.append(('remove',s.sid)),
                           journal=self.events.append, live=True)
        self.human = Session('human','p','human')
        self.worker = Session('worker','p','killer')
        self.args = dict(key='launch1',now=1000,project='p',access=['p'],sessions=[],
                         mode_cap=4,project_cap=2,deadline='12:00')

    def test_prompt(self):
        text = prompt('p','12:00',recipe='fast')
        for s in ['ultracode','[авто]','CLAUDE.md','10 форков','ПАУЗА','ПРОДОЛЖАЙ','СТОП']:
            self.assertIn(s,text)

    def test_launch(self):
        self.assertEqual(self.ex.launch(**self.args).role,'killer')
        self.assertEqual(self.ex.last_spawn,1000)

    def test_empty_access(self):
        self.assertFalse(self.ex.launch(**{**self.args,'access':[]}))
        self.assertFalse(self.calls)

    def test_caps(self):
        for override in [dict(mode_cap=1,sessions=[self.worker]),dict(project_cap=1,sessions=[self.worker])]:
            self.assertFalse(self.ex.launch(**{**self.args,**override}))

    def test_human_not_counted(self):
        self.assertTrue(self.ex.launch(**{**self.args,'sessions':[self.human],'mode_cap':1}))

    def test_cooldown_and_idempotency(self):
        self.ex.launch(**self.args)
        self.assertFalse(self.ex.launch(**{**self.args,'key':'other','now':1179}))
        self.assertFalse(self.ex.launch(**{**self.args,'now':1180}))
        self.assertTrue(self.ex.launch(**{**self.args,'key':'other','now':1180}))
        self.assertEqual(len(self.calls),2)

    def test_uncalibrated(self):
        self.assertFalse(self.ex.launch(**{**self.args,'model':'fable'}))

    def test_dry_run(self):
        self.ex.live=False
        self.assertFalse(self.ex.launch(**self.args))
        self.assertFalse(self.calls)
        self.assertTrue(self.events[0]['dry_run'])

    def test_protocol_boundaries(self):
        base=dict(continuing=True,minutes_left=55,pct=100,context_tokens=400000)
        self.assertEqual(protocol(**base),'ПАУЗА')
        for extra in [dict(minutes_left=55.01),dict(context_tokens=400001),dict(continuing=False)]:
            self.assertEqual(protocol(**{**base,**extra}),'КОНЕЦ ОКНА')
        self.assertEqual(protocol(**{**base,'minutes_left':60,'pings_at_limit':True}),'ПАУЗА')

    def test_pause_resume_only_workers_once(self):
        args=dict(sessions=[self.human,self.worker],window='one',now=100,
                  minutes_left=15,pct=90,continuing=lambda s:True)
        self.ex.finish(**args)
        self.ex.finish(**args)
        self.ex.resume(sessions=args['sessions'],window='one')
        self.assertEqual(self.calls,[('ПАУЗА','worker')])
        self.ex.resume(sessions=args['sessions'],window='two')
        self.ex.resume(sessions=args['sessions'],window='two')
        self.assertEqual(self.calls[-1],('ПРОДОЛЖАЙ','worker'))
        self.assertEqual(len(self.calls),2)

    def test_stop_only_workers_once(self):
        for _ in range(2):
            self.ex.emergency_stop(sessions=[self.human,self.worker],request_id='stop1')
        self.assertEqual(self.calls,[('СТОП','worker'),('remove','worker')])

    def test_stop_survives_mail_failure(self):
        def fail(*args): raise RuntimeError('mail unavailable')
        self.ex.send=fail
        with self.assertRaises(ExceptionGroup):
            self.ex.emergency_stop(sessions=[self.human,self.worker,Session('w2','p','killer')],request_id='s')
        self.assertEqual(self.calls,[('remove','worker'),('remove','w2')])

    def test_invalid_metrics(self):
        with self.assertRaises(ValueError):
            protocol(continuing=True,minutes_left=float('nan'),pct=90,context_tokens=0)

    def test_transport_failure_not_marked_done(self):
        self.ex.spawn=lambda *a: (_ for _ in ()).throw(RuntimeError('failure'))
        with self.assertRaises(RuntimeError):
            self.ex.launch(**self.args)
        self.assertEqual(self.ex.last_spawn,1000)
        self.assertFalse(self.ex.done)


class RouterTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.project=self.root/'project'
        self.project.mkdir()
        self.queue=RouterQueue(self.root/'jobs.sqlite')
        self.calls=[]
        def client(**kwargs):
            self.calls.append(kwargs)
            return 'draft'
        self.args=dict(client=client,access=[self.project],model='m',day='day1',now=1000,
                       daily_limit=10,external_used=0,rpm=10,tpm=1000)

    def add(self,**kw):
        return self.queue.enqueue(**dict(project=self.project,kind='черновик',model='m',payload={'prompt':'text'},max_tokens=100,**kw))

    def test_output_only_inbox(self):
        self.add()
        self.assertEqual(self.queue.run_one(**self.args),1)
        path=Path(self.queue.jobs()[0]['result_path'])
        self.assertEqual(path.parent,self.project/'.claude/office/router-inbox')
        self.assertIn('Роутер, перепроверить', path.read_text(encoding='utf-8'))
        self.assertEqual(self.queue.jobs()[0]['status'],'done')

    def test_empty_access(self):
        self.add()
        self.assertIsNone(self.queue.run_one(**{**self.args,'access':[]}))
        self.assertFalse(self.calls)

    def test_pinned_model(self):
        self.add()
        self.assertIsNone(self.queue.run_one(**{**self.args,'model':'other'}))

    def test_day_reserve_and_rollover(self):
        for _ in range(10): self.add()
        for _ in range(8): self.assertIsNotNone(self.queue.run_one(**self.args))
        self.assertIsNone(self.queue.run_one(**self.args))
        self.assertIsNotNone(self.queue.run_one(**{**self.args,'day':'day2','now':1100}))

    def test_external_usage(self):
        self.add()
        self.assertIsNone(self.queue.run_one(**{**self.args,'external_used':8}))

    def test_reserve_cannot_be_lowered(self):
        self.add()
        with self.assertRaises(ValueError): self.queue.run_one(**{**self.args,'reserve_pct':19})

    def test_rpm(self):
        self.add();self.add()
        args={**self.args,'rpm':1}
        self.queue.run_one(**args)
        self.assertIsNone(self.queue.run_one(**args))
        self.assertIsNotNone(self.queue.run_one(**{**args,'now':1060}))

    def test_tpm(self):
        self.add();self.add()
        args={**self.args,'tpm':150}
        self.queue.run_one(**args)
        self.assertIsNone(self.queue.run_one(**args))

    def test_failure_not_retried(self):
        self.add()
        def fail(**kwargs): raise RuntimeError('provider failure')
        with self.assertRaises(RuntimeError): self.queue.run_one(**{**self.args,'client':fail})
        self.assertEqual(self.queue.jobs()[0]['status'],'failed')
        self.assertIsNone(self.queue.run_one(**self.args))

    def test_symlink_rejected(self):
        self.add()
        (self.project/'.claude').symlink_to(self.root,target_is_directory=True)
        with self.assertRaises(ValueError): self.queue.run_one(**self.args)
        self.assertEqual(self.queue.jobs()[0]['status'],'failed')

    def test_second_instance_same_ledger(self):
        self.add();self.add()
        self.queue.run_one(**{**self.args,'external_used':7})
        other=RouterQueue(self.root/'jobs.sqlite')
        self.assertIsNone(other.run_one(**{**self.args,'external_used':7}))


if __name__ == '__main__': unittest.main()
