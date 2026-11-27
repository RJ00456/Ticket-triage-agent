"""Local Foundry Responses entry point for the same single ticket triage agent."""
import asyncio
import os

from agent_framework import Executor, WorkflowBuilder, WorkflowContext, handler
from agent_framework_foundry_hosting import ResponsesHostServer, WorkflowTurn

from src.agent import triage
from src.config import ROOT
from src.models import TicketIn


class TriageExecutor(Executor):
    @handler
    async def propose(self, ticket: TicketIn, context: WorkflowContext[None, str]) -> None:
        result = await asyncio.to_thread(triage, ticket)
        await context.yield_output(result.model_dump_json())


def build_workflow(_request):
    return WorkflowBuilder(start_executor=TriageExecutor(id="ticket-triage")).build()


async def parse_response(request):
    text = await request.get_input_text()
    return WorkflowTurn(input=TicketIn.model_validate_json(text or ""))


if __name__ == "__main__":
    os.environ.setdefault('AGENTSERVER_STATE_ROOT', str(ROOT / 'logs' / 'foundry-state'))
    ResponsesHostServer(workflow=build_workflow, parse_response=parse_response).run(host="127.0.0.1")
