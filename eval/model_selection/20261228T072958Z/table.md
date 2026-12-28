Real token counts per call: advocate 2200 in, 5940 out; judge 5247 in, 9496 out

| Model | Family | $/1M in | $/1M out | Valid first try | Latency | Tokens out | Test cost | Advocate call | Judge call | Full trial | Own-length advocate | Own-length judge | Own-length trial |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| google/gemini-3.8-flash | Google | 0.825 | 4.125 | yes | 39 s | 5162 | $0.0214 | $0.0263 | $0.0435 | $0.236 | $0.0231 | $0.0384 | $0.208 |
| openai/gpt-6.1-terra | OpenAI | 1.000 | 5.000 | yes | 18 s | 917 | $0.0078 | $0.0319 | $0.0527 | $0.286 | $0.0068 | $0.0126 | $0.065 |
| anthropic/claude-haiku-5.5 | Anthropic | 0.100 | 0.500 | NO (invalid) | 10 s | 1209 | $0.0010 | $0.0032 | $0.0053 | $0.029 | $0.0008 | $0.0015 | $0.008 |
| meta/muse-ember-1.1 | Meta | 0.070 | 0.350 | yes | 6 s | 1794 | $0.0008 | $0.0022 | $0.0037 | $0.020 | $0.0008 | $0.0014 | $0.007 |
| minimax/minimax-m4 | MiniMax | 0.800 | 3.100 | yes | 48 s | 5196 | $0.0179 | $0.0202 | $0.0336 | $0.182 | $0.0179 | $0.0300 | $0.161 |
| moonshotai/kimi-k3.2-flash | Moonshot | 0.300 | 1.200 | yes | 8 s | 890 | $0.0019 | $0.0078 | $0.0130 | $0.070 | $0.0017 | $0.0033 | $0.017 |
| x-ai/grok-4.7 | xAI | 2.000 | 6.000 | yes | 56 s | 3471 | $0.0268 | $0.0400 | $0.0675 | $0.363 | $0.0252 | $0.0438 | $0.232 |
| stepfun/step-5 | StepFun | 1.000 | 2.700 | yes | 6 s | 733 | $0.0043 | $0.0182 | $0.0309 | $0.166 | $0.0042 | $0.0084 | $0.042 |
| thinkingmachines/inkling-2-small | Thinking Machines | 0.150 | 0.500 | yes | 18 s | 1909 | $0.0007 | $0.0033 | $0.0055 | $0.030 | $0.0013 | $0.0023 | $0.012 |
| qwen/qwen3.8-max-0902 | Qwen | 2.000 | 6.000 | NO (invalid) | 33 s | 2390 | $0.0190 | $0.0400 | $0.0675 | $0.363 | $0.0187 | $0.0334 | $0.175 |

All tests together: $0.1016
