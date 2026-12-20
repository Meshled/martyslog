package main

import (
	"crypto/ed25519"
	"crypto/sha256"
	"crypto/x509"
	"encoding/hex"
	"encoding/pem"
	"flag"
	"fmt"
	"os"
	"path/filepath"
	"sort"
	"strings"
)

var (
	eventPrefix       = []byte("martyslog-event-v1|")
	checkpointPrefix  = []byte("martyslog-checkpoint-v1|")
	genesisHash       = strings.Repeat("0", 64)
	requiredFields    = []string{"schema", "event_id", "sequence", "timestamp", "actor", "event_type", "subject", "details", "previous_hash", "hash"}
)

// eventHash: SHA-256(ASCII(prefix) || UTF8(JCS(event minus hash))).
func eventHash(ev map[string]any) string {
	body := make(map[string]any, len(ev))
	for k, v := range ev {
		if k != "hash" {
			body[k] = v
		}
	}
	h := sha256.Sum256(append(eventPrefix, []byte(jcs(body))...))
	return hex.EncodeToString(h[:])
}

type failure struct {
	name string
	msg  string
}

var failures []failure

func check(name string, ok bool, detail string) {
	if !ok {
		failures = append(failures, failure{name, detail})
		fmt.Printf("FAIL %s: %s\n", name, detail)
	}
}

func readJSON(path string) map[string]any {
	data, err := os.ReadFile(path)
	if err != nil {
		panic(err)
	}
	v := decodeJCS(data)
	m, ok := v.(map[string]any)
	if !ok {
		panic("not a JSON object: " + path)
	}
	return m
}

func main() {
	fixtures := flag.String("fixtures", "", "path to fixtures/ directory")
	flag.Parse()
	if *fixtures == "" {
		fmt.Fprintln(os.Stderr, "usage: go run . -fixtures <path-to-fixtures>")
		os.Exit(2)
	}
	fix := func(p string) string { return filepath.Join(*fixtures, p) }

	// 1. every valid event: hash + canonical bytes + hash file
	validDir := fix("valid")
	entries, err := os.ReadDir(validDir)
	if err != nil {
		panic(err)
	}
	var names []string
	for _, e := range entries {
		if strings.HasSuffix(e.Name(), ".event.json") {
			names = append(names, e.Name())
		}
	}
	sort.Strings(names)
	for _, name := range names {
		ev := readJSON(filepath.Join(validDir, name))
		h := eventHash(ev)
		check(name, h == ev["hash"], fmt.Sprintf("recomputed %s != stored %v", h, ev["hash"]))
		stem := strings.TrimSuffix(name, ".event.json")
		// canonical bytes file (where present)
		if canon, err := os.ReadFile(fix("expected/" + stem + ".canonical.json")); err == nil {
			body := map[string]any{}
			for k, v := range ev {
				if k != "hash" {
					body[k] = v
				}
			}
			check(name, strings.TrimSpace(string(canon)) == jcs(body), "canonical bytes differ")
		}
		// hash file (where present)
		if hf, err := os.ReadFile(fix("expected/" + stem + ".hash.txt")); err == nil {
			check(name, strings.TrimSpace(string(hf)) == ev["hash"], "hash file differs")
		}
		// schema strictness: no unknown top-level fields
		for k := range ev {
			known := false
			for _, rf := range requiredFields {
				if k == rf {
					known = true
					break
				}
			}
			check(name, known, "unknown top-level field: "+k)
		}
	}

	// 2. chain fixture: genesis sentinel, contiguity, links
	var chain []map[string]any
	for i := 1; i <= 5; i++ {
		chain = append(chain, readJSON(fix(fmt.Sprintf("valid/02-chain-0%d.event.json", i))))
	}
	check("chain/genesis", chain[0]["previous_hash"] == genesisHash, "genesis must use 64-zero sentinel")
	for i, ev := range chain {
		check(fmt.Sprintf("chain/seq-%d", i+1), fmt.Sprint(ev["sequence"]) == fmt.Sprint(i+1), "sequence not contiguous")
		if i > 0 {
			check(fmt.Sprintf("chain/link-%d", i+1), ev["previous_hash"] == chain[i-1]["hash"], "broken link")
		}
	}

	// 3. signed export checkpoint (ed25519, SPKI PEM)
	cp := readJSON(fix("expected/08-signed-export.checkpoint.json"))
	pemStr, okStr := cp["public_key_pem"].(string)
	if !okStr {
		check("checkpoint/pem", false, "public_key_pem missing or not a string")
		pemStr = ""
	}
	block, _ := pem.Decode([]byte(pemStr))
	if block == nil {
		check("checkpoint/pem", false, "no PEM block")
	} else {
		pub, err := x509.ParsePKIXPublicKey(block.Bytes)
		check("checkpoint/pem", err == nil, fmt.Sprintf("ParsePKIXPublicKey: %v", err))
		if err == nil {
			edPub, ok := pub.(ed25519.PublicKey)
			check("checkpoint/alg", ok, "key is not ed25519")
			if ok {
				cpBody := map[string]any{"sequence": cp["sequence"], "last_hash": cp["last_hash"], "created_at": cp["created_at"]}
				data := append(checkpointPrefix, []byte(jcs(cpBody))...)
				sig, err := hex.DecodeString(cp["signature"].(string))
				check("checkpoint/sig-decode", err == nil, fmt.Sprintf("%v", err))
				if err == nil {
					check("checkpoint/signature", ed25519.Verify(edPub, data, sig), "signature verification failed")
				}
			}
		}
	}

	if len(failures) == 0 {
		fmt.Println("ALL FIXTURE CHECKS PASSED (go reference)")
		os.Exit(0)
	}
	fmt.Printf("%d FAILURE(S)\n", len(failures))
	os.Exit(1)
}
