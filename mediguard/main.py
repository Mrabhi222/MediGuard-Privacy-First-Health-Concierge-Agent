import sys
from mediguard.cli import main_loop
from mediguard.mcp_server import mcp

if __name__ == "__main__":
    # If launched with server arguments, run as a standard MCP server
    if len(sys.argv) > 1 and sys.argv[1].lower() in ["--server", "--mcp"]:
        print("Starting MediGuard MCP Server on stdio transport...")
        mcp.run()
    else:
        main_loop()
