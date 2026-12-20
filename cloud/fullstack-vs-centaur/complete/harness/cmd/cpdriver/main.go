package main

import (
	"bytes"
	"context"
	"crypto/tls"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"math"
	"net"
	"net/http"
	"os"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	hdr "github.com/HdrHistogram/hdrhistogram-go"
)

type kvFlags [][2]string

func (k *kvFlags) String() string { return "" }
func (k *kvFlags) Set(v string) error {
	a, b, ok := strings.Cut(v, ":")
	if !ok {
		return fmt.Errorf("expected Key: Value, got %q", v)
	}
	*k = append(*k, [2]string{strings.TrimSpace(a), strings.TrimSpace(b)})
	return nil
}

// Student-t 95% two-sided critical values for df = n-1 (n=2..30)
func tCrit95(n int) float64 {
	tbl := map[int]float64{
		1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571,
		6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228,
		14: 2.145, 19: 2.093, 29: 2.045,
	}
	df := n - 1
	if v, ok := tbl[df]; ok {
		return v
	}
	if df >= 30 {
		return 1.96
	}
	return 2.776
}

type CI struct {
	Mean float64 `json:"mean"`
	Lo   float64 `json:"lo"`
	Hi   float64 `json:"hi"`
	SD   float64 `json:"sd"`
	N    int     `json:"n"`
}

func ci95(xs []float64) CI {
	n := len(xs)
	if n == 0 {
		return CI{}
	}
	sum := 0.0
	for _, x := range xs {
		sum += x
	}
	mean := sum / float64(n)
	if n == 1 {
		return CI{Mean: round3(mean), Lo: round3(mean), Hi: round3(mean), SD: 0, N: 1}
	}
	ss := 0.0
	for _, x := range xs {
		d := x - mean
		ss += d * d
	}
	sd := math.Sqrt(ss / float64(n-1))
	hw := tCrit95(n) * sd / math.Sqrt(float64(n))
	return CI{Mean: round3(mean), Lo: round3(mean - hw), Hi: round3(mean + hw), SD: round3(sd), N: n}
}

func round3(v float64) float64 { return math.Round(v*1000) / 1000 }

func extractToken(body []byte, path string) string {
	var m map[string]any
	if err := json.Unmarshal(body, &m); err != nil {
		return ""
	}
	cur := any(m)
	for _, part := range strings.Split(path, ".") {
		if mm, ok := cur.(map[string]any); ok {
			cur = mm[part]
		} else {
			return ""
		}
	}
	if s, ok := cur.(string); ok {
		return s
	}
	return ""
}

