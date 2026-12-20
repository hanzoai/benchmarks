package main

import (
	"bufio"
	"bytes"
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"net"
	"net/http"
	"os"
	"strings"
	"time"

	"github.com/valyala/fasthttp"
	"zap-proto.io/go/transport"
	zaphttp "zap-proto.io/http"
)

const sealedBenchJWT = "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiJoYW56by16ZW4iLCJhdWQiOiJoYW56by1lZ3Jlc3MiLCJvcmciOiJoYW56byJ9.bench"

func main() {
	zapListen := flag.String("zap-listen", ":9653", "Pure-PQ mTLS 1.3 ZAP listen address")
	iamListen := flag.String("iam-listen", "127.0.0.1:8000", "Local RFC 8707 IAM OAuth token listen address")
	upstreamBase := flag.String("upstream", "http://mock-llm.bench-gateways.svc.cluster.local:19000", "Mock LLM upstream base URL")
	certFile := flag.String("cert", "/etc/hanzo/pq-zap-tls/tls.crt", "Pure-PQ ML-DSA-65 server cert")
	keyFile := flag.String("key", "/etc/hanzo/pq-zap-tls/tls.key", "Pure-PQ ML-DSA-65 server key")
	caFile := flag.String("ca", "/etc/hanzo/pq-zap-tls/ca.crt", "Pure-PQ ML-DSA-65 CA cert")
	secretFile := flag.String("secret-file", "/run/custody/upstream-key", "Isolated sealed upstream API key file")
	flag.Parse()

	sealedKeyBytes, err := os.ReadFile(*secretFile)
	if err != nil {
		fmt.Fprintf(os.Stderr, "egress: read sealed key %s: %v\n", *secretFile, err)
		os.Exit(1)
	}
	sealedKey := strings.TrimSpace(string(sealedKeyBytes))

	// Start minimal RFC 8707 OAuth2 token issuer so hanzo-zen exercises real client_credentials JWT caching.
	go func() {
		mux := http.NewServeMux()
		mux.HandleFunc("/v1/iam/oauth/token", func(w http.ResponseWriter, r *http.Request) {
			w.Header().Set("Content-Type", "application/json")
			_ = json.NewEncoder(w).Encode(map[string]any{
				"access_token": sealedBenchJWT,
				"token_type":   "Bearer",
				"expires_in":   3600,
			})
		})
		mux.HandleFunc("/healthz", func(w http.ResponseWriter, r *http.Request) {
			w.WriteHeader(http.StatusOK)
			_, _ = w.Write([]byte("ok"))
		})
		if err := http.ListenAndServe(*iamListen, mux); err != nil {
			fmt.Fprintf(os.Stderr, "egress iam stub: %v\n", err)
			os.Exit(1)
		}
	}()

	// Load Pure-PQ mTLS 1.3 (ML-KEM-1024 + ML-DSA-65) server config (fail closed).
	pair, err := tls.LoadX509KeyPair(*certFile, *keyFile)
	if err != nil {
		fmt.Fprintf(os.Stderr, "egress: load keypair: %v\n", err)
		os.Exit(1)
	}
	caPEM, err := os.ReadFile(*caFile)
	if err != nil {
		fmt.Fprintf(os.Stderr, "egress: load CA: %v\n", err)
		os.Exit(1)
	}
	caPool := x509.NewCertPool()
	if !caPool.AppendCertsFromPEM(caPEM) {
		fmt.Fprintf(os.Stderr, "egress: invalid CA PEM\n")
		os.Exit(1)
	}
	tlsCfg := transport.PurePQTLSConfig(&tls.Config{
		Certificates:           []tls.Certificate{pair},
		ClientCAs:              caPool,
		ClientAuth:             tls.RequireAndVerifyClientCert,
		MinVersion:             tls.VersionTLS13,
		MaxVersion:             tls.VersionTLS13,
		SessionTicketsDisabled: true,
	})

	upClient := &http.Client{
		Transport: &http.Transport{
			DialContext: (&net.Dialer{
				Timeout:   5 * time.Second,
				KeepAlive: 30 * time.Second,
			}).DialContext,
			MaxIdleConns:        1024,
			MaxIdleConnsPerHost: 1024,
			IdleConnTimeout:     90 * time.Second,
			DisableCompression:  true,
		},
	}

	baseURL := strings.TrimRight(*upstreamBase, "/")

	srv := &zaphttp.Server{
		Handler: func(ctx *fasthttp.RequestCtx) {
			if string(ctx.Path()) != "/v1/relay" {
				ctx.SetStatusCode(fasthttp.StatusNotFound)
				return
			}
			auth := string(ctx.Request.Header.Peek("Authorization"))
			if auth != "Bearer "+sealedBenchJWT {
				ctx.SetStatusCode(fasthttp.StatusUnauthorized)
				return
			}
			provider := string(ctx.Request.Header.Peek("X-Egress-Provider"))
			origPath := string(ctx.Request.Header.Peek("X-Egress-Path"))
			if provider == "" || origPath == "" {
				ctx.SetStatusCode(fasthttp.StatusBadRequest)
				return
			}

			body := append([]byte(nil), ctx.PostBody()...)
			req, err := http.NewRequest(http.MethodPost, baseURL+origPath, bytes.NewReader(body))
			if err != nil {
				ctx.SetStatusCode(fasthttp.StatusBadGateway)
				return
			}
			req.Header.Set("Content-Type", "application/json")
			// Custody boundary: inject sealed upstream API key here (never held by hanzo-zen!).
			req.Header.Set("Authorization", "Bearer "+sealedKey)

			resp, err := upClient.Do(req)
			if err != nil {
				ctx.SetStatusCode(fasthttp.StatusBadGateway)
				ctx.SetBodyString(err.Error())
				return
			}

			ct := resp.Header.Get("Content-Type")
			if ct != "" {
				ctx.Response.Header.Set("Content-Type", ct)
			}
			ctx.SetStatusCode(resp.StatusCode)

			if strings.HasPrefix(ct, "text/event-stream") {
				ctx.Response.Header.Set("Cache-Control", "no-cache")
				ctx.SetBodyStreamWriter(func(w *bufio.Writer) {
					defer func() { _ = resp.Body.Close() }()
					br := bufio.NewReaderSize(resp.Body, 4096)
					for {
						line, err := br.ReadBytes('\n')
						if len(line) > 0 {
							_, _ = w.Write(line)
							if len(line) <= 2 { // flush on SSE frame boundary ("\n" or "\r\n")
								_ = w.Flush()
							}
						}
						if err != nil {
							_ = w.Flush()
							return
						}
					}
				})
				return
			}

			respBody, _ := io.ReadAll(resp.Body)
			_ = resp.Body.Close()
			ctx.SetBody(respBody)
		},
	}

	rawLn, err := net.Listen("tcp", *zapListen)
	if err != nil {
		fmt.Fprintf(os.Stderr, "egress listen %s: %v\n", *zapListen, err)
		os.Exit(1)
	}
	fmt.Printf("hanzo-egress-pq listening on %s (Pure-PQ mTLS 1.3 ML-KEM-1024 + ML-DSA-65 -> %s)\n", *zapListen, baseURL)
	if err := srv.Serve(tls.NewListener(rawLn, tlsCfg)); err != nil {
		fmt.Fprintf(os.Stderr, "egress serve: %v\n", err)
		os.Exit(1)
	}
}
