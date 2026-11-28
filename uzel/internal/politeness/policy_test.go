package politeness

import (
	"testing"
	"time"
)

// Переключаемые правила ПК: полный экран и ввод. Выключенный ввод не делает
// узел «занятым», но тишина idle_after_s по-прежнему держит «уступает»;
// выключенная и она — узел свободен сразу.
func TestBusyRulesSwitchable(t *testing.T) {
	now := time.Now()
	s := Signals{At: now, IdleSec: 0.2, Fullscreen: true, MemFreeMB: 8000, DiskFreeMB: 50000}
	p := pol()
	m := NewMachine(p)
	if a, r, _ := m.Feed(s); a != Busy || r != "fullscreen" {
		t.Fatalf("умолчание: полный экран — busy, %s %q", a, r)
	}
	p.BusyOnFullscreen = false
	m.SetPolicy(p)
	if a, r, _ := m.Feed(s); a != Busy || r != "input" {
		t.Fatalf("без полного экрана остаётся ввод: %s %q", a, r)
	}
	p.BusyOnInput = false
	m.SetPolicy(p)
	if a, r, _ := m.Feed(s); a != Yielding || r != "recent-input" {
		t.Fatalf("без ввода — тишина держит yielding: %s %q", a, r)
	}
	p.IdleAfterS = 0
	m.SetPolicy(p)
	if a, _, changed := m.Feed(s); a != Free || !changed {
		t.Fatalf("всё выключено — free сразу: %s", a)
	}
	if m.Policy() != p {
		t.Error("Policy() не отдаёт действующую")
	}
}

// Резерв памяти живьём: тот же сигнал после снятия резерва — свободен,
// после возвращения — снова «недоступен/память».
func TestReserveLive(t *testing.T) {
	now := time.Now()
	s := Signals{At: now, IdleSec: 900, MemFreeMB: 1500, DiskFreeMB: 50000}
	p := pol()
	m := NewMachine(p)
	if a, r, _ := m.Feed(s); a != Unavailable || r != "memory" {
		t.Fatalf("резерв %d при свободных 1500 — unavailable/memory, %s %q", p.MemReserveMB, a, r)
	}
	p.MemReserveMB = 0
	m.SetPolicy(p)
	if a, _, _ := m.Feed(s); a != Free {
		t.Fatalf("резерв снят — free, %s", a)
	}
	p.MemReserveMB = 2000
	m.SetPolicy(p)
	if a, r, _ := m.Feed(s); a != Unavailable || r != "memory" {
		t.Fatalf("резерв возвращён — снова unavailable/memory, %s %q", a, r)
	}
}
