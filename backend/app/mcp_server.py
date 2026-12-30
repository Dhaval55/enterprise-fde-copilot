"""FastMCP server exposing get_order_status and process_refund tools."""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mcp.server.fastmcp import FastMCP
from app.db import get_order, process_refund, init_db

mcp = FastMCP("fde-support-co-pilot")


@mcp.tool()
def get_order_status(order_id: str) -> dict:
    """Get the status and details of an order by order ID (e.g., ORD-1001)."""
    init_db()
    order = get_order(order_id)
    if order is None:
        return {"found": False, "message": f"Order {order_id} not found."}
    return {"found": True, "order": order}


@mcp.tool()
def process_refund(order_id: str, amount: float) -> dict:
    """Process a refund for an order. Amounts > $50 require HITL approval via the API."""
    init_db()
    return process_refund(order_id, amount)


if __name__ == "__main__":
    print("[MCP] Starting FastMCP server...")
    mcp.run()
