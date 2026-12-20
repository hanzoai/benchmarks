package main

import (
	"bufio"
	"bytes"
	"context"
	"crypto/ecdsa"
	"crypto/elliptic"
	"crypto/mldsa"
	"crypto/rand"
	"crypto/tls"
	"crypto/x509"
	"crypto/x509/pkix"
	"encoding/json"
	"encoding/pem"
	"flag"
	"fmt"
	"io"
	"math"
	"math/big"
	"net"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"sync"
	"sync/atomic"
	"time"

	hdr "github.com/HdrHistogram/hdrhistogram-go"
	"github.com/valyala/fasthttp"
	"zap-proto.io/go/transport"
	zaphttp "zap-proto.io/http"
)

const (
	expectedUpstreamKey = "Bearer bench-placeholder-key"
	chunksPerStream     = 64
	tokensPerChunk      = 4
	expectedTokens      = chunksPerStream * tokensPerChunk
)

func main() {
	if len(os.Args) < 2 {
		fmt.Fprintf(os.Stderr, "usage: driver <serve-mock|gen-pq-pki|run> [flags]\n")
		os.Exit(2)
	}
	switch os.Args[1] {
	case "serve-mock":
		runMockServer(os.Args[2:])
	case "gen-pq-pki":
		runGenPQPKI(os.Args[2:])
	case "run":
		runBenchmark(os.Args[2:])
	default:
		fmt.Fprintf(os.Stderr, "unknown subcommand %q\n", os.Args[1])
		os.Exit(2)
	}
}

// =============================================================================
// 1. Deterministic Mock LLM Server (runs on ARM64 client host, CPU-only)
// =============================================================================

func runMockServer(args []string) {
	fs := flag.NewFlagSet("serve-mock", flag.ExitOnError)
	addr := fs.String("addr", ":19000", "listen address")
	ttft := fs.Duration("ttft", 2*time.Millisecond, "simulated TTFT before first chunk")
	itl := fs.Duration("itl", 100*time.Microsecond, "inter-chunk spacing")
	tlsCert := fs.String("tls-cert", "", "optional TLS cert file")
	tlsKey := fs.String("tls-key", "", "optional TLS key file")
	_ = fs.Parse(args)

	var totalReqs, streamReqs, authOKReqs, totalChunks atomic.Int64

	// Pre-build SSE frames to minimize mock server CPU overhead so 100% of delta is gateway overhead.
	firstChunk := []byte("data: {\"id\":\"chatcmpl-bench\",\"object\":\"chat.completion.chunk\",\"created\":1700000000,\"model\":\"bench-model\",\"choices\":[{\"index\":0,\"delta\":{\"role\":\"assistant\",\"content\":\" tok1 tok2 tok3 tok4\"},\"finish_reason\":null}]}\n\n")
	midChunk := []byte("data: {\"id\":\"chatcmpl-bench\",\"object\":\"chat.completion.chunk\",\"created\":1700000000,\"model\":\"bench-model\",\"choices\":[{\"index\":0,\"delta\":{\"content\":\" tok1 tok2 tok3 tok4\"},\"finish_reason\":null}]}\n\n")
	finalChunk := []byte("data: {\"id\":\"chatcmpl-bench\",\"object\":\"chat.completion.chunk\",\"created\":1700000000,\"model\":\"bench-model\",\"choices\":[{\"index\":0,\"delta\":{},\"finish_reason\":\"stop\"}],\"usage\":{\"prompt_tokens\":16,\"completion_tokens\":256,\"total_tokens\":272}}\n\n")
	doneFrame := []byte("data: [DONE]\n\n")
	nonStreamBody := []byte(`{"id":"chatcmpl-bench","object":"chat.completion","created":1700000000,"model":"bench-model","choices":[{"index":0,"message":{"role":"assistant","content":"ok"},"finish_reason":"stop"}],"usage":{"prompt_tokens":16,"completion_tokens":1,"total_tokens":17}}`)
	modelsBody := []byte(`{"object":"list","data":[{"id":"bench-model","object":"model","created":1700000000,"owned_by":"bench"},{"id":"bench-model-alt","object":"model","created":1700000000,"owned_by":"bench"}]}`)

	mux := http.NewServeMux()
	mux.Handle("/bins/", http.StripPrefix("/bins/", http.FileServer(http.Dir("/tmp/bins"))))
	mux.HandleFunc("/health", func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte(`{"status":"ok"}`))
	})
	mux.HandleFunc("/v1/models", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write(modelsBody)
	})
	mux.HandleFunc("/stats", func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Query().Get("reset") == "1" {
			totalReqs.Store(0)
			streamReqs.Store(0)
			authOKReqs.Store(0)
			totalChunks.Store(0)
		}
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(map[string]int64{
			"total_requests":   totalReqs.Load(),
			"stream_requests":  streamReqs.Load(),
			"auth_ok_requests": authOKReqs.Load(),
			"total_chunks":     totalChunks.Load(),
		})
	})

	chatHandler := func(w http.ResponseWriter, r *http.Request) {
		totalReqs.Add(1)
		if r.Header.Get("Authorization") == expectedUpstreamKey {
			authOKReqs.Add(1)
		}
		body, _ := io.ReadAll(io.LimitReader(r.Body, 1<<20))
		_ = r.Body.Close()

		isStream := bytes.Contains(body, []byte(`"stream":true`)) || bytes.Contains(body, []byte(`"stream": true`))
		if !isStream {
			w.Header().Set("Content-Type", "application/json")
			w.WriteHeader(http.StatusOK)
			_, _ = w.Write(nonStreamBody)
			return
		}

		streamReqs.Add(1)
		fl, ok := w.(http.Flusher)
		if !ok {
			http.Error(w, "streaming unsupported", http.StatusInternalServerError)
			return
		}

		if *ttft > 0 {
			time.Sleep(*ttft)
		}
		w.Header().Set("Content-Type", "text/event-stream; charset=utf-8")
		w.Header().Set("Cache-Control", "no-cache")
		w.Header().Set("Connection", "keep-alive")
		w.Header().Set("X-Accel-Buffering", "no")
		w.WriteHeader(http.StatusOK)

		ctx := r.Context()
		streamStart := time.Now()
		for i := 0; i < chunksPerStream; i++ {
			if ctx.Err() != nil {
				return
			}
			if i == 0 {
				if _, err := w.Write(firstChunk); err != nil {
					return
				}
			} else {
				if *itl > 0 {
					target := streamStart.Add(time.Duration(i) * *itl)
					if d := time.Until(target); d > 0 {
						time.Sleep(d)
					}
				}
				if _, err := w.Write(midChunk); err != nil {
					return
				}
			}
			fl.Flush()
			totalChunks.Add(1)
		}
		_, _ = w.Write(finalChunk)
		_, _ = w.Write(doneFrame)
		fl.Flush()
	}

	mux.HandleFunc("/v1/chat/completions", chatHandler)
	mux.HandleFunc("/chat/completions", chatHandler)

	srv := &http.Server{
		Addr:              *addr,
		Handler:           mux,
		ReadHeaderTimeout: 10 * time.Second,
		IdleTimeout:       120 * time.Second,
	}
	if *tlsCert != "" && *tlsKey != "" {
		fmt.Printf("mock-llm TLS listening on %s (ttft=%v, itl=%v, chunks=%d, tokens=%d)\n",
			*addr, *ttft, *itl, chunksPerStream, expectedTokens)
		if err := srv.ListenAndServeTLS(*tlsCert, *tlsKey); err != nil {
			fmt.Fprintf(os.Stderr, "mock-llm TLS error: %v\n", err)
			os.Exit(1)
		}
		return
	}
	fmt.Printf("mock-llm listening on %s (ttft=%v, itl=%v, chunks=%d, tokens=%d)\n",
		*addr, *ttft, *itl, chunksPerStream, expectedTokens)
	if err := srv.ListenAndServe(); err != nil {
		fmt.Fprintf(os.Stderr, "mock-llm error: %v\n", err)
		os.Exit(1)
	}
}

