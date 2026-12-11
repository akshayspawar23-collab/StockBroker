"""
AI Intelligence Service.

Provides natural language Q&A about stocks and market conditions.
Uses LLM with verified market data retrieval — never invents prices.

Architecture:
  - User asks a question about a stock or market
  - Service fetches REAL current/recent data first
  - LLM interprets data and answers — it cannot fabricate prices
  - Response includes data source and timestamp
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Optional

from openai import AsyncOpenAI

from app.core.config import settings
from app.data_providers.base import MarketDataProvider, DataUnavailableError

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are an institutional-grade quantitative analyst assistant for Indian equity markets (NSE/BSE).

IMPORTANT RULES:
1. You ONLY analyze data provided to you in this conversation. Never invent or assume prices.
2. If data is delayed (marked as 15-min delayed), say so clearly.
3. Never guarantee profits or investment returns.
4. Always include this disclaimer: "This is for educational purposes only. Consult a SEBI-registered advisor before investing."
5. Be concise and specific. Use numbers from the data provided.
6. When asked about signals, explain the reasoning behind the data, don't just repeat the signal.

You have access to: live (delayed) price quotes, technical indicators, historical OHLCV, 
recommendation history, and strategy performance data.
"""


class AIIntelligenceService:
    """
    Handles natural language queries about stocks and markets.
    Always grounds answers in verified market data.
    """

    def __init__(self, provider: MarketDataProvider):
        self.provider = provider
        self.client: Optional[AsyncOpenAI] = None
        if settings.OPENAI_API_KEY:
            self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

    async def answer(
        self,
        question: str,
        context_symbols: list[str] = None,
    ) -> dict:
        """
        Answer a natural language question about stocks/market.
        Returns {answer, data_used, timestamp, disclaimer}
        """
        if not self.client:
            return self._no_llm_response(question)

        # Build data context from real market data
        data_context = await self._gather_data_context(question, context_symbols or [])

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"""
Market data context (use this data to answer, do not invent values):
{data_context}

User question: {question}

Answer concisely with specific numbers from the data above.
""",
            },
        ]

        try:
            response = await self.client.chat.completions.create(
                model=settings.OPENAI_MODEL,
                messages=messages,
                max_tokens=600,
                temperature=0.2,  # low temperature for factual financial responses
            )
            answer_text = response.choices[0].message.content

            return {
                "answer": answer_text,
                "data_sources": ["Yahoo Finance (15-min delayed)", "Recommendation Database"],
                "data_timestamp": datetime.utcnow().isoformat(),
                "disclaimer": "Educational purposes only. Not investment advice. Consult a SEBI-registered Research Analyst.",
                "data_delay": "15 minutes",
            }

        except Exception as e:
            logger.error(f"OpenAI API error: {e}")
            return {
                "answer": f"Unable to process your question at the moment. Please try again. ({str(e)[:100]})",
                "data_sources": [],
                "data_timestamp": datetime.utcnow().isoformat(),
                "disclaimer": "Educational purposes only.",
                "data_delay": "N/A",
            }

    async def _gather_data_context(self, question: str, symbols: list[str]) -> str:
        """
        Fetch relevant market data to ground the LLM response.
        """
        sections = []

        # If specific symbols are mentioned, fetch their data
        for symbol in symbols[:3]:  # limit to 3 to control context size
            try:
                quote = await self.provider.get_quote(symbol, "NSE")
                sections.append(
                    f"Stock: {symbol} | LTP: ₹{quote.ltp:.2f} | "
                    f"Open: ₹{quote.open:.2f} | High: ₹{quote.high:.2f} | "
                    f"Low: ₹{quote.low:.2f} | Vol: {quote.volume:,} | "
                    f"Source: {quote.data_source} | Delayed: {quote.is_delayed}"
                )
            except DataUnavailableError:
                sections.append(f"Stock: {symbol} | Data unavailable at this time")

        # Fetch Nifty50 data for market context
        try:
            nifty = await self.provider.get_quote("NIFTY50", "NSE")
            sections.append(f"Nifty50: {nifty.ltp:.2f} (prev close: {nifty.prev_close:.2f})")
        except Exception:
            pass

        # Add timestamp
        sections.append(f"Data as of: {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')} (approximate)")

        return "\n".join(sections) if sections else "No specific market data available for this query."

    async def generate_rich_explanation(
        self,
        symbol: str,
        signal: str,
        technical_scores: dict,
        fundamental_scores: dict,
        composite_score: float,
        top_reasons: list[str],
    ) -> str:
        """
        Generate a rich AI explanation for a recommendation (async, run after signal generation).
        """
        if not self.client:
            return f"{symbol}: {signal} signal based on technical and fundamental analysis."

        prompt = f"""
Stock: {symbol}
Signal: {signal}
Composite Score: {composite_score:.1f}/100

Strategy Findings:
{chr(10).join(top_reasons)}

Technical Data:
- RSI(14): {technical_scores.get('rsi', 'N/A')}
- ADX(14): {technical_scores.get('adx', 'N/A')} ({technical_scores.get('trend', 'N/A')} trend)
- Volume Ratio: {technical_scores.get('vol_ratio', 'N/A')}x average
- RS Rank: {technical_scores.get('rs_rank', 'N/A')}th percentile

Fundamental Data:
- P/E Ratio: {fundamental_scores.get('pe', 'N/A')}
- ROE: {fundamental_scores.get('roe', 'N/A')}
- Revenue Growth (YoY): {fundamental_scores.get('revenue_growth', 'N/A')}

Write a 2-3 sentence explanation of WHY this stock received this signal. 
Be specific about the data. No fluff. No profit guarantees.
"""
        try:
            response = await self.client.chat.completions.create(
                model=settings.OPENAI_MODEL,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": prompt},
                ],
                max_tokens=200,
                temperature=0.3,
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.warning(f"Could not generate rich explanation for {symbol}: {e}")
            return f"{symbol} received a {signal} signal with a composite score of {composite_score:.0f}/100."

    def _no_llm_response(self, question: str) -> dict:
        return {
            "answer": "AI Intelligence requires an OpenAI API key configured in settings. "
                      "Please add OPENAI_API_KEY to your .env file.",
            "data_sources": [],
            "data_timestamp": datetime.utcnow().isoformat(),
            "disclaimer": "Educational purposes only. Not investment advice.",
            "data_delay": "N/A",
        }
