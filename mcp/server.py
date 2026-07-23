# mcp/server.py
import truststore
truststore.inject_into_ssl()

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

from rag_mcp import config
from rag_mcp.auth import TokenAuthMiddleware
from rag_mcp.blob_client import BlobWriter
from rag_mcp.embeddings_client import Embedder
from rag_mcp.flow import FlowStore
from rag_mcp.llm_client import ChatClient
from rag_mcp.reindex_client import ReindexClient
from rag_mcp.search_client import SearchStore
from rag_mcp.tools.articles import register_article_tools
from rag_mcp.tools.search import register_search_tools

config.ensure_required()

mcp = FastMCP(
    "docs-rag",
    stateless_http=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)

embedder = Embedder(config.AOAI_ENDPOINT, config.AOAI_KEY,
                    config.AOAI_EMBEDDING_DEPLOYMENT, config.AOAI_API_VERSION)
store = SearchStore(config.SEARCH_ENDPOINT, config.SEARCH_QUERY_KEY, config.SEARCH_INDEX_NAME)
chat = ChatClient(config.AOAI_ENDPOINT, config.AOAI_KEY,
                  config.AOAI_CHAT_DEPLOYMENT, config.AOAI_API_VERSION)
blob = BlobWriter(config.BLOB_CONNECTION_STRING, config.BLOB_CONTAINER)
flow = FlowStore()
reindexer = ReindexClient(config.REINDEXER_URL) if config.REINDEXER_URL else None

register_search_tools(mcp, embedder, store, chat)
register_article_tools(mcp, chat, blob, flow, reindexer)

app = TokenAuthMiddleware(mcp.streamable_http_app(), api_key=config.MCP_API_KEY)
