"""Research tools with Progressive Disclosure pattern.

Tools are organized in three levels of detail:

LEVEL 1 - DISCOVERY (Low token usage, use first)
├── exa_discover: Quick web search, returns titles + URLs only
├── exa_linkedin_discover: Find LinkedIn profiles, names + URLs only
└── exa_find_similar: Find pages similar to a URL

LEVEL 2 - PREVIEW (Medium token usage, use selectively)
├── exa_get_highlights: Get key highlights for specific URLs
└── exa_linkedin_preview: Get profile highlights for LinkedIn URLs

LEVEL 3 - DEEP DIVE (High token usage, use sparingly)
├── exa_get_contents: Get full text content for URLs
└── tavily_deep_search: AI-summarized comprehensive search

UTILITY
└── think_tool: Strategic reflection and planning

Usage Pattern:
1. Start with DISCOVER to find relevant sources
2. Use PREVIEW to evaluate promising results
3. Only DEEP DIVE into the most relevant content
"""

import logging
from typing import Any

from exa_py import Exa
from langchain_core.tools import tool
from tavily import TavilyClient

logger = logging.getLogger(__name__)


# =============================================================================
# UTILITY TOOLS
# =============================================================================


@tool
def think_tool(thought: str) -> str:
    """Strategic thinking tool for planning and reflection.

    Use this to:
    - Plan your research strategy before searching
    - Reflect on results after each search
    - Decide which results need deeper investigation
    - Synthesize findings before moving on

    Args:
        thought: Your strategic thinking or reflection

    Returns:
        Confirmation that thinking was recorded
    """
    logger.info(f"Think: {thought[:200]}...")
    return "Thought recorded. Continue with your plan."


# =============================================================================
# RESEARCH TOOLS CLASS WITH PROGRESSIVE DISCLOSURE
# =============================================================================


