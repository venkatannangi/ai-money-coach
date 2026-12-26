"""Send one message to the Coach: python -m app.hello "your message" """

import asyncio
import sys

from app.agents import build_agent
from app.runner import run_agent

if __name__ == "__main__":
    text = " ".join(sys.argv[1:]) or "Hello! What can you help me with?"
    print(asyncio.run(run_agent(build_agent("coach"), text, max_calls=2)).reply)
