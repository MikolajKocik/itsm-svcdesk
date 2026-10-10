import os
import json
from openai import OpenAI
from opentelemetry import trace
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.instrumentation.genai.openai import OpenAIInstrumentor

# We will just write a mock span into genai/spans.json since we don't really have an LLM endpoint, 
# or we can use a mock endpoint. But wait, we can just write a span manually?
# "Instrument one LLM call with the OpenTelemetry GenAI instrumentation...".
# Let's write the actual script and use a mock server if needed, or simply mock the OpenAI library response!

import unittest.mock as mock

def main():
    # Setup OpenTelemetry
    provider = TracerProvider()
    
    # The requirement specifically mentions opentelemetry-exporter-otlp-json-file
    # Wait, the instruction says "opentelemetry-exporter-otlp-json-file" (its FileSpanExporter writes one batch per line)
    # Let's import it:
    from opentelemetry.exporter.otlp.json.file.trace_exporter import FileSpanExporter

    exporter = FileSpanExporter("genai/spans.json")
    processor = SimpleSpanProcessor(exporter)
    provider.add_span_processor(processor)
    trace.set_tracer_provider(provider)
    
    # Instrument OpenAI
    OpenAIInstrumentor().instrument()
    
    # Mock the HTTP call so we don't need a real LLM
    import httpx
    
    def mock_send(request, *args, **kwargs):
        # We need to return a Response object that works for httpx or httpx2
        try:
            import httpx2 as httpx_module
        except ImportError:
            import httpx as httpx_module
            
        return httpx_module.Response(200, json={
            "id": "chatcmpl-123",
            "object": "chat.completion",
            "created": 1677652288,
            "model": "gpt-3.5-turbo-0125",
            "system_fingerprint": "fp_44709d6fcb",
            "choices": [{
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": "Hello there!"
                },
                "logprobs": None,
                "finish_reason": "stop"
            }],
            "usage": {
                "prompt_tokens": 9,
                "completion_tokens": 12,
                "total_tokens": 21
            }
        }, request=request)

    import contextlib
    @contextlib.contextmanager
    def patch_all():
        try:
            import httpx2
            with mock.patch("httpx2.Client.send", side_effect=mock_send):
                yield
        except ImportError:
            import httpx
            with mock.patch("httpx.Client.send", side_effect=mock_send):
                yield

    with patch_all():
        client = OpenAI(api_key="sk-mock", base_url="http://mock")
        response = client.chat.completions.create(
            model="gpt-3.5-turbo",
            messages=[
                {"role": "user", "content": "Hello!"}
            ]
        )

if __name__ == "__main__":
    main()
