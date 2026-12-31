"""Models offered for the browser agent.

Ids come from https://docs.browser-use.com/cloud/agent/models (read December 2026).
An empty id leaves the choice to the Browser Use project's own default.
"""
AGENT_MODELS = [
    ("", "Browser Use default"),
    ("bu-4.0", "Browser Use 4.0"),
    ("bu-4.0-mini", "Browser Use 4.0 Mini"),
    ("gpt-6-luna", "GPT-6 Luna"),
    ("gpt-6.2-sol", "GPT-6.2 Sol"),
    ("claude-sonnet-5-5", "Claude Sonnet 5.5"),
    ("claude-opus-5-5", "Claude Opus 5.5"),
    ("gemini-3.6-flash", "Gemini 3.6 Flash"),
]
