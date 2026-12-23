---
title: "Example projects: pytest gate, choosing a judge, planning an eval"
description: "Three small projects you can run offline in under a minute: a pytest regression gate, choosing between two LLM judge prompts, and planning eval size."
---

# Example projects

Three small projects, each solving one problem from start to finish. Each has its own folder with a README, pinned
requirements and a small test, so you can copy the folder out and use it as the start of your own repository.

They run offline on Windows, macOS and Linux, need no API key and take under a minute. **All their data is
synthetic**: it shows how the method works, not how any real model performs.

| Your problem | Project | osel version |
|---|---|---|
| pytest scores my LLM app, and I want it to fail only on a real drop | [pytest-regression-gate](https://github.com/orridian/osel/tree/main/examples/pytest-regression-gate) | 0.1.0a6 or newer |
| I have two LLM judge prompts and some human labels. Which judge should I use? | [choose-a-judge](https://github.com/orridian/osel/tree/main/examples/choose-a-judge) | 0.1.0a7 or newer |
| I ran a small pilot. How many questions should I pay for? | [plan-before-spending](https://github.com/orridian/osel/tree/main/examples/plan-before-spending) | 0.1.0a6 or newer |

## Run one

```bash
git clone https://github.com/orridian/osel.git
cd osel/examples/plan-before-spending
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Then follow the README in that folder. The outputs shown there are checked against real output in osel's own tests.

## Read more

- [Python API](api.md), used by the pytest project
- [Is your LLM judge reliable?](judge-agreement.md), for the numbers that `osel agreement` prints
- [How many eval questions do I need?](power.md), for `osel power`
- [Statistics](statistics.md#what-the-intervals-mean-and-what-they-dont), for what an interval does and does not say
