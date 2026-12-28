"""Opt-in integration test using an actual client, subprocess, and stdio transport."""

import asyncio
import json
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def run(command):
    launch = StdioServerParameters(command=command[0], args=command[1:])
    async with stdio_client(launch) as (read, write), ClientSession(read, write) as client:
        await client.initialize()
        tools = sorted(t.name for t in (await client.list_tools()).tools)
        assert tools == ["os1_compare", "os1_intent", "os1_policy", "os1_solve"]

        async def call(name, **args):
            reply = await client.call_tool(name, arguments=args)
            if reply.isError:
                raise RuntimeError("unexpected tool failure: " + name)
            return reply.structuredContent or json.loads(reply.content[0].text)

        policy = await client.call_tool("os1_policy", arguments={})
        assert not policy.isError and policy.content[0].text.startswith("# OS1")
        result = await call("os1_solve", question="7 * 8")
        assert (
            result["answer"] == "56"
            and result["status"] == "adopt"
            and result["receipt"]["adapter_calls"] == 0
        )
        question = "What did the recipient do?"
        assert (await call("os1_solve", question=question))["status"] == "needs_baseline"
        floor = await call("os1_solve", question=question, baseline=" not known\n")
        assert floor["answer"] == " not known\n" and floor["status"] == "fallback"
        turn = "I forgot my password. Please help me reset my password."
        start = await call("os1_intent", turns=[turn], prior_answers=[])
        assert start["status"] == "needs_baseline" and len(start["labels"]) == 47
        stop = await call("os1_intent", turns=[turn] * 5, prior_answers=["recover_password"] * 4)
        assert (
            stop["receipt"]["policy"] == "CERTIFIED_DEPTH_STOP"
            and stop["answer"] == "recover_password"
        )
        pairs = [dict(id="one", before=True, after=False), dict(id="two", before=False, after=True)]
        result = await call("os1_compare", rows=pairs, reference="A", variant="B")
        assert (
            result["net"] == 0
            and result["fixed_ids"] == ["two"]
            and result["broken_ids"] == ["one"]
        )
        print(
            json.dumps(
                dict(
                    tools=tools,
                    solver="adopt",
                    no_control="needs_baseline",
                    unchanged_control="fallback",
                    intent=stop["receipt"]["policy"],
                    fixed=result["fixed_count"],
                    broken=result["broke_correct_count"],
                    net=result["net"],
                )
            )
        )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("checks require Python assertions")
    asyncio.run(run(sys.argv[1:] or ["os1-mcp"]))
