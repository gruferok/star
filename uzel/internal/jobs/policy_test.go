package jobs

import (
	"encoding/json"
	"strings"
	"sync"
	"testing"
	"time"

	"razrab/uzel/internal/config"
	"razrab/uzel/internal/executor"
	"razrab/uzel/internal/inventory"
	"razrab/uzel/internal/politeness"
	"razrab/uzel/internal/proto"
)

// Подставной исполнитель: процесса нет, есть ручка, которая помнит паузу и
// долю CPU. Живое применение политики проверяется по ней — без настоящих
// процессов и без гонки с планировщиком Windows.
type fakeHandle struct {
	mu     sync.Mutex
	paused bool
	cpu    int
	sets   int
	killed chan string
}

func (h *fakeHandle) Wait() executor.Result {
	o := <-h.killed
	return executor.Result{RC: -1, Outcome: o}
}
func (h *fakeHandle) Pause() error { h.mu.Lock(); h.paused = true; h.mu.Unlock(); return nil }
func (h *fakeHandle) Resume() error {
	h.mu.Lock()
	h.paused = false
	h.mu.Unlock()
	return nil
}
func (h *fakeHandle) Kill(o string) {
	select {
	case h.killed <- o:
	default:
	}
}
func (h *fakeHandle) SetCPU(p int) error {
	h.mu.Lock()
	h.cpu, h.sets = p, h.sets+1
	h.mu.Unlock()
	return nil
}
func (h *fakeHandle) Stats() executor.Stats { return executor.Stats{} }
func (h *fakeHandle) Pid() int              { return 1 }
func (h *fakeHandle) state() (bool, int) {
	h.mu.Lock()
	defer h.mu.Unlock()
	return h.paused, h.cpu
}

type fakeRunner struct {
	mu      sync.Mutex
	handles []*fakeHandle
	reqs    []executor.Request
}

func (r *fakeRunner) Start(req executor.Request) (executor.Handle, error) {
	h := &fakeHandle{killed: make(chan string, 1), cpu: req.CPUPercent}
	r.mu.Lock()
	r.handles = append(r.handles, h)
	r.reqs = append(r.reqs, req)
	r.mu.Unlock()
	return h, nil
}
func (r *fakeRunner) SelfTest(string) executor.SelfTestResult {
	return executor.SelfTestResult{JobObject: true}
}
func (r *fakeRunner) handle(i int) *fakeHandle {
	r.mu.Lock()
	defer r.mu.Unlock()
	if i < len(r.handles) {
		return r.handles[i]
	}
	return nil
}

func newPolicyManager(t *testing.T) (*Manager, *fakeSender, *fakeRunner) {
	t.Helper()
	fs := &fakeSender{up: true}
	rn := &fakeRunner{}
	caps := inventory.Caps{Roles: []string{"process"}, Packs: []string{"shell"},
		Isolation: map[string]any{"network": []string{"none", "allow", "full"}}, MaxJobs: 2}
	pol := config.Defaults(16384, false)
	pol.MemCapMB = 4096
	cfg := config.Config{Politeness: pol, BundleCacheMB: 4096, JobsKeepDays: 7}
	m := NewManager(Env{Dir: t.TempDir(), Cfg: cfg, Caps: caps, Target: inventory.Target(), Send: fs,
		Log: func(s string) { t.Log(s) }, Runner: rn, DiskFreeMB: func() int { return 100000 }})
	return m, fs, rn
}

func until(t *testing.T, what string, cond func() bool) {
	t.Helper()
	edge := time.Now().Add(5 * time.Second)
	for time.Now().Before(edge) {
		if cond() {
			return
		}
		time.Sleep(10 * time.Millisecond)
	}
	t.Fatal(what)
}

