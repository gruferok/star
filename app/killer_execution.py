"""Isolated stage-C primitives. No live transport is imported or enabled."""
from dataclasses import dataclass
from threading import RLock
from typing import Callable
import math
import json


class AuditIntentError(RuntimeError):
    """Intent audit failed before any transport was invoked."""


def operation_key(*parts):
    if any(not isinstance(p, str) or not p for p in parts):
        raise ValueError('nonempty string identifiers required')
    return json.dumps(parts, ensure_ascii=False, separators=(',', ':'))


@dataclass(frozen=True)
class Session:
    sid: str
    project: str
    role: str
    context_tokens: int = 0


def protocol(*, continuing: bool, minutes_left: float, pct: float,
             context_tokens: int, pings_at_limit: bool = False) -> str:
    """Caller invokes at target reached or T-15; never on human sessions."""
    if (not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in (minutes_left, pct))
            or not 0 <= pct <= 100 or type(context_tokens) is not int or context_tokens < 0
            or type(continuing) is not bool or type(pings_at_limit) is not bool):
        raise ValueError('invalid protocol metrics')
    if context_tokens > 400_000 or (pct >= 100 and minutes_left > 55 and not pings_at_limit):
        return 'КОНЕЦ ОКНА'
    return 'ПАУЗА' if continuing else 'КОНЕЦ ОКНА'


def prompt(project: str, deadline: str, task: str = 'нет', mission: str = '',
           recipe: str = '') -> str:
    extra = ('Разведчик собирает PROJECT_INDEX и закрытые направления; 10 форков ищут '
             'новые направления, затем непрерывная проверка по CLAUDE.md. '
             'Не трогай live/ и production без разрешения.' if recipe == 'fast' else recipe)
    return f'''ultracode. Ты — выжимщик KILLER в проекте {project}, срок {deadline}.
Максимально полезная работа; независимые задачи распараллель по агентам.
Приоритет: 1. [авто] в поставленных задачах через office_task where=поставленные
(action=список|взять|сделано|вернуть). 2. План: {task}. 3. Бэклог офиса.
4. Миссия: {mission}. Если всё пусто — аудит с отчётом без правок.
{extra}
CLAUDE.md выше этого текста. Не ломай работающий код, не трогай сессии человека,
чужие проекты и панель; никаких пробных claude -p.
ПАУЗА: не запускай новых агентов, заверши шаг и стой без хэндоффа.
ПРОДОЛЖАЙ: продолжай с того же места.
КОНЕЦ ОКНА: заверши шаг, хэндофф в .claude/office/killer/<дата>-handoff.md.
СТОП: хэндофф и остановись сразу. На вехах короткий отчёт оркестратору.
'''


