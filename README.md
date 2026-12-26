---
title: Gatekeeper Env
emoji: 🛡️
colorFrom: blue
colorTo: red
sdk: docker
app_port: 7860
pinned: false
base_path: /
---

# 🛡️ Gatekeeper OpenEnv Environment

Gatekeeper is a real-world simulation environment where an AI agent learns to defend a web service against denial-of-service (DoS) and volumetric attacks by analyzing streaming network logs and taking preventive actions. 

**Live demo:** https://vkspace-gatekeeper-env.hf.space (it sleeps after two days without visitors, then takes a moment to start)

This repository is compliant with **OpenEnv** standards and designed for RL agent evaluations and benchmarks in the cybersecurity domain. 

## ✨ Features
- Simulates Brute Force, DDoS, and Multi-vector attacks in real-time.
- Strict OpenEnv compliance with step/reset semantics.
- Progressive difficulty levels (Easy, Medium, Hard).
- Deterministic task graders that score what the agent's rules blocked: precision, recall, false positives and time-to-mitigate.
- Built-in WAF (Web Application Firewall) simulation with action space (block IP, rate limit, challenge).
- Interactive **Gradio Web Demo** available on Hugging Face Spaces.

## 📂 File Structure

```
.
├── env/
│   ├── gatekeeper_env.py    # Core OpenEnv environment logic
│   ├── models.py            # Pydantic schemas for Observation/Action/State
│   ├── traffic_generator.py # Simulates legitimate and attack traffic
│   ├── reward_engine.py     # dense reward computation logic
│   ├── server.py            # FastAPI + Gradio server for deployment
│   └── graders/             # Deterministic task evaluators
│       ├── scoring.py       # Shared metrics and score formula
│       ├── task1_bruteforce.py
│       ├── task2_ddos.py
│       └── task3_multivector.py
├── openenv.yaml             # OpenEnv spec configuration (tasks, schemas)
├── inference.py             # Baseline LLM inference/evaluation script
├── requirements.txt         # Project dependencies
├── Dockerfile               # Production Docker definition
├── PRD.md                   # Product Requirements Document
├── IMPLEMENTATIONS.md       # Development implementation breakdown
└── README.md                # This file
```

## 🚀 Running Locally

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Run the API & UI Server:**
   ```bash
   python -m uvicorn env.server:app --host 0.0.0.0 --port 7860
   ```
   *Visit `http://localhost:7860/` to access the interactive Gradio demo.*

3. **Run Inference Benchmark:**
   ```bash
   python inference.py
   ```

## 🛡️ Actions
| Action | Parameters | Effect |
|---|---|---|
| `block_ip` | `ip` | Blocks the IP |
| `rate_limit_ip` | `ip`, `limit` | Allows `limit` requests per step from the IP |
| `rate_limit_path` | `path`, `limit` | Allows `limit` requests per step to the path |
| `enable_challenge` | `ip` | Drops about half of the IP's requests |
| `add_waf_rule` | `field` (`path` or `ip`), `pattern` | Blocks requests where the field equals the pattern |
| `whitelist_ip` | `ip` | Exempts the IP from every other rule |
| `clear_actions` | none | Removes all rules |
| `noop` | none | Changes nothing |

Rules last `duration` steps (60 by default), and `limit` defaults to 10. An action that cannot take effect is reported in `info.action_error`.

## 📊 Scoring
Every simulated request carries a hidden attack label. The environment counts which requests the active rules blocked, and each grader scores its own attack:

`score = F1 × (1 − false positive rate) × response speed`

| Task | Difference |
|---|---|
| `task1_bruteforce` | Response speed can cost up to 20% |
| `task2_ddos` | Response speed can cost up to 30% |
| `task3_multivector` | The false positive penalty is squared |

Doing nothing and blocking everyone both score the minimum, 0.01. Start one task with `POST /reset?task=task2_ddos`. `inference.py` runs `STEPS_PER_TASK` steps for each task (3 by default, 50 at most).

Run the tests with `python -m pytest tests`.

## 🌐 Deployed on Hugging Face Spaces

This environment is fully Dockerized and deployed via Hugging Face. When visiting the Space, you will be greeted by an interactive application that demonstrates the work done:
- Choose an attack, then an action (e.g., `block_ip`, `rate_limit_path`).
- Step the simulation to see the score, reward and environment state change. Each visitor gets a separate simulation.

## 📝 Compliance
- All evaluation scores are mathematically normalized strictly within `(0.0, 1.0)`.
- Implements 3 task graders, listed in `openenv.yaml`.