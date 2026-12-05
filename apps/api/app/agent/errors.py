"""Agent-specific failures."""


class AgentError(Exception):
    code = "agent_error"

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class AgentPermissionError(AgentError):
    code = "agent_permission_error"


class AgentContextError(AgentError):
    code = "agent_context_error"