// =============================================================================
// 2. Pure-PQ ML-DSA-65 Ephemeral PKI Generator
// =============================================================================

func runGenPQPKI(args []string) {
	fs := flag.NewFlagSet("gen-pq-pki", flag.ExitOnError)
	outDir := fs.String("out", "/tmp/pq-pki", "output directory")
	dnsCSV := fs.String("dns", "localhost,hanzo-zen,hanzo-egress,hanzo-zen.bench-gateways.svc.cluster.local,hanzo-egress.bench-gateways.svc.cluster.local", "comma-separated DNS SANs")
	_ = fs.Parse(args)

	if err := os.MkdirAll(*outDir, 0o700); err != nil {
		panic(err)
	}

	now := time.Now()
	caKey, err := mldsa.GenerateKey(mldsa.MLDSA65())
	if err != nil {
		panic(err)
	}
	caTmpl := &x509.Certificate{
		SerialNumber:          big.NewInt(1),
		Subject:               pkix.Name{CommonName: "bench-gateways-pure-pq-mldsa65-ca"},
		NotBefore:             now.Add(-time.Hour),
		NotAfter:              now.Add(24 * time.Hour),
		KeyUsage:              x509.KeyUsageCertSign | x509.KeyUsageCRLSign,
		BasicConstraintsValid: true,
		IsCA:                  true,
	}
	caDER, err := x509.CreateCertificate(rand.Reader, caTmpl, caTmpl, caKey.Public(), caKey)
	if err != nil {
		panic(err)
	}
	caCert, err := x509.ParseCertificate(caDER)
	if err != nil {
		panic(err)
	}

	var dnsNames []string
	for _, s := range strings.Split(*dnsCSV, ",") {
		if t := strings.TrimSpace(s); t != "" {
			dnsNames = append(dnsNames, t)
		}
	}

	leafKey, err := mldsa.GenerateKey(mldsa.MLDSA65())
	if err != nil {
		panic(err)
	}
	leafTmpl := &x509.Certificate{
		SerialNumber: big.NewInt(2),
		Subject:      pkix.Name{CommonName: "hanzo-zen"},
		DNSNames:     dnsNames,
		IPAddresses:  []net.IP{net.ParseIP("127.0.0.1")},
		NotBefore:    now.Add(-time.Hour),
		NotAfter:     now.Add(24 * time.Hour),
		KeyUsage:     x509.KeyUsageDigitalSignature,
		ExtKeyUsage:  []x509.ExtKeyUsage{x509.ExtKeyUsageServerAuth, x509.ExtKeyUsageClientAuth},
	}
	leafDER, err := x509.CreateCertificate(rand.Reader, leafTmpl, caCert, leafKey.Public(), caKey)
	if err != nil {
		panic(err)
	}
	leafKeyDER, err := x509.MarshalPKCS8PrivateKey(leafKey)
	if err != nil {
		panic(err)
	}

	mustWrite := func(name string, block *pem.Block) {
		if err := os.WriteFile(filepath.Join(*outDir, name), pem.EncodeToMemory(block), 0o600); err != nil {
			panic(err)
		}
	}
	mustWrite("ca.crt", &pem.Block{Type: "CERTIFICATE", Bytes: caDER})
	mustWrite("tls.crt", &pem.Block{Type: "CERTIFICATE", Bytes: leafDER})
	mustWrite("tls.key", &pem.Block{Type: "PRIVATE KEY", Bytes: leafKeyDER})
	fmt.Printf("generated Pure-PQ ML-DSA-65 PKI in %s (SANs=%v)\n", *outDir, dnsNames)
}

