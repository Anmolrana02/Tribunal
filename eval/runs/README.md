# Evaluation records

One file per hearing. The files are never edited, so what they are is said here and by the `seat` in each file.

| Folder | v2 system | |
|---|---|---|
| `stability`, `swap`, `order_bias`, `no_arguments`, `doubt`, `trials` | **unpinned** | OpenRouter chose the host for each call; `seat` has no `host` |
| `pinned_*` | **pinned** | one host per seat, no fallback; `seat` has the `host` |
| `order_bias_10`, `neutral_control` | (v1 only) | Gemini directly: there is no host to choose |
