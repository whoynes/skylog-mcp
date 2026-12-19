"""Expose the packaged skill to clients with MCP prompts or resources."""

from pathlib import Path

SKILL_DIR = Path(__file__).parent / "plugin/skills/skylog-research"
SKILL = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")


def register_guides(server):
    @server.resource("skill://skylog-research/SKILL.md", mime_type="text/markdown")
    def skill_file() -> str:
        """Skylog research instructions in Agent Skills format."""
        return SKILL

    @server.resource(
        "skill://skylog-research/agents/openai.yaml", mime_type="application/yaml"
    )
    def skill_metadata() -> str:
        """Optional Codex interface and local MCP dependency metadata."""
        return (SKILL_DIR / "agents/openai.yaml").read_text(encoding="utf-8")

    @server.resource(
        "skill://skylog-research/references/catalog-counts.md",
        mime_type="text/markdown",
    )
    def catalog_counts_guide() -> str:
        """Count detections in a verified catalog and record a reproducible result."""
        return (SKILL_DIR / "references/catalog-counts.md").read_text(encoding="utf-8")

    @server.resource(
        "skill://skylog-research/references/imaging.md", mime_type="text/markdown"
    )
    def imaging_guide() -> str:
        """Plan an operator-approved local FITS study and inspect its evidence."""
        return (SKILL_DIR / "references/imaging.md").read_text(encoding="utf-8")

    @server.resource(
        "skill://skylog-research/references/investigations.md",
        mime_type="text/markdown",
    )
    def investigations_guide() -> str:
        """Choose a first question, check an alternative and resume a study."""
        return (SKILL_DIR / "references/investigations.md").read_text(encoding="utf-8")

    @server.resource("skylog://skills/skylog-research", mime_type="text/markdown")
    def research_skill() -> str:
        """Roman hypothesis testing and evidence handoff procedure."""
        return SKILL

    @server.prompt()
    def investigate(question: str) -> str:
        """Investigate a Roman observation using the Skylog research skill."""
        return SKILL.split("---", 2)[-1] + "\n\nResearch question\n" + question
