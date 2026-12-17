"""Unified failures for the public hardware Skill API. Author: Kawhi.He."""


class QaSkillError(RuntimeError):
    """Describe a failed action with device, action and reason.

    Args:
        device: Human-readable device identity, including channel if available.
        action: Public action name.
        reason: Expected/actual details or the original failure description.
    Returns:
        A RuntimeError instance with device, action and reason attributes.
    Author: Kawhi.He.
    """

    def __init__(self, device: str, action: str, reason: str) -> None:
        """Initialize the failure with structured diagnostic details.

        Args:
            device: Human-readable device identity.
            action: Name of the failed action.
            reason: Failure description, including expected/actual details.
        Returns:
            None.
        Author: Kawhi.He.
        """
        self.device = device
        self.action = action
        self.reason = reason
        super().__init__(f"device={device}; action={action}; reason={reason}")
