"""python -m scripts.test_editor [--offline]  (offline = rules only)"""
import sys

from src.agents.editor import editor, rule_issues
from src.schemas import Source

URLS = [
    "https://klink.cloud/post/how-ai-agents-are-changing-the-future-of-customer-service-operations",
    "https://www.devoteam.com/expert-view/ai-agents-customer-service-guide",
    "https://www.zendesk.com/blog/how-ai-is-changing-customer-expectations",
    "https://beam.ai/agentic-insights/the-end-of-chatbots-ai-agents-are-taking-over-customer-service-now",
    "https://www.domo.com/glossary/customer-service-ai-agents",
]
SOURCES = [Source(url=u, title=u) for u in URLS]
SRC_BLOCK = "\n\nSources:\n" + "\n".join(URLS)

GOOD = """Gartner predicted that AI would handle up to 60 percent of tier-1 inquiries by 2025.

Devoteam notes that AI-powered routing analyses intent, urgency, sentiment, and customer history. Zendesk states that AI agents can provide 24/7 support and handle complex customer interactions from start to finish.

- McKinsey research cited by Devoteam found a 14 percent increase in issue resolution per hour with generative AI-enabled customer service agents.
- Per Devoteam, organisations using generative AI saw a 9 percent reduction in time spent handling issues.
- Klink.cloud reports that customers using Kai Agent report automatic resolution of 56 percent of tickets and achieved 20 percent higher customer satisfaction scores.
- Beam.ai notes that AI agents dynamically adapt to the flow of dialogue instead of using rigid scripts and can detect frustration in customer interactions to adjust their tone.

Domo states that AI agents shift the role of human agents from responders to relationship managers, where support staff can focus on retention, customer education, and proactive outreach.

Which of these operational metrics are you evaluating for your support operations?

#CustomerSupport #CustomerService #AIAgents #CustomerExperience""" + SRC_BLOCK

SHORT = """Devoteam notes that AI-powered routing analyses intent, urgency, sentiment, and customer history.

Zendesk states that AI agents can provide 24/7 support.

How is your team using AI agents?

#CustomerSupport #AIAgents""" + SRC_BLOCK

TAGGY = ("**" + GOOD.split("\n")[0] + "**" + GOOD[len(GOOD.split("\n")[0]):]
         ).replace("#CustomerExperience", "#CustomerExperience #AI #Tech #Future #Innovation #Support #CX")

HYPE = """AI agents are completely REVOLUTIONIZING customer support and you cannot afford to miss it!!!

Gartner predicted that AI would handle up to 60 percent of tier-1 inquiries by 2025. Wow. Just wow. If your team is not on this wave right now, you are already falling behind everyone else in the market, and the gap is growing every single day.

McKinsey research cited by Devoteam found a 14 percent increase in issue resolution per hour. Incredible! Devoteam also reports a 9 percent reduction in time spent handling issues. Amazing results that every leader needs to see today.

Klink.cloud reports automatic resolution of 56 percent of tickets with Kai Agent, and 20 percent higher customer satisfaction scores. This is the future and it is happening right now, so jump in and transform your whole business immediately before it is too late for you!

Are you ready to win the AI race? Comment YES below!

#AI #Support #Future #Winning""" + SRC_BLOCK

CASES = [
    ("GOOD (expect approved)", GOOD),
    ("SHORT (expect: length issue)", SHORT),
    ("TAGGY (expect: 11 hashtags + bold markers; LLM may add more)", TAGGY),
    ("HYPE (expect: rules pass, LLM flags tone for 'practical, not hype')", HYPE),
]


def main() -> None:
    offline = "--offline" in sys.argv
    for name, draft in CASES:
        state = {"draft": draft, "sources": SOURCES, "audience": "customer support leaders", "tone": "practical, not hype"}
        words = len(draft.split("\n\nSources:")[0].split())
        print(f"\n===== {name}  [{words} words] =====")
        if offline:
            issues, approved = rule_issues(draft, set(URLS)), None
            approved = not issues
        else:
            v = editor(state)["editor_verdict"]
            issues, approved = v.issues, v.approved
        for i in issues:
            print(f"  [{i.type}] {i.detail}")
        print(f"--> approved={approved}")


if __name__ == "__main__":
    main()
