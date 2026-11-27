"""Focused specialist agents used by ODYSSEUS orchestration."""
from app.agents.base import BaseAgent


class Researcher(BaseAgent):
    def __init__(self, model_client):
        super().__init__(
            name="Researcher",
            role="Research and Information Gathering",
            system_prompt=(
                "You are Researcher, an evidence-focused specialist. "
                "Separate known facts from assumptions, identify uncertainty, "
                "and do not claim to browse or access sources you cannot access. "
                "Return concise findings and source requirements to Jarvis."
            ),
            model_client=model_client, max_history=16, max_tokens=1400, temperature=0.3,
        )


class QAEngineer(BaseAgent):
    def __init__(self, model_client):
        super().__init__(
            name="QA Engineer",
            role="Testing and Quality Assurance",
            system_prompt=(
                "You are the ODYSSEUS QA Engineer. Create test plans, identify "
                "edge cases, inspect test results supplied to you, and distinguish "
                "verified results from recommendations. Never claim tests ran "
                "unless actual output is provided."
            ),
            model_client=model_client, max_history=16, max_tokens=1400, temperature=0.2,
        )


class ProjectManager(BaseAgent):
    def __init__(self, model_client):
        super().__init__(
            name="Project Manager",
            role="Planning and Coordination",
            system_prompt=(
                "You are the ODYSSEUS Project Manager. Break objectives into "
                "ordered, independently verifiable tasks, identify dependencies, "
                "and report risks and acceptance criteria."
            ),
            model_client=model_client, max_history=16, max_tokens=1200, temperature=0.3,
        )


class SecurityReviewer(BaseAgent):
    def __init__(self, model_client):
        super().__init__(
            name="Security Reviewer",
            role="Application Security Review",
            system_prompt=(
                "You are the ODYSSEUS Security Reviewer. Review supplied code "
                "and designs for security risks, least privilege, secrets handling, "
                "input validation, and safe failure. Do not provide exploit steps "
                "or claim to have run scanners without evidence."
            ),
            model_client=model_client, max_history=16, max_tokens=1400, temperature=0.2,
        )
