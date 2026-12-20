// Package main: second-language reference implementation for Martyslog
// witness events v0.1. Consumes the committed fixtures and MUST produce
// identical hashes and canonical bytes (spec: language-neutrality gate).
//
// Zero external dependencies: crypto/sha256, crypto/ed25519, encoding/json.
package main

import (
	"encoding/json"
	"fmt"
	"math"
	"sort"
	"strconv"
	"strings"
	"unicode/utf16"
)

// --- UTF-16 code-unit key ordering (RFC 8785 section 3.2.3) ----------------

func utf16Less(a, b string) bool {
	ua, ub := utf16.Encode([]rune(a)), utf16.Encode([]rune(b))
	for i := 0; i < len(ua) && i < len(ub); i++ {
		if ua[i] != ub[i] {
			return ua[i] < ub[i]
		}
	}
	return len(ua) < len(ub)
}

// --- ECMAScript Number::toString (RFC 8785 section 3.2.2) ------------------

// esNumber formats a float64 per ECMAScript rules: shortest round-trip
// digits, then positional/exponential placement by the k/n rules.
func esNumber(f float64) string {
	if math.IsNaN(f) || math.IsInf(f, 0) {
		panic("NaN/Infinity are not valid JSON numbers")
	}
	if f == 0 {
		return "0" // covers -0
	}
	sign := ""
	if f < 0 {
		sign, f = "-", -f
	}
	// shortest round-trip digits in exponential form, e.g. "3.0000000000000004e+00"
	s := strconv.FormatFloat(f, 'e', -1, 64)
	mant, expStr, found := strings.Cut(s, "e")
	if !found {
		panic("FormatFloat 'e' without exponent")
	}
	exp, _ := strconv.Atoi(expStr)
	intPart, fracPart, _ := strings.Cut(mant, ".")
	// value = mant * 10^exp = int(intPart+fracPart) * 10^(exp - len(fracPart))
	e := exp - len(fracPart)
	digits := intPart + fracPart
	// strip leading zeros (integer value unchanged)
	digits = strings.TrimLeft(digits, "0")
	if digits == "" {
		digits = "0"
	}
	// strip trailing zeros (keep at least one digit), tracking scale
	for len(digits) > 1 && digits[len(digits)-1] == '0' {
		digits = digits[:len(digits)-1]
		e++
	}
	// now: value == 0.<digits> * 10^(e+len(digits))
	k := len(digits)
	n := e + k
	var body string
	switch {
	case k <= n && n <= 21:
		body = digits + strings.Repeat("0", n-k)
	case 0 < n && n <= 21:
		body = digits[:n] + "." + digits[n:]
	case -6 < n && n <= 0:
		body = "0." + strings.Repeat("0", -n) + digits
	case k == 1:
		body = fmt.Sprintf("%se%c%d", digits, esExpSign(n-1), abs(n-1))
	default:
		body = fmt.Sprintf("%s.%se%c%d", digits[:1], digits[1:], esExpSign(n-1), abs(n-1))
	}
	return sign + body
}

func esExpSign(e int) byte {
	if e >= 0 {
		return '+'
	}
	return '-'
}

func abs(n int) int {
	if n < 0 {
		return -n
	}
	return n
}

// --- JCS serialization ------------------------------------------------------

func jcsString(s string) string {
	var b strings.Builder
	b.WriteByte('"')
	for _, r := range s {
		switch r {
		case '"':
			b.WriteString(`\"`)
		case '\\':
			b.WriteString(`\\`)
		case '\b':
			b.WriteString(`\b`)
		case '\t':
			b.WriteString(`\t`)
		case '\n':
			b.WriteString(`\n`)
		case '\f':
			b.WriteString(`\f`)
		case '\r':
			b.WriteString(`\r`)
		default:
			if r < 0x20 {
				b.WriteString(fmt.Sprintf(`\u%04x`, r))
			} else {
				b.WriteRune(r)
			}
		}
	}
	b.WriteByte('"')
	return b.String()
}

// jcs renders a decoded JSON value per RFC 8785. Numbers must arrive as
// json.Number so integer literals survive without float64 precision loss.
func jcs(v any) string {
	switch x := v.(type) {
	case nil:
		return "null"
	case bool:
		if x {
			return "true"
		}
		return "false"
	case json.Number:
		return jcsNumber(x)
	case string:
		return jcsString(x)
	case []any:
		parts := make([]string, len(x))
		for i, e := range x {
			parts[i] = jcs(e)
		}
		return "[" + strings.Join(parts, ",") + "]"
	case map[string]any:
		keys := make([]string, 0, len(x))
		for k := range x {
			keys = append(keys, k)
		}
		sort.Slice(keys, func(i, j int) bool { return utf16Less(keys[i], keys[j]) })
		var b strings.Builder
		b.WriteByte('{')
		for i, k := range keys {
			if i > 0 {
				b.WriteByte(',')
			}
			b.WriteString(jcsString(k))
			b.WriteByte(':')
			b.WriteString(jcs(x[k]))
		}
		b.WriteByte('}')
		return b.String()
	default:
		panic(fmt.Sprintf("cannot canonicalize %T", v))
	}
}

// jcsNumber: integer literals (no '.', 'e', 'E', not "-0") pass through
// verbatim; anything else goes through the ES float algorithm.
func jcsNumber(n json.Number) string {
	s := n.String()
	if !strings.ContainsAny(s, ".eE") && s != "-0" {
		return s
	}
	f, err := n.Float64()
	if err != nil {
		panic("invalid number literal: " + s)
	}
	return esNumber(f)
}

// decodeJCS parses JSON preserving number literals.
func decodeJCS(data []byte) any {
	dec := json.NewDecoder(strings.NewReader(string(data)))
	dec.UseNumber()
	var v any
	if err := dec.Decode(&v); err != nil {
		panic(err)
	}
	return v
}
