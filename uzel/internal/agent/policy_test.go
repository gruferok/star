package agent

import (
	"encoding/json"
	"os"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"razrab/uzel/internal/channel"
	"razrab/uzel/internal/config"
	"razrab/uzel/internal/executor"
	"razrab/uzel/internal/inventory"
	"razrab/uzel/internal/jobs"
	"razrab/uzel/internal/politeness"
	"razrab/uzel/internal/proto"
)

// Агент без сети: канал не подключён (Send отвечает ошибкой, ответы
// проверяются по возврату applyPolicy), менеджер настоящий, UZEL_DIR —
// временный. Хозяин «печатает» и памяти мало: узел занят и недоступен.
func newPolicyAgent(t *testing.T) (*Agent, string) {
	t.Helper()
	dir := t.TempDir()
	t.Setenv("UZEL_DIR", dir)
	c, err := config.Load()
	if err != nil {
		t.Fatal(err)
	}
	c.Politeness.MemReserveMB = 4096
	c.Politeness.IdleAfterS = 300
	if err := config.Save(c); err != nil {
		t.Fatal(err)
	}
	log := func(s string) { t.Log(s) }
	a := &Agent{version: "test", log: log, cfg: c,
		inv:     inventory.Inventory{MemTotalMB: 16384, Threads: 8},
		caps:    inventory.Caps{MaxJobs: c.Politeness.MaxJobs},
		machine: politeness.NewMachine(c.Politeness), avail: politeness.Yielding}
	a.ch = channel.New(config.Identity{}, a, log)
	a.jobs = jobs.NewManager(jobs.Env{Dir: dir, Cfg: c, Caps: a.caps, Target: inventory.Target(), Send: a.ch,
		Log: log, Runner: executor.New(log), DiskFreeMB: func() int { return 100000 }})
	a.last = politeness.Signals{At: time.Now(), IdleSec: 0.3, MemFreeMB: 1000, DiskFreeMB: 50000}
	a.avail, a.reason, _ = a.machine.Feed(a.last)
	a.jobs.SetAvail(a.avail, a.reason)
	if a.avail != politeness.Unavailable || a.reason != "memory" {
		t.Fatalf("исходно ждали unavailable/memory, %s/%s", a.avail, a.reason)
	}
	return a, dir
}

func setMsg(t *testing.T, req string, patch map[string]any) []byte {
	t.Helper()
	raw, err := json.Marshal(map[string]any{"t": proto.TPolicySet, "req": req, "policy": patch})
	if err != nil {
		t.Fatal(err)
	}
	return raw
}

// policy.set живьём: файл переписан, автомат и менеджер видят новые пороги
// без перезапуска, узел сразу свободен; отказ ничего не трогает.
func TestPolicySetLive(t *testing.T) {
	a, dir := newPolicyAgent(t)
	tomlPath := filepath.Join(dir, "uzel.toml")

	rep := a.applyPolicy(setMsg(t, "r1", map[string]any{"mem_reserve_mb": 0, "busy_on_input": false,
		"idle_after_s": 0, "max_jobs": 5}))
	ap, ok := rep.(proto.PolicyApplied)
	if !ok {
		t.Fatalf("ждали policy.applied, пришло %#v", rep)
	}
	if ap.T != proto.TPolicyApplied || ap.Req != "r1" || ap.Policy.MemReserveMB != 0 || ap.Policy.BusyOnInput ||
		strings.Join(ap.Changed, ",") != "busy_on_input,idle_after_s,max_jobs,mem_reserve_mb" {
		t.Fatalf("ответ: %+v", ap)
	}
	if a.avail != politeness.Free {
		t.Fatalf("после снятия резерва, ввода и тишины узел обязан стать free сразу, %s/%s", a.avail, a.reason)
	}
	if a.machine.Policy() != ap.Policy {
		t.Error("автомат не получил новую политику")
	}
	a.mu.Lock()
	cfgPol, capsMax := a.cfg.Politeness, a.caps.MaxJobs
	a.mu.Unlock()
	if cfgPol != ap.Policy || capsMax != 5 {
		t.Errorf("hello ушёл бы со старой политикой: %+v, caps.max_jobs %d", cfgPol, capsMax)
	}
	disk, err := config.Load()
	if err != nil {
		t.Fatal(err)
	}
	if disk.Politeness != ap.Policy || !disk.Roles.Shell {
		t.Errorf("uzel.toml: %+v shell=%v", disk.Politeness, disk.Roles.Shell)
	}

	// Отказ: файл и работающий узел не тронуты.
	before, _ := os.ReadFile(tomlPath)
	rep = a.applyPolicy(setMsg(t, "r2", map[string]any{"cpu_cap_percent": 90, "roles": map[string]any{"shell": false}}))
	rf, ok := rep.(proto.PolicyRefused)
	if !ok || rf.Req != "r2" || !strings.Contains(rf.Reason, "роль shell с панели не переключается") || rf.Policy != ap.Policy {
		t.Fatalf("ждали отказа про shell: %#v", rep)
	}
	after, _ := os.ReadFile(tomlPath)
	if string(before) != string(after) || a.machine.Policy().CpuCapPercent == 90 {
		t.Error("отказ изменил файл или живую политику")
	}

	// Хозяин правил файл руками без перезапуска: правка с панели ложится
	// поверх файла, а не поверх памяти, и его правка не стирается.
	hand := disk
	hand.Politeness.KillAfterPausedS = 77
	if err := config.Save(hand); err != nil {
		t.Fatal(err)
	}
	rep = a.applyPolicy(setMsg(t, "r3", map[string]any{"cpu_cap_percent": 90}))
	ap, ok = rep.(proto.PolicyApplied)
	if !ok || ap.Policy.KillAfterPausedS != 77 || ap.Policy.CpuCapPercent != 90 {
		t.Fatalf("правка руками потерялась: %#v", rep)
	}

	// Возвращённый резерв — снова «недоступен/память», тем же путём.
	rep = a.applyPolicy(setMsg(t, "r4", map[string]any{"mem_reserve_mb": 2048}))
	if _, ok := rep.(proto.PolicyApplied); !ok || a.avail != politeness.Unavailable || a.reason != "memory" {
		t.Fatalf("резерв вернулся, а узел %s/%s: %#v", a.avail, a.reason, rep)
	}

	// Через OnMessage (как из канала): ответ не ушёл — канала нет, — но
	// правка применена; мусор вместо JSON — отказ, а не паника.
	a.OnMessage(proto.TPolicySet, setMsg(t, "r5", map[string]any{"pause_on_busy": false}))
	if a.machine.Policy().PauseOnBusy {
		t.Error("policy.set через OnMessage не применился")
	}
	if _, ok := a.applyPolicy([]byte("{нет")).(proto.PolicyRefused); !ok {
		t.Error("битый policy.set должен дать policy.refused")
	}
}