class Executor:
    """Single coordinator instance; adapters must honour idempotency keys.

    spawn(project, model, prompt, key)->Session must assign and persist killer
    role before returning. stop(session, key) must verify current role itself.
    journal(event) must be durable; exceptions are not swallowed.
    """
    def __init__(self, *, spawn: Callable, send: Callable, stop: Callable,
                 journal: Callable, live: bool = False):
        if type(live) is not bool:
            raise ValueError("live must be explicit bool")
        self.spawn, self.send, self.stop, self.journal = spawn, send, stop, journal
        self.live = live
        self.lock = RLock()
        self.last_spawn = None
        self.done = set()
        self.paused = {}
        self.stopped = False
        self.closed = set()

    def _act(self, key, action, reason, numbers, call, on_success=lambda: None):
        if not isinstance(key, str) or not key:
            raise ValueError("nonempty idempotency key required")
        if key in self.done:
            return False
        try:
            self.journal(dict(key=key, action=action, reason=reason, numbers=numbers,
                              phase='intent', dry_run=not self.live))
        except Exception as exc:
            raise AuditIntentError('intent audit unavailable') from exc
        if not self.live:
            return False
        result = call()
        if result is False:
            raise RuntimeError("adapter rejected operation")
        self.done.add(key)
        on_success()
        self.journal(dict(key=key, action=action, reason=reason, numbers=numbers,
                          phase='completed', dry_run=False))
        return result if result is not None else True

    def launch(self, *, key, now, project, access, sessions, mode_cap,
               project_cap, deadline, task='', mission='', recipe='', model='opus',
               calibrated_models=('opus',)):
        with self.lock:
            if (not isinstance(now, (int, float)) or isinstance(now, bool) or not math.isfinite(now)
                    or type(mode_cap) is not int or mode_cap < 1
                    or type(project_cap) is not int or project_cap < 1):
                raise ValueError('invalid time or caps')
            if self.stopped:
                return False
            workers = [s for s in sessions if s.role == 'killer']
            if (project not in access or len(workers) >= mode_cap or
                    sum(s.project == project for s in workers) >= project_cap or
                    model not in calibrated_models or
                    (self.last_spawn is not None and now - self.last_spawn < 180)):
                return False
            def spawn_checked():
                # Ambiguous transport timeout can mean a process already exists.
                self.last_spawn = now
                result = self.spawn(project, model,
                    prompt(project, deadline, task, mission, recipe), key)
                # Reserve cooldown even if transport returns a malformed receipt:
                # the external process may already have been created.
                if (not isinstance(result, Session) or not result.sid or
                        result.role != 'killer' or result.project != project):
                    raise RuntimeError('invalid spawn receipt; reconcile external outcome')
                return result
            return self._act(key, 'spawn', 'access/caps/cooldown verified',
                             dict(project=project, now=now), spawn_checked)

    def finish(self, *, sessions, window, now, minutes_left, pct, continuing,
               pings_at_limit=False):
        with self.lock:
            if self.stopped:
                return
            for s in sessions:
                if s.role != 'killer':
                    continue
                if (window, s.sid) in self.closed:
                    continue
                action = protocol(continuing=continuing(s), minutes_left=minutes_left,
                                  pct=pct, context_tokens=s.context_tokens,
                                  pings_at_limit=pings_at_limit)
                key = operation_key(window, s.sid, action)
                def update_state(s=s, action=action):
                    if action == 'ПАУЗА':
                        self.paused[s.sid] = window
                    else:
                        self.paused.pop(s.sid, None)
                        self.closed.add((window, s.sid))
                self._act(key, action, 'end-window protocol',
                                 dict(now=now, pct=pct, minutes_left=minutes_left),
                                 lambda s=s, action=action, key=key: self.send(s, action, key),
                                 on_success=update_state)

    def resume(self, *, sessions, window):
        with self.lock:
            if self.stopped:
                return
            for s in sessions:
                if s.role != 'killer' or s.sid not in self.paused or self.paused[s.sid] == window:
                    continue
                key = operation_key(window, s.sid, 'resume')
                if self._act(key, 'ПРОДОЛЖАЙ', 'new window confirmed', {},
                             lambda s=s, key=key: self.send(s, 'ПРОДОЛЖАЙ', key),
                             on_success=lambda s=s: self.paused.pop(s.sid, None)):
                    self.paused.pop(s.sid, None)

    def emergency_stop(self, *, sessions, request_id):
        with self.lock:
            self.stopped = True
            errors = []
            for s in sessions:
                if s.role != 'killer':
                    continue
                key = operation_key(request_id, s.sid, 'stop')
                # Broken mail transport must not prevent removal or other stops.
                for suffix, action, callback in (
                    ('', 'СТОП', lambda s=s, key=key: self.send(s, 'СТОП', key)),
                    (':remove', 'remove', lambda s=s, key=key: self.stop(s, key + ':remove')),
                ):
                    try:
                        self._act(key + suffix, action, 'human emergency stop; adapter handles grace', {}, callback)
                    except Exception as exc:
                        errors.append(exc)
                        if (action == 'remove' and isinstance(exc, AuditIntentError)
                                and self.live and key + suffix not in self.done):
                            try:
                                result = callback()
                                if result is False:
                                    raise RuntimeError("removal rejected")
                                self.done.add(key + suffix)
                            except Exception as removal_error:
                                errors.append(removal_error)
                self.paused.pop(s.sid, None)
            if errors:
                raise ExceptionGroup('emergency stop transport failures', errors)