// =============================================================================
// 3. Cross-Node Streaming Benchmark Driver (HDR Histograms + 95% Student-t CI)
// =============================================================================

type headerFlags []string

func (h *headerFlags) String() string { return strings.Join(*h, ",") }
func (h *headerFlags) Set(v string) error {
	*h = append(*h, v)
	return nil
}

type PQGateResult struct {
	Enabled                   bool   `json:"enabled"`
	TLSVersion                string `json:"tls_version,omitempty"`
	Curve                     string `json:"curve,omitempty"`
	CipherSuite               string `json:"cipher_suite,omitempty"`
	PeerCertAlg               string `json:"peer_cert_alg,omitempty"`
	LocalCertAlg              string `json:"local_cert_alg,omitempty"`
	ClassicalDowngradeBlocked bool   `json:"classical_downgrade_blocked,omitempty"`
	Verified                  bool   `json:"verified"`
}

type LatencyStats struct {
	P50Ms   float64 `json:"p50_ms"`
	P95Ms   float64 `json:"p95_ms"`
	P99Ms   float64 `json:"p99_ms"`
	P999Ms  float64 `json:"p999_ms"`
	MeanMs  float64 `json:"mean_ms"`
	MaxMs   float64 `json:"max_ms"`
	Samples int64   `json:"samples"`
}

type TrialResult struct {
	Trial         int            `json:"trial"`
	DurationSec   float64        `json:"duration_sec"`
	CompletedReqs int64          `json:"completed_reqs"`
	FailedReqs    int64          `json:"failed_reqs"`
	TotalTokens   int64          `json:"total_tokens"`
	ReqPerSec     float64        `json:"req_per_sec"`
	TokPerSec     float64        `json:"tok_per_sec"`
	TTFT          LatencyStats   `json:"ttft"`
	FullStream    LatencyStats   `json:"full_stream"`
	ITL           LatencyStats   `json:"itl"`
	StatusCounts  map[string]int `json:"status_counts"`
}

type ConcurrencySummary struct {
	Concurrency     int            `json:"concurrency"`
	Trials          []TrialResult  `json:"trials"`
	ReqPerSecMean   float64        `json:"req_per_sec_mean"`
	ReqPerSecCI95   float64        `json:"req_per_sec_ci95"`
	TokPerSecMean   float64        `json:"tok_per_sec_mean"`
	TokPerSecCI95   float64        `json:"tok_per_sec_ci95"`
	TotalCompleted  int64          `json:"total_completed"`
	TotalFailed     int64          `json:"total_failed"`
	ErrorRatePct    float64        `json:"error_rate_pct"`
	TTFTMerged      LatencyStats   `json:"ttft_merged"`
	FullMerged      LatencyStats   `json:"full_stream_merged"`
	ITLMerged       LatencyStats   `json:"itl_merged"`
	StatusCountsAll map[string]int `json:"status_counts_all"`
}

type BenchOutput struct {
	GatewayName  string               `json:"gateway_name"`
	Protocol     string               `json:"protocol"`
	Model        string               `json:"model"`
	TimestampUTC string               `json:"timestamp_utc"`
	TCPRTTMs     LatencyStats         `json:"tcp_rtt_ms"`
	PQGate       PQGateResult         `json:"pq_gate"`
	WarmupSec    float64              `json:"warmup_sec"`
	TrialSec     float64              `json:"trial_sec"`
	NumTrials    int                  `json:"num_trials"`
	Results      []ConcurrencySummary `json:"results"`
}

