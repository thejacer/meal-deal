"""MCP (Model Context Protocol) client for web search integration.

Connects to the MCP server via SSE transport using the official mcp library.
The server exposes a 'web_search' tool powered by Brave Search.
"""

import json
import logging
from dataclasses import dataclass, field
from typing import Any, List, Optional

from mcp.client.sse import sse_client
from mcp import ClientSession

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class RecipeSearchResult:
    """Parsed recipe result from web search."""

    title: str
    source_url: str
    description: str
    ingredients: List[str] = field(default_factory=list)
    instructions: str = ""
    prep_time_minutes: Optional[int] = None
    servings: Optional[int] = None


class MCPSearchError(Exception):
    """Raised when MCP search fails."""

    pass


# Alias used by the approval service
MCPBraveSearch = None  # defined below after the class


class MCPSearchClient:
    """MCP client for searching recipes via the web_search tool."""

    def __init__(self, server_url: Optional[str] = None) -> None:
        self.server_url = server_url or get_settings().mcp_server_url

    async def search(self, query: str, count: int = 3) -> List[dict[str, Any]]:
        """Run a web search and return raw result dicts.

        Args:
            query: Search query string.
            count: Number of results to request.

        Returns:
            List of result dicts with keys: title, url, description.
        """
        logger.info(f"MCP web_search: {query!r}")
        try:
            async with sse_client(self.server_url, timeout=20) as (read, write):
                async with ClientSession(read, write) as session:
                    await session.initialize()
                    result = await session.call_tool(
                        "web_search",
                        {"query": query, "count": count},
                    )

                    if result.isError:
                        error_text = (
                            result.content[0].text if result.content else "unknown"
                        )
                        raise MCPSearchError(f"web_search tool error: {error_text}")

                    # The tool returns a JSON array as text content
                    raw_text = result.content[0].text if result.content else "[]"
                    logger.debug(f"MCP raw response: {raw_text[:500]}")

                    try:
                        items = json.loads(raw_text)
                    except json.JSONDecodeError:
                        items = []

                    if not isinstance(items, list):
                        items = [items] if isinstance(items, dict) else []

                    logger.info(
                        f"MCP search returned {len(items)} results for {query!r}"
                    )
                    return items

        except MCPSearchError:
            raise
        except Exception as e:
            raise MCPSearchError(f"MCP connection failed: {e}") from e

    async def search_recipes(
        self, query: str, max_results: int = 3
    ) -> List[RecipeSearchResult]:
        """Search for recipes and return structured results.

        Args:
            query: Recipe search query.
            max_results: Maximum number of results.

        Returns:
            List of RecipeSearchResult objects.
        """
        items = await self.search(query, count=max_results)
        results: List[RecipeSearchResult] = []
        for item in items[:max_results]:
            results.append(
                RecipeSearchResult(
                    title=item.get("title", query),
                    source_url=item.get("url", ""),
                    description=item.get("description", ""),
                )
            )
        return results


# Alias so the approval service import works unchanged
MCPBraveSearch = MCPSearchClient


# Singleton
_mcp_search_client: Optional[MCPSearchClient] = None


def get_mcp_search_client() -> MCPSearchClient:
    """Get global MCP search client instance."""
    global _mcp_search_client
    if _mcp_search_client is None:
        _mcp_search_client = MCPSearchClient()
    return _mcp_search_client


@dataclass
class MealGenerationContext:
    """Manages state during two-phase meal generation."""

    user_id: int
    preferences: dict
    current_phase: str = "titles"
    generated_titles: List[dict] = field(default_factory=list)
    grounded_recipes: dict = field(default_factory=dict)


async def search_recipes_for_meal(meal_title: str) -> Optional[RecipeSearchResult]:
    """Convenience function to search for a single recipe."""
    client = get_mcp_search_client()
    results = await client.search_recipes(meal_title, max_results=3)
    return results[0] if results else None