func main() {
	name := flag.String("name", "control-plane", "name")
	mintURL := flag.String("mint-url", "", "step 1 URL (token mint POST)")
	mintMethod := flag.String("mint-method", "POST", "step 1 HTTP method")
	mintBody := flag.String("mint-body", "", "step 1 body")
	mintContentType := flag.String("mint-content-type", "application/x-www-form-urlencoded", "step 1 Content-Type")
	tokenField := flag.String("token-field", "access_token", "JSON field path for token extraction")
	checkURL := flag.String("check-url", "", "optional step 2 URL (authenticated policy/audit request with Bearer token)")
	checkMethod := flag.String("check-method", "GET", "step 2 HTTP method")
	checkBody := flag.String("check-body", "", "step 2 body")
	checkContentType := flag.String("check-content-type", "application/json", "step 2 Content-Type")
	concCSV := flag.String("concurrencies", "1,16,64", "comma-separated concurrencies")
	warmup := flag.Duration("warmup", 1*time.Second, "warmup per concurrency")
	trialDur := flag.Duration("trial-dur", 2*time.Second, "duration per trial")
	numTrials := flag.Int("trials", 5, "number of trials")
	timeout := flag.Duration("timeout", 10*time.Second, "per-request timeout")
	insecure := flag.Bool("insecure", false, "skip TLS verify")
	outFile := flag.String("out", "", "JSON output path")
	var mintHdrs, checkHdrs kvFlags
	flag.Var(&mintHdrs, "mint-header", "header for step 1")
	flag.Var(&checkHdrs, "check-header", "header for step 2")
	flag.Parse()

	if *mintURL == "" {
		fmt.Fprintln(os.Stderr, "--mint-url is required")
		os.Exit(2)
	}

	tr := &http.Transport{
		MaxIdleConns:        512,
		MaxIdleConnsPerHost: 512,
		MaxConnsPerHost:     512,
		IdleConnTimeout:     90 * time.Second,
		TLSClientConfig:     &tls.Config{InsecureSkipVerify: *insecure},
		DialContext: (&net.Dialer{
			Timeout:   5 * time.Second,
			KeepAlive: 30 * time.Second,
		}).DialContext,
	}
	client := &http.Client{Transport: tr, Timeout: *timeout}

	doOnce := func(ctx context.Context) (time.Duration, error) {
		t0 := time.Now()
		var bodyR io.Reader
		if *mintBody != "" {
			bodyR = bytes.NewBufferString(*mintBody)
		}
		req, err := http.NewRequestWithContext(ctx, *mintMethod, *mintURL, bodyR)
		if err != nil {
			return 0, err
		}
		if *mintBody != "" {
			req.Header.Set("Content-Type", *mintContentType)
		}
		for _, h := range mintHdrs {
			req.Header.Set(h[0], h[1])
		}
		resp, err := client.Do(req)
		if err != nil {
			return 0, err
		}
		b, _ := io.ReadAll(io.LimitReader(resp.Body, 1<<20))
		_ = resp.Body.Close()
		if resp.StatusCode < 200 || resp.StatusCode >= 300 {
			return 0, fmt.Errorf("mint HTTP %d: %s", resp.StatusCode, strings.TrimSpace(string(b[:min(len(b), 120)])))
		}
		if *checkURL != "" {
			tok := ""
			if *tokenField != "" {
				tok = extractToken(b, *tokenField)
				if tok == "" {
					return 0, fmt.Errorf("missing token field %q", *tokenField)
				}
			}
			var cb io.Reader
			if *checkBody != "" {
				cb = bytes.NewBufferString(*checkBody)
			}
			creq, err := http.NewRequestWithContext(ctx, *checkMethod, *checkURL, cb)
			if err != nil {
				return 0, err
			}
			if *checkBody != "" {
				creq.Header.Set("Content-Type", *checkContentType)
			}
			if tok != "" {
				creq.Header.Set("Authorization", "Bearer "+tok)
			}
			for _, h := range checkHdrs {
				creq.Header.Set(h[0], h[1])
			}
			cresp, err := client.Do(creq)
			if err != nil {
				return 0, err
			}
			cb2, _ := io.ReadAll(io.LimitReader(cresp.Body, 1<<20))
			_ = cresp.Body.Close()
			if cresp.StatusCode < 200 || cresp.StatusCode >= 300 {
				return 0, fmt.Errorf("check HTTP %d: %s", cresp.StatusCode, strings.TrimSpace(string(cb2[:min(len(cb2), 120)])))
			}
		}
		return time.Since(t0), nil
	}

	runPhase := func(conc int, dur time.Duration) (float64, int64, int64, *hdr.Histogram, string) {
		ctx, cancel := context.WithTimeout(context.Background(), dur)
		defer cancel()
		var okCnt, errCnt atomic.Int64
		var mu sync.Mutex
		merged := hdr.New(1, 60_000_000, 3) // 1 us to 60 s
		var firstErr atomic.Value
		tStart := time.Now()
		var wg sync.WaitGroup
		for i := 0; i < conc; i++ {
			wg.Add(1)
			go func() {
				defer wg.Done()
				h := hdr.New(1, 60_000_000, 3)
				for {
					if ctx.Err() != nil {
						break
					}
					d, err := doOnce(ctx)
					if ctx.Err() != nil {
						break
					}
					if err != nil {
						errCnt.Add(1)
						firstErr.CompareAndSwap(nil, err.Error())
						continue
					}
					okCnt.Add(1)
					us := d.Microseconds()
					if us < 1 {
						us = 1
					}
					if us > 60_000_000 {
						us = 60_000_000
					}
					_ = h.RecordValue(us)
				}
				mu.Lock()
				merged.Merge(h)
				mu.Unlock()
			}()
		}
		wg.Wait()
		elapsed := time.Since(tStart).Seconds()
		ops := float64(okCnt.Load()) / elapsed
		fe, _ := firstErr.Load().(string)
		return ops, okCnt.Load(), errCnt.Load(), merged, fe
	}

	type concResult struct {
		Concurrency int     `json:"concurrency"`
		OpsPerSec   CI      `json:"ops_per_sec"`
		P50Ms       CI      `json:"p50_ms"`
		P95Ms       CI      `json:"p95_ms"`
		P99Ms       CI      `json:"p99_ms"`
		P999Ms      CI      `json:"p999_ms"`
		TotalOK     int64   `json:"total_ok"`
		TotalErr    int64   `json:"total_err"`
		SampleErr   string  `json:"sample_err,omitempty"`
	}

	var results []concResult
	for _, cs := range strings.Split(*concCSV, ",") {
		c, err := strconv.Atoi(strings.TrimSpace(cs))
		if err != nil || c <= 0 {
			continue
		}
		if *warmup > 0 {
			_, _, _, _, _ = runPhase(c, *warmup)
		}
		var opsV, p50V, p95V, p99V, p999V []float64
		var totOK, totErr int64
		var sampleErr string
		for t := 0; t < *numTrials; t++ {
			ops, okC, errC, h, fe := runPhase(c, *trialDur)
			opsV = append(opsV, ops)
			totOK += okC
			totErr += errC
			if sampleErr == "" && fe != "" {
				sampleErr = fe
			}
			if h.TotalCount() > 0 {
				p50V = append(p50V, float64(h.ValueAtQuantile(50))/1000.0)
				p95V = append(p95V, float64(h.ValueAtQuantile(95))/1000.0)
				p99V = append(p99V, float64(h.ValueAtQuantile(99))/1000.0)
				p999V = append(p999V, float64(h.ValueAtQuantile(99.9))/1000.0)
			}
		}
		r := concResult{
			Concurrency: c,
			OpsPerSec:   ci95(opsV),
			P50Ms:       ci95(p50V),
			P95Ms:       ci95(p95V),
			P99Ms:       ci95(p99V),
			P999Ms:      ci95(p999V),
			TotalOK:     totOK,
			TotalErr:    totErr,
			SampleErr:   sampleErr,
		}
		results = append(results, r)
		fmt.Printf("[%s] C=%d ops/s=%.1f [%.1f, %.1f] p50=%.2fms p95=%.2fms p99=%.2fms p99.9=%.2fms ok=%d err=%d %s\n",
			*name, c, r.OpsPerSec.Mean, r.OpsPerSec.Lo, r.OpsPerSec.Hi,
			r.P50Ms.Mean, r.P95Ms.Mean, r.P99Ms.Mean, r.P999Ms.Mean, totOK, totErr, sampleErr)
	}

	out := map[string]any{
		"name":       *name,
		"mint_url":   *mintURL,
		"check_url":  *checkURL,
		"warmup_ms":  warmup.Milliseconds(),
		"trial_ms":   trialDur.Milliseconds(),
		"num_trials": *numTrials,
		"results":    results,
	}
	b, _ := json.MarshalIndent(out, "", "  ")
	if *outFile != "" {
		if err := os.WriteFile(*outFile, b, 0o644); err != nil {
			fmt.Fprintf(os.Stderr, "write out: %v\n", err)
			os.Exit(1)
		}
	}
}