func runBenchmark(args []string) {
	fs := flag.NewFlagSet("run", flag.ExitOnError)
	name := fs.String("name", "gateway", "gateway display name")
	proto := fs.String("proto", "http", "protocol: http or zap-pq")
	targetURL := fs.String("url", "", "target URL (http://host:port/v1/chat/completions) or host:port for zap-pq")
	pathFlag := fs.String("path", "/v1/chat/completions", "request path for zap-pq")
	model := fs.String("model", "bench-model", "model name in JSON body")
	caFile := fs.String("ca", "", "Pure-PQ CA cert file (zap-pq)")
	certFile := fs.String("cert", "", "Pure-PQ client cert file (zap-pq)")
	keyFile := fs.String("key", "", "Pure-PQ client key file (zap-pq)")
	serverName := fs.String("server-name", "hanzo-zen", "TLS ServerName (zap-pq)")
	concCSV := fs.String("concurrencies", "1,24,64,256", "comma-separated concurrency levels")
	warmupDur := fs.Duration("warmup", 1500*time.Millisecond, "warmup duration per concurrency")
	trialDur := fs.Duration("trial-dur", 3000*time.Millisecond, "duration per trial")
	numTrials := fs.Int("trials", 3, "number of trials")
	reqTimeout := fs.Duration("timeout", 10*time.Second, "per-request timeout")
	outFile := fs.String("out", "", "optional JSON output file")
	httpProxy := fs.String("http-proxy", "", "optional HTTP forward proxy URL (e.g. for iron-proxy)")
	var hdrs headerFlags
	fs.Var(&hdrs, "header", "extra HTTP header 'Key: Value' (repeatable)")
	_ = fs.Parse(args)

	if *targetURL == "" {
		fmt.Fprintf(os.Stderr, "--url is required\n")
		os.Exit(2)
	}

	parsedHeaders := make([][2]string, 0, len(hdrs))
	for _, h := range hdrs {
		k, v, ok := strings.Cut(h, ":")
		if ok {
			parsedHeaders = append(parsedHeaders, [2]string{strings.TrimSpace(k), strings.TrimSpace(v)})
		}
	}

	reqBody := []byte(fmt.Sprintf(`{"model":%q,"stream":true,"max_tokens":256,"messages":[{"role":"user","content":"benchmark streaming gateway"}]}`, *model))

	// Parse TCP host:port for RTT ping
	var tcpAddr string
	if *httpProxy != "" {
		u := strings.TrimPrefix(strings.TrimPrefix(*httpProxy, "http://"), "https://")
		if idx := strings.IndexByte(u, '/'); idx >= 0 {
			u = u[:idx]
		}
		tcpAddr = u
	} else if *proto == "zap-pq" {
		tcpAddr = *targetURL
	} else {
		u := strings.TrimPrefix(strings.TrimPrefix(*targetURL, "http://"), "https://")
		if idx := strings.IndexByte(u, '/'); idx >= 0 {
			u = u[:idx]
		}
		tcpAddr = u
	}

	rttStats := measureTCPRTT(tcpAddr, 100)

	var pqGate PQGateResult
	var httpClient *http.Client
	var zapClient *zaphttp.Transport

	if *proto == "zap-pq" {
		tlsCfg, err := loadPQClientTLS(*caFile, *certFile, *keyFile, *serverName)
		if err != nil {
			fmt.Fprintf(os.Stderr, "load PQ TLS failed: %v\n", err)
			os.Exit(1)
		}
		pqGate, err = verifyPQGate(tcpAddr, tlsCfg, *caFile, *serverName)
		if err != nil {
			fmt.Fprintf(os.Stderr, "Pure-PQ mTLS 1.3 gate failed: %v\n", err)
			os.Exit(1)
		}
		zapClient = zaphttp.Dial("tcp", tcpAddr)
		zapClient.SetReadTimeout(0)
		zapClient.SetMaxIdleConns(512)
		zapClient.SetDialContext(func(ctx context.Context, network, addr string) (net.Conn, error) {
			d := &tls.Dialer{
				NetDialer: &net.Dialer{Timeout: 10 * time.Second, KeepAlive: 30 * time.Second},
				Config:    tlsCfg,
			}
			c, err := d.DialContext(ctx, network, addr)
			if err != nil {
				return nil, err
			}
			tc := c.(*tls.Conn)
			cs := tc.ConnectionState()
			if err := transport.VerifyPurePQTLSState(&cs); err != nil {
				_ = c.Close()
				return nil, err
			}
			return tc, nil
		})
	} else {
		tr := &http.Transport{
			DialContext: (&net.Dialer{
				Timeout:   5 * time.Second,
				KeepAlive: 30 * time.Second,
			}).DialContext,
			MaxIdleConns:        1024,
			MaxIdleConnsPerHost: 1024,
			MaxConnsPerHost:     0,
			IdleConnTimeout:     90 * time.Second,
			DisableCompression:  true,
		}
		if *httpProxy != "" {
			pu, err := url.Parse(*httpProxy)
			if err != nil {
				fmt.Fprintf(os.Stderr, "invalid --http-proxy: %v\n", err)
				os.Exit(2)
			}
			tr.Proxy = http.ProxyURL(pu)
		}
		if *caFile != "" {
			pemBytes, err := os.ReadFile(*caFile)
			if err != nil {
				fmt.Fprintf(os.Stderr, "read --ca: %v\n", err)
				os.Exit(2)
			}
			pool := x509.NewCertPool()
			pool.AppendCertsFromPEM(pemBytes)
			tr.TLSClientConfig = &tls.Config{RootCAs: pool}
		}
		httpClient = &http.Client{Transport: tr}
	}

	// Single smoke test first so we fail fast if config is wrong!
	smokeOK, smokeToks, smokeTTFT, smokeFull, smokeStatus, smokeErr := doOneStream(
		*proto, *targetURL, *pathFlag, *serverName, reqBody, parsedHeaders, *reqTimeout, httpClient, zapClient,
	)
	if !smokeOK {
		fmt.Fprintf(os.Stderr, "SMOKE TEST FAILED for %s: status=%s tokens=%d err=%v\n", *name, smokeStatus, smokeToks, smokeErr)
		os.Exit(1)
	}
	fmt.Fprintf(os.Stderr, "[%s] smoke OK: status=%s tokens=%d ttft=%.2fms full=%.2fms tcp_rtt_p50=%.3fms\n",
		*name, smokeStatus, smokeToks, float64(smokeTTFT.Microseconds())/1000.0, float64(smokeFull.Microseconds())/1000.0, rttStats.P50Ms)

	var concurrencies []int
	for _, s := range strings.Split(*concCSV, ",") {
		c, err := strconv.Atoi(strings.TrimSpace(s))
		if err == nil && c > 0 {
			concurrencies = append(concurrencies, c)
		}
	}

	out := BenchOutput{
		GatewayName:  *name,
		Protocol:     *proto,
		Model:        *model,
		TimestampUTC: time.Now().UTC().Format(time.RFC3339),
		TCPRTTMs:     rttStats,
		PQGate:       pqGate,
		WarmupSec:    warmupDur.Seconds(),
		TrialSec:     trialDur.Seconds(),
		NumTrials:    *numTrials,
	}

	for _, c := range concurrencies {
		// Warmup (discarded)
		_, _, _, _ = runPhase(c, *warmupDur, *proto, *targetURL, *pathFlag, *serverName, reqBody, parsedHeaders, *reqTimeout, httpClient, zapClient)

		cs := ConcurrencySummary{
			Concurrency:     c,
			StatusCountsAll: make(map[string]int),
		}
		mergedTTFT := hdr.New(1, 60_000_000, 3)
		mergedFull := hdr.New(1, 60_000_000, 3)
		mergedITL := hdr.New(1, 60_000_000, 3)

		var rpsVals, tpsVals []float64
		for t := 1; t <= *numTrials; t++ {
			tr, hTTFT, hFull, hITL := runPhase(c, *trialDur, *proto, *targetURL, *pathFlag, *serverName, reqBody, parsedHeaders, *reqTimeout, httpClient, zapClient)
			tr.Trial = t
			cs.Trials = append(cs.Trials, tr)
			cs.TotalCompleted += tr.CompletedReqs
			cs.TotalFailed += tr.FailedReqs
			for k, v := range tr.StatusCounts {
				cs.StatusCountsAll[k] += v
			}
			mergedTTFT.Merge(hTTFT)
			mergedFull.Merge(hFull)
			mergedITL.Merge(hITL)
			rpsVals = append(rpsVals, tr.ReqPerSec)
			tpsVals = append(tpsVals, tr.TokPerSec)
		}

		cs.ReqPerSecMean, cs.ReqPerSecCI95 = meanCI95(rpsVals)
		cs.TokPerSecMean, cs.TokPerSecCI95 = meanCI95(tpsVals)
		if cs.TotalCompleted+cs.TotalFailed > 0 {
			cs.ErrorRatePct = 100.0 * float64(cs.TotalFailed) / float64(cs.TotalCompleted+cs.TotalFailed)
		}
		cs.TTFTMerged = histToStats(mergedTTFT)
		cs.FullMerged = histToStats(mergedFull)
		cs.ITLMerged = histToStats(mergedITL)
		out.Results = append(out.Results, cs)

		fmt.Fprintf(os.Stderr, "[%s] C=%-3d req/s=%.1f±%.1f tok/s=%.0f±%.0f TTFT p50=%.2fms p99=%.2fms full p50=%.2fms p99=%.2fms errs=%d/%d\n",
			*name, c, cs.ReqPerSecMean, cs.ReqPerSecCI95, cs.TokPerSecMean, cs.TokPerSecCI95,
			cs.TTFTMerged.P50Ms, cs.TTFTMerged.P99Ms, cs.FullMerged.P50Ms, cs.FullMerged.P99Ms,
			cs.TotalFailed, cs.TotalCompleted+cs.TotalFailed)
	}

	raw, _ := json.MarshalIndent(out, "", "  ")
	if *outFile != "" {
		if err := os.WriteFile(*outFile, raw, 0o644); err != nil {
			fmt.Fprintf(os.Stderr, "write %s: %v\n", *outFile, err)
			os.Exit(1)
		}
	}
	fmt.Println(string(raw))
}

