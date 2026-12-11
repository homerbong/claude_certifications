import asyncio
import sys
import os
from dotenv import load_dotenv
from contextlib import AsyncExitStack

from mcp_client import MCPClient
from core.openai_adapter import OpenAICompatibleClaude

from core.cli_chat import CliChat
from core.cli import CliApp

load_dotenv()

# Model configuration
nous_model = os.getenv("NOUS_MODEL", "")
nous_api_key = os.getenv("NOUS_API_KEY", "")
nous_base_url = os.getenv("NOUS_BASE_URL", "")


assert nous_model, "Error: NOUS_MODEL cannot be empty. Update .env"
assert nous_api_key, (
    "Error: NOUS_API_KEY cannot be empty. Update .env"
)
assert nous_base_url, "Error: NOUS_BASE_URL cannot be empty. Update .env"


async def main():
    claude_service = OpenAICompatibleClaude(
        model=nous_model,
        api_key=nous_api_key,
        base_url=nous_base_url,
    )

    server_scripts = sys.argv[1:]
    clients = {}

    command, args = (
        ("uv", ["run", "mcp_server.py"])
        if os.getenv("USE_UV", "0") == "1"
        else ("python", ["mcp_server.py"])
    )

    async with AsyncExitStack() as stack:
        doc_client = await stack.enter_async_context(
            MCPClient(command=command, args=args, claude_service=claude_service)
        )
        clients["doc_client"] = doc_client

        for i, server_script in enumerate(server_scripts):
            client_id = f"client_{i}_{server_script}"
            client = await stack.enter_async_context(
                MCPClient(command="uv", args=["run", server_script])
            )
            clients[client_id] = client

        chat = CliChat(
            doc_client=doc_client,
            clients=clients,
            claude_service=claude_service,
        )

        cli = CliApp(chat)
        await cli.initialize()
        await cli.run()


if __name__ == "__main__":
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    asyncio.run(main())