class ResearchTools:
    """Research tools implementing progressive disclosure.

    Progressive Disclosure Pattern:
    - Start broad with discovery (low cost)
    - Preview promising results (medium cost)
    - Deep dive only when necessary (high cost)
    """

    def __init__(self, exa_api_key: str, tavily_api_key: str, max_results: int = 10):
        self.exa_client = Exa(api_key=exa_api_key)
        self.tavily_client = TavilyClient(api_key=tavily_api_key)
        self.max_results = max_results

    def create_tools(self) -> list[Any]:
        """Create all research tools organized by disclosure level."""

        # =================================================================
        # LEVEL 1: DISCOVERY - Lightweight, use first
        # =================================================================

        @tool
        def exa_discover(query: str, num_results: int = 10) -> str:
            """🔍 LEVEL 1: Discover relevant web pages (lightweight).

            START HERE. Returns only titles and URLs - very fast and cheap.
            Use this first to find what's available, then use other tools
            to get more details on promising results.

            Args:
                query: Search query (be specific for better results)
                num_results: Number of results (default 10, max 20)

            Returns:
                List of titles and URLs to explore further

            Example:
                exa_discover("Anthropic company culture engineering team")
            """
            try:
                num_results = min(num_results, 20)
                logger.info(f"[DISCOVER] {query}")

                response = self.exa_client.search(
                    query=query,
                    num_results=num_results,
                    type="neural",
                )

                if not response.results:
                    return "No results found. Try a different query."

                results = ["📋 DISCOVERED SOURCES (use exa_get_highlights or exa_get_contents for details):\n"]
                for idx, r in enumerate(response.results, 1):
                    pub_date = ""
                    if hasattr(r, "published_date") and r.published_date:
                        pub_date = f" ({r.published_date[:10]})"
                    results.append(f"{idx}. {r.title}{pub_date}\n   {r.url}")

                results.append(
                    f"\n💡 Found {len(response.results)} sources. Use exa_get_highlights to preview specific URLs."
                )
                return "\n".join(results)

            except Exception as e:
                logger.error(f"exa_discover failed: {e}")
                return f"Discovery failed: {e}"

        @tool
        def exa_linkedin_discover(query: str, num_results: int = 10) -> str:
            """🔍 LEVEL 1: Discover LinkedIn profiles (lightweight).

            START HERE for people research. Returns names and profile URLs only.
            Use exa_linkedin_preview to get more details on interesting profiles.

            Args:
                query: Search for people (e.g., "engineering manager at Stripe")
                num_results: Number of profiles (default 10, max 20)

            Returns:
                List of profile names and URLs

            Example:
                exa_linkedin_discover("software engineer recently joined Anthropic")
            """
            try:
                num_results = min(num_results, 20)
                logger.info(f"[LINKEDIN DISCOVER] {query}")

                response = self.exa_client.search(
                    query=query,
                    num_results=num_results,
                    include_domains=["linkedin.com/in"],
                    type="neural",
                )

                if not response.results:
                    return "No LinkedIn profiles found. Try different keywords."

                results = ["👥 DISCOVERED PROFILES (use exa_linkedin_preview for details):\n"]
                for idx, r in enumerate(response.results, 1):
                    # Extract name from title (usually "Name - Title | LinkedIn")
                    title = r.title or ""
                    name = title.split(" - ")[0] if " - " in title else title.split(" | ")[0]
                    results.append(f"{idx}. {name}\n   {r.url}")

                results.append(
                    f"\n💡 Found {len(response.results)} profiles. Use exa_linkedin_preview to see highlights."
                )
                return "\n".join(results)

            except Exception as e:
                logger.error(f"exa_linkedin_discover failed: {e}")
                return f"LinkedIn discovery failed: {e}"

        @tool
        def exa_find_similar(url: str, num_results: int = 5) -> str:
            """🔍 LEVEL 1: Find pages similar to a URL (for expanding research).

            Use this when you found a great source and want more like it.
            Returns titles and URLs of similar pages.

            Args:
                url: URL of a page you want to find similar content to
                num_results: Number of similar pages (default 5, max 10)

            Returns:
                List of similar pages

            Example:
                exa_find_similar("https://example.com/great-article")
            """
            try:
                num_results = min(num_results, 10)
                logger.info(f"[FIND SIMILAR] {url}")

                response = self.exa_client.find_similar(
                    url=url,
                    num_results=num_results,
                )

                if not response.results:
                    return "No similar pages found."

                results = ["📄 SIMILAR PAGES:\n"]
                for idx, r in enumerate(response.results, 1):
                    results.append(f"{idx}. {r.title}\n   {r.url}")

                return "\n".join(results)

            except Exception as e:
                logger.error(f"exa_find_similar failed: {e}")
                return f"Find similar failed: {e}"

        # =================================================================
        # LEVEL 2: PREVIEW - Get highlights, use selectively
        # =================================================================

        @tool
        def exa_get_highlights(urls: list[str]) -> str:
            """📖 LEVEL 2: Get key highlights from URLs (medium detail).

            Use this after discovery to preview promising results.
            Returns key snippets and highlights - enough to decide if
            you need full content.

            Args:
                urls: List of URLs to get highlights for (max 5)

            Returns:
                Key highlights and snippets from each URL

            Example:
                exa_get_highlights(["https://example.com/page1", "https://example.com/page2"])
            """
            try:
                urls = urls[:5]  # Limit to 5 URLs
                logger.info(f"[GET HIGHLIGHTS] {len(urls)} URLs")

                response = self.exa_client.get_contents(  # type: ignore[call-overload]
                    ids=urls,
                    highlights={
                        "num_sentences": 5,
                        "highlights_per_url": 3,
                    },
                    text=False,  # Don't get full text, just highlights
                )

                if not response.results:
                    return "Could not get highlights for these URLs."

                results = ["📌 HIGHLIGHTS:\n"]
                for r in response.results:
                    results.append(f"\n**{r.title}**")
                    results.append(f"URL: {r.url}")

                    if hasattr(r, "highlights") and r.highlights:
                        for h in r.highlights[:3]:
                            results.append(f"  • {h}")
                    else:
                        results.append("  (No highlights available)")

                results.append("\n💡 Need full content? Use exa_get_contents for specific URLs.")
                return "\n".join(results)

            except Exception as e:
                logger.error(f"exa_get_highlights failed: {e}")
                return f"Get highlights failed: {e}"

        @tool
        def exa_linkedin_preview(urls: list[str]) -> str:
            """📖 LEVEL 2: Preview LinkedIn profiles (medium detail).

            Use this after discovering profiles to see highlights.
            Returns key career highlights and skills.

            Args:
                urls: List of LinkedIn profile URLs (max 5)

            Returns:
                Profile highlights for each person

            Example:
                exa_linkedin_preview(["https://linkedin.com/in/person1"])
            """
            try:
                urls = urls[:5]
                logger.info(f"[LINKEDIN PREVIEW] {len(urls)} profiles")

                response = self.exa_client.get_contents(  # type: ignore[call-overload]
                    ids=urls,
                    highlights={
                        "num_sentences": 5,
                        "highlights_per_url": 5,
                    },
                    text=False,
                )

                if not response.results:
                    return "Could not preview these profiles."

                results = ["👤 PROFILE PREVIEWS:\n"]
                for r in response.results:
                    name = r.title.split(" - ")[0] if " - " in r.title else r.title.split(" | ")[0]
                    results.append(f"\n**{name}**")
                    results.append(f"URL: {r.url}")

                    if hasattr(r, "highlights") and r.highlights:
                        results.append("Key highlights:")
                        for h in r.highlights[:5]:
                            results.append(f"  • {h}")
                    else:
                        results.append("  (Limited profile visibility)")

                results.append("\n💡 Need full profile? Use exa_get_contents for the URL.")
                return "\n".join(results)

            except Exception as e:
                logger.error(f"exa_linkedin_preview failed: {e}")
                return f"LinkedIn preview failed: {e}"

        # =================================================================
        # LEVEL 3: DEEP DIVE - Full content, use sparingly
        # =================================================================

        @tool
        def exa_get_contents(urls: list[str], max_chars_per_url: int = 3000) -> str:
            """📚 LEVEL 3: Get full text content from URLs (use sparingly).

            ⚠️ HIGH TOKEN USAGE - Only use for URLs you've confirmed are relevant.

            Use this only when you need complete information from a source.
            Consider using exa_get_highlights first to verify relevance.

            Args:
                urls: URLs to get full content from (max 3)
                max_chars_per_url: Max characters per URL (default 3000)

            Returns:
                Full text content from each URL

            Example:
                exa_get_contents(["https://example.com/important-page"])
            """
            try:
                urls = urls[:3]  # Strictly limit to 3 URLs
                logger.info(f"[GET CONTENTS] {len(urls)} URLs")

                response = self.exa_client.get_contents(  # type: ignore[call-overload]
                    ids=urls,
                    text=True,
                    highlights=False,
                )

                if not response.results:
                    return "Could not get content for these URLs."

                results = ["📄 FULL CONTENT:\n"]
                for r in response.results:
                    results.append(f"\n{'='*60}")
                    results.append(f"**{r.title}**")
                    results.append(f"URL: {r.url}")
                    results.append("-" * 60)

                    if hasattr(r, "text") and r.text:
                        content = r.text[:max_chars_per_url]
                        if len(r.text) > max_chars_per_url:
                            content += "\n...[truncated]"
                        results.append(content)
                    else:
                        results.append("(No content available)")

                return "\n".join(results)

            except Exception as e:
                logger.error(f"exa_get_contents failed: {e}")
                return f"Get contents failed: {e}"

        @tool
        def tavily_deep_search(query: str) -> str:
            """📚 LEVEL 3: AI-powered deep search with synthesis (use for specific questions).

            ⚠️ HIGH TOKEN USAGE - Best for specific questions that need synthesis.

            Unlike Exa, Tavily provides AI-generated summaries synthesizing
            information across sources. Great for:
            - Salary/compensation questions
            - Company culture summaries
            - "What is X?" type questions

            Args:
                query: Specific question to research

            Returns:
                AI-synthesized answer with supporting sources

            Example:
                tavily_deep_search("What is the typical salary for senior engineer at Anthropic?")
            """
            try:
                logger.info(f"[TAVILY DEEP] {query}")

                response = self.tavily_client.search(
                    query=query,
                    max_results=5,
                    search_depth="advanced",
                    include_answer=True,
                    include_raw_content=False,
                )

                results = ["🔬 DEEP RESEARCH RESULTS:\n"]

                # AI-generated summary
                if response.get("answer"):
                    results.append("**AI Summary:**")
                    results.append(response["answer"])
                    results.append("")

                # Supporting sources
                results.append("**Sources:**")
                for idx, r in enumerate(response.get("results", [])[:5], 1):
                    results.append(f"{idx}. {r['title']}")
                    results.append(f"   {r['url']}")
                    snippet = r["content"][:300] + "..." if len(r["content"]) > 300 else r["content"]
                    results.append(f"   {snippet}")

                return "\n".join(results)

            except Exception as e:
                logger.error(f"tavily_deep_search failed: {e}")
                return f"Deep search failed: {e}"

        # Return all tools organized by level
        return [
            # Level 1: Discovery (use first)
            exa_discover,
            exa_linkedin_discover,
            exa_find_similar,
            # Level 2: Preview (use selectively)
            exa_get_highlights,
            exa_linkedin_preview,
            # Level 3: Deep Dive (use sparingly)
            exa_get_contents,
            tavily_deep_search,
            # Utility
            think_tool,
        ]


def create_research_tools(exa_api_key: str, tavily_api_key: str, max_results: int = 10) -> list[Any]:
    """Create research tools with progressive disclosure pattern.

    Tools are organized in three levels:
    - Level 1 (Discovery): exa_discover, exa_linkedin_discover, exa_find_similar
    - Level 2 (Preview): exa_get_highlights, exa_linkedin_preview
    - Level 3 (Deep Dive): exa_get_contents, tavily_deep_search
    - Utility: think_tool

    Args:
        exa_api_key: Exa.ai API key
        tavily_api_key: Tavily API key
        max_results: Default number of results for searches

    Returns:
        List of research tools
    """
    tools = ResearchTools(exa_api_key, tavily_api_key, max_results)
    return tools.create_tools()