func runPhase(
	conc int,
	dur time.Duration,
	proto, targetURL, pathStr, serverName string,
	reqBody []byte,
	headers [][2]string,
	reqTimeout time.Duration,
	httpClient *http.Client,
	zapClient *zaphttp.Transport,
) (TrialResult, *hdr.Histogram, *hdr.Histogram, *hdr.Histogram) {
	type workerOut struct {
		completed int64
		failed    int64
		tokens    int64
		ttft      *hdr.Histogram
		full      *hdr.Histogram
		itl       *hdr.Histogram
		statuses  map[string]int
	}

	outs := make([]workerOut, conc)
	deadline := time.Now().Add(dur)
	start := time.Now()

	var wg sync.WaitGroup
	wg.Add(conc)
	for i := 0; i < conc; i++ {
		outs[i] = workerOut{
			ttft:     hdr.New(1, 60_000_000, 3),
			full:     hdr.New(1, 60_000_000, 3),
			itl:      hdr.New(1, 60_000_000, 3),
			statuses: make(map[string]int),
		}
		go func(idx int) {
			defer wg.Done()
			wo := &outs[idx]
			for time.Now().Before(deadline) {
				ok, toks, ttftD, fullD, itlUs, status, _ := doOneStreamDetailed(
					proto, targetURL, pathStr, serverName, reqBody, headers, reqTimeout, httpClient, zapClient,
				)
				wo.statuses[status]++
				if ok {
					wo.completed++
					wo.tokens += int64(toks)
					_ = wo.ttft.RecordValue(clampUs(ttftD.Microseconds()))
					_ = wo.full.RecordValue(clampUs(fullD.Microseconds()))
					for _, u := range itlUs {
						_ = wo.itl.RecordValue(clampUs(u))
					}
				} else {
					wo.failed++
				}
			}
		}(i)
	}
	wg.Wait()
	elapsed := time.Since(start).Seconds()

	mTTFT := hdr.New(1, 60_000_000, 3)
	mFull := hdr.New(1, 60_000_000, 3)
	mITL := hdr.New(1, 60_000_000, 3)
	statusCounts := make(map[string]int)
	var completed, failed, tokens int64
	for i := range outs {
		completed += outs[i].completed
		failed += outs[i].failed
		tokens += outs[i].tokens
		mTTFT.Merge(outs[i].ttft)
		mFull.Merge(outs[i].full)
		mITL.Merge(outs[i].itl)
		for k, v := range outs[i].statuses {
			statusCounts[k] += v
		}
	}

	tr := TrialResult{
		DurationSec:   elapsed,
		CompletedReqs: completed,
		FailedReqs:    failed,
		TotalTokens:   tokens,
		ReqPerSec:     float64(completed) / elapsed,
		TokPerSec:     float64(tokens) / elapsed,
		TTFT:          histToStats(mTTFT),
		FullStream:    histToStats(mFull),
		ITL:           histToStats(mITL),
		StatusCounts:  statusCounts,
	}
	return tr, mTTFT, mFull, mITL
}

