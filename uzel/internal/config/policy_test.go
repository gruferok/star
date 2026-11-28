package config

import (
	"encoding/json"
	"os"
	"path/filepath"
	"slices"
	"sort"
	"strings"
	"testing"
)

type policyFixture struct {
	TotalMB int `json:"total_mb"`
	Cases   []struct {
		Patch   map[string]json.RawMessage `json:"patch"`
		OK      bool                       `json:"ok"`
		Changed []string                   `json:"changed"`
		Reason  string                     `json:"reason"`
	} `json:"cases"`
}

func loadPolicyFixture(t *testing.T) policyFixture {
	t.Helper()
	raw, err := os.ReadFile(filepath.Join("..", "..", "..", "tools", "fixtures", "nodes", "policy_set.json"))
	if err != nil {
		t.Skipf("нет эталона policy_set.json: %v", err)
	}
	var f policyFixture
	if err := json.Unmarshal(raw, &f); err != nil {
		t.Fatal(err)
	}
	if len(f.Cases) == 0 {
		t.Fatal("в эталоне нет случаев")
	}
	return f
}

// Эталон общий с панелью (tools/check_nodes_policy.py гоняет те же случаи
// через app/nodepolicy): границы, типы и тексты отказов обязаны совпасть,
// иначе страница пропустит то, что узел отвергнет, или наоборот.
func TestPatchPolicyFixture(t *testing.T) {
	f := loadPolicyFixture(t)
	for i, c := range f.Cases {
		base := Defaults(f.TotalMB, false)
		got, changed, err := PatchPolicy(base, c.Patch, f.TotalMB)
		raw, _ := json.Marshal(c.Patch)
		if c.OK {
			if err != nil {
				t.Errorf("случай %d %s: ждали принятия, отказ %v", i, raw, err)
				continue
			}
			want := c.Changed
			if want == nil {
				want = []string{}
			}
			if !slices.Equal(changed, want) {
				t.Errorf("случай %d %s: changed %v, ждали %v", i, raw, changed, want)
			}
			// Принятые значения действительно легли в политику.
			gm := policyMap(got)
			for k, v := range c.Patch {
				var want any
				json.Unmarshal(v, &want)
				if gm[k] != want {
					t.Errorf("случай %d: %s = %v, ждали %v", i, k, gm[k], want)
				}
			}
		} else {
			if err == nil {
				t.Errorf("случай %d %s: ждали отказа с «%s», принято", i, raw, c.Reason)
				continue
			}
			if !strings.Contains(err.Error(), c.Reason) {
				t.Errorf("случай %d %s: отказ %q без «%s»", i, raw, err, c.Reason)
			}
			if got != base || changed != nil {
				t.Errorf("случай %d: при отказе политика обязана остаться прежней", i)
			}
		}
	}
}

// Каждый ключ политики проверяется, и проверяются только ключи политики:
// новое поле Policy без правила молча не принималось бы с панели.
func TestPolicyRulesCoverPolicy(t *testing.T) {
	var keys []string
	for k := range policyMap(Defaults(8192, false)) {
		keys = append(keys, k)
	}
	var rules []string
	for k := range PolicyRules(8192) {
		rules = append(rules, k)
	}
	sort.Strings(keys)
	sort.Strings(rules)
	if !slices.Equal(keys, rules) {
		t.Errorf("правила %v не совпали с ключами политики %v", rules, keys)
	}
	if r := PolicyRules(0)["mem_cap_mb"]; r.Max <= 1<<19 {
		t.Errorf("без объёма памяти граница не должна стать нулём: %+v", r)
	}
}

// Старый uzel.toml (как на rimma до 25.09 — без busy_on_*): читается как
// раньше, новые правила — умолчание «действуют», без жалобы на ключи; запись
// после правки с панели сохраняет [roles] и дописывает новые ключи.
func TestOldTomlCompatible(t *testing.T) {
	dir := t.TempDir()
	t.Setenv("UZEL_DIR", dir)
	old := "# Пороги вежливости узла. Правит хозяин устройства; панель читает.\n" +
		"name = \"\"\nbundle_cache_mb = 4096\njobs_keep_days = 7\n\n[politeness]\n" +
		"  idle_after_s = 0\n  pause_on_busy = false\n  kill_after_paused_s = 1800\n  cpu_cap_percent = 100\n" +
		"  mem_cap_mb = 7168\n  mem_reserve_mb = 0\n  disk_cap_mb = 100000\n  max_jobs = 4\n" +
		"  allow_metered = false\n  require_charging = false\n  min_battery_pct = 40\n  max_temp_c = 45.0\n" +
		"  busy_load = 0.5\n\n[roles]\n  shell = true\n"
	if err := os.WriteFile(filepath.Join(dir, "uzel.toml"), []byte(old), 0o644); err != nil {
		t.Fatal(err)
	}
	var warned []string
	prev := Warn
	Warn = func(s string) { warned = append(warned, s) }
	defer func() { Warn = prev }()
	c, err := Load()
	if err != nil {
		t.Fatal(err)
	}
	p := c.Politeness
	if len(warned) > 0 {
		t.Errorf("старый файл дал предупреждения: %v", warned)
	}
	if p.IdleAfterS != 0 || p.PauseOnBusy || p.MaxJobs != 4 || p.MemCapMB != 7168 || p.MemReserveMB != 0 || p.CpuCapPercent != 100 {
		t.Errorf("значения старого файла прочитаны не так: %+v", p)
	}
	if !p.BusyOnFullscreen || !p.BusyOnInput {
		t.Errorf("новых строк нет — правила обязаны действовать, как раньше: %+v", p)
	}
	if !c.Roles.Shell {
		t.Error("роль shell из файла потерялась")
	}
	// Правка с панели поверх старого файла: только политика, [roles] как был.
	np, changed, err := PatchPolicy(p, map[string]json.RawMessage{"busy_on_input": json.RawMessage("false")}, 8192)
	if err != nil || !slices.Equal(changed, []string{"busy_on_input"}) {
		t.Fatalf("%v %v", changed, err)
	}
	c.Politeness = np
	if err := Save(c); err != nil {
		t.Fatal(err)
	}
	c2, err := Load()
	if err != nil {
		t.Fatal(err)
	}
	if c2.Politeness != np || !c2.Roles.Shell || c2.BundleCacheMB != 4096 {
		t.Errorf("после записи: %+v shell=%v", c2.Politeness, c2.Roles.Shell)
	}
	raw, _ := os.ReadFile(filepath.Join(dir, "uzel.toml"))
	if !strings.Contains(string(raw), "busy_on_input = false") || !strings.Contains(string(raw), "busy_on_fullscreen = true") {
		t.Errorf("новые ключи не записаны:\n%s", raw)
	}
	if !strings.Contains(string(raw), "[roles]") {
		t.Errorf("раздел ролей пропал:\n%s", raw)
	}
}

func TestDefaultsKeepOldBehaviour(t *testing.T) {
	for _, phone := range []bool{false, true} {
		p := Defaults(8192, phone)
		if !p.BusyOnFullscreen || !p.BusyOnInput {
			t.Errorf("умолчания (телефон=%v): правила ПК обязаны действовать: %+v", phone, p)
		}
	}
	if HardwareDefaults() != defaults().Politeness {
		t.Error("HardwareDefaults расходится с подложкой Load")
	}
}
