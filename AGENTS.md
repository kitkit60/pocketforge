## Local and Hosted LLM Architecture

PocketForge must support optional local inference, hosted inference and hybrid inference.

### Local inference
- Support quantized models through suitable runtimes such as llama.cpp.
- Investigate GGUF Q4 and Q5 model variants.
- Support configurable model profiles, including small models around 0.5B, 1B and 3B parameters where compatible.
- Detect available device memory and runtime capabilities before loading a model.
- Never automatically load a model that exceeds the configured resource budget.
- Load models on demand, not permanently at application startup.
- Unload inactive models and release associated resources.
- Support bounded context windows and configurable generation limits.
- Investigate CPU inference and optional hardware acceleration.
- Provide graceful cancellation and recovery from out-of-memory errors.

### Task-specific inference
- Route individual tasks to suitable model profiles.
- Avoid running multiple large models concurrently.
- Separate completion, explanation, classification, debugging and complex reasoning tasks.
- Keep model selection configurable rather than hardcoding a single model.

### Hosted inference
- Support multiple OpenAI-compatible providers.
- Keep credentials server-side.
- Use hosted inference when local resources or model capability are insufficient.
- Support explicit user preferences for local-only, hosted-only and hybrid operation.
- Never silently use paid inference when the user has selected local-only mode.

### Hybrid inference
- Prefer local execution for suitable lightweight tasks.
- Escalate to hosted inference only when necessary and permitted.
- Allow users to approve or disable escalation.
- Avoid transferring private source code to hosted providers without user consent.

### Performance and privacy
- Show the selected model, execution mode and approximate resource requirements.
- Measure model loading time, inference latency and memory consumption.
- Keep model downloads separate from the initial application installation.
- Allow users to remove downloaded models.
- Never download or load all supported models automatically.