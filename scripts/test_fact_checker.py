"""python -m scripts.test_fact_checker [--offline]  (offline = rules only)"""
import sys

from src.agents.fact_checker import _facts_block, absolutes_check, fact_checker, number_check
from src.schemas import Source

SOURCES = [
    Source(url="https://www.devoteam.com/expert-view/ai-agents-customer-service-guide", title="Devoteam", facts=[
        "AI agents are changing how support tickets move through an organisation.",
        "AI-powered routing analyses intent, urgency, sentiment, and customer history to direct each inquiry.",
        "Intelligent triage reduces unnecessary escalations and lowers support costs."]),
    Source(url="https://klink.cloud/post/how-ai-agents-are-changing-the-future-of-customer-service-operations", title="Klink", facts=[
        "Gartner estimates AI will handle up to 60% of tier\u20111 inquiries by 2025.",
        "Klink.cloud customers using Kai Agent report automatic resolution of 56% of tickets with zero human intervention.",
        "Kai Agent users achieved 35% faster overall ticket resolution time and 20% higher customer satisfaction scores."]),
    Source(url="https://www.bolddesk.com/blogs/ai-agents-in-customer-service/amp", title="BoldDesk", facts=[
        "AI virtual assistants are projected to resolve 80% of customer service issues by 2029.",
        "AI assistants free up human agents to focus on complex cases by taking over repetitive tasks."]),
]

GOOD = """AI agents are changing how support tickets move through an organisation.

Devoteam reports that intelligent triage reduces unnecessary escalations and lowers support costs.

- Klink.cloud highlights that Gartner predicted AI would handle up to 60% of tier-1 inquiries by 2025.
- Per Klink.cloud, Kai Agent users report automatic resolution of 56% of tickets with zero human intervention, achieving 35% faster overall ticket resolution time and 20% higher customer satisfaction scores.
- BoldDesk cites a projection that AI virtual assistants will resolve 80% of customer service issues by 2029.

How is your support team considering AI agents for ticket management?

#CustomerSupport #AIAgents

Sources:
https://www.devoteam.com/expert-view/ai-agents-customer-service-guide"""

# planted errors: changed number, overstated claim, invented statistic
BAD = (GOOD.replace("56%", "76%")
       .replace("Devoteam reports that intelligent triage reduces", "Devoteam proves that intelligent triage eliminates")
       .replace("How is your", "Companies save an average of $4 million a year with AI agents, according to McKinsey.\n\nHow is your"))


# numbers are right, but several sentences aren't backed by any fact
SOURCES_INFER = [
    Source(url="https://www.domo.com/glossary/customer-service-ai-agents", title="Domo", facts=[
        "AI agents are shifting the role of human agents from responders to relationship managers.",
        "Freed from routine tickets, support staff can focus on retention, customer education, and proactive outreach."]),
    Source(url="https://www.devoteam.com/expert-view/ai-agents-customer-service-guide", title="Devoteam", facts=[
        "McKinsey research found that organisations using generative AI-enabled customer service agents saw a 14% increase in issue resolution per hour.",
        "Companies using generative AI are 35% less likely to report that human agents feel overwhelmed by the volume of information during customer calls."]),
    Source(url="https://klink.cloud/post/how-ai-agents-are-changing-the-future-of-customer-service-operations", title="Klink", facts=[
        "Kai Agent users achieved 35% faster overall ticket resolution time and 20% higher customer satisfaction scores."]),
]

INFER = """AI agents are changing operational metrics across customer service teams.

Support leaders are seeing shifts in team productivity and workload distribution as autonomous systems assist with daily operations.

- Devoteam highlights McKinsey research showing organizations using generative AI-enabled customer service agents saw a 14% increase in issue resolution per hour. This productivity boost allows teams to clear more inquiries in the same timeframe.
- Per Devoteam, companies using generative AI are 35% less likely to report that human agents feel overwhelmed by the volume of information during customer calls. Easing that information burden helps representatives stay focused during live interactions.
- Klink.cloud reports that Kai Agent users achieved 35% faster overall ticket resolution time and 20% higher customer satisfaction scores. Quicker resolution times directly support higher satisfaction ratings.
- Domo notes that AI agents are shifting the role of human agents from responders to relationship managers.

How is your organization adjusting agent roles as support tools evolve?

#CustomerSupport #AIAgents"""


def show(name: str, draft: str, offline: bool, sources=None) -> None:
    state = {"draft": draft, "sources": sources or SOURCES}
    print(f"\n===== {name} =====")
    if offline:
        fb = _facts_block(state)
        checks = number_check(draft, fb) + absolutes_check(draft, fb)
    else:
        checks = fact_checker(state)["claim_checks"]
    for c in checks:
        print(f"[{c.verdict:13}] {c.failure_reason or '-':14} {c.claim}\n{'':32}{c.note}")
    bad = [c for c in checks if c.verdict == "unsupported"]
    print(f"--> {len(bad)} unsupported claim(s) -> {'REVISE' if bad else 'pass to editor'}")


if __name__ == "__main__":
    offline = "--offline" in sys.argv
    show("GOOD post (expect 0 unsupported)", GOOD, offline)
    show("BAD post (expect: 76%, 'proves/eliminates', $4 million/McKinsey flagged)", BAD, offline)
    show("INFERENCE post (expect: hook, 'leaders are seeing', 'allows teams', 'helps representatives', 'directly support' flagged; the 4 stats supported)",
         INFER, offline, SOURCES_INFER)
