package config

// Частичная политика с панели (policy.set). Узел — последняя инстанция:
// панель проверяет то же самое у себя (app/nodepolicy.py), но правит
// uzel.toml только узел и только после своей проверки. Обе стороны держат
// одни границы и одни тексты отказов; договор — эталон
// tools/fixtures/nodes/policy_set.json, его читают и Go-тест, и
// tools/check_nodes_policy.py.

import (
	"bytes"
	"encoding/json"
	"fmt"
	"math"
	"sort"
	"strconv"
	"strings"
)

// PolicyRule — вид и границы одного ключа политики.
type PolicyRule struct {
	Kind     byte // 'b' — да/нет, 'i' — целое, 'f' — число
	Min, Max float64
}

// ShellRefusal — отказ на любую попытку тронуть роль shell с панели. Роль
// shell — доверие хозяина устройства, а не панели (docs/nodes.md §11 п. 16):
// команда «тем, что есть» с наивысшими правами узла включается только
// руками в uzel.toml на самом устройстве.
const ShellRefusal = "роль shell с панели не переключается — доверие хозяина устройства: uzel.toml → [roles] shell (docs/nodes.md §11 п. 16)"

// PolicyRules — ключи, которые панель вправе прислать, с границами.
// totalMB — память устройства: потолок и резерв больше неё — опечатка, а не
// «снять ограничение» (снятие потолка — это ровно вся память).
//
// Нижние границы защищают от значений, при которых узел мёртв навсегда:
// cpu_cap_percent 0 — задача без CPU, max_jobs 0 — не берёт ничего,
// mem_cap_mb ниже 256 — ни одна задача не пройдёт Accept, max_temp_c ниже
// 20 — телефон «перегрет» всегда, busy_load 0 — сервер вечно «занят».
func PolicyRules(totalMB int) map[string]PolicyRule {
	mem := float64(totalMB)
	if totalMB <= 0 {
		mem = 1 << 20 // память не прочиталась — граница «терабайт», не ноль
	}
	return map[string]PolicyRule{
		"idle_after_s":        {'i', 0, 86400},
		"pause_on_busy":       {'b', 0, 0},
		"kill_after_paused_s": {'i', 0, 7 * 86400},
		"cpu_cap_percent":     {'i', 1, 100},
		"mem_cap_mb":          {'i', 256, mem},
		"mem_reserve_mb":      {'i', 0, mem},
		"disk_cap_mb":         {'i', 0, 100_000_000},
		"max_jobs":            {'i', 1, 64},
		"allow_metered":       {'b', 0, 0},
		"require_charging":    {'b', 0, 0},
		"min_battery_pct":     {'i', 0, 100},
		"max_temp_c":          {'f', 20, 150},
		"busy_load":           {'f', 0.05, 1},
		"busy_on_fullscreen":  {'b', 0, 0},
		"busy_on_input":       {'b', 0, 0},
	}
}

func fmtNum(v float64) string { return strconv.FormatFloat(v, 'f', -1, 64) }

// PatchPolicy накладывает частичную политику на p. Всё или ничего: хоть
// один плохой ключ — отказ целиком с перечнем причин, иначе «снять все»
// с одной опечаткой применилось бы наполовину. changed — ключи, чьё
// значение действительно сменилось (по алфавиту).
func PatchPolicy(p Policy, patch map[string]json.RawMessage, totalMB int) (Policy, []string, error) {
	rules := PolicyRules(totalMB)
	keys := make([]string, 0, len(patch))
	for k := range patch {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	vals := map[string]any{}
	var errs []string
	shellSaid := false
	for _, k := range keys {
		raw := patch[k]
		if k == "roles" || k == "shell" || strings.HasPrefix(k, "roles.") {
			if !shellSaid {
				errs = append(errs, ShellRefusal)
				shellSaid = true
			}
			continue
		}
		r, ok := rules[k]
		if !ok {
			errs = append(errs, "незнакомый ключ «"+k+"»")
			continue
		}
		dec := json.NewDecoder(bytes.NewReader(raw))
		dec.UseNumber()
		var v any
		if err := dec.Decode(&v); err != nil {
			errs = append(errs, k+": не JSON")
			continue
		}
		shown := strings.TrimSpace(string(raw))
		switch r.Kind {
		case 'b':
			b, ok := v.(bool)
			if !ok {
				errs = append(errs, k+": нужно true или false, пришло "+shown)
				continue
			}
			vals[k] = b
		case 'i', 'f':
			n, ok := v.(json.Number)
			if !ok {
				if r.Kind == 'i' {
					errs = append(errs, k+": нужно целое число, пришло "+shown)
				} else {
					errs = append(errs, k+": нужно число, пришло "+shown)
				}
				continue
			}
			f, err := n.Float64()
			if err != nil || math.IsInf(f, 0) || math.IsNaN(f) {
				errs = append(errs, k+": нужно число, пришло "+shown)
				continue
			}
			if r.Kind == 'i' && f != math.Trunc(f) {
				errs = append(errs, k+": нужно целое число, пришло "+shown)
				continue
			}
			if f < r.Min || f > r.Max {
				errs = append(errs, fmt.Sprintf("%s: %s вне границ %s…%s", k, fmtNum(f), fmtNum(r.Min), fmtNum(r.Max)))
				continue
			}
			if r.Kind == 'i' {
				vals[k] = int64(f)
			} else {
				vals[k] = f
			}
		}
	}
	if len(errs) > 0 {
		return p, nil, fmt.Errorf("%s", strings.Join(errs, "; "))
	}
	before := policyMap(p)
	after := policyMap(p)
	for k, v := range vals {
		after[k] = v
	}
	raw, err := json.Marshal(after)
	if err != nil {
		return p, nil, err
	}
	var out Policy
	if err := json.Unmarshal(raw, &out); err != nil {
		return p, nil, err
	}
	now := policyMap(out)
	changed := []string{}
	for k := range vals {
		if fmt.Sprint(before[k]) != fmt.Sprint(now[k]) {
			changed = append(changed, k)
		}
	}
	sort.Strings(changed)
	return out, changed, nil
}

// policyMap — политика словарём по JSON-именам, числа — float64.
func policyMap(p Policy) map[string]any {
	raw, _ := json.Marshal(p)
	m := map[string]any{}
	json.Unmarshal(raw, &m)
	return m
}

// DiffPolicy — «ключ: было → стало» по сменившимся ключам, для журнала узла.
func DiffPolicy(a, b Policy, keys []string) string {
	ma, mb := policyMap(a), policyMap(b)
	parts := make([]string, 0, len(keys))
	for _, k := range keys {
		parts = append(parts, fmt.Sprintf("%s %v → %v", k, ma[k], mb[k]))
	}
	return strings.Join(parts, ", ")
}
