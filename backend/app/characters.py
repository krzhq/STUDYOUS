"""Character configuration contract shared by profiles and multiplayer snapshots."""

import copy
import json
from pathlib import Path
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, ValidationInfo

CATALOG = json.loads(
    (Path(__file__).parent / "data/wardrobe.json").read_text(encoding="utf-8")
)
ALLOWED = {
    group: {item["id"] for item in items} for group, items in CATALOG["groups"].items()
}


def default_character():
    return copy.deepcopy(CATALOG["default"])


class CharacterColors(BaseModel):
    model_config = ConfigDict(extra="forbid")
    skin: str = "#EAC3A5"
    hair: str = "#4B3732"
    eyes: str = "#648F80"
    top: str = "#AEBB9B"
    bottom: str = "#53667B"
    shoes: str = "#E4DFD4"
    glasses: str = "#393B3B"
    hat: str = "#8A7799"
    accessory: str = "#C4A361"
    accent: str = "#E4CB99"

    @field_validator("*")
    @classmethod
    def hex_color(cls, value):
        import re

        if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
            raise ValueError("A six-digit HEX color is required")
        return value.upper()


class CharacterConfig(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: Literal[1] = 1
    body: str = "masculine"
    hair: str = "hair-m-03"
    eyes: str = "eyes-m-00"
    brows: str = "brows-00"
    mouth: str = "mouth-01"
    top: str = "top-00"
    bottom: str = "bottom-02"
    shoes: str = "shoes-00"
    glasses: str | None = None
    hat: str | None = None
    accessory: str | None = None
    colors: CharacterColors = Field(default_factory=CharacterColors)

    @field_validator(
        "body",
        "hair",
        "eyes",
        "brows",
        "mouth",
        "top",
        "bottom",
        "shoes",
        "glasses",
        "hat",
        "accessory",
    )
    @classmethod
    def valid_part(cls, value, info: ValidationInfo):
        if value is None and info.field_name in ("glasses", "hat", "accessory"):
            return value
        if value not in ALLOWED[info.field_name]:
            raise ValueError("Unknown wardrobe part")
        return value


class CharacterUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    character: CharacterConfig
    character_revision: int = Field(ge=1)
