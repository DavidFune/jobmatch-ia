from dataclasses import dataclass

@dataclass(frozen=True)
class DeleteProfileOutput:
    profile_id: str
    deleted:    bool