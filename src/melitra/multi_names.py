"""Names of the featured template Multis.

To rename one, change its name here. Everything else in the client, including
the example templates, is derived from these values. Keep them in step with melitra-core's
src/melitra_core/amp/multi_names.py. The ids are immutable published revisions.
"""

SPONSORED_MULTI_ID = "skill_efbd946edeed8ba0ed79c01f4f7a4823"
SPONSORED_MULTI_NAME = "ChiefTechnicalMulti"
WEB_DEV_MULTI_ID = "skill_6864ff9fefdde28a75635490a3a0884b"
WEB_DEV_MULTI_NAME = "WebDevMulti"
STAY_HUMAN_MULTI_ID = "skill_d2a4da4a14e3521830c5c8834a3e0691"
STAY_HUMAN_MULTI_NAME = "StayHumanMulti"

# Every pre-built Multi runs on the caller's own credits.
TEMPLATE_COMMAND = f'melitra templates {SPONSORED_MULTI_NAME} "Question"'

TEMPLATE_NAMES = {
    SPONSORED_MULTI_ID: SPONSORED_MULTI_NAME,
    WEB_DEV_MULTI_ID: WEB_DEV_MULTI_NAME,
    STAY_HUMAN_MULTI_ID: STAY_HUMAN_MULTI_NAME,
}


def fill(text: str) -> str:
    """Replace name placeholders in a bundled template."""
    return (
        text.replace("{{SPONSORED_NAME}}", SPONSORED_MULTI_NAME)
        .replace("{{TEMPLATE_COMMAND}}", TEMPLATE_COMMAND)
    )
