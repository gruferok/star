package proto

import (
	"encoding/json"
	"os"
	"path/filepath"
	"slices"
	"testing"

	"razrab/uzel/internal/config"
	"razrab/uzel/internal/inventory"
)

// Форма сообщений правки политики — по эталону, общему с панелью
// (tools/fixtures/nodes/policy_set.json; Python читает его в
// tools/check_nodes_policy.py): панель шлёт set в этом виде, узел отвечает
// ровно этими ключами. Имя возможности в caps.features — оттуда же.
func TestPolicyMessagesMatchFixture(t *testing.T) {
	raw, err := os.ReadFile(filepath.Join("..", "..", "..", "tools", "fixtures", "nodes", "policy_set.json"))
	if err != nil {
		t.Skipf("нет эталона: %v", err)
	}
	var f struct {
		Feature     string          `json:"feature"`
		Set         json.RawMessage `json:"set"`
		AppliedKeys []string        `json:"applied_keys"`
		RefusedKeys []string        `json:"refused_keys"`
	}
	if err := json.Unmarshal(raw, &f); err != nil {
		t.Fatal(err)
	}
	var set PolicySet
	if err := json.Unmarshal(f.Set, &set); err != nil || set.T != TPolicySet || set.Req == "" || len(set.Policy) == 0 {
		t.Fatalf("policy.set эталона не разобрался: %v %+v", err, set)
	}
	keys := func(v any) []string {
		raw, _ := json.Marshal(v)
		m := map[string]any{}
		json.Unmarshal(raw, &m)
		var out []string
		for k := range m {
			out = append(out, k)
		}
		slices.Sort(out)
		return out
	}
	pol := config.Defaults(16384, false)
	if got := keys(PolicyApplied{T: TPolicyApplied, Req: "r", Policy: pol, Changed: []string{}}); !slices.Equal(got, f.AppliedKeys) {
		t.Errorf("policy.applied: %v, эталон %v", got, f.AppliedKeys)
	}
	if got := keys(PolicyRefused{T: TPolicyRefused, Req: "r", Reason: "x", Policy: pol}); !slices.Equal(got, f.RefusedKeys) {
		t.Errorf("policy.refused: %v, эталон %v", got, f.RefusedKeys)
	}
	if f.Feature != FeaturePolicySet {
		t.Errorf("возможность %q, эталон %q", FeaturePolicySet, f.Feature)
	}
	caps := inventory.Detect(inventory.Inventory{OS: "windows"}, true, 2)
	if !slices.Contains(caps.Features, f.Feature) {
		t.Errorf("узел не объявляет %q в caps.features: %v", f.Feature, caps.Features)
	}
	// hello несёт умолчания политики рядом с действующей.
	raw, _ = json.Marshal(Hello{T: THello, Policy: pol, PolicyDefaults: pol})
	var h map[string]any
	json.Unmarshal(raw, &h)
	if _, ok := h["policy_defaults"].(map[string]any); !ok {
		t.Errorf("hello без policy_defaults: %s", raw)
	}
}