func doOneStream(
	proto, targetURL, pathStr, serverName string,
	reqBody []byte,
	headers [][2]string,
	timeout time.Duration,
	httpClient *http.Client,
	zapClient *zaphttp.Transport,
) (bool, int, time.Duration, time.Duration, string, error) {
	ok, toks, ttft, full, _, status, err := doOneStreamDetailed(proto, targetURL, pathStr, serverName, reqBody, headers, timeout, httpClient, zapClient)
	return ok, toks, ttft, full, status, err
}

func doOneStreamDetailed(
	proto, targetURL, pathStr, serverName string,
	reqBody []byte,
	headers [][2]string,
	timeout time.Duration,
	httpClient *http.Client,
	zapClient *zaphttp.Transport,
) (bool, int, time.Duration, time.Duration, []int64, string, error) {
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()

	t0 := time.Now()
	var reader io.Reader
	var closer func()
	var statusCode int

	if proto == "zap-pq" {
		freq := fasthttp.AcquireRequest()
		freq.Header.SetMethod(http.MethodPost)
		freq.SetRequestURI(pathStr)
		freq.Header.SetHost(serverName)
		freq.Header.Set("Content-Type", "application/json")
		for _, kv := range headers {
			freq.Header.Set(kv[0], kv[1])
		}
		freq.SetBodyRaw(reqBody)

		fresp := fasthttp.AcquireResponse()
		err := zapClient.DoContext(ctx, freq, fresp)
		fasthttp.ReleaseRequest(freq)
		if err != nil {
			fasthttp.ReleaseResponse(fresp)
			return false, 0, 0, 0, nil, "zap_err", err
		}
		statusCode = fresp.StatusCode()
		if statusCode != 200 {
			body := string(fresp.Body())
			fasthttp.ReleaseResponse(fresp)
			return false, 0, 0, 0, nil, fmt.Sprintf("http_%d", statusCode), fmt.Errorf("status %d: %s", statusCode, trunc(body, 160))
		}
		if fresp.IsBodyStream() {
			bs := fresp.BodyStream()
			reader = bs
			closer = func() {
				if c, ok := bs.(io.Closer); ok {
					_ = c.Close()
				}
				fasthttp.ReleaseResponse(fresp)
			}
		} else {
			buf := append([]byte(nil), fresp.Body()...)
			fasthttp.ReleaseResponse(fresp)
			reader = bytes.NewReader(buf)
			closer = func() {}
		}
	} else {
		req, err := http.NewRequestWithContext(ctx, http.MethodPost, targetURL, bytes.NewReader(reqBody))
		if err != nil {
			return false, 0, 0, 0, nil, "req_err", err
		}
		req.Header.Set("Content-Type", "application/json")
		for _, kv := range headers {
			req.Header.Set(kv[0], kv[1])
		}
		resp, err := httpClient.Do(req)
		if err != nil {
			return false, 0, 0, 0, nil, "http_err", err
		}
		statusCode = resp.StatusCode
		if statusCode != 200 {
			b, _ := io.ReadAll(io.LimitReader(resp.Body, 256))
			_ = resp.Body.Close()
			return false, 0, 0, 0, nil, fmt.Sprintf("http_%d", statusCode), fmt.Errorf("status %d: %s", statusCode, trunc(string(b), 160))
		}
		reader = resp.Body
		closer = func() { _ = resp.Body.Close() }
	}
	defer closer()

	// Parse SSE stream line-by-line, measuring exact TTFT (first content token) and ITL.
	br := bufio.NewReaderSize(reader, 8192)
	var ttft, full time.Duration
	var lastChunkAt time.Time
	var itlUs []int64
	tokens := 0
	gotDone := false

	for {
		line, err := br.ReadBytes('\n')
		if len(line) > 0 {
			trimmed := bytes.TrimSpace(line)
			if bytes.HasPrefix(trimmed, []byte("data:")) {
				payload := bytes.TrimSpace(trimmed[5:])
				if bytes.Equal(payload, []byte("[DONE]")) {
					gotDone = true
					full = time.Since(t0)
					// Drain to EOF so HTTP/1.1 keep-alive and ZAP FrameEnd return the connection cleanly to the pool!
					_, _ = io.Copy(io.Discard, br)
					break
				}
				// Count exact " tok" tokens emitted by our deterministic mock LLM (4 per chunk = 256/stream)
				nTok := bytes.Count(payload, []byte(" tok"))
				if nTok > 0 {
					now := time.Now()
					if ttft == 0 {
						ttft = now.Sub(t0)
					} else {
						itlUs = append(itlUs, now.Sub(lastChunkAt).Microseconds())
					}
					lastChunkAt = now
					tokens += nTok
				}
			}
		}
		if err != nil {
			if err == io.EOF {
				break
			}
			return false, tokens, ttft, time.Since(t0), itlUs, "read_err", err
		}
	}
	if full == 0 {
		full = time.Since(t0)
	}
	if tokens < expectedTokens {
		return false, tokens, ttft, full, itlUs, "truncated", fmt.Errorf("truncated stream: got %d/%d tokens (done=%v)", tokens, expectedTokens, gotDone)
	}
	return true, tokens, ttft, full, itlUs, "200", nil
}

