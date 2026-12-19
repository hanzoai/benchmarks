package main

import (
	"bytes"
	"encoding/json"
	"flag"
	"fmt"
	"io"
	"net"
	"os"
	"sync/atomic"

	corev3 "github.com/envoyproxy/go-control-plane/envoy/config/core/v3"
	extprocv3 "github.com/envoyproxy/go-control-plane/envoy/service/ext_proc/v3"
	"google.golang.org/grpc"
)

type aiExtProcServer struct {
	extprocv3.UnimplementedExternalProcessorServer
	apiKey        string
	reqsProcessed atomic.Int64
	chunksMetered atomic.Int64
}

func (s *aiExtProcServer) Process(stream extprocv3.ExternalProcessor_ProcessServer) error {
	for {
		req, err := stream.Recv()
		if err == io.EOF {
			return nil
		}
		if err != nil {
			return err
		}

		var resp *extprocv3.ProcessingResponse
		switch v := req.Request.(type) {
		case *extprocv3.ProcessingRequest_RequestHeaders:
			resp = &extprocv3.ProcessingResponse{
				Response: &extprocv3.ProcessingResponse_RequestHeaders{
					RequestHeaders: &extprocv3.HeadersResponse{
						Response: &extprocv3.CommonResponse{
							Status: extprocv3.CommonResponse_CONTINUE,
							HeaderMutation: &extprocv3.HeaderMutation{
								SetHeaders: []*corev3.HeaderValueOption{
									{
										Header: &corev3.HeaderValue{
											Key:      "authorization",
											RawValue: []byte("Bearer " + s.apiKey),
										},
									},
								},
							},
						},
					},
				},
			}
		case *extprocv3.ProcessingRequest_RequestBody:
			// Parse JSON request body for model routing (standard Envoy AI Gateway ext_proc path)
			var payload struct {
				Model  string `json:"model"`
				Stream bool   `json:"stream"`
			}
			_ = json.Unmarshal(v.RequestBody.GetBody(), &payload)
			s.reqsProcessed.Add(1)
			resp = &extprocv3.ProcessingResponse{
				Response: &extprocv3.ProcessingResponse_RequestBody{
					RequestBody: &extprocv3.BodyResponse{
						Response: &extprocv3.CommonResponse{
							Status: extprocv3.CommonResponse_CONTINUE,
						},
					},
				},
			}
		case *extprocv3.ProcessingRequest_ResponseHeaders:
			resp = &extprocv3.ProcessingResponse{
				Response: &extprocv3.ProcessingResponse_ResponseHeaders{
					ResponseHeaders: &extprocv3.HeadersResponse{
						Response: &extprocv3.CommonResponse{
							Status: extprocv3.CommonResponse_CONTINUE,
						},
					},
				},
			}
		case *extprocv3.ProcessingRequest_ResponseBody:
			// Inspect streamed SSE chunk for token/usage metering (standard Envoy AI Gateway STREAMED ext_proc path)
			body := v.ResponseBody.GetBody()
			if bytes.Contains(body, []byte("data:")) {
				s.chunksMetered.Add(1)
			}
			resp = &extprocv3.ProcessingResponse{
				Response: &extprocv3.ProcessingResponse_ResponseBody{
					ResponseBody: &extprocv3.BodyResponse{
						Response: &extprocv3.CommonResponse{
							Status: extprocv3.CommonResponse_CONTINUE,
						},
					},
				},
			}
		default:
			resp = &extprocv3.ProcessingResponse{}
		}

		if err := stream.Send(resp); err != nil {
			return err
		}
	}
}

func main() {
	listen := flag.String("listen", "127.0.0.1:50051", "gRPC ext_proc listen address")
	flag.Parse()

	apiKey := os.Getenv("OPENAI_API_KEY")
	if apiKey == "" {
		apiKey = "bench-upstream-custody-key" // placeholder, matches driver serve-mock --expect-key
	}

	ln, err := net.Listen("tcp", *listen)
	if err != nil {
		fmt.Fprintf(os.Stderr, "ext_proc listen: %v\n", err)
		os.Exit(1)
	}
	gsrv := grpc.NewServer()
	extprocv3.RegisterExternalProcessorServer(gsrv, &aiExtProcServer{apiKey: apiKey})
	fmt.Printf("envoy-ext-proc gRPC listening on %s\n", *listen)
	if err := gsrv.Serve(ln); err != nil {
		fmt.Fprintf(os.Stderr, "ext_proc serve: %v\n", err)
		os.Exit(1)
	}
}
