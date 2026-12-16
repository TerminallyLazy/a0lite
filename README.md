<p align="center">
  <a href="https://youtu.be/ekjWZNXcfCk"><img src="https://raw.githubusercontent.com/agent0ai/a0lite/main/.github/assets/banner.svg" alt="Watch the Agent Zero Lite launch video on YouTube" width="100%"></a>
</p>

<p align="center">
  <a href="https://agent-zero.ai"><img alt="Website" src="https://img.shields.io/badge/www-agent--zero.ai-0A192F?style=flat&amp;logo=googlechrome&amp;logoColor=white"></a>
  &nbsp;
  <a href="https://discord.gg/B8KZKNsPpj"><img alt="Discord" src="https://img.shields.io/badge/Discord-5865F2?style=flat&amp;logo=discord&amp;logoColor=white"></a>
  &nbsp;
  <a href="https://x.com/Agent0ai"><img alt="X" src="https://img.shields.io/badge/X-000000?style=flat&amp;logo=x&amp;logoColor=white"></a>
  &nbsp;
  <a href="https://www.youtube.com/@AgentZeroFW"><img alt="YouTube" src="https://img.shields.io/badge/YouTube-FF0000?style=flat&amp;logo=youtube&amp;logoColor=white"></a>
  &nbsp;
  <a href="https://github.com/sponsors/agent0ai"><img alt="GitHub Sponsors" src="https://img.shields.io/badge/Sponsors-FF69B4?style=flat&amp;logo=githubsponsors&amp;logoColor=white"></a>
</p>

# Agent Zero Lite - smaller than Pi, more extensible

<img src="https://raw.githubusercontent.com/agent0ai/a0lite/main/.github/assets/benchmark.webp" width="100%" alt="Peak RAM during a print quote task — A0 Lite 34 MiB, Pi 122 MiB, Claude Code 184 MiB, Codex CLI 372 MiB. A0 Lite has zero external dependencies, one tool and 552 system tokens including tools and skills. It averaged 40% fewer tokens than Pi on 100 completed pairs.">

Agent Zero’s extension system, plugins and code execution, rebuilt into the smallest possible terminal agent.

- **One tool, the terminal.** More efficiency, freedom, power.
- **Zero runtime dependencies.** A0 Lite runs on the Python standard library.
- **Extensible all the way down.** Extensions can wrap or replace core functions and extend each other.
- **Settings at every level.** Configure globally, per folder or per chat. The closest setting wins.
- **Zero telemetry.** Your agent, not ours.

Watch the launch <a href="https://youtu.be/ekjWZNXcfCk">YT video</a>.

<p align="center">
  <img src="https://raw.githubusercontent.com/agent0ai/a0lite/main/.github/assets/session.webp" alt="A0 Lite building a bakery website on desktop and checking system health on an iPhone" width="100%"><br>
  <em>A0 Lite running in a desktop terminal and on an iPhone 17 via Pocket Distro. Fully functional, no jailbreak required.</em>
</p>

## Install

```sh
curl -LsSf https://a0lite.agent-zero.ai/install.sh | sh
```

Or with Python 3.12 or newer:

```sh
pip install a0lite
```

Or clone the repository and run `install.sh`:

```sh
git clone https://github.com/agent0ai/a0lite.git
cd a0lite
./install.sh
```

On Windows, run the same commands inside WSL.

Then run `a0` or `a0lite`.

## Persistent reasoning (beta)

For a long task, choose **OpenAI Responses** in `/provider` (uses `OPENAI_API_KEY`), then:

```text
/model gpt-6.3-astra
/reasoning persistent
```

[Persistent reasoning](https://developers.openai.com/api/docs/guides/persistent-reasoning) gives the model up to 24 hours per turn, including time waiting for local tools. It can cost more than fixed effort. Keep A0 Lite running: it streams in the foreground, not as a background job. The setting stays on for that model until `/reasoning default` or a fixed level such as `/reasoning high`.

The Codex subscription provider can send the same request, but its backend may not support the beta. A0 Lite never switches to paid API access automatically.

## A0 Lite vs Pi

| Metric | A0 Lite 0.10.0 | Pi 1.10.0 |
|---|---:|---:|
| External dependencies (direct / total) | **0 / 0** | 17 / 109 |
| Default tools | **1** | 4 |
| Extensibility | **187 extensible functions** | 41 event hooks |
| System prompt tokens (tools and skills included) | **552** | 1,097 |
| Tasks passed | **100/100** | **100/100** |
| Mean tokens per completed task | **5,816** | 9,642 |
| Peak RAM during task | **34 MiB** | 122 MiB |
| Installed size including runtime | **142 MiB** | 262 MiB |
| Source lines excluding tests | **4,582 Python** | 119,199 TypeScript |

We compared 25 short and medium tasks across debugging, development, everyday work, OS administration and server management on four models — GPT-6.3 Astra, GPT-6.2 Sol, Kimi K3.1 Pro and DeepSeek V4.1 Flash 1017. We scored one completed run per agent, task and model. See the [full benchmark report](https://github.com/agent0ai/a0lite/blob/main/tests/benchmarks/REPORT.md) for the tasks, methods and reproduction steps.

---

<p align="center">
  Made by <a href="https://agent-zero.ai">Agent Zero</a>
</p>
<p align="center">
  <a href="https://agent-zero.ai">Website</a> ·
  <a href="https://github.com/agent0ai">GitHub</a> ·
  <a href="https://discord.gg/B8KZKNsPpj">Discord</a> ·
  <a href="https://x.com/Agent0ai">X</a> ·
  <a href="https://www.youtube.com/@AgentZeroFW">YouTube</a> ·
  <a href="https://github.com/sponsors/agent0ai">Sponsor</a>
</p>