func loadPQClientTLS(caFile, certFile, keyFile, serverName string) (*tls.Config, error) {
	cert, err := tls.LoadX509KeyPair(certFile, keyFile)
	if err != nil {
		return nil, err
	}
	caPEM, err := os.ReadFile(caFile)
	if err != nil {
		return nil, err
	}
	pool := x509.NewCertPool()
	if !pool.AppendCertsFromPEM(caPEM) {
		return nil, fmt.Errorf("invalid CA bundle")
	}
	base := &tls.Config{
		Certificates: []tls.Certificate{cert},
		RootCAs:      pool,
		ServerName:   serverName,
	}
	return transport.PurePQTLSConfig(base), nil
}

func verifyPQGate(addr string, pqCfg *tls.Config, caFile, serverName string) (PQGateResult, error) {
	res := PQGateResult{Enabled: true}
	d := &tls.Dialer{NetDialer: &net.Dialer{Timeout: 5 * time.Second}, Config: pqCfg}
	conn, err := d.DialContext(context.Background(), "tcp", addr)
	if err != nil {
		return res, err
	}
	tc := conn.(*tls.Conn)
	cs := tc.ConnectionState()
	_ = conn.Close()

	if err := transport.VerifyPurePQTLSState(&cs); err != nil {
		return res, err
	}
	res.TLSVersion = tls.VersionName(cs.Version)
	res.Curve = cs.CurveID.String()
	res.CipherSuite = tls.CipherSuiteName(cs.CipherSuite)
	if len(cs.PeerCertificates) > 0 {
		res.PeerCertAlg = cs.PeerCertificates[0].SignatureAlgorithm.String()
	}
	if len(pqCfg.Certificates) > 0 && len(pqCfg.Certificates[0].Certificate) > 0 {
		if lc, err := x509.ParseCertificate(pqCfg.Certificates[0].Certificate[0]); err == nil {
			res.LocalCertAlg = lc.SignatureAlgorithm.String()
		}
	}

	// Verify classical downgrade (X25519 + ECDSA) is rejected by Pure-PQ server
	ecKey, _ := ecdsa.GenerateKey(elliptic.P256(), rand.Reader)
	tmpl := &x509.Certificate{
		SerialNumber: big.NewInt(999),
		Subject:      pkix.Name{CommonName: "classical-downgrade-probe"},
		NotBefore:    time.Now().Add(-time.Minute),
		NotAfter:     time.Now().Add(time.Hour),
		KeyUsage:     x509.KeyUsageDigitalSignature,
		ExtKeyUsage:  []x509.ExtKeyUsage{x509.ExtKeyUsageClientAuth},
	}
	ecDER, _ := x509.CreateCertificate(rand.Reader, tmpl, tmpl, &ecKey.PublicKey, ecKey)
	caPEM, _ := os.ReadFile(caFile)
	pool := x509.NewCertPool()
	pool.AppendCertsFromPEM(caPEM)
	classicalCfg := &tls.Config{
		MinVersion:       tls.VersionTLS13,
		MaxVersion:       tls.VersionTLS13,
		CurvePreferences: []tls.CurveID{tls.X25519},
		Certificates:     []tls.Certificate{{Certificate: [][]byte{ecDER}, PrivateKey: ecKey}},
		RootCAs:          pool,
		ServerName:       serverName,
	}
	c2, err2 := (&tls.Dialer{NetDialer: &net.Dialer{Timeout: 3 * time.Second}, Config: classicalCfg}).DialContext(context.Background(), "tcp", addr)
	if err2 != nil {
		res.ClassicalDowngradeBlocked = true
	} else {
		_ = c2.Close()
		res.ClassicalDowngradeBlocked = false
	}
	res.Verified = res.ClassicalDowngradeBlocked
	return res, nil
}

