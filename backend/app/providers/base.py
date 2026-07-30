from abc import ABC, abstractmethod
from app.models import CreateFunctionRequest, FunctionSummary, MetricsResponse


class FunctionProvider(ABC):
    """
    Common contract for anything the portal can deploy functions to.
    Add a new backend by implementing this and registering it in
    routers/functions.py - the frontend and the rest of the API never
    need to know the difference.
    """

    @abstractmethod
    async def list_functions(self) -> list[FunctionSummary]:
        ...

    @abstractmethod
    async def create_function(self, req: CreateFunctionRequest) -> FunctionSummary:
        ...

    @abstractmethod
    async def upsert_function(self, req: CreateFunctionRequest) -> FunctionSummary:
        """Create if missing, update in place (new image/config -> new revision) if it
        already exists - what CI redeploying the same function on every commit needs,
        as opposed to create_function which errors if the name is already taken."""
        ...

    @abstractmethod
    async def delete_function(self, name: str, **scope) -> None:
        ...

    @abstractmethod
    async def get_metrics(self, name: str, range_minutes: int, **scope) -> MetricsResponse:
        ...

    @abstractmethod
    async def invoke_function(self, name: str, method: str, path: str, body: str, **scope) -> dict:
        ...