// Политика с панели применяется к работающему менеджеру без перезапуска:
// снятая пауза при занятости продолжает стоящую задачу, возвращённая —
// снова ставит на паузу (хозяин всё ещё занят), поднятый потолок CPU
// доходит до идущей задачи, урезанный max_jobs отказывает новой, не трогая
// идущую.
func TestSetPolicyLive(t *testing.T) {
	m, fs, rn := newPolicyManager(t)
	m.SetAvail(politeness.Free, "") // до первого сигнала менеджер «уступает» и режет CPU вдвое
	s := shellSpec(idA, "long")
	s.Limits.CPUPercent = 100 // просит всё — при старте урезана до 50
	submit(m, s)
	if fs.wait(proto.TJobStarted, idA, 5*time.Second) == nil {
		t.Fatal("нет job.started")
	}
	h := rn.handle(0)
	if _, cpu := h.state(); cpu != 50 {
		t.Fatalf("при старте доля CPU %d, ждали 50 (потолок узла)", cpu)
	}

	m.SetAvail(politeness.Busy, "input")
	until(t, "busy не поставил паузу", func() bool { p, _ := h.state(); return p })

	p := m.pol()
	p.PauseOnBusy = false
	m.SetPolicy(p)
	until(t, "снятая пауза при занятости не продолжила задачу", func() bool {
		paused, _ := h.state()
		return !paused && fs.find(proto.TJobResumed, idA) != nil
	})
	if st := m.get(idA).state().Status; st != "running" {
		t.Fatalf("статус после снятия паузы: %s", st)
	}

	p.PauseOnBusy = true
	m.SetPolicy(p)
	until(t, "возвращённая пауза при занятом хозяине не остановила задачу", func() bool { paused, _ := h.state(); return paused })

	m.SetAvail(politeness.Free, "")
	until(t, "free не продолжил", func() bool { paused, _ := h.state(); return !paused })

	p.CpuCapPercent = 100
	m.SetPolicy(p)
	until(t, "поднятый потолок CPU не дошёл до идущей задачи", func() bool { _, cpu := h.state(); return cpu == 100 })
	p.CpuCapPercent = 30
	m.SetPolicy(p)
	until(t, "урезанный потолок CPU не дошёл до идущей задачи", func() bool { _, cpu := h.state(); return cpu == 30 })

	p.MaxJobs = 1
	m.SetPolicy(p)
	submit(m, shellSpec(idB, "second"))
	r := fs.wait(proto.TJobRefused, idB, 5*time.Second)
	if r == nil || !strings.Contains(r["reason"].(string), "занят: 1 задач из 1") {
		t.Fatalf("max_jobs=1 не отказал второй задаче: %v", r)
	}
	if st := m.get(idA).state().Status; st != "running" {
		t.Fatalf("идущая задача пострадала от ужесточения: %s", st)
	}
	// Потолок памяти — для новых: идущая держит свой.
	p.MaxJobs, p.MemCapMB = 2, 256
	m.SetPolicy(p)
	c := shellSpec(idC, "third")
	submit(m, c)
	r = fs.wait(proto.TJobRefused, idC, 5*time.Second)
	if r == nil || !strings.Contains(r["reason"].(string), "память") {
		t.Fatalf("новая задача должна упереться в новый потолок памяти: %v", r)
	}
	if rn.reqs[0].MemMB != 512 || m.get(idA).Eff.MemMB != 512 {
		t.Errorf("потолок памяти идущей задачи сменился: %d", m.get(idA).Eff.MemMB)
	}

	cancel, _ := json.Marshal(proto.JobID{T: proto.TJobCancel, ID: idA})
	m.OnMessage(proto.TJobCancel, cancel)
	if d := fs.wait(proto.TJobDone, idA, 5*time.Second); d == nil || d["outcome"] != "cancelled" {
		t.Fatalf("итог: %v", d)
	}
}

// Снятие после долгой паузы читает политику на каждом такте: 0 с панели —
// preemptible-задача на паузе больше не снимается.
func TestKillAfterPausedLive(t *testing.T) {
	m, fs, rn := newPolicyManager(t)
	submit(m, shellSpec(idA, "long"))
	if fs.wait(proto.TJobStarted, idA, 5*time.Second) == nil {
		t.Fatal("нет job.started")
	}
	m.SetAvail(politeness.Busy, "input")
	until(t, "нет паузы", func() bool { p, _ := rn.handle(0).state(); return p })
	j := m.get(idA)
	j.mu.Lock()
	j.pausedAt = time.Now().Add(-time.Hour)
	j.mu.Unlock()
	p := m.pol()
	p.KillAfterPausedS = 0
	m.SetPolicy(p)
	m.progress(j)
	if fs.find(proto.TJobDone, idA) != nil || j.killedBefore() != "" {
		t.Fatal("kill_after_paused_s = 0 — снимать нельзя")
	}
	p.KillAfterPausedS = 60
	m.SetPolicy(p)
	m.progress(j)
	if d := fs.wait(proto.TJobDone, idA, 5*time.Second); d == nil || d["outcome"] != "evicted" {
		t.Fatalf("час на паузе при пороге 60 с — evicted: %v", d)
	}
}

const idC = "cccccccccccccccccccccccccccccccc"