func measureTCPRTT(addr string, n int) LatencyStats {
	h := hdr.New(1, 60_000_000, 3)
	for i := 0; i < n; i++ {
		t0 := time.Now()
		c, err := net.DialTimeout("tcp", addr, 2*time.Second)
		if err != nil {
			continue
		}
		us := time.Since(t0).Microseconds()
		_ = c.Close()
		_ = h.RecordValue(clampUs(us))
	}
	return histToStats(h)
}

func clampUs(us int64) int64 {
	if us < 1 {
		return 1
	}
	if us > 60_000_000 {
		return 60_000_000
	}
	return us
}

func histToStats(h *hdr.Histogram) LatencyStats {
	if h.TotalCount() == 0 {
		return LatencyStats{}
	}
	return LatencyStats{
		P50Ms:   float64(h.ValueAtQuantile(50)) / 1000.0,
		P95Ms:   float64(h.ValueAtQuantile(95)) / 1000.0,
		P99Ms:   float64(h.ValueAtQuantile(99)) / 1000.0,
		P999Ms:  float64(h.ValueAtQuantile(99.9)) / 1000.0,
		MeanMs:  h.Mean() / 1000.0,
		MaxMs:   float64(h.Max()) / 1000.0,
		Samples: h.TotalCount(),
	}
}

func meanCI95(vals []float64) (float64, float64) {
	n := len(vals)
	if n == 0 {
		return 0, 0
	}
	sum := 0.0
	for _, v := range vals {
		sum += v
	}
	mean := sum / float64(n)
	if n == 1 {
		return mean, 0
	}
	var sq float64
	for _, v := range vals {
		d := v - mean
		sq += d * d
	}
	sd := math.Sqrt(sq / float64(n-1))
	// Student-t 95% two-tailed critical values
	tCrit := map[int]float64{
		2: 12.7062,
		3: 4.3027,
		4: 3.1824,
		5: 2.7764,
	}[n]
	if tCrit == 0 {
		tCrit = 1.96
	}
	sorted := append([]float64(nil), vals...)
	sort.Float64s(sorted)
	_ = sorted
	return mean, tCrit * sd / math.Sqrt(float64(n))
}

func trunc(s string, max int) string {
	if len(s) <= max {
		return s
	}
	return s[:max] + "..."
}
