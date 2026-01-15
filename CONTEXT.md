# Format JSONL Claude Code

Wpis JSONL:
```
type: "user" | "assistant" | "system"
sessionId, timestamp, uuid
cwd: "/home/przemo/projects/app"    ← ścieżka projektu
gitBranch: "feature/xyz"            ← branch
message.role: "user" | "assistant"
message.content: string | array
message.usage: {input_tokens, output_tokens, cache_creation_input_tokens, cache_read_input_tokens}
```

Content jako array:
```
[
  {type: "thinking", thinking: "..."},     ← IGNORUJ
  {type: "text", text: "Odpowiedź"},       ← wyciągnij text
  {type: "tool_use", name: "Bash", input: {...}}  ← tool usage
]
```

Tokeny (tylko assistant):
- Total input = input_tokens + cache_creation_input_tokens + cache_read_input_tokens
- Total output = output_tokens
