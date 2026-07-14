"""Fixed editorial profile registry for the three-by-three output matrix."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class EditorialProfile:
    """One fixed editorial angle and target-platform pairing."""

    profile_id: str
    angle: str
    platform: str


ALL_EDITORIAL_PROFILES = tuple(
    EditorialProfile(f"{angle}.{platform}", angle, platform)
    for angle in ("hot", "fun", "warm")
    for platform in ("tiktok", "youtube_shorts", "facebook_reels")
)
PROFILE_BY_ID = {item.profile_id: item for item in ALL_EDITORIAL_PROFILES}


def resolve_profile_ids(requested: tuple[str, ...]) -> tuple[str, ...]:
    """Expand an empty selection and reject ambiguous or unknown profile IDs."""

    resolved = requested or tuple(PROFILE_BY_ID)
    if len(set(resolved)) != len(resolved):
        raise ValueError("profile_ids must not contain duplicates")
    unknown = tuple(item for item in resolved if item not in PROFILE_BY_ID)
    if unknown:
        raise ValueError(f"unknown profile_ids: {', '.join(unknown)}")
    return resolved
