from pydantic import BaseModel, Field
from typing import Literal, Optional

class PetDisplayPayload(BaseModel):
    timestamp: str
    emotion: Literal[
        "idle", "happy", "curious", "alert", 
        "tired", "focused", "grumpy", "sleeping"
    ]
    animation_id: str = Field(default="breath_loop")
    speech: Optional[str] = Field(default=None, max_length=120)
    stats: dict = Field(default_factory=lambda: {
        "energy": 100,
        "affinity": 50,
        "unread_emails": 0,
        "pending_tasks": 0
    })
    sound_cue: Literal["none", "chirp", "alert_soft", "alert_urgent", "snore"] = "none"
